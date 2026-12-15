"""Controlled repository, real commits, operator HTTP surface and PostgreSQL."""
from pathlib import Path
from datetime import datetime, timezone
from hashlib import sha256
import os
import subprocess
import sys

from fastapi.testclient import TestClient
import pytest
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

from vulntrace.api import create_app
from vulntrace.store import import_commit


def commit(root: Path, db) -> int:
    def git(*args):
        return subprocess.check_output(["git", "-c", "user.name=Fixture", "-c",
                                        "user.email=test@localhost", "-c", "core.hooksPath=/dev/null",
                                        "-c", "commit.gpgSign=false", *args], cwd=root, text=True).strip()
    git("init", "-q")
    git("add", "-A")
    git("commit", "-qm", "fixture change")
    return import_commit(db, root, git("rev-parse", "HEAD"))


def write(c, path, **body):
    resp = c.post("/api/" + path, json=body)
    assert resp.is_success, resp.text
    return resp.json()


@pytest.fixture
def scenario(pg, tmp_path):
    root = tmp_path / "app"
    root.mkdir()
    (root / ".gitignore").write_text("__pycache__/\n.pytest_cache/\n")
    (root / "controls.py").write_text("def owner(user, record):\n    return user == record\n\n"
                                      "def login(user):\n    return bool(user)\n")
    (root / "test_controls.py").write_text("from controls import owner, login\n"
        "def test_owner():\n    assert not owner('sam', 'other')\n"
        "def test_login():\n    assert not login('')\n")
    base = commit(root, pg)
    with TestClient(create_app(pg), base_url="http://localhost") as c:
        repo = c.get("/api/snapshots").json()[0]["repository_id"]
        ids = {}
        for e in c.get(f"/api/snapshots/{base}/components").json():
            ids[e["kind"], e["qualified_name"]] = e["component_id"]
        invariants = {}
        for name, category in [("owner", "resource_ownership"), ("login", "authentication")]:
            iid = write(c, f"repositories/{repo}/invariants", key=name, category=category,
                        title=name, description=f"Enforce {name}", actor="designer")["invariant_id"]
            invariants[name] = iid
            for cid in (ids["function", name], ids["test_candidate", "test_" + name]):
                edge = write(c, f"snapshots/{base}/mappings", dependency_id=cid, invariant_id=iid,
                             version=1, actor="author", rationale="fixture contract")
                write(c, f"mappings/{edge['id']}/reviews", expected_sequence=0,
                      status="confirmed", actor="reviewer", rationale="checked")
        yield root, c, base, ids, invariants


def test_compare_changed_deleted_and_harmless(pg, scenario):
    root, c, base, ids, invariants = scenario
    path = root / "controls.py"
    path.write_text("# line shifts alone do not change either control\n" + path.read_text())
    harmless = commit(root, pg)
    assert write(c, f"snapshots/{base}/impact/{harmless}")["report"]["affected"] == []
    path.write_text(path.read_text().replace("user == record", "True"))
    target = commit(root, pg)
    result = write(c, f"snapshots/{base}/impact/{target}")
    report = result["report"]
    assert [(x["qualified_name"], x["change"]) for x in report["changes"]] == [("owner", "modified")]
    owner, = report["affected"]
    assert owner["invariant_id"] == invariants["owner"]
    assert owner["base_tests"] == [ids["test_candidate", "test_owner"]]
    assert len(owner["target_test_candidates"]) == 1 and owner["target_tests"] == []
    assert report["changes"][0]["base"][0]["invariants"][0]["mapping_path"]
    assert write(c, f"snapshots/{base}/impact/{target}")["id"] == result["id"]
    path.write_text(path.read_text().replace("def owner(", "def renamed("))
    renamed = commit(root, pg)
    r = write(c, f"snapshots/{base}/impact/{renamed}")["report"]
    assert {(x["qualified_name"], x["change"]) for x in r["changes"]} == {("owner","deleted"),("renamed","added")}
    assert [x["invariant_id"] for x in r["affected"]] == [invariants["owner"]]
    assert c.get(f"/api/impact/{result['id']}").json() == result


ENV = sha256(f"controlled-test:{sys.version}:{pytest.__version__}".encode()).hexdigest()


def executed_report(root, test):
    xml = root.parent / f"{test}.xml"
    outcome = subprocess.run([sys.executable, "-m", "pytest", "-q", "-o", "junit_family=xunit2",
                              f"--junitxml={xml}", f"test_controls.py::{test}"], cwd=root,
                             env={**os.environ, "PYTEST_DISABLE_PLUGIN_AUTOLOAD": "1",
                                  "PYTHONDONTWRITEBYTECODE": "1"}, capture_output=True, text=True)
    assert xml.is_file(), outcome.stderr
    return {"report_xml": xml.read_text(), "executed_at": datetime.now(timezone.utc).isoformat(),
            "environment_digest": ENV, "actor": "acceptance-fixture", "exit_code": outcome.returncode,
            "git_commit": subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=root, text=True).strip()}


def test_actual_results_remain_historical_and_target_relative(pg, scenario):
    root, c, base, ids, invariants = scenario

    def assess(target, env=ENV):
        result = write(c, f"snapshots/{base}/assess/{target}", environment_digest=env)
        states = {v["key"]: v for v in result["report"]["invariants"]}
        return result, states

    _, initial = assess(base)
    assert {v["state"] for v in initial.values()} == {"unverified"}
    saved = {}
    for key in invariants:
        test = "test_" + key
        payload = dict(**executed_report(root, test), run_id="baseline", version=1,
                       invariant_id=invariants[key], test_id=ids["test_candidate", test])
        saved[key] = write(c, f"snapshots/{base}/evidence", **payload)
        assert saved[key]["outcome"] == "passed"
        assert write(c, f"snapshots/{base}/evidence", **payload)["id"] == saved[key]["id"]
        changed = {**payload, "exit_code": 1}
        assert c.post(f"/api/snapshots/{base}/evidence", json=changed).status_code == 409
    baseline, before = assess(base)
    assert all(v["state"] == "verified" for v in before.values())
    assert assess(base)[0]["id"] == baseline["id"]
    assert {v["state"] for v in assess(base, "f"*64)[1].values()} == {"stale"}
    controls = root / "controls.py"
    controls.write_text("# documentation only\n" + controls.read_text())
    harmless = commit(root, pg)
    assert all(v["state"] == "verified" for v in assess(harmless)[1].values())
    controls.write_text(controls.read_text().replace("user == record", "True"))
    target = commit(root, pg)
    stale, after = assess(target)
    assert after["owner"]["state"] == "stale" and after["login"]["state"] == "verified"
    check, = after["owner"]["checks"]
    assert check["evidence_id"] == saved["owner"]["id"] and check["reasons"]
    target_ids = {(e["kind"], e["qualified_name"]): e["component_id"]
                  for e in c.get(f"/api/snapshots/{target}/components").json()}
    for entity in [("function", "owner"), ("test_candidate", "test_owner")]:
        mapping = write(c, f"snapshots/{target}/mappings", dependency_id=target_ids[entity],
                        invariant_id=invariants["owner"], version=1, actor="author", rationale="rechecked")
        write(c, f"mappings/{mapping['id']}/reviews", expected_sequence=0, status="confirmed",
              actor="reviewer", rationale="fixture")
    rerun = write(c, f"snapshots/{target}/evidence", **executed_report(root, "test_owner"),
                  test_id=target_ids["test_candidate", "test_owner"], run_id="rerun",
                  version=1, invariant_id=invariants["owner"])
    assert rerun["outcome"] == "failed"
    _, latest = assess(target)
    assert latest["owner"]["state"] == "failed" and latest["login"]["state"] == "verified"
    assert c.get(f"/api/evidence/{saved['owner']['id']}").json() == saved["owner"]
    assert c.get(f"/api/assessments/{stale['id']}").json() == stale
    assert assess(base)[0] == baseline
    validity = c.get(f"/api/evidence/{saved['owner']['id']}/validity/{target}", params={"environment_digest": ENV})
    assert validity.json()["validity"] == "stale" and validity.json()["outcome"] == "passed"
    for table, rid in [("evidence", rerun["id"]), ("assessments", baseline["id"])]:
        with pytest.raises(DBAPIError, match="immutable"), pg.begin() as con:
            con.execute(text(f"DELETE FROM {table} WHERE id=:id"), {"id": rid})


def test_runtime_inputs_and_uncertain_sources(pg, scenario):
    root, c, base, _, invariants = scenario
    (root / "conftest.py").write_text("FLAG = True\n")
    (root / "controls.py").write_text("not python !")
    target = commit(root, pg)
    report = write(c, f"snapshots/{base}/impact/{target}")["report"]
    assert report["changed_runtime_inputs"] == ["conftest.py"]
    assert report["diagnostics"]["target"]["controls.py"]
    assert {x["change"] for x in report["changes"] if x["path"] == "controls.py"} == {"ambiguous"}
    assert {v["invariant_id"] for v in report["affected"]} == set(invariants.values())


def test_target_only_reviews_and_repo_boundary(pg, scenario, tmp_path):
    root, c, base, _, invariants = scenario
    (root / "added.py").write_text("def extra(): return False\n")
    target = commit(root, pg)
    extra = next(e["component_id"] for e in c.get(f"/api/snapshots/{target}/components").json()
                 if e["qualified_name"] == "extra")
    m = write(c, f"snapshots/{target}/mappings", dependency_id=extra, invariant_id=invariants["owner"],
              version=1, actor="developer", rationale="new dependency")
    pending = write(c, f"snapshots/{base}/impact/{target}")
    assert pending["report"]["affected"] == []
    write(c, f"mappings/{m['id']}/reviews", expected_sequence=0, status="confirmed",
          actor="reviewer", rationale="checked")
    confirmed = write(c, f"snapshots/{base}/impact/{target}")
    assert confirmed["id"] != pending["id"]
    change, = confirmed["report"]["changes"]
    assert change["target"][0]["invariants"][0]["invariant_id"] == invariants["owner"]
    other = tmp_path / "other"
    other.mkdir()
    (other / "app.py").write_text("x = 1\n")
    outsider = commit(other, pg)
    assert c.post(f"/api/snapshots/{base}/impact/{outsider}").status_code == 409
    assert c.post(f"/api/snapshots/{base}/assess/{outsider}", json={"environment_digest": ENV}).status_code == 409


def test_skip_and_rejected_evidence_inputs(pg, scenario):
    root, c, base, ids, invariants = scenario
    run = executed_report(root, "test_login")
    payload = dict(**run, test_id=ids["test_candidate", "test_owner"], invariant_id=invariants["owner"],
                   version=1, run_id="invalid")
    url = f"/api/snapshots/{base}/evidence"
    for changes in ({}, {"git_commit": "f"*40}, {"report_xml": "<!DOCTYPE r><r/>"},
                    {"test_id": ids["function", "owner"]}):
        assert c.post(url, json={**payload, **changes}).status_code == 409
    # Exercise a real skipped external run at its own commit with confirmed mappings.
    tests = root / "test_controls.py"
    tests.write_text(tests.read_text().replace("def test_owner():", "import pytest\n"
                                              "@pytest.mark.skip(reason='fixture unavailable')\ndef test_owner():"))
    target = commit(root, pg)
    for e in c.get(f"/api/snapshots/{target}/components").json():
        if (e["kind"], e["qualified_name"]) in {("function", "owner"), ("test_candidate", "test_owner")}:
            m = write(c, f"snapshots/{target}/mappings", invariant_id=invariants["owner"], version=1,
                      dependency_id=e["component_id"], actor="operator", rationale="fixture")
            write(c, f"mappings/{m['id']}/reviews", expected_sequence=0, status="confirmed",
                  actor="operator", rationale="checked")
            if e["kind"] == "test_candidate":
                test_id = e["component_id"]
    obs = write(c, f"snapshots/{target}/evidence", **executed_report(root, "test_owner"), test_id=test_id,
                invariant_id=invariants["owner"], version=1, run_id="skipped")
    assert obs["exit_code"] == 0 and obs["outcome"] == "inconclusive"
    result = write(c, f"snapshots/{base}/assess/{target}", environment_digest=ENV)
    assert next(v["state"] for v in result["report"]["invariants"] if v["key"] == "owner") == "inconclusive"


def test_sibling_tests_and_target_reviews(pg, scenario):
    root, c, base, ids, invariants = scenario
    run = write(c, f"snapshots/{base}/evidence", **executed_report(root, "test_login"),
                invariant_id=invariants["login"], version=1, test_id=ids["test_candidate", "test_login"],
                run_id="login")
    f = root / "test_controls.py"
    f.write_text(f.read_text().replace("'sam'", "'someone'"))
    target = commit(root, pg)

    def state():
        result = write(c, f"snapshots/{base}/assess/{target}", environment_digest=ENV)
        return next(v for v in result["report"]["invariants"] if v["key"] == "login")

    assert state()["state"] == "verified"
    # Explicit rejection at the target overrides fingerprint-based applicability.
    login = next(e["component_id"] for e in c.get(f"/api/snapshots/{target}/components").json()
                 if (e["kind"], e["qualified_name"]) == ("function", "login"))
    edge = write(c, f"snapshots/{target}/mappings", invariant_id=invariants["login"], version=1,
                 dependency_id=login, actor="developer", rationale="review for target")
    assert state()["state"] == "verified"
    write(c, f"mappings/{edge['id']}/reviews", status="rejected", expected_sequence=0,
          actor="reviewer", rationale="no longer applicable")
    assert state()["state"] == "stale"
    assert state()["checks"][0]["reasons"] == ["target rejects a captured dependency"]
    assert c.get(f"/api/evidence/{run['id']}").json()["outcome"] == "passed"
    hist = c.get(f"/api/snapshots/{base}/history").json()
    assert hist["evidence"][0]["id"] == run["id"] and len(hist["assessments"]) == 2


def test_ambiguous_declaration_and_fixture_scope(pg, scenario):
    root, c, base, _, inv = scenario
    p = root / "controls.py"
    p.write_text(p.read_text() + "\ndef owner(user, record): return False\n")
    (root / "elsewhere").mkdir()
    (root / "elsewhere/conftest.py").write_text("FLAG = True\n")
    target = commit(root, pg)
    r = write(c, f"snapshots/{base}/impact/{target}")["report"]
    assert [v["invariant_id"] for v in r["affected"]] == [inv["owner"]]
    ambiguous, = [v for v in r["changes"] if v["qualified_name"] == "owner"]
    assert ambiguous["change"] == "ambiguous" and len(ambiguous["target"]) == 2


def test_transitive_impact_after_upgrade_from_reviewed_graph(pg, scenario):
    root, c, base, ids, inv = scenario
    # Downgrade only this isolated test schema to a populated M2 database, then
    # upgrade in place with a shared control -> dependent control -> invariant path.
    subprocess.run([sys.executable, "-m", "alembic", "downgrade", "0002_graph"], check=True)
    edge = write(c, f"snapshots/{base}/mappings", dependency_id=ids["function", "login"],
                 dependent_id=ids["function", "owner"], actor="author", rationale="shared dependency")
    write(c, f"mappings/{edge['id']}/reviews", expected_sequence=0,
          status="confirmed", actor="reviewer", rationale="fixture")
    history = c.get(f"/api/mappings/{edge['id']}").json()
    subprocess.run([sys.executable, "-m", "alembic", "upgrade", "head"], check=True)
    assert c.get(f"/api/mappings/{edge['id']}").json() == history
    p = root / "controls.py"
    p.write_text(p.read_text().replace("bool(user)", "user is not None"))
    target = commit(root, pg)
    result = write(c, f"snapshots/{base}/impact/{target}")
    changed, = result["report"]["changes"]
    assert len(changed["base"][0]["invariants"]) == 2
    owner = next(v for v in changed["base"][0]["invariants"] if v["invariant_id"] == inv["owner"])
    assert len(owner["mapping_path"]) == 2 and owner["mapping_path"][0]["mapping_id"] == edge["id"]
    with pytest.raises(DBAPIError, match="immutable"), pg.begin() as con:
        con.execute(text("UPDATE impact_reports SET report='{}' WHERE id=:id"), {"id": result["id"]})


def confirm_target(c, sid, iid, name="owner"):
    entities = c.get(f"/api/snapshots/{sid}/components").json()
    for e in entities:
        if (e["kind"], e["qualified_name"]) in {("function", name), ("test_candidate", "test_" + name)}:
            m = write(c, f"snapshots/{sid}/mappings", dependency_id=e["component_id"], invariant_id=iid,
                      version=1, actor="operator", rationale="Confirmed at target commit")
            write(c, f"mappings/{m['id']}/reviews", expected_sequence=0, status="confirmed",
                  actor="reviewer", rationale="Checked source")


def verify_cli(target, *args, expected=0):
    import json
    command = [str(Path(sys.executable).parent / "vulntrace"), "verify", str(target), *map(str, args)]
    result = subprocess.run(command, capture_output=True, text=True, timeout=90)
    assert result.returncode == expected, (result.stdout, result.stderr)
    return json.loads(result.stdout)


docker_runner = pytest.mark.skipif(os.getenv("VULNTRACE_TEST_RUNNER") != "1",
                                   reason="Build runner image and set VULNTRACE_TEST_RUNNER=1")


@docker_runner
def test_isolated_selective_verification(pg, scenario):
    root, c, base, _, invariants = scenario
    baseline = verify_cli(base)
    before = baseline["report"]
    assert [(x["node"], x["outcome"]) for x in sorted(before["checks"], key=lambda x: x["node"])] == [
        ("test_controls.py::test_login", "passed"), ("test_controls.py::test_owner", "passed")]
    assert before["environment"]["image_id"].startswith("sha256:")
    controls = root / "controls.py"
    original = controls.read_text()
    controls.write_text("# line shift\n" + original)
    harmless = commit(root, pg)
    quiet = verify_cli(harmless, "--base", base, "--image", "unused-image")
    assert quiet["report"]["checks"] == [] and not quiet["report"]["blocked"]
    controls.write_text(original.replace("user == record", "True"))
    target = commit(root, pg)
    controls.write_text(original)  # The dirty worktree would pass the assertion.
    pending = verify_cli(target, "--base", base, expected=2)
    assert pending["report"]["checks"] == []
    assert pending["report"]["blocked"][0]["reason"] == "Target test mapping needs review"
    confirm_target(c, target, invariants["owner"])
    executed = verify_cli(target, "--base", base, expected=1)
    check, = executed["report"]["checks"]
    assert check["node"] == "test_controls.py::test_owner" and check["outcome"] == "failed"
    obs = c.get(f"/api/evidence/{check['evidence_ids'][0]}").json()
    assert obs["git_commit"] == executed["report"]["git_commit"] and obs["actor"] == "vulntrace-runner"
    assert obs["exit_code"] == 1 and obs["outcome"] == "failed" and obs["run_id"] == executed["id"]
    assert obs["environment_digest"] == before["environment_digest"]
    assessment = write(c, f"snapshots/{base}/assess/{target}", environment_digest=obs["environment_digest"])
    assert {v["key"]: v["state"] for v in assessment["report"]["invariants"]} == {"owner": "failed", "login": "verified"}
    history = c.get(f"/api/snapshots/{target}/history").json()
    assert {r["id"] for r in history["verification_runs"]} == {pending["id"], executed["id"]}
    saved = c.get(f"/api/verification-runs/{executed['id']}").json()
    assert saved["report"] == executed["report"] and saved["impact_id"] == executed["impact_id"]
    assert c.get(f"/api/verification-runs/{baseline['id']}").json()["report"] == before


@docker_runner
def test_worker_limits_and_error_classification(pg, scenario, monkeypatch):
    root, c, base, _, invariants = scenario
    monkeypatch.setenv("VULNTRACE_ISOLATION_SENTINEL", "host-only")
    (root / "untracked").write_text("not committed")
    with (root / ".git/info/exclude").open("a") as ignore:
        ignore.write("untracked\n")
    tests = root / "test_controls.py"
    tests.write_text(tests.read_text() + '''
    import os
    from pathlib import Path
    assert os.getuid() == 65534
    assert os.statvfs("/").f_flag & os.ST_RDONLY
    assert len(Path("/proc/net/route").read_text().splitlines()) == 1
    assert not Path("/var/run/docker.sock").exists()
    assert not Path("untracked").exists() and not Path(".git").exists()
    assert "VULNTRACE_DATABASE_URL" not in os.environ and "VULNTRACE_ISOLATION_SENTINEL" not in os.environ
    assert "NoNewPrivs:\\t1" in Path("/proc/self/status").read_text()
    assert int(Path("/sys/fs/cgroup/memory.max").read_text()) == 256 * 1024 * 1024
    assert int(Path("/sys/fs/cgroup/pids.max").read_text()) == 64
''')
    # The appended assertions are part of test_login.
    target = commit(root, pg)
    confirm_target(c, target, invariants["login"], "login")
    validated = verify_cli(target, "--base", base)
    login, = validated["report"]["checks"]
    assert login["outcome"] == "passed"
    controls = root / "controls.py"
    controls.write_text(controls.read_text().replace("return bool(user)", "raise RuntimeError('service unavailable')"))
    broken = commit(root, pg)
    confirm_target(c, broken, invariants["login"], "login")
    run = verify_cli(broken, "--base", target, expected=2)
    item, = run["report"]["checks"]
    assert item["exit_code"] == 1 and item["outcome"] == "inconclusive"
    obs = c.get(f"/api/evidence/{item['evidence_ids'][0]}").json()
    assert "service unavailable" in obs["report_xml"] and obs["outcome"] == "inconclusive"
    controls.write_text(controls.read_text().replace("raise RuntimeError('service unavailable')",
                                                    "import time; time.sleep(15); return False"))
    slow = commit(root, pg)
    confirm_target(c, slow, invariants["login"], "login")
    timed = verify_cli(slow, "--base", broken, "--timeout", 2, expected=2)
    attempt, = timed["report"]["checks"]
    assert attempt["detail"] == "Check timed out" and attempt["evidence_ids"] == []
    unavailable = verify_cli(slow, "--base", broken, "--image", "vulntrace-missing:fixture", expected=2)
    attempt, = unavailable["report"]["checks"]
    assert attempt["outcome"] == "infrastructure_error" and "unavailable" in attempt["detail"]
    assert c.get(f"/api/snapshots/{slow}/history").json()["evidence"] == []


@docker_runner
def test_shared_execution_and_review_change(pg, scenario, monkeypatch):
    from vulntrace import sandbox, verification

    root, c, base, _, invariants = scenario
    controls = root / "controls.py"
    controls.write_text(controls.read_text().replace("user == record", "record == user"))
    target = commit(root, pg)
    for iid in invariants.values():
        confirm_target(c, target, iid)
    edges = c.get(f"/api/snapshots/{target}/mappings").json()
    withdraw = next(e for e in edges if e["invariant_id"] == invariants["owner"])
    execute = sandbox.execute
    nodes = []

    def run_then_withdraw(env, archive, node):
        result = execute(env, archive, node)
        nodes.append(node)
        write(c, f"mappings/{withdraw['id']}/reviews", expected_sequence=1, status="rejected",
              actor="reviewer", rationale="Withdrawn during execution")
        return result

    monkeypatch.setattr(sandbox, "execute", run_then_withdraw)
    batch = verification.verify(pg, target, base)
    assert nodes == ["test_controls.py::test_owner"]
    item, = batch["report"]["checks"]
    assert len(item["revisions"]) == 2 and item["outcome"] == "passed"
    eid, = item["evidence_ids"]
    assert c.get(f"/api/evidence/{eid}").json()["invariant_id"] == invariants["login"]
    blocked = batch["report"]["blocked"]
    assert any(b["invariant_id"] == invariants["owner"] and "during execution" in b["reason"] for b in blocked)
    with pytest.raises(DBAPIError, match="immutable"), pg.begin() as con:
        con.execute(text("DELETE FROM verification_runs WHERE id=:id"), {"id": batch["id"]})
