"""Snapshot-scoped, reviewed dependency graph. Arrows run dependency -> dependent."""
from collections import defaultdict, deque
from typing import Annotated, Any, Literal, Self, TypedDict

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator
from sqlalchemy import Connection, text

ID = Annotated[int, Field(gt=0, le=2**63-1)]
Version = Annotated[int, Field(ge=1, le=2**31-1)]
Label = Annotated[str, Field(min_length=1, max_length=160)]
Note = Annotated[str, Field(min_length=1, max_length=4000)]
Category = Literal["authentication", "role_based_authorization", "resource_ownership",
                   "multi_tenant_isolation"]
Row = dict[str, Any]


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    @field_validator("*")
    @classmethod
    def postgres_text(cls, value: Any) -> Any:
        if isinstance(value, str):
            value.encode("utf-8")
            if "\0" in value:
                raise ValueError("NUL is not allowed")
        return value


class Definition(Input):
    title: Label
    description: Note
    actor: Label


class NewInvariant(Definition):
    key: Annotated[str, Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,79}$")]
    category: Category


class Revision(Definition):
    expected_version: Version


class Proposal(Input):
    dependency_id: ID
    dependent_id: ID | None = None
    invariant_id: ID | None = None
    version: Version | None = None
    actor: Label
    rationale: Note

    @model_validator(mode="after")
    def one_target(self) -> Self:
        if ((self.invariant_id is None) != (self.version is None)
                or (self.invariant_id is None) == (self.dependent_id is None)
                or self.dependency_id == self.dependent_id):
            raise ValueError("Select a different dependent component OR an invariant ID and version")
        return self


class Decision(Input):
    expected_sequence: Annotated[int, Field(ge=0, lt=2**31-1)]
    status: Literal["confirmed", "rejected"]
    actor: Label
    rationale: Note


class Missing(LookupError):
    pass


class Conflict(ValueError):
    pass


def rows(c: Connection, sql: str, **params: Any) -> list[Row]:
    return [dict(r) for r in c.execute(text(sql), params).mappings()]


def one(c: Connection, sql: str, **params: Any) -> Row:
    result = rows(c, sql, **params)
    if not result:
        raise Missing("No matching record in this scope")
    return result[0]


def snapshots(c: Connection) -> list[Row]:
    return rows(c, """SELECT s.id,s.repository_id,r.path,s.git_commit,s.index_version
                      FROM snapshots s JOIN repositories r ON r.id=s.repository_id ORDER BY s.id""")


def definitions(c: Connection, repository: int) -> list[Row]:
    one(c, "SELECT id FROM repositories WHERE id=:r", r=repository)
    return rows(c, """SELECT i.key,i.category,v.* FROM invariants i JOIN invariant_versions v
                   ON v.invariant_id=i.id WHERE i.repository_id=:r ORDER BY i.key,v.version""",
                r=repository)


def _definition(c: Connection, invariant: int, version: int, d: Definition) -> Row:
    return one(c, """INSERT INTO invariant_versions(invariant_id,version,title,description,actor)
                  VALUES (:i,:v,:title,:description,:actor) RETURNING *""",
               i=invariant, v=version, **d.model_dump(include={"title", "description", "actor"}))


def create(c: Connection, repository: int, d: NewInvariant) -> Row:
    one(c, "SELECT id FROM repositories WHERE id=:r", r=repository)
    result = rows(c, """INSERT INTO invariants(repository_id,key,category) VALUES (:r,:key,:cat)
                     ON CONFLICT DO NOTHING RETURNING id""", r=repository, key=d.key, cat=d.category)
    if not result:
        raise Conflict("Invariant key already exists in this repository")
    return _definition(c, result[0]["id"], 1, d)


def revise(c: Connection, invariant: int, d: Revision) -> Row:
    one(c, "SELECT id FROM invariants WHERE id=:i FOR UPDATE", i=invariant)
    current = one(c, "SELECT max(version) AS v FROM invariant_versions WHERE invariant_id=:i",
                  i=invariant)["v"]
    if current != d.expected_version:
        raise Conflict("Definition changed; reload before revising")
    return _definition(c, invariant, current + 1, d)


def snapshot(c: Connection, sid: int) -> Row:
    return one(c, "SELECT * FROM snapshots WHERE id=:s", s=sid)


def components(c: Connection, sid: int) -> list[Row]:
    return rows(c, """SELECT component_id,path,kind,qualified_name,line_start,line_end,details
                      FROM entity_versions WHERE snapshot_id=:s ORDER BY path,line_start,component_id""", s=sid)


def mappings(c: Connection, sid: int) -> list[Row]:
    return rows(c, "SELECT * FROM reviewed_mappings WHERE snapshot_id=:s ORDER BY id", s=sid)


def propose(c: Connection, sid: int, p: Proposal) -> Row:
    repo = snapshot(c, sid)["repository_id"]
    for cid in (p.dependency_id, p.dependent_id):
        if cid is not None:
            one(c, "SELECT 1 FROM entity_versions WHERE snapshot_id=:s AND component_id=:cid",
                s=sid, cid=cid)
    if p.invariant_id is not None:
        one(c, """SELECT 1 FROM invariant_versions v JOIN invariants i ON i.id=v.invariant_id
                  WHERE i.repository_id=:r AND i.id=:i AND v.version=:v""",
            r=repo, i=p.invariant_id, v=p.version)
    inserted = rows(c, """INSERT INTO mappings(snapshot_id,repository_id,dependency_id,dependent_id,
                    invariant_id,version,proposed_by,rationale)
                    VALUES (:s,:r,:dependency_id,:dependent_id,:invariant_id,:version,:actor,:rationale)
                    ON CONFLICT DO NOTHING RETURNING id""", s=sid, r=repo, **p.model_dump())
    if not inserted:
        raise Conflict("This mapping already exists; review the existing proposal")
    return one(c, "SELECT * FROM reviewed_mappings WHERE id=:id", **inserted[0])


def review(c: Connection, mid: int, d: Decision) -> Row:
    one(c, "SELECT id FROM mappings WHERE id=:m FOR UPDATE", m=mid)
    state = one(c, "SELECT status,sequence FROM reviewed_mappings WHERE id=:m", m=mid)
    if state["sequence"] != d.expected_sequence or state["status"] == d.status:
        raise Conflict("Stale or redundant review; reload the mapping")
    return one(c, """INSERT INTO mapping_reviews(mapping_id,sequence,status,actor,rationale)
                  VALUES (:m,:seq,:status,:actor,:rationale) RETURNING *""",
               m=mid, seq=state["sequence"] + 1, **d.model_dump())


def history(c: Connection, mid: int) -> Row:
    return {"mapping": one(c, "SELECT * FROM reviewed_mappings WHERE id=:m", m=mid),
            "reviews": rows(c, "SELECT * FROM mapping_reviews WHERE mapping_id=:m ORDER BY sequence", m=mid)}


class Hop(TypedDict):
    mapping_id: int
    review_sequence: int


class Witness(TypedDict):
    invariant_id: int
    version: int
    key: str
    mapping_path: list[Hop]


class Trace(TypedDict):
    snapshot_id: int
    git_commit: str
    component_id: int
    invariants: list[Witness]


def trace(c: Connection, sid: int, start: int) -> Trace:
    """One shortest confirmed mapping path per reachable invariant revision."""
    snap = snapshot(c, sid)
    one(c, "SELECT 1 FROM entity_versions WHERE snapshot_id=:s AND component_id=:cid", s=sid, cid=start)
    paths = witnesses(outgoing(confirmed_edges(c, sid)), start)
    return {"snapshot_id": sid, "git_commit": snap["git_commit"], "component_id": start,
            "invariants": paths}


def confirmed_edges(c: Connection, sid: int) -> list[Row]:
    return rows(c, """SELECT m.id,m.sequence,m.dependency_id,m.dependent_id,m.invariant_id,m.version,i.key
                    FROM reviewed_mappings m LEFT JOIN invariants i ON i.id=m.invariant_id
                    WHERE m.snapshot_id=:s AND m.status='confirmed' ORDER BY m.id""", s=sid)


def outgoing(edges: list[Row]) -> dict[int, list[Row]]:
    outward: dict[int, list[Row]] = defaultdict(list)
    for edge in edges:
        outward[edge["dependency_id"]].append(edge)
    return outward


def witnesses(outward: dict[int, list[Row]], start: int) -> list[Witness]:
    parent: dict[int, tuple[int, Hop]] = {}
    todo = deque([start])
    found: dict[tuple[int, int], Witness] = {}
    while todo:
        node = todo.popleft()
        for edge in outward.get(node, ()):
            target = edge["dependent_id"]
            hop = Hop(mapping_id=edge["id"], review_sequence=edge["sequence"])
            if target is not None:
                if target != start and target not in parent:
                    parent[target] = (node, hop)
                    todo.append(target)
                continue
            key = (edge["invariant_id"], edge["version"])
            if key not in found:
                path, cursor = [hop], node
                while cursor != start:
                    cursor, via = parent[cursor]
                    path.append(via)
                found[key] = {"invariant_id": key[0], "version": key[1], "key": edge["key"],
                              "mapping_path": path[::-1]}
    return [found[k] for k in sorted(found)]
