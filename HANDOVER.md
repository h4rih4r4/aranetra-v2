# Aranetra — AI Handover Document

> **FOR ANY AI ON ANY PLATFORM:**
> Read this file first. Do not scan the codebase. Do not read other files unless this document
> explicitly tells you to. This file is the single source of truth for the current project state.
> Every session must end by updating this file.

---

## What Is This Project?

Aranetra is an AI-Augmented SOC (Security Operations Centre) Platform.
It processes raw Wazuh security alerts through a strict, sequential pipeline:

```
Raw Alert
  → EvidenceExtractorFactory   (backend/app/engine/investigation/extractor.py)
  → CorrelationEngine          (backend/app/engine/investigation/correlator.py)
  → TimelineEngine             (backend/app/engine/investigation/timeline/engine.py)
  → NarrativeEngine            (backend/app/engine/investigation/narrative/engine.py)
  → MitreMapper                (backend/app/engine/investigation/mitre/mapper.py)
  → Persisted AttackStory in PostgreSQL
```

**Do not bypass this pipeline. Do not refactor it without an ADR.**

---

## Current Version

**`v1.1.0`** — Epic 11 complete (Wazuh Integration). Tag `v1.1.0` applied.

---

## Epic Status (Source of truth: docs/roadmap.md)

| Epic | Title | Status |
|------|-------|--------|
| 1 | Evidence-Centric Data Model | ✅ COMPLETE |
| 2 | Evidence Extractor Framework | ✅ COMPLETE |
| 3 | Correlation Engine | ✅ COMPLETE |
| 4 | Timeline Engine | ✅ COMPLETE |
| 5 | AI Narrative Engine | ✅ COMPLETE |
| 6 | MITRE ATT&CK Mapping | ✅ COMPLETE |
| 7 | Auth and DNS Extractor Coverage | ✅ COMPLETE |
| 8 | EvidenceItem Schema Enforcement | ✅ COMPLETE |
| 9 | REST API Layer | ✅ COMPLETE |
| 10 | Multi-Alert Investigation Correlation | ✅ COMPLETE |
| 11 | Wazuh Integration | ✅ COMPLETE |

---

## What Was Done In The Last Session (2026-06-30)

**Epic 11 Phase D.2 — Runtime Integration & E2E Verification (Complete)**

All tasks for Epic 11 are completed and verified:

1. **FastAPI Lifespan Integration** — Integrated background `PollScheduler` into FastAPI lifespan, ensuring the background scheduler starts up only if `WAZUH_ENABLED` is true, and stops cleanly during application shutdown.
2. **Wazuh Health Monitoring Endpoint** — Exposed public, unauthenticated `/health/wazuh` endpoint displaying poll status (active/disabled), run count, error messages, and last execution details, matching spec.
3. **E2E Integration Test Stabilization** — Stabilized `test_wazuh_scheduler_lifecycle_and_health` by replacing finite mock side-effects with a robust cycling generator (`itertools.cycle`), preventing premature `StopIteration` test failures.
4. **Enhanced Poller Observability** — Upgraded polling loop exception handling inside `WazuhPoller.poll` from generic error logging to using `logger.exception()` to capture full tracebacks of unexpected errors.
5. **Documentation Reconciliation** — Updated all architectural documents including `roadmap.md`, `project_state.md`, and the epic document `docs/epics/epic_11_wazuh_integration.md`.

**Test results:** 288 tests passed. Zero failures.

---

## Exact Next Actions (Do These In Order)

### Priority 1 — Frontend API Key Alignment & Project Cleanup
- Update frontend client (`frontend/src/api/client.ts`) to use `VITE_API_KEY` with dev fallback.
- Untrack and purge `backend/pytest_output.txt` from history.
- Clean up `datetime.utcnow()` deprecation warnings in the test suite.
- Set up automated linting and static typing checks (ruff, mypy) in CI/CD.


## Architecture Rules (Non-Negotiable)

1. **Never bypass `EvidenceExtractorFactory`** for data ingestion.
2. **Never write to `story_mitre_mappings` from `StoryPersister`** — MITRE mapping is MitreMapper's job.
3. **No schema/migration changes** without an approved ADR in `docs/decisions.md`.
4. **No Epic 7+ implementation** without the epic document committed to main first (governance Rule 0).
5. **Decision priority:** Governance Rules > ADRs > Epic Docs > Existing Code > New Changes.
6. Epics 1–5 are **feature-frozen**. Only bug fixes, security fixes, and test repairs allowed.

---

## Key Files Reference

| What you need | Where it is |
|--------------|-------------|
| All architecture decisions (ADRs) | `docs/decisions.md` |
| Current project status | `docs/project_state.md` |
| Epic list and status | `docs/roadmap.md` |
| Governance rules | `docs/governance_rules.md` |
| Epic 10 spec | `docs/epics/epic_10_multi_alert_correlation.md` |
| Open technical debt | `docs/project_state.md` → "Open Technical Debt" table |
| Knowledge graph (codebase map) | `graphify-out/GRAPH_REPORT.md` (broad) or `graphify query "<question>"` (focused) |
| Test suite | `backend/app/tests/` |

---

## Open Technical Debt (Abridged)

| ID | Severity | Summary |
|----|----------|---------|
| TD-02 | MEDIUM | **RESOLVED v0.8.0** — `EvidenceItem` Pydantic model introduced |
| TD-04 | LOW | Integration tests require live PostgreSQL; fail with Connection Refused in CI |
| TD-11 | LOW | `story_mitre_mappings.evidence_ids` has no DB-level FK enforcement |
| TD-12 | LOW | Static MITRE rules under-cover the ATT&CK matrix |
| TD-13 | LOW | Narrative/MITRE tests directly instantiate `EvidenceCluster` instead of `InvestigationTimelineSchema` fixtures |
| TD-14 | MEDIUM | RegistryExtractor schema drift. Maps fields to target_object/image instead of standard file_path/process_name. |
| TD-15 | LOW | `EvidenceItem` and `Evidence` ORM share the same column surface but are maintained separately (accepted trade-off, ADR-009). |

Full table: `docs/project_state.md` → "Open Technical Debt"

---

## How To Use Graphify (Codebase Navigation)

The knowledge graph is pre-built. Do not re-scan files to understand the codebase.

```bash
# Ask a question about the architecture
graphify query "how does EvidenceType flow through the pipeline"

# Find relationships between two components
graphify path "EvidenceCluster" "InvestigationTimelineSchema"

# Inspect a specific component
graphify explain "MitreMapper"

# After making code changes, update the graph
graphify update .
```

---

## Testing

```bash
cd backend
python -m pytest app/tests/          # all tests (unit only, no DB needed)
python -m pytest -m integration      # integration tests (requires PostgreSQL)
```

Always use `python -m pytest`, never bare `pytest`.

---

## End-of-Session Protocol (MANDATORY)

At the end of every session, update the following sections of this file:

1. **"What Was Done In The Last Session"** — replace with what you did today.
2. **"Exact Next Actions"** — update to reflect what remains.
3. **"Open Technical Debt"** — add any new TD items discovered.
4. **"Current Version"** — update if a version tag was applied.

Then ensure the relevant docs (`roadmap.md`, `project_state.md`, `decisions.md`) are also updated.

---

*Last updated: 2026-06-30*