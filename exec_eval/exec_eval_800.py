"""Scores for the 800-question plain set.
Gold = GT_GQL in FedBenchQL_800_gold.jsonl.
Default, all models: match% = same query text as gold after parse and re-print. Needs graphql-core.
With --exec: execution accuracy, gold and predictions run on the same live FedBenchQL gateway; correct = no errors and the same `data`.

Usage: python3 exec_eval_800.py <pred_dir> [db ...] [--exec]
  --exec results are cached per database: exec_eval/gold800/gold_<db>.json (gold) and exec_eval/800[_<pred_dir>]/res_<db>.json (predictions)"""
import json, os, sys, glob, time, subprocess, urllib.request, urllib.error, collections
from concurrent.futures import ThreadPoolExecutor
D = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))                        # project root
FB = os.environ.get("FEDBENCHQL") or os.path.join(os.path.dirname(D), "FedBenchQL")    # server checkout, default: next to the project
E = f"{D}/exec_eval"
# folder names inside the external FedBenchQL checkout (it still uses the original project names)
FB_DIR = {"travel": "expedia-federation", "dev-platform": "github-federation", "accounting": "intuit-federation",
          "video": "netflix-federated-graphql", "news": "nyt-federated-graphql", "payments": "paypal-supergraph",
          "crm": "salesforce-federation", "music": "spotify-federated-project", "ride-hailing": "uber-federated-graphql-schema",
          "automotive": "volvo-federation", "e-commerce": "wayfair-federation", "real-estate": "zillow-federation"}
START = {"dev-platform": ["node", "healthcheck.js"], "video": ["npm", "run", "start:all"],
         "ride-hailing": ["npm", "start"]}
use_exec = "--exec" in sys.argv
args = [a for a in sys.argv[1:] if a != "--exec"]
pred_dir = args[0]; only = args[1:]
G = {}
for l in open(f"{D}/FedBenchQL_800_gold.jsonl"):
    j = json.loads(l); G[j["ID"]] = j
dbs_of = {i: g["Database"] for i, g in G.items()}
preds = {}   # db -> [(tag, ID, query)]
for fn in sorted(glob.glob(f"{pred_dir}/*.jsonl")):
    tag = os.path.basename(fn)[:-6]
    for l in open(fn):
        if l.strip():
            j = json.loads(l)
            if j["ID"] in G: preds.setdefault(j["Database"], []).append((tag, j["ID"], j.get("query") or ""))
# Default score for every model: match% = the query equals the gold query after both are parsed and re-printed (no gateway needed).
# Pass --exec to score by execution accuracy on the live gateways instead.
if not use_exec:
    from graphql import parse, print_ast           # pip install graphql-core
    def norm(q):
        try: return print_ast(parse(q))
        except Exception: return None
    gold_text = {i: norm(g["GT_GQL"]) for i, g in G.items()}
    c = collections.defaultdict(collections.Counter)
    for db, rows in preds.items():
        if only and db not in only: continue
        for tag, i, q in rows:
            c[tag]["n"] += 1; c[tag]["match"] += norm(q) == gold_text[i]
    print(f"{'run':<48}{'n':>5}{'match%':>8}{'match':>7}{'differ':>8}")
    for tag, k in sorted(c.items()):
        print(f"{tag:<48}{k['n']:>5}{k['match']/k['n']:>8.1%}{k['match']:>7}{k['n']-k['match']:>8}")
    sys.exit()
# separate results folder per pred folder so one set of runs never hides another (800 = original open-source runs)
_b = os.path.basename(os.path.abspath(pred_dir)); RES = f"{E}/800" if _b == "outputs_800" else f"{E}/800_{_b}"
GOLD = f"{E}/gold800"; os.makedirs(RES, exist_ok=True); os.makedirs(GOLD, exist_ok=True)

def post(q):
    req = urllib.request.Request("http://localhost:4000/graphql", json.dumps({"query": q}).encode(), {"content-type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=60) as r: return json.loads(r.read())
    except urllib.error.HTTPError as e:
        try: return json.loads(e.read())
        except Exception: return {"errors": [{"message": f"http {e.code}"}]}
    except Exception as e: return {"errors": [{"message": f"transport {e}"}]}

busy = lambda: subprocess.run("lsof -tiTCP:4000-4020 -sTCP:LISTEN", shell=True, capture_output=True).stdout.strip()
for db in (only or sorted(set(dbs_of.values()))):
    pf, gf = f"{RES}/res_{db}.json", f"{GOLD}/gold_{db}.json"
    cached = json.load(open(pf)) if os.path.exists(pf) else []
    cq = collections.defaultdict(dict)                       # tag -> {ID: (query-or-None-resp)}
    for r in cached: cq[r["tag"]][r["ID"]] = r
    # a run is stale if it has no cached rows, a different row count, or any query text that changed
    stale = {t for t in {t for t, _, _ in preds.get(db, [])}
             if len(cq.get(t, {})) != sum(1 for tt, _, _ in preds[db] if tt == t)
             or any(cq[t].get(i, {}).get("q") != q for tt, i, q in preds[db] if tt == t)}
    need_p = bool(stale); need_g = not os.path.exists(gf)
    if not (need_p or need_g): continue
    assert not busy(), "ports 4000-4020 busy: stop old stacks first"
    env = dict(os.environ, NODE_OPTIONS=f"--require {FB}/_mock/preload.cjs")
    log = open(f"{RES}/{db}.log", "w")
    subprocess.Popen(START.get(db, ["node", "start.js"]), cwd=f"{FB}/{FB_DIR[db]}", env=env, stdout=log, stderr=log, start_new_session=True)
    try:
        for _ in range(90):
            time.sleep(2)
            if post("{__typename}").get("data"): break
        else: print(db, "gateway never came up"); continue
        qs = {}
        if need_g: qs.update({g["GT_GQL"]: None for i, g in G.items() if g["Database"] == db})
        if need_p: qs.update({q: None for t, _, q in preds[db] if q and t in stale})
        with ThreadPoolExecutor(8) as ex:
            for q, r in zip(list(qs), ex.map(post, list(qs))): qs[q] = r
        if need_g: json.dump({i: qs[g["GT_GQL"]] for i, g in G.items() if g["Database"] == db}, open(gf, "w"))
        if need_p:
            keep = [r for r in cached if r["tag"] not in stale]
            new = [{"tag": t, "ID": i, "q": q, "resp": qs.get(q)} for t, i, q in preds[db] if t in stale]
            json.dump(keep + new, open(pf, "w"))
        print(db, "done", flush=True)
    finally:
        subprocess.run("kill $(lsof -tiTCP:4000-4020 -sTCP:LISTEN) 2>/dev/null; pkill -f concurrently; pkill -f healthcheck", shell=True)
        for _ in range(20):
            time.sleep(1)
            if not busy(): break
        else: subprocess.run("kill -9 $(lsof -tiTCP:4000-4020 -sTCP:LISTEN)", shell=True); time.sleep(2)

gold = {}
for f in glob.glob(f"{GOLD}/gold_*.json"): gold.update(json.load(open(f)))
bad = [i for i, g in gold.items() if g.get("errors") or g.get("data") is None]
print(f"gold queries failing on the gateway (excluded): {len(bad)} {bad}")
c = collections.defaultdict(collections.Counter)
for f in glob.glob(f"{RES}/res_*.json"):
    for r in json.load(open(f)):
        g = gold.get(r["ID"])
        if g is None or r["ID"] in bad: continue
        p = r["resp"]; k = c[r["tag"]]; k["n"] += 1
        if p is None or p.get("errors"): k["error"] += 1
        elif json.dumps(p["data"], sort_keys=True) == json.dumps(g["data"], sort_keys=True): k["match"] += 1
        else: k["mismatch"] += 1
print(f"{'run':<48}{'n':>5}{'EX%':>8}{'exec%':>8}{'mismatch':>9}{'error':>7}")
for t, k in sorted(c.items()):
    print(f"{t:<48}{k['n']:>5}{k['match']/k['n']:>8.1%}{(k['match']+k['mismatch'])/k['n']:>8.1%}{k['mismatch']:>9}{k['error']:>7}")
