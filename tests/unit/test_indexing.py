from vulntrace.indexing import index_source


def test_aliases_nested_symbols_and_declared_route():
    index = index_source("api.py", b"""import fastapi as f
router: f.APIRouter = f.APIRouter(prefix='/v1')
class Guard:
    def allow(self):
        return True
@router.get(path='/items')
async def items():
    return []
""")
    assert not index.warnings
    route, = [e for e in index.entities if e.kind == "route"]
    assert (route.qualified_name, route.line_start, route.details) == (
        "items", 6, {"receiver": "router", "method": "GET", "declared_path": "/items"})
    assert ("function", "Guard.allow") in {(e.kind, e.qualified_name) for e in index.entities}


def test_unresolved_and_dynamic_routes_are_diagnostics():
    index = index_source("api.py", b"""from fastapi import FastAPI as App
app = App()
@app.get(PREFIX)
def a(): pass
app = something_else()
@app.post('/b')
def b(): pass
""")
    assert not any(e.kind == "route" for e in index.entities)
    assert len(index.warnings) == 2


def test_partial_coverage_for_bad_syntax_and_non_utf8_source():
    assert index_source("broken.py", b"def a(").warnings
    result = index_source("encoded.py", b"# coding: latin-1\ndef caf\xe9(): pass\n")
    assert [e.qualified_name for e in result.entities] == ["café"]
