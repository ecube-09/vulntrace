"""Exercise the installed CLI, Alembic and real PostgreSQL in an isolated schema."""
import json
from pathlib import Path
import subprocess
import sys

from sqlalchemy import text
from fastapi.testclient import TestClient
from vulntrace.api import create_app


def test_two_commits_are_isolated_repeatable_and_never_imported(pg, tmp_path, monkeypatch):
    root = tmp_path / "fixture"
    root.mkdir()

    def git(*args):
        return subprocess.check_output(
            ["git", "-c", "user.email=fixture@localhost", "-c", "user.name=Fixture",
             "-c", "commit.gpgSign=false", "-c", "core.hooksPath=/dev/null", *args],
            cwd=root, text=True).strip()

    def cli(*args, check=True):
        return subprocess.run([Path(sys.executable).with_name("vulntrace"), *map(str, args)],
                              capture_output=True, text=True, check=check)

    def ingest(sha):
        return json.loads(cli("import", root, sha).stdout)["snapshot_id"]

    marker = tmp_path / "MUST_NOT_EXIST"
    api = root / "api.py"
    source = f"""from pathlib import Path
Path({str(marker)!r}).touch()
from fastapi import FastAPI
app = FastAPI()
@app.get('/items')
def items():
    return []
"""
    api.write_text(source)
    (root / "test_items.py").write_text("class TestItems:\n    def test_list(self): pass\n")
    (root / "outside.py").symlink_to(marker)
    git("init", "-q")
    git("add", ".")
    git("commit", "-qm", "first")
    a = git("rev-parse", "HEAD")
    api.write_text(source.replace("/items", "/things"))
    git("commit", "-qam", "second")
    b = git("rev-parse", "HEAD")
    api.write_text("raise Exception('uncommitted')\n")
    first, second = ingest(a), ingest(b)
    assert first != second and ingest(a) == first
    with TestClient(create_app(pg),base_url="http://localhost") as client:
        metadata=client.get(f"/api/snapshots/{second}/commit").json()
        assert metadata=={"subject":"second","parents":[a]}
        monkeypatch.setenv("VULNTRACE_GIT_ROOT",str(tmp_path))
        data={"path":"fixture","commit":b}
        assert client.post("/api/workspace/import-git",json=data).status_code==403
        headers={"Origin":"http://localhost"}
        assert client.post("/api/workspace/import-git",json=data,headers=headers).json()=={"snapshot_id":second}
        assert client.post("/api/workspace/import-git",json={**data,"path":"../fixture"},headers=headers).status_code==422

    def inspect(sid):
        return json.loads(cli("inspect", sid).stdout)

    for sid, commit, route in [(first, a, "/items"), (second, b, "/things")]:
        snapshot = inspect(sid)
        assert (snapshot["git_commit"], snapshot["git_tree"]) == (commit, git("rev-parse", commit + "^{tree}"))
        routes = [e for e in snapshot["entities"] if e["kind"] == "route"]
        assert [(e["details"]["declared_path"], e["line_start"]) for e in routes] == [(route, 5)]
        assert any(e["kind"] == "test_candidate" and e["qualified_name"] == "TestItems.test_list"
                   for e in snapshot["entities"])
        link, = [f for f in snapshot["files"] if f["path"] == "outside.py"]
        assert link["sha256"] is None and link["diagnostics"]
    with pg.connect() as con:
        assert con.scalar(text("SELECT count(*) FROM source_blobs")) == 3
        assert bytes(con.scalar(text("""
            SELECT b.content FROM source_blobs b JOIN source_files f USING (sha256)
            WHERE f.path='api.py' AND f.snapshot_id=:s
        """), {"s": first})) == source.encode()
    assert not marker.exists()
    assert cli("import", root, "HEAD", check=False).returncode == 1
    assert cli("inspect", 999999, check=False).returncode == 1
    (root / "large.py").write_bytes(b"#" * ((1 << 20) + 1))
    git("add", "large.py")
    git("commit", "-qm", "over limit")
    rejected = cli("import", root, git("rev-parse", "HEAD"), check=False)
    assert rejected.returncode == 1 and "exceeds" in json.loads(rejected.stderr)["error"]
    with pg.connect() as con:
        assert con.scalar(text("SELECT count(*) FROM snapshots")) == 2
