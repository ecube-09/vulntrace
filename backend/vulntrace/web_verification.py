"""Operator-initiated local runs. The API accepts identities, never a command or image."""

from ipaddress import ip_address
import os
from uuid import UUID

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, ConfigDict, PositiveInt
from sqlalchemy import text

from . import graph, verification

router = APIRouter()


class Launch(BaseModel):
    model_config = ConfigDict(extra="forbid")
    request_id: UUID
    impact_id: PositiveInt | None = None


def enabled():
    return os.getenv("VULNTRACE_WEB_VERIFY") == "1"


@router.get("/api/workspace/runner")
def capability():
    return {"enabled": enabled()}


@router.post("/api/snapshots/{sid}/verify")
def launch(sid: graph.ID, data: Launch, request: Request):
    if not enabled():
        raise HTTPException(403, "Web verification is disabled on this operator server")
    peer = request.client.host if request.client else ""
    try:
        local = ip_address(peer).is_loopback
    except ValueError:
        local = False
    if not local or request.headers.get("origin") != str(request.base_url).rstrip("/"):
        raise HTTPException(403, "Verification requires a same-origin local operator")
    if request.headers.get("content-type", "").split(";")[0].strip() != "application/json":
        raise HTTPException(415, "Expected application/json")
    db = request.app.state.db
    # The transaction lock lives on a separate connection and releases on disconnect.
    # Commit the request identity BEFORE execution so a crash cannot replay a batch.
    with db.begin() as lock:
        if not lock.scalar(text("SELECT pg_try_advisory_xact_lock(853096215141)")):
            raise graph.Conflict("A web verification batch is active; retry after it finishes")
        params = {"id": data.request_id, "sid": sid, "impact": data.impact_id}
        with db.begin() as c:
            graph.snapshot(c, sid)
            base = None
            if data.impact_id is not None:
                pair = graph.one(
                    c, "SELECT base_id,target_id FROM impact_reports WHERE id=:i", i=data.impact_id
                )
                if pair["target_id"] != sid:
                    raise graph.Conflict("Impact report is for another target snapshot")
                base = pair["base_id"]
            inserted = c.scalar(
                text("""INSERT INTO web_run_requests(id,target_id,impact_id)
                VALUES(:id,:sid,:impact) ON CONFLICT DO NOTHING RETURNING id"""),
                params,
            )
            if not inserted:
                receipt = graph.one(c, "SELECT * FROM web_run_requests WHERE id=:id", id=data.request_id)
                if receipt["target_id"] != sid or receipt["impact_id"] != data.impact_id:
                    raise graph.Conflict("Request identity already used for another selection")
                existing = graph.rows(
                    c, "SELECT id,target_id,impact_id FROM verification_runs WHERE id=:id", id=data.request_id
                )
                if existing:
                    return existing[0]
                raise graph.Conflict(
                    "Previous request ended without a published run. Inspect history before starting another batch."
                )
        result = verification.verify(
            db, sid, base, expected_impact=data.impact_id, run_id=str(data.request_id)
        )
        return {k: result[k] for k in ("id", "target_id", "impact_id")}
