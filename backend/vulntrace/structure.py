"""Source-level architecture observations, never inputs to reviewed impact traversal."""

import ast
from collections import Counter, defaultdict
from pathlib import PurePosixPath

from . import graph


def module_name(path):
    parts = list(PurePosixPath(path).with_suffix("").parts)
    if parts[:1] == ["src"]:
        parts = parts[1:]
    if parts[-1:] == ["__init__"]:
        parts.pop()
    return ".".join(parts)


def local_module(path, details, modules):
    module = details.get("module", details["target"])
    dots = len(module) - len(module.lstrip("."))
    if dots:
        package = module_name(path).split(".")
        if not path.endswith("/__init__.py"):
            package.pop()
        if dots > len(package):
            return None
        prefix = package[: len(package) - dots + 1]
        module = ".".join(filter(None, [*prefix, module[dots:]]))
    # `from . import name` may refer to a package attribute. Match a stored
    # module path only; this is deliberately not an assertion about dispatch.
    if details.get("module", "").strip(".") == "" and dots:
        module += "." + details["target"]
    candidates = modules.get(module, [])
    return candidates[0] if len(candidates) == 1 else None


def bindings(node):
    """Names whose binding cannot be treated as a unique module-level function."""
    if isinstance(node, ast.Name) and isinstance(node.ctx, (ast.Store, ast.Del)):
        return [node.id]
    if isinstance(node, ast.arg):
        return [node.arg]
    if isinstance(node, ast.alias):
        return [node.asname or node.name.split(".")[0]]
    if isinstance(
        node,
        (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef, ast.ExceptHandler, ast.MatchAs, ast.MatchStar),
    ):
        return [node.name] if node.name else []
    if isinstance(node, ast.MatchMapping) and node.rest:
        return [node.rest]
    return []


def module_bindings(tree):
    counts = Counter()
    pending = list(tree.body)
    while pending:
        node = pending.pop()
        counts.update(bindings(node))
        if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef, ast.Lambda)):
            pending.extend(ast.iter_child_nodes(node))
    # Globals assigned inside a function can replace the module binding too.
    for node in ast.walk(tree):
        if isinstance(node, ast.Global):
            counts.update(node.names)
    return counts


class LocalCalls(ast.NodeVisitor):
    def __init__(self, funcs, tree, emit):
        self.functions = funcs
        self.module_names = module_bindings(tree)
        self.emit = emit
        self.scope = []
        self.caller = None
        self.shadows = set()

    def visit_ClassDef(self, node):
        previous = self.caller
        self.caller = None
        self.scope.append(node.name)
        for statement in node.body:
            self.visit(statement)
        self.scope.pop()
        self.caller = previous

    def visit_FunctionDef(self, node):
        self.scope.append(node.name)
        occurrences = self.functions.get(".".join(self.scope), [])
        previous = self.caller, self.shadows
        self.caller = next((f for f in occurrences if f["line_start"] == node.lineno), None)
        # Include enclosing bindings and conservatively suppress nested bindings.
        self.shadows = self.shadows.union(
            name for child in ast.walk(node) if child is not node for name in bindings(child)
        )
        for statement in node.body:
            self.visit(statement)
        self.caller, self.shadows = previous
        self.scope.pop()

    visit_AsyncFunctionDef = visit_FunctionDef

    def visit_Call(self, node):
        if self.caller and isinstance(node.func, ast.Name):
            name = node.func.id
            candidates = self.functions.get(name, [])
            if (
                len(candidates) == 1
                and self.module_names[name] == 1
                and "*" not in self.module_names
                and name not in self.shadows
            ):
                self.emit(self.caller, candidates[0], node.lineno)
        self.generic_visit(node)


def observe(files, components, limit=20000):
    modules = defaultdict(list)
    declarations = defaultdict(list)
    for path, _ in files:
        modules[module_name(path)].append(path)
    for item in components:
        declarations[item["path"]].append(item)
    edges, skipped = [], []

    def add(kind, source, destination, path, line):
        if len(edges) < limit:
            edges.append(
                {
                    "id": f"syntax:{len(edges)}",
                    "type": kind,
                    "from": source,
                    "to": destination,
                    "path": path,
                    "line": line,
                }
            )

    for path, content in files:
        if content is None:
            skipped.append(path)
            continue
        funcs, classes = defaultdict(list), defaultdict(list)
        for item in declarations[path]:
            kind, name = item["kind"], item["qualified_name"]
            if kind == "function":
                funcs[name].append(item)
            elif kind == "class":
                classes[name].append(item)
            elif kind == "import":
                other = local_module(path, item["details"], modules)
                if other:
                    add("imports", "file:" + path, "file:" + other, path, item["line_start"])
        for item in declarations[path]:
            parent = classes.get(item["qualified_name"].rpartition(".")[0], [])
            if item["kind"] in {"class", "function"} and len(parent) == 1:
                add(
                    "declares",
                    f"c{parent[0]['component_id']}",
                    f"c{item['component_id']}",
                    path,
                    item["line_start"],
                )
        try:
            tree = ast.parse(content)
        except (ValueError, SyntaxError, RecursionError):
            skipped.append(path)
            continue

        def emit_call(caller, callee, line):
            add("calls", f"c{caller['component_id']}", f"c{callee['component_id']}", path, line)

        try:
            LocalCalls(funcs, tree, emit_call).visit(tree)
        except RecursionError:
            skipped.append(path)
        if len(edges) >= limit:
            return {"edges": edges[:limit], "limited": True, "skipped": skipped}
    return {"edges": edges, "limited": False, "skipped": skipped}


def read(c, sid):
    return inventory(c, sid)[0]


def inventory(c, sid):
    graph.snapshot(c, sid)
    files = graph.rows(
        c,
        """SELECT path,content FROM source_files LEFT JOIN source_blobs USING(sha256)
        WHERE snapshot_id=:sid ORDER BY path""",
        sid=sid,
    )
    components = graph.components(c, sid)
    return observe(
        [(f["path"], bytes(f["content"]) if f["content"] is not None else None) for f in files], components
    ), components


def relation_index(observed, components):
    names = {f"c{e['component_id']}": (e["path"], e["kind"], e["qualified_name"]) for e in components}
    multiplicity = Counter(names.values())
    indexed = defaultdict(list)
    ambiguous = set()
    for edge in observed["edges"]:
        endpoints = [
            names[n] if n in names else (n.removeprefix("file:"), "file", "")
            for n in (edge["from"], edge["to"])
        ]
        key = (edge["type"], *endpoints)
        if any(multiplicity[e] > 1 for e in endpoints):
            ambiguous.add(key)
        indexed[key].append(edge)
    return indexed, ambiguous


def compare(c, iid, change, relation, query, page):
    pair = graph.one(c, "SELECT base_id,target_id FROM impact_reports WHERE id=:i", i=iid)
    base, bc = inventory(c, pair["base_id"])
    target, tc = inventory(c, pair["target_id"])
    if base["limited"] or target["limited"]:
        raise graph.Conflict(
            "Structural inventory reached its limit; a complete edge comparison is unavailable."
        )
    old, a = relation_index(base, bc)
    new, b = relation_index(target, tc)
    uncertain = a | b
    skipped = set(base["skipped"]) | set(target["skipped"])
    rows = []
    for key in sorted(old.keys() | new.keys()):
        kind, source, destination = key
        previous, current = old.get(key, ()), new.get(key, ())
        if key in uncertain or source[0] in skipped or destination[0] in skipped:
            state = "uncertain"
        elif not previous:
            state = "added"
        elif not current:
            state = "removed"
        elif len(previous) != len(current):
            state = "count changed"
        else:
            state = "retained"
        if (change and state != change) or (relation and relation != kind):
            continue
        if query.casefold() not in " ".join((*source, *destination)).casefold():
            continue
        rows.append(
            {
                "type": kind,
                "source": source,
                "destination": destination,
                "state": state,
                "base_count": len(previous),
                "target_count": len(current),
                "base_site": previous[0] if previous else None,
                "target_site": current[0] if current else None,
            }
        )
    return {
        **pair,
        "rows": rows[(page - 1) * 40 : page * 40],
        "total": len(rows),
        "page": page,
        "skipped": sorted(skipped),
    }
