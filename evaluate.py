"""Compare models x techniques on what can be checked without gold queries:
 - parse rate and schema-validity rate (against the merged federated schema),
   per (model, technique) and per database. Truncated outputs and ReAct step counts are shown too.
If you add a gold file later (--gold jsonl with ID,query), exact-match-after-normalisation is reported too.
Usage: python evaluate.py outputs/*.jsonl [--gold gold.jsonl]
"""
import argparse, json, sys, collections
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
from fedgql import schema_tools as st
from graphql import parse, print_ast


def norm(q):
    try: return print_ast(parse(q))
    except Exception: return None


ap = argparse.ArgumentParser(); ap.add_argument("files", nargs="+"); ap.add_argument("--gold")
a = ap.parse_args()
gold = {}
if a.gold:
    gold = {j["ID"]: norm(j["query"]) for j in map(json.loads, open(a.gold)) if "query" in j}

res = collections.defaultdict(collections.Counter)     # (model, technique)
bydb = collections.defaultdict(collections.Counter)    # (model, technique, database)
seen = set()
for fn in a.files:
    for l in open(fn):
        if not l.strip(): continue
        j = json.loads(l)
        m, t = j["model"].rstrip("/").split("/")[-1], j["technique"]
        if (m, t, j["ID"]) in seen: continue            # ignore duplicate rows from re-runs
        seen.add((m, t, j["ID"]))
        errs = st.validate_query(j["Database"], j["query"]) if j["query"] else ["empty"]
        syntax = not (errs and errs[0].startswith("syntax")) and errs != ["empty"]
        for c in (res[(m, t)], bydb[(m, t, j["Database"])]):
            c["n"] += 1; c["parses"] += syntax; c["valid"] += (not errs)
            if j["ID"] in gold: c["gold_n"] += 1; c["exact"] += (norm(j["query"]) == gold[j["ID"]])
        res[(m, t)]["trunc"] += j.get("finish_reason") == "length"
        if t == "react":
            res[(m, t)]["max_steps"] += j.get("status") == "max_steps" or j.get("steps") == 8

print(f"{'model':<32} {'technique':<10} {'n':>5} {'parses':>8} {'valid':>8} {'trunc':>6} {'react@8':>8}" + ("  exact" if gold else ""))
for (m, t), c in sorted(res.items()):
    print(f"{m:<32} {t:<10} {c['n']:>5} {c['parses']/c['n']:>8.1%} {c['valid']/c['n']:>8.1%} {c['trunc']:>6} "
          f"{(c['max_steps'] if t == 'react' else '-'):>8}" + (f"  {c['exact']/c['gold_n']:.1%}" if c["gold_n"] else ""))

print("\nvalid % by database")
keys = sorted(res); dbs = sorted({d for _, _, d in bydb})
print(f"{'database':<32}" + "".join(f"{(m[:9] + ':' + t[:5]):>16}" for m, t in keys))
for d in dbs:
    print(f"{d:<32}" + "".join(
        f"{bydb[(m, t, d)]['valid'] / bydb[(m, t, d)]['n']:>16.0%}" if bydb[(m, t, d)]["n"] else f"{'-':>16}"
        for m, t in keys))
