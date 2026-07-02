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

**`v1.2.0`** — Epic 12 complete (Platform Security & Operational Hardening). Tag `v1.2.0` applied. Epic 13 design in review.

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
| 12 | Platform Security & Operational Hardening | ✅ COMPLETE |
| 13 | Project Cleanup and CI/CD Hardening | 🚧 IN PROGRESS |

---

## What Was Done In The Last Session

**Epic 13 — Phase 2 & 3: Project Cleanup and CI/CD Hardening**

1. **Phase 1 Complete (Datetime Cleanup)** — Migrated all occurrences of `datetime.utcnow()` to timezone-aware `datetime.now(timezone.utc)`.
2. **Phase 2 Complete (TD-13 Resolved)** — Centralized timeline schema generation into `make_timeline_schema` fixture in `conftest.py`, eliminating direct `EvidenceCluster` construction.
3. **Phase 3 Complete (TD-04 Resolved)** — Implemented an environment-aware integration test harness:
   - Configured all database-dependent integration tests to fetch connection details from `TEST_DATABASE_URL` environment variable.
   - Centralized database session setup into a shared `db_session` fixture in `conftest.py`.
   - Setup graceful `pytest.skip()` behavior when `TEST_DATABASE_URL` is absent, preventing test suite failures.
   - Added module-wide `pytestmark = pytest.mark.integration` to `test_models.py` to correctly tag model integration tests.
   - Registered the `integration` marker in `backend/pytest.ini` to eliminate `PytestUnknownMarkWarning`.

---

## Exact Next Actions (Do These In Order)

### Priority 1 — Epic 13 Phase 4: Static Analysis Enforcement
- Create `backend/pyproject.toml` with Ruff and Mypy strict configuration.
- Run `ruff check app --select E,F,I,UP,B,S` and fix lint violations.
- Run `ruff format app` to format the codebase.
- Run `mypy app --strict` and resolve type annotation gaps on pipeline boundaries (`EvidenceItem`, `EvidenceCluster`, `InvestigationTimelineSchema`).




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
| TD-04 | LOW | **RESOLVED v1.3.0** — Integration tests gracefully skip if TEST_DATABASE_URL is not set |
| TD-11 | LOW | `story_mitre_mappings.evidence_ids` has no DB-level FK enforcement |
| TD-12 | LOW | Static MITRE rules under-cover the ATT&CK matrix |
| TD-13 | LOW | **RESOLVED v1.3.0** — Shared timeline schema fixture in conftest.py used across tests |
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