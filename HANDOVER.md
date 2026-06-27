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

**`v0.9.0`** — Epic 9 complete (REST API Layer). Tag `v0.9.0` applied. v0.9.0 Stabilization Complete.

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

---

## What Was Done In The Last Session (2026-06-27)

- **Epic 11 Wazuh Integration — Phase B1 Alert Retrieval & Phase B1.5 Live Validation and Refinement.**
  - Implemented `WazuhIndexerClient` query execution, index discovery, and pagination with `search_after`.
  - Created live validation suite `validate_b1_live.py` and resolved credential audit pathways.
  - Refined unit test `test_client_get_alert_indices_success` to accurately represent realistic OpenSearch index pattern filtering by removing `.kibana_1`.
  - Added safe, pagination-related debug logging in `search_alerts()` to log pagination transitions without exposing query bodies or credentials.
  - Verified 213/213 backend tests passing with no regressions.
- **Epic 11 Wazuh Integration — Phase B2 Alert Normalization.**
  - Created `WazuhAlertNormalizer` in `backend/app/integrations/wazuh/normalizer.py` to parse raw alerts into type-safe `EvidenceItem` Pydantic models.
  - Implemented strict validation checks for `id`/`_id`, `rule.id`, and `timestamp` (ISO 8601 formatting).
  - Resolved string-to-UUID translation using a deterministic `uuid.uuid5` namespace fallback to preserve provenance.
  - Preserved original rule IDs, raw alert IDs, and the full raw alert payload inside the `data` dictionary field.
  - Wrote a comprehensive unit test suite in `backend/app/tests/integrations/test_wazuh_normalizer.py` with 10 passing tests.
  - Verified 223/223 backend tests passing with no regressions.
- **Epic 11 Wazuh Integration — Phase C Stateful Polling & Checkpointing.**
  - Implemented `CheckpointStore` for POSIX-atomic search_after anchor serialization in JSON format.
  - Implemented `WazuhPoller` to execute exactly one poll cycle, normalize raw alerts, invoke caller-supplied ingestion hooks, and advance the checkpoint per page to guarantee at-least-once delivery semantics.
  - Implemented `PollScheduler` to control polling intervals, manage thread background daemon lifecycles, and handle exponential backoff and fatal authorization error conditions.
  - Extended centralized configuration with `WAZUH_ENABLED`, `WAZUH_POLL_INTERVAL`, and `WAZUH_CHECKPOINT_FILE`.
  - Created a robust test suite covering CheckpointStore, WazuhPoller, and PollScheduler, and verified all 279 backend tests pass.

---

## Exact Next Actions (Do These In Order)

### Priority 1 — Phase D Wazuh Ingestion Service Integration
- Integrate `PollScheduler` with backend application startup and shutdown lifecycle event hooks.
- Implement distributed locking (e.g. Redis or file-based lock) to ensure only one replica runs the background poller in containerized deployments.
- Expose administrative endpoints to retrieve last poll status, trigger manual polls, or reset checkpoints.

### Priority 2 — Remaining Post-Epic 10 Cleanup
- Update frontend client (`frontend/src/api/client.ts`) to use `VITE_API_KEY` with dev fallback.
- Untrack and purge `backend/pytest_output.txt` from history.
- Clean up datetime.utcnow() deprecation warnings in the test suite.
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

*Last updated: 2026-06-27*