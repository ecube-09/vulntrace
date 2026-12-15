# Delivery gates

1. **Completed and tested: snapshot/index.** Versioned PostgreSQL schema, explicit local Git commits,
   static indexing, immutable records, idempotent reimport, two-commit acceptance test.
2. **Completed and tested: invariants and graph.** Versioned definitions, snapshot-bound reviewed
   dependencies, deterministic trace paths, API and local inspector.
3. **Completed and tested: change-impact engine.** Compare two commits; traverse base and target dependencies,
   including removed components and uncertain matches.
4. **Completed and tested: evidence engine.** Imported single-check Pytest reports, reviewed dependency
   capture, target-relative assessments, immutable evidence and historical readback.
5. **Completed and tested: verification engine.** Run reviewed baseline or impact-selected target
   checks in offline Docker containers, distinguish assertion failures from runner errors, and
   publish attempts with links to their impact report and evidence.
6. **Completed and tested: investigation.** Pinned Ruff observations, snapshot-source citations
   and read-only tools exercised through an actual MCP stdio client.
7. **Completed and functionally tested: integration and evaluation.** Bounded ZIP intake, an
   end-to-end ownership regression and unrelated control, published reports, graph and review
   UI. Browser and visual checks and the external Requests comparison are recorded in `TESTING.md`.

The subsequent React workspace capability matrix, milestone plan and handoff are in `UI_WORKSPACE.md`.
