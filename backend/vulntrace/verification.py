"""Operator-triggered baseline and change-impact verification."""
from datetime import datetime, timezone
import json
from pathlib import Path
from tempfile import TemporaryFile
from uuid import uuid4

from sqlalchemy import Engine

from . import evidence, graph, impact, sandbox
from .repository import write_runner_archive


def selection(target: impact.Inventory, affected: list[dict], base: impact.Inventory | None):
    checks = {}
    blocked = []
    for entry in affected:
        iid, version = entry["invariant_id"], entry["version"]
        rev = {"invariant_id": iid, "version": version}
        deps = evidence.contract(target, iid, version)
        reviewed = {d["component_id"] for d in deps["components"] if d["key"][1] == "test_candidate"}
        candidates = entry.get("target_test_candidates", reviewed)
        if not candidates:
            blocked.append({**rev, "reason": "No target test candidate"})
        if base is not None:
            for cid in entry["base_tests"]:
                key = evidence.identity(base.by_id[cid])
                if len(base.groups[key]) != 1 or len(target.groups.get(key, [])) != 1:
                    blocked.append({**rev, "base_test_id": cid, "reason": "Missing or ambiguous target match"})
        for cid in sorted(candidates):
            test = target.by_id[cid]
            path, _, name = evidence.identity(test)
            reason = None
            if cid not in reviewed:
                reason = "Target test mapping needs review"
            elif not evidence.has_implementation(deps, test):
                reason = "No reviewed implementation dependency"
            elif any(len(target.groups[tuple(d["key"])]) != 1 or not d["fingerprint"]
                     or d["key"][0] in target.diagnostics for d in deps["components"]):
                reason = "Dependency has uncertain source identity"
            elif "::" in path:
                reason = "Path contains pytest's node separator"
            if reason:
                blocked.append({**rev, "test_id": cid, "reason": reason})
                continue
            check = checks.setdefault(cid, {"test_id": cid, "node": path + "::" + name.replace(".", "::"),
                                             "revisions": []})
            check["revisions"].append({**rev, "contract_digest": impact.digest(deps)})
    if len(checks) > 64:
        raise graph.Conflict("More than 64 selected checks; batch exceeds the local runner limit")
    return list(checks.values()), blocked


def verify(db: Engine, target_id: int, base_id: int | None = None, *,
           image: str = sandbox.IMAGE, timeout: int = 30, expected_impact: int | None = None,
           run_id: str | None = None) -> dict:
    if not 1 <= timeout <= 120:
        raise ValueError("Per-check timeout must be between 1 and 120 seconds")
    run_id = run_id or str(uuid4())
    store = db.execution_options(isolation_level="REPEATABLE READ")
    with store.begin() as c:
        target = impact.inventory(c, target_id)
        snap = target.snapshot
        root = graph.one(c, "SELECT path FROM repositories WHERE id=:r", r=snap["repository_id"])
        base = None
        impact_id = None
        if base_id is None:
            affected = graph.definitions(c, snap["repository_id"])
        else:
            base = impact.inventory(c, base_id)
            comparison = impact.compare(base, target)
            saved = impact.publish(c, "impact_reports", base_id, target_id, comparison)
            impact_id = saved["id"]
            if expected_impact is not None and impact_id != expected_impact:
                raise graph.Conflict("Reviewed inputs changed. Create a new comparison before running verification.")
            affected = comparison["affected"]
        checks, blocked = selection(target, affected, base)

    report = {"git_commit": snap["git_commit"], "git_tree": snap["git_tree"], "image": image,
              "started_at": datetime.now(timezone.utc).isoformat(), "checks": checks, "blocked": blocked,
              "environment": None, "environment_digest": None}
    results = {}
    if checks:
        try:
            env = sandbox.environment(image, timeout)
            report.update(environment=env, environment_digest=impact.digest(env))
            with TemporaryFile() as archive:
                write_runner_archive(Path(root["path"]), snap["git_tree"], archive)
                for check in checks:
                    check["executed_at"] = datetime.now(timezone.utc).isoformat()
                    results[check["test_id"]] = sandbox.execute(env, archive, check["node"])
        except (ValueError, OSError) as exc:
            report["preparation_error"] = str(exc)

    # Execution never holds a DB transaction. Publish the batch and its evidence
    # together, checking review sequences again in this new consistent snapshot.
    with store.begin() as c:
        current = impact.inventory(c, target_id)
        for check in checks:
            cid = check["test_id"]
            result = results.get(cid)
            check.update(exit_code=result.exit_code if result else None, evidence_ids=[])
            if result is None or result.error:
                check.update(outcome="infrastructure_error",
                             detail=result.error if result else report["preparation_error"])
                continue
            for rev in check["revisions"]:
                iid, version = rev["invariant_id"], rev["version"]
                if impact.digest(evidence.contract(current, iid, version)) != rev["contract_digest"]:
                    blocked.append({"test_id": cid, **rev, "reason": "Target reviews changed during execution"})
                    continue
                try:
                    run = evidence.ImportedRun(
                        environment_digest=report["environment_digest"], invariant_id=iid, version=version,
                        test_id=cid, git_commit=snap["git_commit"], run_id=run_id, actor="vulntrace-runner",
                        executed_at=check["executed_at"], exit_code=result.exit_code, report_xml=result.xml)
                    observation = evidence.ingest(c, target_id, run)
                except ValueError as exc:
                    # Validation errors can include raw input. Keep diagnostics bounded.
                    detail = str(exc) if isinstance(exc, graph.Conflict) else "Invalid runner report"
                    check.update(outcome="infrastructure_error", detail=detail)
                    break
                check["evidence_ids"].append(observation["id"])
                check["outcome"] = observation["outcome"]
            check.setdefault("outcome", "blocked")
        saved_run = graph.one(c, """INSERT INTO verification_runs(id,target_id,impact_id,report)
            VALUES (:id,:target,:impact,CAST(:report AS jsonb)) RETURNING id,target_id,impact_id""",
            id=run_id, target=target_id, impact=impact_id, report=json.dumps(report))
    return {**saved_run, "id": run_id, "report": report}
