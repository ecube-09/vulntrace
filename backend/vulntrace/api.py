"""Local operator API. Start with: uvicorn vulntrace.api:app --host 127.0.0.1"""
from collections.abc import Iterator
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Annotated
from uuid import UUID

from fastapi import Depends, FastAPI, HTTPException, Query, Request
from fastapi.staticfiles import StaticFiles
from fastapi.responses import HTMLResponse, JSONResponse
from sqlalchemy import Connection, Engine
from sqlalchemy.exc import OperationalError
from starlette.middleware.trustedhost import TrustedHostMiddleware
from starlette.concurrency import run_in_threadpool

from . import archive, evidence, graph, impact, inspector, investigation, workspace
from .store import database


def connection(request: Request) -> Iterator[Connection]:
    with request.app.state.db.connect() as c:
        if request.method == "GET":
            c.execution_options(isolation_level="REPEATABLE READ")
        with c.begin():
            yield c


DB = Annotated[Connection, Depends(connection, scope="function")]


def consistent_write(request: Request) -> Iterator[Connection]:
    try:
        with request.app.state.db.connect().execution_options(isolation_level="REPEATABLE READ") as c:
            with c.begin():
                yield c
    except OperationalError as exc:
        if getattr(exc.orig, "sqlstate", None) == "40001":
            raise graph.Conflict("Concurrent write; retry this request") from exc
        raise


WriteDB = Annotated[Connection, Depends(consistent_write, scope="function")]


def create_app(engine: Engine | None = None) -> FastAPI:
    @asynccontextmanager
    async def lifespan(app: FastAPI):
        app.state.db = database() if engine is None else engine
        try:
            yield
        finally:
            if engine is None:
                app.state.db.dispose()

    app = FastAPI(title="VulnTrace · reviewed assurance graph", lifespan=lifespan)
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost"])
    app.mount("/static", StaticFiles(directory=Path(__file__).with_name("static")), name="static")

    @app.exception_handler(graph.Missing)
    async def missing(_: Request, exc: graph.Missing):
        return JSONResponse({"detail": str(exc)}, status_code=404)

    @app.exception_handler(graph.Conflict)
    async def conflict(_: Request, exc: graph.Conflict):
        return JSONResponse({"detail": str(exc)}, status_code=409)

    pages = {"/": "Overview", "/repositories": "Repositories", "/comparisons": "Comparisons",
             "/graph": "Dependency graph", "/requirements": "Requirements",
             "/verification": "Verification", "/history": "Investigation history", "/search": "Search"}

    def workspace_page(request: Request):
        return inspector.render("application", title=pages[request.url.path], route=request.url.path)

    for path in pages:
        app.add_api_route(path, workspace_page, response_class=HTMLResponse, include_in_schema=False)

    @app.get("/api/workspace/snapshots")
    def inventory(c: DB):
        return workspace.inventory(c)

    @app.get("/api/workspace/overview")
    def overview(c: DB):
        return workspace.overview(c)

    @app.get("/api/workspace/history")
    def activity(c: DB, kind: str = "", page: Annotated[int, Query(ge=1, le=1000000)] = 1):
        return workspace.history(c, kind, page)

    @app.get("/api/workspace/search")
    def search(c: DB, q: Annotated[str, Query(max_length=160)] = ""):
        return workspace.search(c, q)

    @app.get("/api/snapshots/{sid}/files")
    def files(c: DB, sid: graph.ID):
        graph.snapshot(c, sid)
        return graph.rows(c, "SELECT path,sha256 FROM source_files WHERE snapshot_id=:s ORDER BY path", s=sid)

    @app.get("/inspect/{sid}", response_class=HTMLResponse)
    def inspect(sid: graph.ID, c: DB, q: str = "", page: graph.ID = 1):
        return inspector.show(c, sid, q, page)

    @app.get("/inspect/{sid}/trace/{cid}", response_class=HTMLResponse)
    def witness(sid: graph.ID, cid: graph.ID, c: DB):
        return inspector.witness(c, sid, cid)

    @app.get("/api/snapshots")
    def snapshots(c: DB):
        return graph.snapshots(c)

    @app.get("/api/snapshots/{sid}/components")
    def components(sid: graph.ID, c: DB):
        graph.snapshot(c, sid)
        return graph.components(c, sid)

    @app.get("/api/repositories/{rid}/invariants")
    def definitions(rid: graph.ID, c: DB):
        return graph.definitions(c, rid)

    @app.post("/api/repositories/{rid}/invariants", status_code=201)
    def create(rid: graph.ID, data: graph.NewInvariant, c: DB):
        return graph.create(c, rid, data)

    @app.post("/api/invariants/{iid}/versions", status_code=201)
    def revise(iid: graph.ID, data: graph.Revision, c: DB):
        return graph.revise(c, iid, data)

    @app.get("/api/snapshots/{sid}/mappings")
    def mappings(sid: graph.ID, c: DB):
        graph.snapshot(c, sid)
        return graph.mappings(c, sid)

    @app.post("/api/snapshots/{sid}/mappings", status_code=201)
    def propose(sid: graph.ID, data: graph.Proposal, c: DB):
        return graph.propose(c, sid, data)

    @app.get("/api/mappings/{mid}")
    def history(mid: graph.ID, c: DB):
        return graph.history(c, mid)

    @app.post("/api/mappings/{mid}/reviews", status_code=201)
    def review(mid: graph.ID, data: graph.Decision, c: DB):
        return graph.review(c, mid, data)

    @app.get("/api/snapshots/{sid}/trace/{cid}")
    def trace(sid: graph.ID, cid: graph.ID, c: DB) -> graph.Trace:
        return graph.trace(c, sid, cid)

    @app.post("/api/snapshots/{base}/impact/{target}")
    def compare(base: graph.ID, target: graph.ID, c: WriteDB):
        return impact.record(c, base, target)

    @app.get("/api/impact/{report_id}")
    def report(report_id: graph.ID, c: DB):
        return graph.one(c, "SELECT * FROM impact_reports WHERE id=:id", id=report_id)

    @app.post("/api/snapshots/{sid}/evidence")
    def import_result(sid: graph.ID, data: evidence.ImportedRun, c: WriteDB):
        return evidence.ingest(c, sid, data)

    @app.get("/api/evidence/{eid}")
    def observation(eid: graph.ID, c: DB):
        return evidence.read(c, eid)

    @app.get("/api/evidence/{eid}/validity/{target}")
    def validity(eid: graph.ID, target: graph.ID, environment_digest: evidence.Digest, c: DB):
        return evidence.applicability(c, eid, target, environment_digest)

    @app.post("/api/snapshots/{base}/assess/{target}")
    def assess(base: graph.ID, target: graph.ID, data: evidence.Environment, c: WriteDB):
        return evidence.assess(c, base, target, data.environment_digest)

    @app.get("/api/assessments/{aid}")
    def assessment(aid: graph.ID, c: DB):
        return graph.one(c, "SELECT * FROM assessments WHERE id=:id", id=aid)

    @app.get("/api/snapshots/{sid}/history")
    def published_history(sid: graph.ID, c: DB):
        graph.snapshot(c, sid)
        return {
            "scans": graph.rows(c, "SELECT id,digest,created_at FROM scans WHERE snapshot_id=:s ORDER BY id", s=sid),
            "reports": graph.rows(c, """SELECT r.id,r.assessment_id,r.created_at FROM assurance_reports r
                                 JOIN assessments a ON a.id=r.assessment_id WHERE a.target_id=:s ORDER BY r.id""", s=sid),
            "verification_runs": graph.rows(c, """SELECT id,target_id,impact_id,created_at FROM verification_runs
                                           WHERE target_id=:s ORDER BY created_at,id""", s=sid),
            "evidence": graph.rows(c, """SELECT id,invariant_id,version,test_id,run_id,executed_at,outcome
                                  FROM evidence WHERE snapshot_id=:s ORDER BY id""", s=sid),
            "impact": graph.rows(c, """SELECT id,base_id,target_id,created_at FROM impact_reports
                                WHERE base_id=:s OR target_id=:s ORDER BY id""", s=sid),
            "assessments": graph.rows(c, """SELECT id,base_id,target_id,created_at FROM assessments
                                     WHERE base_id=:s OR target_id=:s ORDER BY id""", s=sid),
        }

    @app.get("/api/verification-runs/{run_id}")
    def verification_run(run_id: UUID, c: DB):
        return graph.one(c, "SELECT * FROM verification_runs WHERE id=:id", id=run_id)

    @app.get("/api/snapshots/{sid}/source")
    def source(sid: graph.ID, path: str, line: graph.ID, c: DB):
        return investigation.source(c, sid, path, line)

    @app.get("/inspect/{sid}/source", response_class=HTMLResponse)
    def source_view(sid: graph.ID, path: str, line: graph.ID, c: DB):
        return inspector.render("source", title="Source citation", excerpt=investigation.source(c, sid, path, line))

    @app.post("/api/snapshots/{sid}/scans")
    def scan(sid: graph.ID, c: WriteDB):
        return investigation.scan(c, sid)

    @app.get("/api/scans/{scan_id}")
    def scan_record(scan_id: graph.ID, c: DB):
        return graph.one(c, "SELECT * FROM scans WHERE id=:id", id=scan_id)

    @app.post("/api/assessments/{aid}/reports")
    def publish(aid: graph.ID, c: WriteDB):
        return investigation.publish_report(c, aid)

    @app.get("/api/reports/{rid}")
    def saved_report(rid: graph.ID, c: DB):
        return graph.one(c, "SELECT * FROM assurance_reports WHERE id=:id", id=rid)

    @app.get("/intake", response_class=HTMLResponse)
    def intake():
        return inspector.render("intake", title="Import a snapshot")

    @app.post("/api/archives/{collection}", status_code=201)
    async def zip_upload(collection: str, request: Request):
        if request.headers.get("content-type") != "application/zip":
            raise HTTPException(415, "Send the ZIP as application/zip")
        data = bytearray()
        async for chunk in request.stream():
            if len(data) + len(chunk) > 16 << 20:
                raise HTTPException(413, "ZIP exceeds 16 MiB")
            data.extend(chunk)
        try:
            return await run_in_threadpool(archive.import_bytes, request.app.state.db, bytes(data), collection)
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from exc

    @app.get("/reports", response_class=HTMLResponse)
    def reports(c: DB):
        return inspector.reports(c)

    @app.get("/reports/{rid}", response_class=HTMLResponse)
    def report_view(rid: graph.ID, c: DB):
        return inspector.render("report", title=f"Assurance report {rid}", saved=saved_report(rid, c))

    @app.get("/scans/{scan_id}", response_class=HTMLResponse)
    def scan_view(scan_id: graph.ID, c: DB, page: graph.ID = 1):
        return inspector.render("scan", title=f"Static scan {scan_id}", saved=scan_record(scan_id, c), page=page)

    return app


app = create_app()
