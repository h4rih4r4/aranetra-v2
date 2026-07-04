# Project State

This document is the single source of truth for the current state of the aranetra-v2 repository. It must be updated on every epic completion.

---

## Current Version

`v1.3.0` — Epic 13 complete (Project Cleanup and CI/CD Hardening). Ruff and MyPy enforcement active.
**Stabilization Complete:** Tag `v1.3.0` target applied.
**Validation:** 296 tests passed, 0 failures.

---


## Governance Version

**v2** — Documentation-First Rule (Rule 0) and Epic Lifecycle (Rule 1) added 2026-06-11. All future epics require `docs/epics/epic_XX_name.md` before any design or implementation work.

---

## Completed Epics

### Epic 1 — Evidence-Centric Data Model
**Status:** COMPLETE  
**Version:** `v0.1.0`  
**Epic Document:** Not required (pre-governance-v2)  
**Migration:** `001_initial` (`backend/alembic/versions/001_initial_schema.py`)

Delivered:
- `Evidence` SQLAlchemy model with `source_alert_id` FK, typed enum, standardised searchable columns (`host_id`, `user_id`, `process_name`, `ip_address`, `file_path`, `hash`), and a JSONB `data` spillover field.
- `AttackStory`, `StoryEvidence`, `StoryMitreMapping`, `StoryReasoning` models.
- Stub models for `Alert` and `Incident` to maintain referential integrity without importing the legacy stack.
- Alembic migration `001_initial` covering all tables, ENUMs, indexes, and FK constraints.
- Unit tests: `test_models.py`.

### Epic 2 — Evidence Extractor Framework
**Status:** COMPLETE  
**Version:** `v0.2.0`  
**Epic Document:** Not required (pre-governance-v2)

Delivered:
- `BaseExtractor` abstract class enforcing a standard extraction contract.
- `ProcessExtractor` — Sysmon EventID 1 / Auditd execve.
- `NetworkExtractor` — Sysmon EventID 3 / Suricata / Zeek.
- `FileExtractor` — FIM Syscheck / Sysmon EventID 11.
- `RegistryExtractor` — Sysmon EventIDs 12, 13, 14.
- `EvidenceExtractorFactory` central dispatcher with rule-ID routing.
- Unit tests: `test_extractor.py` (happy path, edge cases, SQLAlchemy model compatibility).
- Documentation: `docs/extractors.md`.

### Epic 3 — Correlation Engine
**Status:** COMPLETE  
**Version:** `v0.3.0`  
**Epic Document:** Not required (pre-governance-v2)

Delivered:
- `EvidenceCluster` Pydantic schema (`backend/app/schemas/correlation.py`).
- `BaseCorrelator` abstract class.
- `HostCorrelator` — groups evidence by `host_id` within a configurable time window (default 10 min).
- `UserCorrelator` — groups evidence by `user_id` across hosts.
- `IOCCorrelator` — groups evidence by `ip_address` and `hash`.
- `AttackChainCorrelator` — detects ordered evidence-type sequences using `chain_rules.json`.
- `CorrelationEngine` central runner.
- `chain_rules.json` with four rules: `Process->Network`, `File->Process`, `Registry->Process`, `Auth->Process`.
- Unit tests: `test_correlation.py`.
- Documentation: `docs/correlation.md`.

### Epic 4 — Timeline Engine
**Status:** COMPLETE  
**Version:** `v0.4.0`  
**Epic Document:** `docs/epics/epic_04_timeline_engine.md`

Delivered:
- `InvestigationTimelineSchema` and `TimelineEntrySchema` Pydantic schemas (`backend/app/schemas/timeline.py`). The in-memory contract for Epic 5.
- `PersistedEvidence` named tuple — pairs an evidence dict with its DB-assigned PK and cluster provenance.
- `EvidencePersister` — bulk-inserts evidence dicts into the `evidence` table, calls `session.flush()`, returns PKs. Resolves TD-03.
- `TimelineAssembler` — pure in-memory. Merges, de-duplicates, sorts chronologically, assigns `sequence_order`, annotates with `cluster_ids`.
- `TimelineEngine` — orchestrator with injected dependencies. Enforces two-phase pipeline and session boundary contract (ADR-006).
- Unit tests: `test_timeline.py` (11 unit tests, 4 integration tests).
- No new DB tables. No migration. Writes only to the existing `evidence` table.

### Epic 5 — AI Narrative Engine
**Status:** COMPLETE  
**Version:** `v0.5.0`  
**Epic Document:** `docs/epics/epic_05_ai_narrative_engine.md`

Delivered:
- `NarrativeEngine` orchestrator enforcing the three-phase pipeline (generate → validate → persist).
- `RuleBasedAIClient` for deterministic generation of `NarrativeResult` with multi-evidence claims.
- `NarrativeValidator` for strict pre-persistence contract enforcement (bounds, non-empty, timeline provenance).
- `StoryPersister` for atomic single-session persistence of `AttackStory`, `StoryEvidence`, and `StoryReasoning` (ADR-007).
- `NarrativeResult` and `ClaimResult` internal Pydantic schemas.
- Unit and integration tests: `test_narrative.py` (21 unit tests, 8 integration tests).
- Resolves TD-06 (in-memory timeline now durably anchored). No new DB tables or migrations.

---

### Epic 6 — MITRE ATT&CK Mapping
**Status:** COMPLETE  
**Version:** `v0.6.0`  
**Epic Document:** `docs/epics/epic_06_mitre_mapping.md`

Delivered:
- `MitreMapper` orchestration component for applying static rules.
- `MITRE_RULES` static registry with support for `$contains` and `$suffix` JSONB operators.
- Persists `StoryMitreMapping` rows linked to `AttackStory`.
- Unit tests and integration tests implemented (with environmental test debt recorded).

---

### Epic 7 — Auth and DNS Extractor Coverage
**Status:** COMPLETE  
**Version:** `v0.7.0`  
**Epic Document:** `docs/epics/epic_07_auth_dns_extractors.md`

Delivered:
- `AuthExtractor` and `DnsExtractor` parsing logic.
- `EvidenceExtractorFactory` routing rules for Auth/DNS Wazuh alerts.
- Updated `RuleBasedAIClient` to generate narratives for Auth/DNS.
- Added T1078, T1110, and T1071.004 static MITRE rules.
- Resolved TD-01.

---

### Epic 8 — EvidenceItem Schema Enforcement
**Status:** COMPLETE  
**Version:** `v0.8.0`  
**Epic Document:** `docs/epics/epic_08_evidence_item_schema.md`

Delivered:
- `EvidenceItem` Pydantic model in `backend/app/schemas/correlation.py` with `extra='allow'` to preserve unknown extractor fields.
- `EvidenceCluster.evidence_items` typed as `List[EvidenceItem]`.
- `CorrelationEngine.run()` converts extractor dicts to `EvidenceItem` at the gateway (single conversion point).
- `BaseCorrelator.correlate()` signature updated to `List[EvidenceItem]`.
- All correlators (`HostCorrelator`, `UserCorrelator`, `IOCCorrelator`, `AttackChainCorrelator`) updated to use typed attribute access.
- `EvidencePersister` updated: reads `EvidenceItem` attributes, reconstructs `original_dict` via `model_dump(mode='python')` preserving the `PersistedEvidence` contract.
- Test suite migrated: correlation, timeline, narrative, MITRE, and E2E fixtures updated.
- `test_unknown_extractor_fields_survive_round_trip` added to verify `extra='allow'` contract.
- Resolves TD-02. Introduces TD-15 (accepted schema synchronization burden).

---

### Epic 9 — REST API Layer
**Status:** COMPLETE  
**Version:** `v0.9.0`  
**Epic Document:** `docs/epics/epic_09_rest_api.md`

Delivered:
- FastAPI application with router-based endpoint structure.
- `POST /investigations` — raw alert ingestion, full pipeline execution (extract → correlate → timeline → narrative → MITRE), returns persisted `AttackStory`.
- `GET /investigations/{id}` — investigation summary retrieval.
- `GET /investigations/{id}/story` — story with eager-loaded `StoryReasoning` entries.
- `GET /investigations/{id}/story/mitre` — MITRE ATT&CK mappings for a story.
- `GET /investigations/{id}/evidence` — ordered evidence list via `StoryEvidence` join.
- `GET /investigations/{id}/timeline` — derived timeline projection from persisted `Evidence` and `StoryEvidence` tables, ordered by `sequence_order`. Uses dedicated `TimelineEntryReadResponse` and `InvestigationTimelineReadResponse` DTOs that omit ephemeral `cluster_ids` (TD-09).
- `GET /health` and `GET /ready` operational endpoints.
- API key authentication via `X-API-Key` header on all non-health endpoints.
- Service-layer orchestration without engine contract changes.
- 21 unit/mock tests covering all endpoints (success, unauthorized, not found, ordering).
- No new DB tables. No migrations. No schema changes outside API DTOs.

---

### Epic 10 — Multi-Alert Investigation Correlation
**Status:** COMPLETE  
**Version:** `v1.0.0`  
**Epic Document:** `docs/epics/epic_10_multi_alert_correlation.md`

Delivered:
- Ownership Engine with Candidate Discovery, Hard Match (HM-01, HM-02, HM-03), and Scoring logic per ADR-012.
- Synchronous DB-Backed Correlation workflow implemented in `investigation_service.py` to append telemetry to active/investigating investigations.
- `InvestigationOwnershipAssignment` audit logs generated during ingestion.
- Re-run orchestration (TimelineEngine, NarrativeEngine, MitreMapper) on append.
- 194/194 tests passing, covering unit/mock and database integration scenarios.

---

### Epic 11 — Wazuh Integration
**Status:** COMPLETE  
**Version:** `v1.1.0`  
**Epic Document:** `docs/epics/epic_11_wazuh_integration.md`

Delivered:
- Wazuh Indexer OpenSearch client mapping and discovery queries.
- search_after pagination for high-volume telemetry indexing.
- `WazuhAlertNormalizer` converting raw alerts to type-safe `EvidenceItem` schemas.
- Atomic, file-backed `CheckpointStore` with transactional lock protection.
- Main background loop orchestrator `PollScheduler` with thread safety and backoff logic.
- Background scheduler integration into FastAPI lifespan lifecycle.
- Public `/health/wazuh` health-check endpoint tracking poller execution stats.
- Stabilized E2E integration test suite simulating live ingestion, callbacks, and checkpointing.

---

### Epic 12 — Platform Security & Operational Hardening
**Status:** COMPLETE  
**Version:** `v1.2.0`  
**Epic Document:** `docs/epics/epic_12_platform_security_operational_hardening.md`

Delivered:
- Role-Based Access Control (RBAC) via FastAPI dependencies, replacing static `X-API-Key`.
- Password hashing (Argon2id) and stateless JWT authentication with dual token rotation.
- Centralised error handling via RFC 7807 problem details boundary middleware.
- Hardened security headers (HSTS, CSP, X-Frame-Options) via middleware.
- In-memory token-bucket rate limiting applied to authentication and ingestion endpoints.
- Strict production configuration validation to prevent insecure deployment.
- Extended investigation router to include state transition endpoints for analyst triage.

---

### Epic 13 — Project Cleanup and CI/CD Hardening
**Status:** COMPLETE  
**Version:** `v1.3.0`  
**Epic Document:** `docs/epics/epic_13_project_cleanup_and_cicd_hardening.md`

Delivered:
- Phase 1: Migrated all deprecated `datetime.utcnow()` usages to timezone-aware `datetime.now(timezone.utc)`.
- Phase 2: Resolved test fixture debt (TD-13) by creating a centralized timeline schema fixture.
- Phase 3: Resolved test portability issues (TD-04) by supporting `TEST_DATABASE_URL` with graceful skip behavior in the absence of a live DB.
- Phase 4: Enforced static analysis by integrating Ruff (linting and formatting) and MyPy (strict type checking) with configurations in `pyproject.toml`. Resolved all tool-surfaced type checking and linting violations.

---

## Active Work

None. Epic 13 is complete.

---

## Open Technical Debt (Abridged)

| ID | Severity | Description | Location |
|----|----------|-------------|----------|
| TD-01 | HIGH | **RESOLVED** in v0.7.0. `EvidenceType.auth` and `EvidenceType.dns` now have dedicated extractors. | `extractors/`, `chain_rules.json` |
| TD-02 | MEDIUM | **RESOLVED** in v0.8.0. `EvidenceItem` Pydantic model introduced. `EvidenceCluster.evidence_items` is now `List[EvidenceItem]`. | `schemas/correlation.py` |
| TD-04 | LOW | **RESOLVED** in Epic 13 Phase 3. Integration tests configured to read database connection from `TEST_DATABASE_URL` and gracefully skip when not defined. | `tests/*.py` |
| TD-05 | LOW | `AttackChainCorrelator` only evaluates 2-stage rules. The `stages` array in `chain_rules.json` supports arbitrary length but chains of 3+ stages are silently ignored. | `correlation/chain.py` |
| TD-07 | LOW | `RuleBasedAIClient` produces lower-quality narratives than an LLM. | `narrative/client.py` |
| TD-08 | LOW | `StoryReasoning.supporting_evidence_ids` has no DB-level FK enforcement. | `narrative/validator.py` |
| TD-09 | LOW | `cluster_ids` not persisted; correlation dimension context lost after session ends. | `narrative/client.py` |
| TD-11 | LOW | `story_mitre_mappings.evidence_ids` has no DB-level FK enforcement. | `mitre/mapper.py` |
| TD-12 | LOW | Static MITRE rules under-cover the ATT&CK matrix. | `mitre/rules.py` |
| TD-13 | LOW | **RESOLVED** in Epic 13 Phase 2. Shared `make_timeline_schema` fixture introduced in `conftest.py`; direct `EvidenceCluster` construction removed from `test_narrative.py` and `test_mitre_mapping.py`. | `tests/conftest.py` |
| TD-14 | MEDIUM | RegistryExtractor schema drift. RegistryExtractor maps fields to target_object and image instead of standard Epic 1 columns file_path and process_name. This causes downstream TimelineEntrySchema fields to remain null and Narrative Engine fallback strings to appear. | extractors/registry.py, narrative/client.py |
| TD-15 | LOW | `EvidenceItem` (Pydantic) and `Evidence` (SQLAlchemy) share the same column surface but are maintained separately. Any new column added to the ORM model must be manually mirrored on `EvidenceItem`. Accepted as permanent design trade-off per ADR-009. | `schemas/correlation.py`, `models/evidence.py` |
| TD-16 | MEDIUM | **RESOLVED** in v1.2.0. Centralized backend config and validation implemented. | `backend/app/config.py` |
| TD-17 | LOW | Mypy type checking errors suppressed for legacy modules (models, API, and core engines) via overrides in pyproject.toml. | `backend/pyproject.toml` |


---

## Audit Findings

The following findings were recorded during the Epic 3 provenance audit (2026-06-11):

| Finding | Result | Notes |
|---------|--------|-------|
| `source_alert_id` present in `Evidence` model | PASS | Non-nullable FK to `alerts.id`. |
| Extractor populates `source_alert_id` | PASS | Set in `BaseExtractor.extract()`, never overridden. |
| `source_alert_id` survives into evidence dicts | PASS | Dict passed by reference; no filtering applied. |
| `source_alert_id` survives into `EvidenceCluster.evidence_items` | PASS | All correlators receive typed `EvidenceItem` objects; `source_alert_id` is a required field (Epic 8). |
| `AttackChainCorrelator` enum/string comparison | PASS | `EvidenceType(str, Enum)` constructor call on the RHS correctly resolves JSON strings to enum members. |
| `auth`/`dns` extractor coverage | ~~FAIL~~ **RESOLVED** | TD-01 resolved in Epic 7. `AuthExtractor` and `DnsExtractor` implemented. |
| Inner dict schema enforcement | ~~WARNING~~ **RESOLVED** | TD-02 resolved in Epic 8 by `EvidenceItem` Pydantic model. |
| Pre-persistence `id` availability | ~~WARNING~~ **RESOLVED** | TD-03 resolved in Epic 4 by `EvidencePersister`. |

**Overall provenance chain verdict (updated after Epic 8): PASS** — TD-01, TD-02, TD-03 all resolved. Remaining open technical debt tracked above.

---

## Next Milestone

`v1.4.0` — To be determined.