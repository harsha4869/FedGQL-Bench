"""CPU-only check (no GPU/vLLM needed): builds every prompt, exercises ReAct tools, validates examples.
Run on the login node after setup:  python smoke_test.py"""
import json, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
from fedgql import prompts as P, schema_tools as st, examples as ex

rows = [json.loads(l) for l in open(Path(__file__).parent / "fedgql_bench_v3_model_input.jsonl")]
seen = {}
for r in rows: seen.setdefault(r["Database"], r)
for db, r in sorted(seen.items()):
    st.merged_schema(db)
    sizes = {t: sum(len(x) for x in P.BUILDERS[t](r)) // 4 for t in P.TECHNIQUES}
    print(f"{db:<32} ~tokens {sizes}")
    assert max(sizes.values()) < 28000, "prompt too long for 32k context"
for k, (db, exs) in ex.EXAMPLE_GRAPH.items():
    for _, q in exs: assert not st.validate_query(db, q), (k, q)
print("few-shot examples validate; ReAct tools:")
db = "ride-hailing"
print(st.tool_search(db, "payout")); print(st.tool_validate(db, "{ user(userId:\"u\") { nope } }"))
print(P.parse_react("Thought: x\nAction: get_type\nAction Input: Rider\n"))
print("OK")
