# Architecture and contracts

## Implemented

The local CLI calls three modules in order:

1. `backend/vulntrace/repository.py` resolves a worktree root, verifies a full commit ID,
   reads its tree and regular Python blobs via Git plumbing, and reports skipped Python
   symlinks and submodules. It never checks out a revision or imports Python. Blob sizes,
   aggregate Python bytes, path count and raw tree-list bytes are bounded.
2. `indexing.py` uses the host Python AST parser. Extracted records include import names,
   nested qualified function/class names, method-decorator route declarations and test candidates.
   File diagnostics accompany parse failures and unresolved route-like decorators. Function
   spans cover the definition/body; decorator records have their own spans.
3. `store.py` publishes the snapshot, files and entity versions in one PostgreSQL transaction.
   SHA-256 addresses the exact input bytes, including encoding and whitespace. The index
   version includes the parser's Python minor version. Bump the `ast-vN` prefix for changes
   to extraction semantics. Old rows are retained.

### Database (Alembic `0001_index`)

| Table | Identity and relationships |
|---|---|
| `repositories` | Generated ID, unique canonical worktree path. |
| `snapshots` | Generated ID; unique `(repository_id, git_commit, index_version)`; stores Git tree and database timestamp. |
| `source_blobs` | SHA-256 primary key and original bytes, shared across snapshots. |
| `source_files` | `(snapshot_id, path)`; nullable blob reference for skipped links, JSON diagnostics. |
| `entity_versions` | Scoped to a source file by composite FK; kind, qualified name, start line and column identify the occurrence. End line and kind-specific JSON details are stored. Lines are 1-based and inclusive; columns are 0-based UTF-8 byte offsets. |

The unique snapshot key handles duplicate imports. The application does not update published
records; this is not tamper-proof storage against a database administrator. File-level digests
are not yet implementation dependency fingerprints.

### CLI contract

- `vulntrace import <worktree-root> <full-lowercase-commit-id>` → `{"snapshot_id": <integer>}`.
  A syntax error is a file diagnostic, not a successful analysis of that file. Exceeding an
  intake limit rejects the entire import.
- `vulntrace inspect <snapshot_id>` → JSON including `id`, `repository_id`, `repository_path`,
  `git_commit`, `git_tree`, `index_version`, `indexed_at`, `files` and `entities`.
  Routes carry `method`, `declared_path` and `receiver`; a `test_candidate` is not a test result.
- Command errors return exit 1 with a JSON diagnostic on stderr; argument syntax errors
  use argparse's exit 2. This CLI contract is unchanged by the graph migration.

## Reviewed assurance graph (`0002_graph`)

`graph.py` owns versioning, proposals, reviews and traversal. `api.py` provides FastAPI
transactions, and `inspector.py` renders escaped HTML from the same domain queries.
All service writes run in one transaction per request; multi-query GETs use repeatable read.

| Schema change | Contract |
|---|---|
| `entity_versions.component_id` | Generated handle for a concrete occurrence (including existing rows), FK-addressable with its snapshot. Not a cross-commit symbol ID. Original primary key retained. |
| `invariants` | Stable ID and repository-unique key, fixed category: `authentication`, `role_based_authorization`, `resource_ownership` or `multi_tenant_isolation`. |
| `invariant_versions` | Immutable `(invariant_id,version)` with title, description, actor and timestamp. Revision creation locks the identity row and checks the expected current version. |
| `mappings` | Proposal with snapshot and repository, dependency occurrence, and exactly one target: dependent occurrence or invariant revision. Typed composite FKs enforce scope. Proposal records actor, time and rationale. An identical proposal cannot be duplicated. |
| `mapping_reviews` | Append-only explicit decisions keyed by `(mapping_id,sequence)` with actor, timestamp and rationale. Review writes lock the proposal and check the expected sequence. |
| `reviewed_mappings` | View of proposals with latest decision. No decision means pending, sequence 0. Rejection after confirmation removes a link from future traces while preserving its history. |

Arrows run **dependency → dependent**. A shared control is represented by its actual indexed
component, reused by multiple edges. Invariant revisions are terminal nodes. The backend reads
one snapshot's confirmed edges in mapping-ID order and runs breadth-first search with visited
components. It returns each reachable invariant revision once, with a shortest path; ordered
edges break ties. Each hop identifies a proposal **and the review sequence that authorized it**.
Cycles terminate. Traversal is linear in the loaded graph plus the size of the returned paths.
Publishing a definition never moves old edges to the new version.

### HTTP contract

| Route | Purpose |
|---|---|
| `GET /api/snapshots`, `GET /api/snapshots/{sid}/components` | Discover stored snapshots, repository IDs and occurrence handles. |
| `GET/POST /api/repositories/{rid}/invariants` | List all definition revisions / create identity and version 1. |
| `POST /api/invariants/{iid}/versions` | Append title, description and actor with `expected_version`. |
| `GET/POST /api/snapshots/{sid}/mappings` | Inspect current mapping states / propose a pending link. |
| `GET /api/mappings/{mid}` | Read proposal and complete ordered decision history. |
| `POST /api/mappings/{mid}/reviews` | Confirm or reject with `expected_sequence`, actor and rationale. |
| `GET /api/snapshots/{sid}/trace/{cid}` | Return snapshot, commit, starting component and versioned invariants with mapping paths. |
| `GET /`, `/inspect/{sid}`, `/inspect/{sid}/trace/{cid}` | Read-only HTML inspection. |

Writes return 201. A missing or out-of-scope reference returns 404, duplicate/stale/redundant
writes return 409, and invalid payloads return 422. See `/openapi.json` for request schemas.

## Impact (`impact.py`, migration `0003_impact`)

A comparison uses stored Python source bytes, not the worktree. Within a repository and
index version, match unique `(path, kind, qualified_name)` tuples. The comparison parses
source and hashes ASTs without line coordinates; fingerprints include decorators, containing
scope and module-level statements. A route covers its handler. Test candidates additionally
include test-module helpers. Moving lines/comments does not change an AST. A rename/move
is reported as deletion plus addition; ambiguous occurrences and lost parse coverage do
not establish identity. Each changed occurrence traverses the confirmed graph on its own
side. The result identifies the exact witness and all reviewed test dependencies. Unique
target matches of baseline test names are candidates, not confirmed target reviews.

Opaque Git tree IDs for non-Python runtime inputs and `conftest.py` supplement the
Python index. A nested fixture change is scoped to checks beneath its directory; an
unscoped input change may require all mapped checks to be repeated. Markdown/reStructuredText
are treated as documentation. Inaccessible Git inputs are explicitly unknown. Changed
Python files without traced occurrences remain visible in `changed_files`.

`impact_reports` contains base and target FKs, content digest, JSON result, and timestamp.
`POST /api/snapshots/{base}/impact/{target}` publishes or returns the existing identical
report. `GET /api/impact/{id}` reads the saved result even after reviews change.

## External evidence and assessment (`evidence.py`, migration `0004_evidence`)

`evidence` pins a repository, snapshot/commit, invariant revision and test occurrence using
FKs. The immutable row includes external run ID, asserted actor/time/environment digest,
exit code, raw bounded JUnit XML and SHA-256, result, and a dependency manifest. The manifest
includes all transitive reviewed dependencies, exact mapping/review IDs, AST fingerprints,
original test module content digest, runtime input IDs, and fingerprint algorithm version.
It is derived server-side. The report and its association with that execution are trusted
operator imports, **not independently attested runner output**.

`POST /api/snapshots/{sid}/evidence` accepts a single executed testcase at its indexed
module/class/function name. Skips/errors are inconclusive. A reported pass needs exit 0
and consistent counts; a failure needs exit 1 and a reported assertion failure. Other
execution failures are inconclusive. A malformed/mismatched artifact is rejected. The
same run/revision/test and identical payload return the original row; conflicting reuses
return 409. `GET /api/evidence/{id}` includes the original report. For any observation,
including a superseded one, `GET /api/evidence/{id}/validity/{target}?environment_digest=...`
returns the unchanged recorded outcome and its target-relative applicability and reasons.

`POST /api/snapshots/{base}/assess/{target}` snapshots current reviews and observations
in a repeatable-read transaction. Baseline and target are explicit; results from arbitrary
other branches or snapshots do not participate. For each invariant revision, required
checks are the union of reviewed test dependencies and previously observed tests from
these two snapshots. Target runs take precedence, then latest execution time and ID.
Dependencies must still resolve uniquely with matching fingerprints; the environment,
runtime inputs and captured origin reviews must remain applicable. Unreviewed target
graphs do not create confirmations: portability describes evidence for the captured
baseline contract. Explicit target rejections or additional confirmed dependencies
invalidate that portability. Missing evidence is unverified. Aggregate precedence is
failed, inconclusive, stale, unverified, verified; all required checks must have applicable
passes for verified. These are conclusions about the reviewed checks only.

`assessments` stores the base/target FKs, timestamp, digest, and immutable per-check
decisions and evidence IDs. Read by `GET /api/assessments/{id}`. Both report tables deduplicate
identical results. `GET /api/snapshots/{sid}/history` lists related artifacts; triggers reject
updates/deletes of published observations and reports. This is not protection against a DB
administrator. Concurrent publish conflicts may return a retryable 409.

## Selective verification (`verification.py`, `sandbox.py`, `runner/`, `0005_verification`)

`vulntrace verify TARGET [--base BASE]` takes one repeatable-read view for selection.
Without a base it considers the repository's invariant revisions; with a base it publishes
the existing M3 comparison and considers only affected revisions. It groups confirmed target
test occurrences by ID so a shared test executes once. Missing, unreviewed and ambiguous
dependencies are reported explicitly. Each selected revision carries its target contract digest.

The CLI resolves the trusted local runner image to an immutable ID and platform. It exports
regular files from the stored Git tree with `ls-tree` and `cat-file`, including committed fixture
data; the archive never comes from a worktree checkout. One container receives the archive on
stdin and expands it into its own tmpfs. No repository code runs in the host CLI, API or DB.
The worker uses a clean environment, non-root UID, read-only root, no network, no host binds,
dropped capabilities, no new privileges, and CPU, memory, PID, file descriptor and time limits.
It verifies the collected node before executing, records call-phase assertion vs other exceptions,
and returns at most 256 KiB of JUnit. Infrastructure errors without usable reports create an
attempt with diagnostics and no evidence. A complete error/skip testcase can yield inconclusive
evidence. A changed dependency is never itself a failed result.

Once the processes exit, a second repeatable-read transaction checks the captured reviews and
atomically publishes eligible M4 evidence rows and one immutable `verification_runs` row.
If a review changed during execution, the affected association is blocked. Concurrent late
reviews remain subject to normal M4 validity checks. Interrupted unpublished batches cannot
leave partially published evidence. Each explicit rerun has a fresh UUID. The run row links to
the target snapshot and optional impact report; its JSON contains the commit/tree, runner
profile and digest, start times, selected nodes, revision associations, outcomes and evidence IDs.

## Static investigations and model reads (`0006_investigation`)

`investigation.scan` consumes stored blobs, decodes their Python source encoding, and writes
generated, numeric module names into a temporary directory. The only subprocess is the installed
Ruff executable, with fixed arguments, disabled project configuration, and bounded output/time.
It never imports the inspected project. Findings are sorted, mapped back to the original path,
line/column and source SHA-256, and published with rule set, tool version, skipped files and
commit in append-only `scans`. The unique snapshot/content digest deduplicates identical reports.
Failure to finish produces no claim of a clean scan. `POST /api/snapshots/{sid}/scans` publishes;
`GET /api/scans/{id}` and `GET /api/snapshots/{sid}/source?path=...&line=...` resolve citations.
Source excerpts cover up to five lines (2,000 characters per line).

`vulntrace-mcp` exposes a finite set of discovery, source, trace, scan and evidence reads.
No tool executes user-supplied SQL, commands or file paths. Each opens a PostgreSQL read-only
repeatable-read transaction. Returned relative URLs cite local snapshot records, immutable
observations, historical assessments or identified mapping/review sequences.

## Archive intake, reports and workspace (`0007_reports`)

The CLI and raw `application/zip` upload endpoint share `archive.import_bytes`. Validate and
bound entries, expansion, special file modes, traversal and file/directory/name collisions.
Serialize writers per managed collection; pass only regular files as inline data to Git's
fast-import protocol. No member is extracted onto the host. Each digest has a retained Git ref;
fixed commit metadata and sorted file paths give equivalent captures the same commit. Managed
objects are a retryable content cache. Snapshot indexing and `archive_imports` provenance
commit together. The existing comparison and offline execution paths consume the same Git tree.

`POST /api/assessments/{aid}/reports` freezes an existing assessment with evidence citations,
target scan references, related run/impact links and ZIP provenance available at publication.
Static observations never contribute to assurance counts. The immutable record deduplicates by
assessment and digest; publishing again after new scans can create a distinct report. Read the
saved JSON via `/api/reports/{id}` or its human-readable version at `/reports/{id}`.

FastAPI serves the React/TypeScript investigation workspace inside a shared Jinja shell.
`frontend/src/` groups comparison, graph, register, repository and activity features;
`backend/vulntrace/workspace.py` supplies read-only navigation queries. A Vite build is
checked in under `backend/vulntrace/static/app/` so startup and wheel installation require
no Node runtime. Rebuild after editing TS or feature CSS: `cd frontend && npm ci && npm run build`.
The existing inspector, intake and published report views remain server-rendered. The UI submits requests to the
same review/scan/assessment APIs as other clients; it does not connect to Docker. The graph view
distinguishes pending/rejected edges from confirmed paths. Typed evidence, including baseline
reuse, remains visible in published reports.

## Candidate findings and reviews (`0010_candidate_findings`, `0011_backfill_candidates`)

Candidate IDs are stable within a saved scan. The ordered candidate records pin the scan,
snapshot, analyzer, rule and source digest. The fingerprint covers the analyzer, rule, file,
source digest, start position and message. Reviews belong to a single candidate ID.
Positions are 1-based. End positions and analyzer-reported severity are nullable. The snapshot's
source citation is derived from its stored path and start line.

New Ruff candidates retain the diagnostic JSON with the temporary filename replaced by the
repository path. Historical candidates retain the finding as stored in the original scan,
including only the detail available at the time. `alembic upgrade head` backfills candidates
while preserving existing scan IDs, payloads and digests. Stop scan writers during the upgrade
and restart on the new version. A downgrade through `0010` drops candidate and review history.

- `GET /api/scans/{scan_id}/findings` lists candidates in scan order. Pass `next_after_ordinal`
  back as `after_ordinal` to continue. The optional `limit` is capped at 100.
- `GET /api/findings/{finding_id}` returns the candidate, its scanner record and ordered reviews.
  Pass `next_after_sequence` back as `after_sequence` to continue through the review history.
- `POST /api/findings/{finding_id}/reviews` records a human decision with `status`, `actor`,
  `rationale` and `expected_sequence`. Candidates start at `pending` with sequence `0`.
  Review decisions are `confirmed`, `rejected` or `unresolved`. Stale and redundant changes
  return HTTP 409. Finding reviews and assurance assessments have independent lifecycles.
