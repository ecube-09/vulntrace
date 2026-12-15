# VulnTrace operator workspace

Software: an evidence review tool for engineers, security reviewers and maintainers.
Use the supplied dark charcoal/blue palette, compact revision typography and local
Host Grotesk / JetBrains Mono. The principal action is opening a comparison. Use
TasteSkill's real product UI, alignment, copy, focus and responsive checks; the
specified persistent engineering workspace takes precedence over landing-page heroes.

## Discovery and capability matrix

The initial checkpoint is `4e812e0`. Core milestones 1–7 exist. FastAPI serves Jinja
views plus JSON over PostgreSQL. The local Docker worker is CLI-only. Stored evidence,
reviews, assessments, scans and published reports have distinct lifetimes and reference IDs.
There was no JS package manager, SPA router, worker queue or user account system.

| Surface | Data and supported actions | Limits / presentation contract |
|---|---|---|
| Overview and history | Indexed snapshots, impact records, mapping decisions, verification attempts, scan and report publications; timestamp, type, ID, origin snapshot | Add read-only aggregate/list queries; distinguish no records from read failure |
| Repository and source | Group snapshots by repository ID; path, commit, index version, files, component kinds, ranges and exact source excerpts | ZIP upload over HTTP, explicit local Git commit via CLI; no remote clone, progress percentages, branch metadata or whole-file editor |
| Comparison | Create impact via POST, reopen immutable report via GET. Base/target component identities, changes, affected versions and witnesses. Read evidence at each origin | No implied test execution from impact. A baseline observation is not a target run. Unsupported branch/message fields omitted |
| Graph | Component inventory, actual file membership, reviewed directed edges with decision sequences, deterministic traces and revision changes | Import and route declarations are observations. No resolved call graph. A file membership edge cannot establish security impact |
| Requirements | Versioned invariant definitions, proposals and append-only decisions, mapped components, test candidates | Author and decision rationale are recorded; no AI provenance inferred, no free-form global comments |
| Verification | Snapshot history and run/check records, outcomes, environment and artifact digest, exact evidence, assessments | CLI execution. No schedulable web jobs, live progress, or invented logs |
| Investigation | Stored reports and comparisons; JSON export, review rationale; global search by indexed entity | No generic annotation or account API. Hide settings, notifications, workspace selector and profile |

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
