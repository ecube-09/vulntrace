"""Bounded text diffs of immutable, indexed file bytes."""

from difflib import unified_diff
from itertools import islice

from . import graph, investigation


def read(c, report_id, path):
    pair = graph.one(
        c,
        """SELECT base_id,target_id,report->'changed_files' AS paths
        FROM impact_reports WHERE id=:i""",
        i=report_id,
    )
    if path not in pair["paths"]:
        raise graph.Missing("File is not a changed indexed file in this comparison")
    rows = graph.rows(
        c,
        """SELECT snapshot_id,sha256,content FROM source_files LEFT JOIN source_blobs
        USING(sha256) WHERE path=:p AND snapshot_id IN (:b,:t)""",
        p=path,
        b=pair["base_id"],
        t=pair["target_id"],
    )
    files = {r["snapshot_id"]: r for r in rows}
    lines, origins = [], []
    for sid in [pair["base_id"], pair["target_id"]]:
        file = files.get(sid)
        origins.append({"sid": sid, "present": file is not None, "sha256": file["sha256"] if file else None})
        if file is None:
            lines.append([])
            continue
        if file["content"] is None:
            raise graph.Conflict("File was indexed without retained source bytes")
        try:
            source = investigation.decode(bytes(file["content"]))
        except (ValueError, SyntaxError, LookupError) as exc:
            raise graph.Conflict("Stored file encoding cannot be decoded") from exc
        split = source.splitlines(keepends=True)
        if len(split) > 5000 or len(source) > 512_000:
            raise graph.Conflict(
                "Diff limit: 5,000 lines and 512,000 characters per side. Use the source explorer."
            )
        lines.append(split)
    diff = list(
        islice(unified_diff(*lines, fromfile=f"baseline/{path}", tofile=f"target/{path}", lineterm=""), 601)
    )
    return {
        "path": path,
        "origins": origins,
        "lines": [s.removesuffix("\n") for s in diff[:600]],
        "limited": len(diff) > 600,
    }
