"""Load a benchmark database's subgraphs, merge them into one plain GraphQL schema
(federation directives stripped, `extend type` folded in), validate queries, and
provide the tools used by the ReAct technique."""
from functools import lru_cache
from pathlib import Path

from graphql import (GraphQLError, build_ast_schema, parse, print_type, validate)
from graphql.language import ast as A

ROOT = Path(__file__).resolve().parent.parent
BUILTIN_SCALARS = {"String", "Int", "Float", "Boolean", "ID"}

_MERGE = {  # (definition kind, extension kind, list attribute)
    "object": (A.ObjectTypeDefinitionNode, A.ObjectTypeExtensionNode, "fields"),
    "interface": (A.InterfaceTypeDefinitionNode, A.InterfaceTypeExtensionNode, "fields"),
    "input": (A.InputObjectTypeDefinitionNode, A.InputObjectTypeExtensionNode, "fields"),
    "enum": (A.EnumTypeDefinitionNode, A.EnumTypeExtensionNode, "values"),
    "union": (A.UnionTypeDefinitionNode, A.UnionTypeExtensionNode, "types"),
}


def schema_files(db: str):
    d = ROOT / db
    if not d.is_dir():
        raise FileNotFoundError(d)
    files = sorted(d.rglob("*.graphql")) + sorted(d.rglob("*.gql"))
    sub = [f for f in files if f.name != "supergraph.graphql"]  # supergraph duplicates subgraphs
    return sub or files


@lru_cache(maxsize=None)
def raw_schema_text(db: str) -> str:
    d = ROOT / db
    return "\n\n".join(f"# ---- {f.relative_to(d)} ----\n{f.read_text()}" for f in schema_files(db))


def _strip_directives(node):
    if hasattr(node, "directives"):
        node.directives = ()
    for k in getattr(node, "keys", []):
        v = getattr(node, k, None)
        if isinstance(v, A.Node):
            _strip_directives(v)
        elif isinstance(v, (list, tuple)):
            for x in v:
                if isinstance(x, A.Node):
                    _strip_directives(x)


@lru_cache(maxsize=None)
def merged_schema(db: str):
    """Merged plain-GraphQL schema for the whole federated graph."""
    groups = {}   # name -> [nodes]   (defs first, then extensions)
    others = []
    for f in schema_files(db):
        for d in parse(f.read_text()).definitions:
            if isinstance(d, (A.SchemaDefinitionNode, A.SchemaExtensionNode, A.DirectiveDefinitionNode)):
                continue
            if isinstance(d, (A.ScalarTypeDefinitionNode, A.ScalarTypeExtensionNode)):
                others.append(d)
            else:
                groups.setdefault(d.name.value, []).append(d)
    defs, scalars = [], {}
    for d in others:
        scalars[d.name.value] = A.ScalarTypeDefinitionNode(name=d.name, directives=())
    for name, nodes in groups.items():
        base = next((n for n in nodes if not n.kind.endswith("extension")), nodes[0])
        for kind, (dk, ek, attr) in _MERGE.items():
            if isinstance(base, (dk, ek)):
                seen, items = set(), []
                for n in nodes:
                    for it in getattr(n, attr) or []:
                        key = it.name.value if hasattr(it, "name") else it.name.value
                        if key not in seen:
                            seen.add(key); items.append(it)
                ifaces = []
                if kind in ("object", "interface"):
                    ifaces = list({i.name.value: i for n in nodes for i in (n.interfaces or [])}.values())
                if kind == "object":
                    defs.append(A.ObjectTypeDefinitionNode(name=base.name, interfaces=ifaces, fields=items, directives=(), description=base.description))
                elif kind == "interface":
                    defs.append(A.InterfaceTypeDefinitionNode(name=base.name, interfaces=ifaces, fields=items, directives=(), description=base.description))
                elif kind == "input":
                    defs.append(A.InputObjectTypeDefinitionNode(name=base.name, fields=items, directives=(), description=base.description))
                elif kind == "enum":
                    defs.append(A.EnumTypeDefinitionNode(name=base.name, values=items, directives=(), description=base.description))
                else:
                    defs.append(A.UnionTypeDefinitionNode(name=base.name, types=items, directives=(), description=base.description))
                break
    doc = A.DocumentNode(definitions=list(scalars.values()) + defs)
    _strip_directives(doc)
    # add any scalars that are referenced but never declared
    schema = build_ast_schema(doc, assume_valid_sdl=True)
    return schema


def validate_query(db: str, query: str):
    """Return [] if the query is a syntactically & schema-valid operation, else list of messages."""
    try:
        doc = parse(query)
    except GraphQLError as e:
        return [f"syntax error: {e.message}"]
    return [e.message for e in validate(merged_schema(db), doc)]


# ---------------------------------------------------------------- ReAct helpers
def schema_overview(db: str) -> str:
    s = merged_schema(db)
    q = s.query_type
    lines = ["Root query fields:"]
    for n, f in q.fields.items():
        args = ", ".join(f"{a}: {v.type}" for a, v in f.args.items())
        lines.append(f"  {n}({args}): {f.type}" if args else f"  {n}: {f.type}")
    names = sorted(t for t in s.type_map if not t.startswith("__") and t not in BUILTIN_SCALARS and t != q.name)
    lines.append("\nAll types: " + ", ".join(names))
    return "\n".join(lines)


def tool_get_type(db: str, name: str) -> str:
    s = merged_schema(db)
    name = name.strip().strip("`'\"[]")
    t = s.type_map.get(name)
    if t is None:
        cand = [k for k in s.type_map if name.lower() in k.lower() and not k.startswith("__")]
        return f"Unknown type '{name}'." + (f" Did you mean: {', '.join(cand[:8])}?" if cand else "")
    return print_type(t)


def tool_search(db: str, kw: str, limit: int = 25) -> str:
    s, kw = merged_schema(db), kw.strip().strip("`'\"").lower()
    hits = []
    for tn, t in s.type_map.items():
        if tn.startswith("__") or not hasattr(t, "fields"):
            continue
        for fn, f in t.fields.items():
            blob = f"{fn} {getattr(f, 'description', '') or ''}".lower()
            if kw in blob or kw in tn.lower():
                hits.append(f"{tn}.{fn}: {f.type}" + (f"  # {f.description.strip()}" if getattr(f, "description", None) else ""))
    if not hits:
        return f"No fields matching '{kw}'. Try a synonym or a shorter keyword."
    return "\n".join(hits[:limit]) + (f"\n... {len(hits)-limit} more" if len(hits) > limit else "")


def tool_validate(db: str, query: str) -> str:
    errs = validate_query(db, query)
    return "OK: query is valid." if not errs else "INVALID:\n" + "\n".join(f"- {e}" for e in errs[:8])
