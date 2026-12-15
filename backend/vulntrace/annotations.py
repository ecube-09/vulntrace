from uuid import UUID

from sqlalchemy import text

from . import graph


class Note(graph.Input):
    request_id: UUID
    actor: graph.Label
    body: graph.Note


def notes(c, iid):
    graph.one(c, "SELECT id FROM impact_reports WHERE id=:i", i=iid)
    return graph.rows(c, "SELECT * FROM investigation_notes WHERE impact_id=:i ORDER BY id DESC", i=iid)


def add(c, iid, note):
    graph.one(c, "SELECT id FROM impact_reports WHERE id=:i", i=iid)
    params = {"i": iid, **note.model_dump()}
    c.execute(
        text("""INSERT INTO investigation_notes(impact_id,request_id,actor,body)
        VALUES(:i,:request_id,:actor,:body) ON CONFLICT DO NOTHING"""),
        params,
    )
    row = graph.one(
        c, "SELECT * FROM investigation_notes WHERE impact_id=:i AND request_id=:request_id", **params
    )
    if row["body"] != note.body or row["actor"] != note.actor:
        raise graph.Conflict("This submission ID already identifies a different note")
    return row
