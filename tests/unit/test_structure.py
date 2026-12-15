from vulntrace.indexing import index_source
from vulntrace.structure import observe


def test_structural_observations_do_not_require_review_or_execution():
    files = [
        (
            "pkg/actions.py",
            b"from .policy import allow\n"
            b"def helper(): return 1\n"
            b"class Service:\n def apply(self): return helper()\n"
            b"def masked(helper): return helper()\n",
        ),
        ("pkg/policy.py", b"def allow(): pass\n"),
    ]
    components = []
    for path, content in files:
        for e in index_source(path, content).entities:
            components.append({**vars(e), "path": path, "component_id": len(components) + 1})
    result = observe(files, components)
    links = result["edges"]
    assert {(l["type"], l["line"]) for l in links} == {("imports", 1), ("declares", 4), ("calls", 4)}
    assert links[0]["to"] == "file:pkg/policy.py"
    assert not result["limited"]


def test_rebound_module_and_closure_names_do_not_resolve_as_local_functions():
    content = b"""def replaced(): pass
replaced = plugin
def shadow(): pass
def outer(shadow):
    def nested():
        shadow()
        replaced()
"""
    path = "example.py"
    components = [
        {**vars(e), "path": path, "component_id": i}
        for i, e in enumerate(index_source(path, content).entities, 1)
    ]
    assert not observe([(path, content)], components)["edges"]


def test_cross_module_paths_aliases_reexports_local_imports_and_shadowing():
    files = [
        ("src/pkg/lib.py", b"def real(): return 3\n"),
        ("src/pkg/__init__.py", b"from .lib import real as public\n"),
        ("src/main.py", b"""import pkg.lib
import pkg.lib as mod
from pkg import public as alias
from pkg import lib as child
def use():
    from pkg.lib import real as local
    return pkg.lib.real(), mod.real(), alias(), child.real(), local()
def shadow(mod): return mod.real()
""")]
    components = [{**vars(e), "path": path} for path, data in files for e in index_source(path, data).entities]
    for i, e in enumerate(components):
        e["component_id"] = i
    edges = [e for e in observe(files, components)["edges"] if e["type"] == "calls"]
    assert len(edges) == 5 and all(e["to"] == "c0" and e["line"] == 7 for e in edges)
