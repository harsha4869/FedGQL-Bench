import os, re
from . import examples as ex
from . import schema_tools as st

TECHNIQUES = ["zero_shot", "few_shot", "cot", "react"]

BASE = (
    "You are an expert in Apollo Federation and GraphQL. You are given the subgraph schemas of a federated "
    "graph and a natural-language request. Write ONE GraphQL query (a single anonymous operation, possibly "
    "with several root fields) that fulfils the request.\n"
    "Rules: use only types, fields, arguments and enum values that exist in the schemas; the request may "
    "paraphrase field names, so map each phrase to the closest real field; put literal IDs/values from the "
    "request into arguments; select exactly the fields asked for."
)
PLAIN = os.environ.get("PROMPT_STYLE") == "plain"   # request already uses (spaced-out) schema field names
if PLAIN:
    BASE = BASE.replace("the request may paraphrase field names, so map each phrase to the closest real field",
                        "the request uses the real field names, written as plain words (e.g. 'created at' = createdAt, "
                        "'total streams' = totalStreams), so map each phrase to the matching real field")
FINAL_FMT = "Output the final query in a single ```graphql code block."


def _schema_block(db):
    return f"## Subgraph schemas\n{st.raw_schema_text(db)}"


def zero_shot(r):
    sys_ = BASE + "\n" + FINAL_FMT + " No explanation."
    user = f"{_schema_block(r['Database'])}\n\n## Request\n{r['NL_Question']}"
    return sys_, user


def few_shot(r):
    ex_db, exs = ex.pick(r["Database"])
    shots = "\n\n".join(f"Request: {q}\nQuery:\n```graphql\n{a}\n```" for q, a in exs)
    sys_ = (BASE + "\n" + FINAL_FMT + " No explanation.\n\n"
            f"### Worked examples (from a DIFFERENT graph, for format and mapping style only)\n"
            f"Example graph schemas:\n{st.raw_schema_text(ex_db)}\n\n{shots}")
    user = f"{_schema_block(r['Database'])}\n\n## Request\n{r['NL_Question']}"
    return sys_, user


def cot(r):
    # in plain style the request uses real names written as words

    sys_ = (BASE + "\nThink step by step before answering, using this structure:\n"
            "1. Root fields: list each top-level lookup in the request and the Query field + arguments that serves it.\n"
            "2. Field mapping: for every phrase in the request, give the real field name it maps to "
            "(requests paraphrase names), and the type it lives on.\n"
            "3. Nesting: describe how nested objects connect (including fields contributed by other subgraphs).\n"
            "4. Final query.\n" + FINAL_FMT)
    if PLAIN:
        sys_ = sys_.replace("(requests paraphrase names)", "(requests write names as plain words)")
    user = f"{_schema_block(r['Database'])}\n\n## Request\n{r['NL_Question']}"
    return sys_, user


REACT_SYS = BASE + """

You work in a Thought / Action / Observation loop. You can NOT see the full schema; use the tools to explore it.

Tools (Action name, then Action Input on the following line):
- search: keyword (case-insensitive) -> matching fields as Type.field: ReturnType. Use synonyms; request wording is paraphrased.
- get_type: TypeName -> full definition of that type (all fields incl. ones from other subgraphs).
- validate: a GraphQL query -> "OK" or the validation errors.
- finish: the final GraphQL query. Only call after validate returned OK.

Format, exactly (one action per turn; end your turn right after Action Input and wait for the Observation; never write the word STOP):
Thought: <reasoning>
Action: <search|get_type|validate|finish>
Action Input: <input>
"""

if PLAIN:
    REACT_SYS = REACT_SYS.replace("request wording is paraphrased.", "request words are spaced-out field names, so try each word.")


def react_initial(r):
    user = (f"## Schema overview\n{st.schema_overview(r['Database'])}\n\n"
            f"## Request\n{r['NL_Question']}\n\nBegin.")
    return REACT_SYS, user


BUILDERS = {"zero_shot": zero_shot, "few_shot": few_shot, "cot": cot, "react": react_initial}

_BLOCK = re.compile(r"```(?:graphql|gql)?\s*\n(.*?)```", re.S)


def extract_query(text: str) -> str:
    """Last fenced block wins (CoT puts reasoning first). Falls back to raw text."""
    blocks = _BLOCK.findall(text)
    if blocks:
        return blocks[-1].strip()
    return text.strip()


_TOOLS = ("search", "get_type", "validate", "finish")
# Tolerant: the model sometimes writes "Action: search foo bar" on one line, or puts blank lines
# between "Action:" and "Action Input:".
_ACTION = re.compile(r"Action:\s*`?(\w+)`?[^\n]*\n(?:\s*\n)*\s*Action Input:\s*(.*)", re.S)
_ACTION_ONELINE = re.compile(r"Action:\s*`?(\w+)`?[ \t]*(.*)", re.S)


def parse_react(text: str):
    """-> (action, input) for the first Action in a model turn, or (None, None)."""
    m = _ACTION.search(text)
    if not m:
        m = _ACTION_ONELINE.search(text)          # no 'Action Input:' line: use the rest after the tool name
        if not m or m.group(1).lower() not in _TOOLS:
            return None, None
    inp = m.group(2).strip()
    inp = re.sub(r"\s*\bSTOP\b[\s.]*$", "", inp)       # models sometimes append the word STOP (old prompt wording)
    if inp.startswith("```"):
        inp = extract_query(inp)
    return m.group(1).lower(), inp
