# Engineering decisions

- **Build the evidence path in independently testable stages.** First publish immutable
  source snapshots. An earlier academic synopsis emphasises scanner output; the approved
  continuous assurance specification governs the product.
- **Local Git plumbing over checkout or GitPython for M1.** Read named objects directly,
  independent of dirty worktrees, hooks or checkout filters. No remote repository input.
  The repository adapter is the boundary for future intake formats.
- **PostgreSQL is the reference database.** Verify migrations and transactions on the real
  engine rather than relying on SQLite compatibility. Use SQLAlchemy Core and explicit,
  versioned Alembic DDL. Defer graph tables until traversal behavior can be tested.
- **Keep small source blobs inside PostgreSQL initially.** This adjusts the proposed
  separate artifact directory: source bytes and index metadata commit together, without
  orphan cleanup or a second backup procedure. Intake is bounded. Revisit external storage
  for large verification logs and artifacts.
- **CLI first.** Direct JSON readback provides a testable contract before API/UI work.
  Store decorator-local paths, not guessed effective URLs, and expose parse uncertainty.
- **M2: reuse indexed occurrences as graph nodes.** Add an occurrence handle, not a second
  copy of each symbol or a synthetic middleware node. Requirements have repository-level IDs;
  links always target explicit revisions. PostgreSQL composite FKs reject mixed scopes.
- **Propose separately from review.** There is no write path that confirms a new proposal
  implicitly. Keep decisions append-only; optimistic sequence checks plus row locks prevent
  a stale reviewer from silently overwriting a newer decision.
- **Backend breadth-first search over confirmed PostgreSQL edges.** This replaces the initial
  suggestion of a recursive SQL traversal: a visited set gives cycle safety and one
  reproducible shortest witness without enumerating all paths. Scope is one operator-sized
  snapshot. Revisit database-side traversal if measured graph size warrants it.
- **Local API and HTML inspector now; richer UI later.** An HTML view and JSON API meet
  M2 inspection needs without another build pipeline. Following the revised roadmap,
  compare dependency graphs in M3 before introducing evidence storage and isolated execution.
- **M3: compare immutable source ASTs, traverse reviewed edges independently on both sides.**
  Line offsets track locations, not identity. Decline heuristic rename matches and never
  copy reviews automatically. Read ancillary inputs from the exact Git tree, not current
  files; this supports old snapshots without rewriting them.
- **M4: accept external Pytest artifacts, not hand-entered pass/fail flags.** Single-case
  ingestion keeps outcome attribution checkable before the isolated runner exists. Store
  evidence, dependency manifests and assessments atomically in PostgreSQL. Preserve every
  old decision: validity is a relation to a target/environment, not a mutable evidence flag.
- **Scoped reuse.** A unique matching dependency may support an unchanged *captured* contract
  without claiming the target graph itself was reviewed. Expose whether each supporting run
  belongs to the target. Uncertainty, changed review history and environment mismatch prevent reuse.
- **M5: keep Docker access at the operator CLI.** Send committed blobs over stdin to one
  fresh container per selected node. This avoids giving the API Docker access or binding a
  worktree, host environment or the database into a test process.
- **Publish attempts separately from observations.** A missing report, timeout or changed
  review deserves an inspectable run record, but cannot be converted into an assertion
  result. Reuse the M4 evidence path for actual single-check JUnit artifacts.
- **M6: separate automated observations from assurance.** Pin a small Ruff rule profile.
  Give model clients a local read-only MCP interface and resolvable citations, without a
  provider dependency or an action that can change a review, evidence or assessment.
- **M7: normalize archives once.** Use real synthetic Git objects, explicitly labeled in
  provenance, to reuse the existing source, comparison and sandbox contracts. Publish immutable
  JSON reports from saved assessments; the browser renders those records, not a live recomputation.
