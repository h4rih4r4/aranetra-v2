## MANDATORY FIRST STEP

**Before doing anything else, read `HANDOVER.md` in the repository root.**
It contains the current project state, the exact next actions, and all context
needed to continue work without scanning the codebase. Do not read other files
until HANDOVER.md directs you to specific ones.

At the end of every session, update HANDOVER.md with what was done and what comes next.

---

## graphify

This project has a knowledge graph at graphify-out/ with god nodes, community structure, and cross-file relationships.

Rules:
- For codebase questions, first run `graphify query "<question>"` when graphify-out/graph.json exists. Use `graphify path "<A>" "<B>"` for relationships and `graphify explain "<concept>"` for focused concepts. These return a scoped subgraph, usually much smaller than GRAPH_REPORT.md or raw grep output.
- If graphify-out/wiki/index.md exists, use it for broad navigation instead of raw source browsing.
- Read graphify-out/GRAPH_REPORT.md only for broad architecture review or when query/path/explain do not surface enough context.
- After modifying code, run `graphify update .` to keep the graph current (AST-only, no API cost).
