from fastapi.testclient import TestClient

from vulntrace.api import create_app
from test_assurance import commit


def test_file_moves_symbol_renames_and_revision_specific_diff(pg, tmp_path):
    root = tmp_path / "project"
    root.mkdir()
    source = "def work(x):\n    total = x + 8\n    return total * 2\n\ndef execute(x):\n    return work(x)\n"
    (root / "old.py").write_text(source)
    (root / "service.py").write_text("def previous(): return 23\n")
    base = commit(root, pg)
    (root / "old.py").rename(root / "new.py")
    (root / "new.py").write_text(source.replace(" + 8", " + 9"))
    (root / "service.py").write_text("def renamed(): return 23\n")
    target = commit(root, pg)
    with TestClient(create_app(pg), base_url="http://localhost") as c:
        saved = c.post(f"/api/snapshots/{base}/impact/{target}").json()
        report = saved["report"]
        assert report["file_moves"] == [
            {"base": "old.py", "target": "new.py", "basis": "unique similar source"}
        ]
        assert {(v["base_name"], v["qualified_name"], v["change"]) for v in report["changes"]} == {
            ("work", "work", "moved"),
            ("execute", "execute", "moved"),
            ("previous", "renamed", "renamed"),
        }
        assert all(len(v["base"]) == len(v["target"]) == 1 for v in report["changes"])
        api = f"/api/impact/{saved['id']}"
        for path in ("old.py", "new.py"):
            diff = c.get(api + "/diff", params={"path": path}).json()
            assert [(o["sid"], o["path"], o["present"]) for o in diff["origins"]] == [
                (base, "old.py", True),
                (target, "new.py", True),
            ]
            assert "-    total = x + 8" in diff["lines"] and "+    total = x + 9" in diff["lines"]
        refs = c.get(api + "/structure", params={"change": "retained", "relation": "calls"}).json()
        (row,) = refs["rows"]
        assert (row["base_site"]["path"], row["target_site"]["path"]) == ("old.py", "new.py")
        assert c.get(api).json() == saved


def test_duplicate_content_is_not_paired_and_edited_symbol_can_move(pg, tmp_path):
    root = tmp_path / "ambiguous"
    root.mkdir()
    source = "def old(x):\n a = x + 1\n b = a * 4\n c = b + x\n return c + 3\n"
    (root / "one.py").write_text("def shared(): return 1\n")
    (root / "before.py").write_text(source)
    (root / "after.py").write_text("# existing module\n")
    base = commit(root, pg)
    (root / "one.py").rename(root / "two.py")
    (root / "three.py").write_text((root / "two.py").read_text())
    (root / "before.py").write_text("# moved\n")
    (root / "after.py").write_text(source.replace("def old", "def new").replace("c + 3", "c - 3"))
    target = commit(root, pg)
    with TestClient(create_app(pg), base_url="http://localhost") as c:
        report = c.post(f"/api/snapshots/{base}/impact/{target}").json()["report"]
        assert not report["file_moves"]
        changes = report["changes"]
        assert sorted(x["change"] for x in changes if x["qualified_name"] == "shared") == [
            "added",
            "added",
            "deleted",
        ]
        (moved,) = [x for x in changes if x["change"] == "moved"]
        assert (moved["base_path"], moved["path"], moved["base_name"], moved["qualified_name"]) == (
            "before.py",
            "after.py",
            "old",
            "new",
        )
        assert moved["definition_edited"]
