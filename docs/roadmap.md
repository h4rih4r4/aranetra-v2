# Roadmap

This document lists all planned epics for aranetra-v2 with their current status. It must be updated whenever an epic status changes.

---

## Epic Status Key

| Symbol | Meaning |
|--------|---------|
| ✅ COMPLETE | All six lifecycle stages complete. Approved. Tag pending creation. |
| 🚧 IN PROGRESS | Implementation branch open (Stage 2). |
| 🕐 PENDING | Approved and queued; epic document exists; not yet started. |
| 📝 DESIGN REVIEW | Epic document exists; awaiting written approval. |
| 📄 NEEDS EPIC DOC | Epic document (`docs/epics/epic_XX_name.md`) not yet created. Blocked by Rule 0. |
| ⏸️ BLOCKED | Cannot start; depends on an unresolved item. |
| ❌ CANCELLED | Descoped. |

---

## Governance Note

From Epic 4 onwards, **every epic requires `docs/epics/epic_XX_name.md` committed to `main` before any design or implementation work may begin** (governance Rule 0). The lifecycle is:

```
Design → Implementation → Testing → Review → Documentation → Tag
```

---

## Epic List

### Epic 1 — Evidence-Centric Data Model
**Status:** ✅ COMPLETE  
**Version:** `v0.1.0`  
**Epic Document:** N/A (pre-governance-v2)  
**Summary:** Replaced the alert-centric raw-JSON model with a typed `Evidence` table. Introduced `AttackStory`, `StoryEvidence`, `StoryMitreMapping`, and `StoryReasoning` models. Delivered Alembic migration `001_initial`.

---

### Epic 2 — Evidence Extractor Framework
**Status:** ✅ COMPLETE  
**Version:** `v0.2.0`  
**Epic Document:** N/A (pre-governance-v2)  
**Summary:** Implemented `BaseExtractor` and four concrete extractors (`ProcessExtractor`, `NetworkExtractor`, `FileExtractor`, `RegistryExtractor`) plus the `EvidenceExtractorFactory` dispatcher. Documented in `docs/extractors.md`.

---

### Epic 3 — Correlation Engine
**Status:** ✅ COMPLETE  
**Version:** `v0.3.0`  
**Epic Document:** N/A (pre-governance-v2)  
**Summary:** Implemented `CorrelationEngine` with four correlators (`HostCorrelator`, `UserCorrelator`, `IOCCorrelator`, `AttackChainCorrelator`). Introduced `EvidenceCluster` Pydantic schema and JSON-configured attack chain rules. Documented in `docs/correlation.md`.

---

### Epic 4 — Timeline Engine
**Status:** ✅ COMPLETE  
**Version:** `v0.4.0`  
**Epic Document:** `docs/epics/epic_04_timeline_engine.md`  
**Summary:** Implemented `EvidencePersister` (resolves TD-03), `TimelineAssembler` (pure in-memory), and `TimelineEngine` orchestrator. Produces `InvestigationTimelineSchema` Pydantic objects for Epic 5. No new DB tables. 11 unit tests + 4 integration tests in `test_timeline.py`.

---

### Epic 5 — AI Narrative Engine
**Status:** ✅ COMPLETE  
**Version:** `v0.5.0`  
**Epic Document:** `docs/epics/epic_05_ai_narrative_engine.md`  
**Branch:** `epic/5-ai-narrative-engine`  
**Summary:** Consumes `InvestigationTimelineSchema` from the Timeline Engine and generates a persisted `AttackStory` with human-readable narrative, severity, confidence, `StoryEvidence` join rows, and `StoryReasoning` explainability rows. Resolves TD-06. No new DB tables. No migration. Stage 5 complete.

---

### Epic 6 — MITRE ATT&CK Mapping
**Status:** ✅ COMPLETE  
**Version:** `v0.6.0`  
**Epic Document:** `docs/epics/epic_06_mitre_mapping.md`  
**Summary:** Map `AttackStory` evidence to MITRE ATT&CK techniques. Populate `StoryMitreMapping` with `technique_id`, `confidence`, and `evidence_ids` provenance arrays.

---

### Epic 7 — Auth and DNS Extractor Coverage
**Status:** ✅ COMPLETE  
**Version:** `v0.7.0`  
**Epic Document:** `docs/epics/epic_07_auth_dns_extractors.md`  
**Summary:** Implemented `AuthExtractor` and `DnsExtractor` to resolve TD-01. Added routing rules to `EvidenceExtractorFactory`. Activated the `Auth->Process` chain rule.

---

### Epic 8 — EvidenceItem Schema Enforcement
**Status:** ✅ COMPLETE  
**Version:** `v0.8.0`  
**Epic Document:** `docs/epics/epic_08_evidence_item_schema.md`  
**Summary:** Introduced `EvidenceItem` Pydantic model with `extra='allow'` in `backend/app/schemas/correlation.py`. Updated `EvidenceCluster.evidence_items` to `List[EvidenceItem]`. `CorrelationEngine` converts extractor dicts to `EvidenceItem` at the gateway. All correlators (`HostCorrelator`, `UserCorrelator`, `IOCCorrelator`, `AttackChainCorrelator`) and `BaseCorrelator` updated to consume typed objects. `EvidencePersister` updated to read attributes and reconstruct `original_dict` via `model_dump(mode='python')`. Unknown extractor fields preserved through round-trip. Resolves TD-02. Accepts TD-15.

---

### Epic 9 — REST API Layer
**Status:** ✅ COMPLETE  
**Version:** `v0.9.0`  
**Epic Document:** `docs/epics/epic_09_rest_api.md`  
**Summary:** Exposed investigation pipeline via FastAPI REST API. Eight endpoints for alert ingestion, investigation retrieval, story/evidence/timeline/MITRE queries, and operational health checks. API key authentication. Dedicated timeline projection DTOs (TD-09). 21 unit tests. No engine contract changes.

---

### Epic 10 — Multi-Alert Investigation Correlation
**Status:** ✅ COMPLETE  
**Version:** `v1.0.0`  
**Epic Document:** `docs/epics/epic_10_multi_alert_correlation.md`  
**Summary:** Stateful multi-alert investigation correlation. Implemented candidate discovery, Hard Match (HM-01, HM-02, HM-03), and scoring model per ADR-012, allowing synchronous DB-backed appending of telemetry to active investigations.

---

### Epic 11 — Wazuh Integration
**Status:** ✅ COMPLETE  
**Version:** `v1.1.0`  
**Epic Document:** `docs/epics/epic_11_wazuh_integration.md`  
**Summary:** Integrated Wazuh Indexer with the Aranetra investigation pipeline. Implemented query execution with search_after pagination, WazuhAlertNormalizer parser mapping to EvidenceItem, file-backed CheckpointStore, single-cycle WazuhPoller, background PollScheduler, and FastAPI lifespan integration with public health status tracking. Fully tested with unit and E2E integration suites.

---

### Epic 12 — Platform Security & Operational Hardening
**Status:** ✅ COMPLETE  
**Version:** `v1.2.0`  
**Epic Document:** `docs/epics/epic_12_platform_security_operational_hardening.md`  
**Summary:** Transitioned Aranetra from a laboratory prototype to a production-hardened SOC platform. Implemented OAuth2/JWT token authentication, Role-Based Access Control (RBAC) with `system`, `analyst`, and `manager` roles, structured JSON audit logging, database-backed state transitions, security headers, global exception boundary handlers, rate limiting, and secure persistent configuration verification.

---

### Epic 13 — Project Cleanup and CI/CD Hardening
**Status:** 🚧 IN PROGRESS  
**Version:** TBD  
**Epic Document:** `docs/epics/epic_13_project_cleanup_and_cicd_hardening.md`  
**Summary:** Technical debt remediation and pipeline hardening. Eliminates deprecated datetime usage, resolves test fixture debt (TD-13), prevents hard failures in CI for database integration tests (TD-04), and introduces Ruff (linting) and Mypy (static typing) strict enforcement.  
**Completed phases:** Phase 1 (datetime migration, all `datetime.utcnow()` → `datetime.now(timezone.utc)`), Phase 2 (TD-13: shared `make_timeline_schema` fixture; `EvidenceCluster` removed from integration tests), Phase 3 (TD-04: `pytest.mark.integration` harness + environment-aware DB config with graceful skipping).  
**Remaining:** Phase 4 (Ruff + Mypy enforcement).