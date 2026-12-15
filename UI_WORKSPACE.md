# VulnTrace operator workspace

Software: an evidence review tool for engineers, security reviewers and maintainers.
Use the supplied dark charcoal/blue palette, compact revision typography and local
Host Grotesk / JetBrains Mono. The principal action is opening a comparison. Use
TasteSkill's real product UI, alignment, copy, focus and responsive checks; the
specified persistent engineering workspace takes precedence over landing-page heroes.

## Discovery and capability matrix

The initial checkpoint is `4e812e0`. Core milestones 1–7 exist. FastAPI serves Jinja
views plus JSON over PostgreSQL. The local Docker worker supports CLI and opt-in loopback requests. Stored evidence,
reviews, assessments, scans and published reports have distinct lifetimes and reference IDs.
There was no JS package manager, SPA router, worker queue or user account system.

| Surface | Data and supported actions | Limits / presentation contract |
|---|---|---|
| Overview and history | Indexed snapshots, impact records, mapping decisions, verification attempts, scan and report publications; timestamp, type, ID, origin snapshot | Add read-only aggregate/list queries; distinguish no records from read failure |
| Repository and source | Git or ZIP snapshots, browsable source windows, local commit subject and parents when objects remain available | No remote clone or editor. Set `VULNTRACE_GIT_ROOT` to permit intake by relative repository path and full commit ID |
| Comparison | Pinned impact paths, origin-specific evidence, rename/move matches, file diffs, structural reference changes, notes and JSON export | Moves carry their match basis and both original component IDs. Matching never transfers a baseline observation or approval |
| Graph | File and class membership, local imports, same- and cross-module call sites, run-specific observed dispatch, mapping decisions, findings and test observations | Static references and profiled Python calls are separate relationship types. Only reviewed paths participate in security traversal |
| Requirements | Versioned invariant definitions, proposals and append-only decisions, mapped components, test candidates | Author and decision rationale are recorded; no AI provenance inferred, no free-form global comments |
| Verification | CLI or explicit browser confirmation; durable runs, outcomes, environment and artifact digest, assessments | Web launch is disabled by default. No scheduler or streaming logs |
| Investigation | Append-only comparison notes, history links, investigation JSON export, immutable published reports | Notes have operator-supplied names; they are neither mapping reviews nor test evidence |

## Delivery and verification plan

1. **Foundation** — FastAPI workspace reads, React/TypeScript entry point, shared request
   hook and dark application shell. Keep `/inspect`, `/intake`, scan and report URLs.
   Verify routing, JSON errors, empty states and existing browser journey.
2. **Repository explorer** — depends on snapshot and file inventory. Inspect selectable
   source locations in both Git and ZIP captures; test on an actual indexed revision.
3. **Comparison** — depends on impact and origin-specific records. Verify selection,
   revision switching, deleted items, missing evidence and immutable saved reports.
4. **Graph** — use a graph domain model independent of layout, typed edges and a list
   alternative. Check selection, filters, zoom/fit, trace and keyboard operation.
5. **Registers** — read pinned definitions and run provenance. Inspect mapping decisions,
   test outcomes, runner errors and actions through their established APIs.
6. **History and integration** — chronological register, cross-domain search, report links.
   Build and typecheck, run backend/browser acceptance tests and visually inspect workspace.

Feature modules own domain records and interactions; shared code owns snapshot identity,
fetch cancellation, retry and shell presentation. Do not populate the app with examples.
Principal risks: version mixing, confusing source findings with assertions, overwhelming
large AST inventories, stale fetches during navigation and losing the original record.

## Engineering handoff

The seven navigation areas, global search, source explorer, revision comparison,
two graph modes, evidence viewer and history register are integrated. A saved comparison
opens at `/comparisons?impact=ID`; a graph deep link includes `sid`, `impact` and
`component`. The overlay compares witnessed requirement paths on both sides, not every
runtime edge in a program. File membership, recorded witness hops, test candidates and
actual observations have different meanings and controls. The inspector links each
observation to its origin and shows the decision at the pinned mapping sequence.

The comparison reads current evidence at each origin; its impact paths are immutable,
but this investigation view is not a publication-time evidence freeze. Use published
reports for that. No account service, source-code execution in the browser, complete
call graph or remote ingestion was added. The graph's
six-record pages trade whole-repository overview for readable, reachable neighbors.
Filtering still downloads the snapshot inventory; large-repo load has not been benchmarked.

### Running the extended workspace

Apply `uv run --locked alembic upgrade head` (`0009_web_runs`). For web verification,
build the trusted image with `docker build -t vulntrace-pytest:m5 runner`, then start
`VULNTRACE_WEB_VERIFY=1 uv run --locked uvicorn vulntrace.api:app --host 127.0.0.1`.
Open a saved comparison, expand **Run verification**, confirm, and follow the recorded
run to its checks. Only one web batch can run at a time. A retry with the same request
ID cannot launch it twice. If interrupted before publication, a new batch requires a
new request. A changed impact selection requires a new comparison.

The structural comparison aligns references across paired files and symbols, retaining
each side's source citation. File moves use unique exact bytes or distinctive shared
lines; symbols match within paired files, by a unique name-neutral declaration AST,
or by similar statements and a matching signature. Ambiguous matches stay separate.
Older saved comparisons remain unchanged; use **Compare again with move detection**.
The JSON export contains the saved impact record plus notes,
snapshot observations, scan references and related publications as of the export transaction.

In **Architecture**, filter by **cross-module calls** for statically resolved local imports
(including aliases and explicit re-exports). For observed dispatch, rebuild the runner image
after updating, run reviewed checks, then select a run under **Runtime dispatch**. The
inspector links the actual caller site, callee and run. Capture covers indexed Python function
frames on the test thread during the pytest call phase (up to 256 distinct sites per test).
Native calls, child processes, other threads and unexecuted alternatives are outside its scope.
Historical runs without a trace remain readable and are marked as such.

To develop: in `frontend/`, run `npm ci`, `npm run build`, `npm run lint`, and `npm test`
(Node 22.13+; `CHROME_BIN` selects Chromium/Edge for the large-report browser test).
Commit source and rebuilt local assets together. See `TESTING.md` for observed checks.
