"""NL question -> federated GraphQL query with a local model (vLLM), 4 prompting techniques.

  python run_inference.py --technique {zero_shot,few_shot,cot,react} --out outputs/x/preds.jsonl
"""
import argparse, json, os, sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from fedgql import prompts as P, schema_tools as st

ROOT = Path(__file__).resolve().parent


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", default=str(ROOT / "fedgql_bench_v3_model_input.jsonl"))
    ap.add_argument("--out", required=True)
    ap.add_argument("--technique", required=True, choices=P.TECHNIQUES)
    ap.add_argument("--model", default=os.environ.get("MODEL", "Qwen/Qwen2.5-Coder-32B-Instruct"))
    ap.add_argument("--tp", type=int, default=int(os.environ.get("TP", 1)))
    ap.add_argument("--max-model-len", type=int, default=32768)
    ap.add_argument("--max-new-tokens", type=int, default=None, help="default: 1024 (zero/few), 3072 (cot), 768 per ReAct step")
    ap.add_argument("--react-steps", type=int, default=8)
    ap.add_argument("--temperature", type=float, default=0.0)
    ap.add_argument("--limit", type=int)
    ap.add_argument("--shard", type=int, default=0)
    ap.add_argument("--num-shards", type=int, default=1)
    a = ap.parse_args()

    rows = [json.loads(l) for l in open(a.input)][a.shard::a.num_shards]
    if a.limit:
        rows = rows[: a.limit]
    out = Path(a.out); out.parent.mkdir(parents=True, exist_ok=True)
    done = {json.loads(l)["ID"] for l in open(out) if l.strip()} if out.exists() else set()
    rows = [r for r in rows if r["ID"] not in done]
    print(f"[{a.technique}] {len(rows)} to run ({len(done)} done)", flush=True)
    if not rows:
        return
    rows.sort(key=lambda r: r["Database"])  # prefix-cache friendliness

    from vllm import LLM, SamplingParams
    extra = {}
    if "ministral" in a.model.lower() or "mistralai/" in a.model.lower():
        # Repo ships both HF and Mistral-native files; force the Mistral tokenizer/config/weights
        # (HF path gives repeated-token garbage for Ministral 3).
        extra = dict(tokenizer_mode="mistral", config_format="mistral", load_format="mistral")
    llm = LLM(a.model, tensor_parallel_size=a.tp, max_model_len=a.max_model_len,
              enable_prefix_caching=True, gpu_memory_utilization=0.92, **extra)

    # Qwen3.x templates think by default, which eats the token budget before the query starts.
    # Turn thinking off so the output is the answer (ignored by templates without this flag).
    chat_kw = {}
    if "qwen3" in a.model.lower():
        chat_kw = dict(chat_template_kwargs={"enable_thinking": False})

    # Use llm.chat(): vLLM applies each model's own chat template AND tokenizer (incl. Mistral's tokenizer).
    # Do NOT render the template to a string and call llm.generate(): that re-tokenizes the text and gives
    # garbage for models with non-HF tokenizers (e.g. Ministral 3).
    def msgs(sys_, user):
        return [{"role": "system", "content": sys_}, {"role": "user", "content": user}]

    def write(f, r, **kw):
        f.write(json.dumps({"ID": r["ID"], "Database": r["Database"], "technique": a.technique,
                            "model": a.model, **kw}) + "\n"); f.flush()

    f = open(out, "a")
    if a.technique != "react":
        mt = a.max_new_tokens or (4096 if a.technique == "cot" else 2048)
        convs = [msgs(*P.BUILDERS[a.technique](r)) for r in rows]
        outs = llm.chat(convs, SamplingParams(temperature=a.temperature, max_tokens=mt), **chat_kw)
        for r, o in zip(rows, outs):
            raw = o.outputs[0].text
            write(f, r, query=P.extract_query(raw), raw=raw, finish_reason=o.outputs[0].finish_reason,
                  prompt_tokens=len(o.prompt_token_ids), gen_tokens=len(o.outputs[0].token_ids))
        return

    # ---------------- ReAct: batched multi-turn loop over all questions ----------------
    mt = a.max_new_tokens or 768
    sp = SamplingParams(temperature=a.temperature, max_tokens=mt, stop=["Observation:"])
    OUT_OF_STEPS = ("You are out of steps. Reply now with exactly:\n"
                    "Thought: <one line>\nAction: finish\nAction Input: <your final GraphQL query>")
    # Chat-style ReAct: every model reply is an assistant message and every tool result comes back as a new
    # user message ("Observation: ..."). No continue_final_message, so it works with any chat template.
    S = [{"r": r, "conv": msgs(*P.react_initial(r)), "trace": "", "query": None,
          "status": "running", "steps": 0} for r in rows]
    for step in range(a.react_steps):
        active = [s for s in S if s["status"] == "running"]
        if not active:
            break
        last = step == a.react_steps - 1
        if last:                                           # final step: ask for the answer explicitly
            for s in active:                                 # merge into the last user turn: roles must alternate
                s["conv"][-1] = {"role": "user", "content": s["conv"][-1]["content"] + "\n\n" + OUT_OF_STEPS}
        outs = llm.chat([s["conv"] for s in active], sp, **chat_kw)
        for s, o in zip(active, outs):
            gen = o.outputs[0].text.strip()
            s["steps"] += 1
            act, inp = P.parse_react(gen)
            db = s["r"]["Database"]
            s["trace"] += (gen or "(empty reply)") + "\n"
            if act == "finish":
                s["query"], s["status"] = inp, "finished"
                continue
            if act is None and "```" in gen:                 # model answered directly
                s["query"], s["status"] = P.extract_query(gen), "finished_noaction"
                continue
            if last:                                         # still no finish after being told to: keep what it wrote
                s["query"] = inp or P.extract_query(gen)
                s["status"] = "forced_noaction"
                continue
            if act is None:
                obs = "Format error: reply with 'Thought:', 'Action:' and 'Action Input:'."
            elif act == "search":
                obs = st.tool_search(db, inp)
            elif act == "get_type":
                obs = st.tool_get_type(db, inp)
            elif act == "validate":
                obs = st.tool_validate(db, inp)
            else:
                obs = f"Unknown action '{act}'. Use search, get_type, validate or finish."
            s["conv"].append({"role": "assistant", "content": gen or "Thought: (no reply)"})
            s["conv"].append({"role": "user", "content": f"Observation: {obs}"})
            s["trace"] += f"Observation: {obs}\n"
        print(f"step {step+1}: {sum(s['status']=='running' for s in S)} still running", flush=True)
    for s in S:
        if s["status"] == "running":
            s["status"] = "max_steps"
        write(f, s["r"], query=s["query"] or "", raw=s["trace"], status=s["status"], steps=s["steps"])


if __name__ == "__main__":
    main()
