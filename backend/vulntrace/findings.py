"""Read scan candidates and record human review decisions."""

from typing import Annotated, Literal

from pydantic import Field
from sqlalchemy import Connection

from . import graph
from .investigation import source_url

Cursor = Annotated[int, Field(ge=0, le=2**31 - 1)]
REVIEW_PAGE_SIZE = 100


class Decision(graph.Input):
    expected_sequence: Annotated[int, Field(ge=0, lt=2**31 - 1)]
    status: Literal["confirmed", "rejected", "unresolved"]
    actor: graph.Label
    rationale: graph.Note


def cited(row: graph.Row) -> graph.Row:
    return {**row, "source_citation": source_url(row["snapshot_id"], row["path"], row["line_start"])}


def list_for_scan(c: Connection, scan_id: int, after_ordinal: int, limit: int) -> graph.Row:
    graph.one(c, "SELECT id FROM scans WHERE id=:scan", scan=scan_id)
    rows = graph.rows(c, """SELECT f.id,f.scan_id,f.snapshot_id,f.ordinal,f.analyzer,f.analyzer_version,
                   f.rule_id,f.kind,f.message,f.severity,f.path,f.source_sha256,f.line_start,f.column_start,
                   f.line_end,f.column_end,f.fingerprint,f.status,f.sequence,s.git_commit
        FROM reviewed_candidate_findings f JOIN snapshots s ON s.id=f.snapshot_id
        WHERE f.scan_id=:scan AND f.ordinal>:cursor ORDER BY f.ordinal LIMIT :limit""",
        scan=scan_id, cursor=after_ordinal, limit=limit + 1)
    return {"findings": [cited(r) for r in rows[:limit]],
            "next_after_ordinal": rows[limit - 1]["ordinal"] if len(rows) > limit else None}


def read(c: Connection, finding_id: int, after_sequence: int) -> graph.Row:
    finding = graph.one(c, """SELECT f.*,s.git_commit FROM reviewed_candidate_findings f
        JOIN snapshots s ON s.id=f.snapshot_id WHERE f.id=:finding""", finding=finding_id)
    reviews = graph.rows(c, """SELECT * FROM candidate_reviews WHERE finding_id=:finding AND sequence>:cursor
        ORDER BY sequence LIMIT :limit""", finding=finding_id, cursor=after_sequence, limit=REVIEW_PAGE_SIZE + 1)
    page = reviews[:REVIEW_PAGE_SIZE]
    return {"finding": cited(finding), "reviews": page,
            "next_after_sequence": page[-1]["sequence"] if len(reviews) > REVIEW_PAGE_SIZE else None}


def review(c: Connection, finding_id: int, decision: Decision) -> graph.Row:
    graph.one(c, "SELECT id FROM candidate_findings WHERE id=:finding FOR NO KEY UPDATE", finding=finding_id)
    current = graph.one(c, "SELECT status,sequence FROM reviewed_candidate_findings WHERE id=:finding",
                        finding=finding_id)
    if current["sequence"] != decision.expected_sequence or current["status"] == decision.status:
        raise graph.Conflict("Stale or redundant finding review; reload the candidate")
    return graph.one(c, """INSERT INTO candidate_reviews(finding_id,sequence,status,actor,rationale)
        VALUES (:finding,:sequence,:status,:actor,:rationale) RETURNING *""",
        finding=finding_id, sequence=current["sequence"] + 1,
        status=decision.status, actor=decision.actor, rationale=decision.rationale)
