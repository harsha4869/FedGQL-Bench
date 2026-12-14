"""Run the 4 prompting techniques through OpenRouter (same prompts/output format as run_inference.py).
  export OPENROUTER_API_KEY=...        (never written to disk)
  PROMPT_STYLE=plain python3 run_openrouter.py --technique few_shot --limit 20 --out outputs_800_gemini/x.jsonl
  python3 run_openrouter.py --technique cot --dry-run      # token + cost estimate, no API calls
"""
import argparse, json, os, sys, time, threading, urllib.request, urllib.error
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))

# --- load .env first (real environment variables win), so PROMPT_STYLE etc. apply before the prompts import ---
_env = Path(__file__).resolve().parent / ".env"
if _env.exists():
    for _l in _env.read_text().splitlines():
        _l = _l.strip()
        if _l and not _l.startswith("#") and "=" in _l:
            _k, _v = _l.split("=", 1); os.environ.setdefault(_k.strip(), _v.strip().strip('"').strip("'"))
E = os.environ.get
from fedgql import prompts as P, schema_tools as st
ap = argparse.ArgumentParser()
ap.add_argument("--input", default=E("INPUT") or "FedBenchQL_800_model_input.jsonl")
ap.add_argument("--technique", required=True, choices=P.TECHNIQUES)
ap.add_argument("--model", default=E("MODEL") or "google/gemini-3.7-flash")
ap.add_argument("--provider", default=E("PROVIDER") or "google-ai-studio/flex", help="OpenRouter endpoint tag; fallbacks are disabled")
ap.add_argument("--out", default=None)
ap.add_argument("--limit", type=int)
ap.add_argument("--workers", type=int, default=int(E("WORKERS") or 8))
ap.add_argument("--max-tokens", type=int, default=None)
ap.add_argument("--effort", default=E("REASONING_EFFORT") or "low", help="reasoning effort: minimal|low|medium|high")
ap.add_argument("--react-steps", type=int, default=8)
ap.add_argument("--dry-run", action="store_true")
ap.add_argument("--price-in", type=float, default=float(E("PRICE_IN") or 0.375)); ap.add_argument("--price-out", type=float, default=float(E("PRICE_OUT") or 1.875))  # $/M tokens
a = ap.parse_args()
rows = [json.loads(l) for l in open(a.input) if l.strip()]
if a.limit: rows = rows[: a.limit]

if a.dry_run:
    n_in = sum(len("".join(P.BUILDERS[a.technique](r))) for r in rows) / 3.5
    out_per = {"zero_shot": 250, "few_shot": 250, "cot": 1700, "react": 4000}[a.technique]
    mult = 5 if a.technique == "react" else 1          # react resends the growing conversation each step
    n_out = out_per * len(rows)
    print(f"{a.technique}: {len(rows)} q  ~{n_in*mult/1e6:.1f}M in, ~{n_out/1e6:.2f}M out (+ hidden reasoning)  "
          f"~${n_in*mult/1e6*a.price_in + n_out/1e6*a.price_out:.2f}")
    sys.exit()

KEY = E("OPENROUTER_API_KEY") or sys.exit("OPENROUTER_API_KEY is empty: fill it in .env (or export it)")
out = Path(a.out or f"{E('OUT_DIR') or 'outputs_800_gemini'}/{a.model.split('/')[-1]}__{a.technique}.jsonl")
out.parent.mkdir(parents=True, exist_ok=True)
done = {json.loads(l)["ID"] for l in open(out) if l.strip()} if out.exists() else set()
rows = [r for r in rows if r["ID"] not in done]
print(f"[{a.technique}] {len(rows)} to run ({len(done)} done) via {a.provider}", flush=True)
lock = threading.Lock(); f = open(out, "a"); usage = {"in": 0, "out": 0, "cost": 0.0}

def call(messages, max_tokens, stop=None):
    body = {"model": a.model, "messages": messages, "temperature": 0, "max_tokens": max_tokens,
            "provider": {"order": [a.provider], "allow_fallbacks": False},
            "reasoning": {"effort": a.effort}, "usage": {"include": True}}
    if stop: body["stop"] = stop
    for attempt in range(6):
        try:
            req = urllib.request.Request("https://openrouter.ai/api/v1/chat/completions", json.dumps(body).encode(),
                                         {"Authorization": f"Bearer {KEY}", "Content-Type": "application/json"})
            with urllib.request.urlopen(req, timeout=300) as resp: j = json.loads(resp.read())
            if "choices" not in j: raise RuntimeError(str(j)[:300])
            u = j.get("usage", {})
            with lock:
                usage["in"] += u.get("prompt_tokens", 0); usage["out"] += u.get("completion_tokens", 0); usage["cost"] += u.get("cost", 0) or 0
            c = j["choices"][0]
            return c["message"].get("content") or "", c.get("finish_reason"), u
        except urllib.error.HTTPError as e:
            msg = e.read().decode()[:300]
            if e.code in (401, 402, 403): sys.exit(f"HTTP {e.code}: {msg}")      # key/credit problem: stop, don't retry
            time.sleep(2 ** attempt); err = f"HTTP {e.code} {msg}"
        except Exception as e:
            time.sleep(2 ** attempt); err = str(e)
    return "", "error:" + err[:200], {}

def write(r, **kw):
    with lock:
        f.write(json.dumps({"ID": r["ID"], "Database": r["Database"], "technique": a.technique, "model": a.model, **kw}) + "\n"); f.flush()

def single(r):
    sys_, user = P.BUILDERS[a.technique](r)
    raw, fin, u = call([{"role": "system", "content": sys_}, {"role": "user", "content": user}],
                       a.max_tokens or (8192 if a.technique == "cot" else 4096))
    write(r, query=P.extract_query(raw), raw=raw, finish_reason=fin, prompt_tokens=u.get("prompt_tokens"), gen_tokens=u.get("completion_tokens"))

OUT_OF_STEPS = ("You are out of steps. Reply now with exactly:\nThought: <one line>\nAction: finish\nAction Input: <your final GraphQL query>")
def react(r):
    sys_, user = P.react_initial(r); conv = [{"role": "system", "content": sys_}, {"role": "user", "content": user}]
    trace, q, status, steps = "", None, "running", 0
    for step in range(a.react_steps):
        last = step == a.react_steps - 1
        if last: conv[-1] = {"role": "user", "content": conv[-1]["content"] + "\n\n" + OUT_OF_STEPS}
        gen, fin, _ = call(conv, a.max_tokens or 2048, stop=["Observation:"]); gen = gen.strip(); steps += 1
        trace += (gen or "(empty reply)") + "\n"
        act, inp = P.parse_react(gen)
        if act == "finish": q, status = inp, "finished"; break
        if act is None and "```" in gen: q, status = P.extract_query(gen), "finished_noaction"; break
        if last: q, status = inp or P.extract_query(gen), "forced_noaction"; break
        db = r["Database"]
        obs = ("Format error: reply with 'Thought:', 'Action:' and 'Action Input:'." if act is None else
               st.tool_search(db, inp) if act == "search" else st.tool_get_type(db, inp) if act == "get_type" else
               st.tool_validate(db, inp) if act == "validate" else f"Unknown action '{act}'. Use search, get_type, validate or finish.")
        conv += [{"role": "assistant", "content": gen or "Thought: (no reply)"}, {"role": "user", "content": f"Observation: {obs}"}]
        trace += f"Observation: {obs}\n"
    write(r, query=q or "", raw=trace, status=status if status != "running" else "max_steps", steps=steps)

fn = react if a.technique == "react" else single
t0 = time.time(); n = 0
with ThreadPoolExecutor(a.workers) as ex:
    for _ in ex.map(fn, rows):
        n += 1
        if n % 25 == 0: print(f"{n}/{len(rows)}  {time.time()-t0:.0f}s  tokens in {usage['in']} out {usage['out']}  cost ${usage['cost']:.3f}", flush=True)
print(f"done: {n} rows, tokens in {usage['in']} out {usage['out']}, cost ${usage['cost']:.3f}")
