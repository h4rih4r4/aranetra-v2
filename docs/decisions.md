# Architecture Decisions

This document records every significant architecture decision made in the aranetra-v2 project. Entries are append-only. Reversals are recorded as new entries that reference the original.

---

## ADR-001 — Evidence-Centric Architecture

**Date:** Epic 1  
**Status:** ACCEPTED

### Context
The legacy system stored raw Wazuh alert JSON in a single `alerts.raw_data` JSONB column. Downstream consumers (correlation, AI narrative, MITRE mapping) had to re-parse the same unstructured blob repeatedly, with no type safety and no shared field contract.

### Decision
Transition the core investigation workflow from alert-centric to evidence-centric. Raw alerts are decomposed into typed `Evidence` rows at ingest time. All downstream engines operate exclusively on `Evidence` objects, never on raw alert JSON.

### Consequences
- **Positive:** Standardised, queryable fields (`host_id`, `user_id`, `ip_address`, `hash`, etc.) enable efficient correlation without JSON parsing at query time.
- **Positive:** `source_alert_id` FK preserves full provenance back to the originating alert.
- **Positive:** The `data` JSONB spillover field retains evidence-specific detail without polluting the standard schema.
- **Negative:** Two `EvidenceType` values (`auth`, `dns`) are declared but not yet implemented (TD-01). Alerts of those types are silently dropped until extractors are written.
- **Negative:** The `Evidence.id` PK is only assigned at DB insert time, making pre-persistence cross-referencing impossible (TD-03).

### Alternatives Rejected
- **Keep alert-centric model:** Rejected because it forces every consumer to re-implement alert parsing and makes cross-alert correlation expensive.
- **Flat denormalised table per evidence type:** Rejected because it would require schema migrations for every new Wazuh rule variant.

---

## ADR-002 — JSON-Configured Attack Chain Rules

**Date:** Epic 3  
**Status:** ACCEPTED

### Context
The `AttackChainCorrelator` needs to detect ordered sequences of evidence types that indicate a multi-stage attack (e.g., process execution followed by a network connection). Hard-coding these sequences in Python would require a code change and redeployment for every new detection rule.

### Decision
Define attack chain rules in an external JSON file (`chain_rules.json`). Each rule specifies a `name` and an ordered `stages` array of `EvidenceType` string values. The correlator loads this file at startup and evaluates all rules against each per-host evidence window.

### Consequences
- **Positive:** New detection rules can be added or modified without touching Python source code.
- **Positive:** Rules are human-readable and can be reviewed independently of the engine logic.
- **Positive:** The `AttackChainCorrelator` accepts a `rules_path` override, enabling isolated unit testing with custom rule sets.
- **Negative:** The current implementation only evaluates 2-stage rules. The `stages` array supports arbitrary length but chains of 3+ stages are silently ignored (TD-05).
- **Negative:** There is no schema validation on `chain_rules.json`. A malformed file will raise an unhandled exception at startup.

### Alternatives Rejected
- **Hard-coded rule list in Python:** Rejected because it couples detection logic to deployment cycles.
- **Database-stored rules:** Rejected as over-engineering for the current scale; revisit if rule volume grows significantly.

---

## ADR-003 — Correlation Engine Design

**Date:** Epic 3  
**Status:** ACCEPTED

### Context
Raw `Evidence` objects need to be grouped into meaningful clusters before the AI narrative engine can reason about them. Multiple independent grouping strategies are required simultaneously (by host, by user, by IOC, by attack chain).

### Decision
Implement a `CorrelationEngine` that owns a list of `BaseCorrelator` instances and runs all of them against the same flat evidence list in sequence. Each correlator returns a list of `EvidenceCluster` objects. The engine aggregates all clusters and returns them together.

Four correlators are implemented:
- `HostCorrelator` — groups by `host_id` within a sliding time window.
- `UserCorrelator` — groups by `user_id` across hosts.
- `IOCCorrelator` — groups by `ip_address` and `hash`.
- `AttackChainCorrelator` — detects ordered type sequences per host.

`EvidenceCluster` is a Pydantic model with a `cluster_id` (UUID), `correlation_type` (enum), `correlation_key` (string), and `evidence_items` (list of raw evidence dicts).

### Consequences
- **Positive:** Adding a new correlation strategy requires only implementing `BaseCorrelator` and registering it in `CorrelationEngine.__init__`. No other code changes needed.
- **Positive:** All correlators are independently testable.
- **Positive:** The same evidence item can appear in multiple clusters (e.g., a process event can be in both a host cluster and an attack chain cluster), which is the correct behaviour for multi-dimensional correlation.
- **Negative:** `evidence_items` is `List[Dict[str, Any]]` with no inner schema enforcement (TD-02).
- **Negative:** The engine runs all correlators unconditionally. For very large evidence sets, this may be inefficient; a filtering or prioritisation layer may be needed in future.

### Alternatives Rejected
- **Single monolithic correlator:** Rejected because it cannot be extended without modifying existing logic.
- **Graph-based correlation:** Considered for future epics; deferred as premature for the current scale.

---

## ADR-004 — Provenance Preservation Requirement

**Date:** Epic 3 (formalised during provenance audit, 2026-06-11)  
**Status:** ACCEPTED

### Context
The audit confirmed that `source_alert_id` is correctly preserved from the `Evidence` model through the extractor dicts and into `EvidenceCluster.evidence_items`. However, the audit also identified that this preservation is enforced only by convention, not by a typed contract.

### Decision
Establish `source_alert_id` preservation as a hard architectural requirement:

1. Every `Evidence` row **must** carry a non-nullable `source_alert_id` FK. This is enforced at the DB level.
2. Every extractor **must** include `source_alert_id` in the returned dict. `BaseExtractor.extract()` guarantees this; concrete extractors must not override `extract()`.
3. No correlator or downstream engine may strip or rename `source_alert_id` from evidence dicts.
4. Any future `EvidenceItem` schema (resolving TD-02) must include `source_alert_id` as a required field.

### Consequences
- **Positive:** Full audit trail from any `EvidenceCluster` item back to the originating raw alert is guaranteed.
- **Positive:** MITRE mapping and AI reasoning provenance arrays (`evidence_ids`, `supporting_evidence_ids`) can be traced back to source alerts.
- **Negative:** Until TD-02 is resolved, the requirement is enforced by code review and this document rather than by the type system.

### Alternatives Rejected
- **Omit `source_alert_id` from in-memory dicts:** Rejected because it breaks the audit trail between correlation and persistence.
- **Store provenance only at the DB layer:** Rejected because downstream engines need the ID before persistence (see TD-03, which is a known gap to be resolved in Epic 4).

---

## ADR-006 — Timeline Engine: In-Memory Output and Evidence Persistence Boundary

**Date:** 2026-06-11 (Epic 4 design review)  
**Status:** ACCEPTED

### Context

The initial Epic 4 design proposed creating `InvestigationTimeline` and `TimelineEntry` SQLAlchemy models, a new Alembic migration (`002_timeline_schema`), and persisting timeline objects to the database. During design review, this was challenged: the reviewer asked why DB persistence was required for the timeline itself, and what requirement could not be satisfied without it.

Analysis showed that the only hard DB write requirement in Epic 4 is **evidence persistence** — inserting evidence dicts into the `evidence` table so that downstream components can reference `evidence.id` PKs. This is the resolution of TD-03. Timeline persistence (storing `InvestigationTimeline` rows) is a separate concern that belongs to Epic 5 (AI Narrative Engine), which will decide how timelines are consumed and whether they need to be stored.

### Decision

1. The Timeline Engine produces an **in-memory `InvestigationTimelineSchema` Pydantic object** as its output. It does not persist timeline or timeline-entry rows to the database.
2. `EvidencePersister` persists evidence dicts to the existing `evidence` table (from `001_initial_schema.py`) and returns the assigned PKs. This is the only DB write in Epic 4.
3. No new SQLAlchemy models and no new Alembic migration are created in Epic 4.
4. Epic 5 is responsible for deciding how to consume `InvestigationTimelineSchema` and whether to persist it.
5. The alternative of assigning `Evidence.id` client-side in `BaseExtractor` (before any DB write) is explicitly deferred. It would resolve TD-03 without a `session.flush()`, but requires changes to `BaseExtractor`, all four concrete extractors, `EvidenceExtractorFactory`, `EvidenceCluster`, and all existing extractor and correlation tests. This is recorded here as a future option for a dedicated refactor epic.

### Consequences
- **Positive:** Epic 4 scope is reduced. No new DB tables, no migration, no ORM relationships to maintain.
- **Positive:** `TimelineAssembler` is a pure in-memory function, fully unit-testable without a DB fixture.
- **Positive:** Epic 5 retains full freedom to design its own persistence strategy for timelines.
- **Positive:** No changes to `BaseExtractor`, extractors, `EvidenceCluster`, `CorrelationEngine`, or any existing tests.
- **Negative:** `InvestigationTimelineSchema` objects are ephemeral. If the calling process crashes after evidence is persisted but before Epic 5 consumes the timeline, the timeline is lost (though the evidence rows remain). This is acceptable at the current stage.
- **Negative:** TD-06 is introduced: the in-memory timeline has no persistence until Epic 5 is implemented.

### Alternatives Rejected
- **Persist `InvestigationTimeline` + `TimelineEntry` in Epic 4:** Rejected. Adds DB schema and session complexity that Epic 4 does not need. Defers the Epic 5 persistence design to a document not yet written.
- **Assign `Evidence.id` client-side in `BaseExtractor`:** Deferred, not rejected. Scope is too broad for Epic 4. Candidate for a future refactor epic.
- **No evidence persistence in Epic 4:** Rejected. `StoryEvidence.evidence_id` is a non-nullable FK. Evidence must be persisted before Epic 5 can reference it.

---

## ADR-007 — AI Narrative Engine: Three-Phase Pipeline, RuleBasedAIClient, cluster_ids Persistence, and Single-Transaction Session Contract

**Date:** 2026-06-11 (Epic 5 Stage 1 design; updated Round 2 review 2026-06-11; finalized Epic 5 completion)  
**Status:** ACCEPTED

### Context

Epic 5 must consume an `InvestigationTimelineSchema` (in-memory, from Epic 4) and produce a persisted `AttackStory` with a human-readable narrative, severity, confidence, `StoryEvidence` join rows, and `StoryReasoning` explainability rows. Three blocking design questions were raised in Round 1 review:

1. **OQ-01:** Should `cluster_ids` from `TimelineEntrySchema` be persisted, and where?
2. **OQ-04:** What is the concrete `AIClient` implementation, and how does it produce per-claim `supporting_evidence_ids`?
3. **OQ-06:** Should Epic 4 and Epic 5 share a single database session/transaction, or use separate sessions?

### Decision

1. **Three-phase pipeline:** (a) AI generation via abstract `BaseAIClient`, (b) validation via `NarrativeValidator`, (c) persistence via `StoryPersister`. Dependency injection throughout, consistent with `TimelineEngine` (ADR-006).

2. **`RuleBasedAIClient` with multi-evidence claims (OQ-04):** The concrete client for v0.5.0 is a deterministic, template-driven generator. It groups `TimelineEntrySchema` entries by shared `ATTACK_CHAIN` cluster membership (using `cluster_ids`) and generates one multi-evidence claim per attack-chain group, plus one single-evidence claim per ungrouped entry. `supporting_evidence_ids` for each claim is the list of `evidence_id` values in that group. External LLM integration is deferred to a later epic.

3. **`cluster_ids` not persisted (OQ-01 Option A):** `cluster_ids` from `TimelineEntrySchema` are ephemeral UUIDs and are used only in-memory by `RuleBasedAIClient`. They are not persisted to `story_evidence`. TD-09 is accepted.

4. **Single session, single transaction (OQ-06):** The caller opens one `Session` and passes it to both `TimelineEngine.build()` and `NarrativeEngine.generate()`. Both engines flush but do not commit. The caller commits once after both succeed, or rolls back everything on any failure. This guarantees atomicity: no orphaned evidence rows, no orphaned story rows.

5. **Confidence derivation (OQ-02):** `AttackStory.confidence` = arithmetic mean of `ClaimResult.confidence` values.

6. **Narrative length limit (OQ-05):** Maximum 50,000 characters, enforced by `NarrativeValidator`.

7. **`AttackStory.status`** always set to `StoryStatus.draft` on creation. Epic 5 must not bypass the analyst review workflow.

8. **`StoryPersister`** must not write to `story_mitre_mappings`. MITRE mapping is Epic 6 scope.

### Consequences
- **Positive:** The pipeline is fully unit-testable with a mock `AIClient` and a mock session.
- **Positive:** `RuleBasedAIClient` is deterministic. Narrative reproducibility is guaranteed for v0.5.0.
- **Positive:** `cluster_ids` are persisted on `story_evidence`, giving Epic 6 the correlation dimension context it needs for MITRE technique selection.
- **Positive:** Single-transaction session contract guarantees atomicity. No orphaned rows on failure.
- **Positive:** Switching to an LLM client requires only implementing `BaseAIClient`. No changes to validator, persister, or engine.
- **Negative:** `RuleBasedAIClient` produces lower-quality narratives than an LLM. Accepted for v0.5.0.
- **Negative:** `StoryReasoning.supporting_evidence_ids` has no DB-level FK enforcement (TD-08). Application-level validation only.
- **Negative:** Epic 6 cannot reconstruct correlation dimension context from the `evidence` table alone because `cluster_ids` are discarded (TD-09).
- **Negative:** `RuleBasedAIClient` severity heuristic (attack chain → `high`) may not be appropriate in all contexts (R-09). Accepted for v0.5.0.

### Alternatives Rejected
- **`cluster_ids JSONB` column on `story_evidence` (OQ-01 Option B):** Initially proposed but rejected. `cluster_ids` are ephemeral UUIDs with no corresponding DB row. Storing them would create unresolvable foreign keys. Epic 6 will derive technique context from `evidence.type`.
- **Separate `story_evidence_clusters` table (OQ-01 Option C):** Rejected as over-engineered for current scale.
- **LLM API as the only client (OQ-04 Option C):** Rejected for v0.5.0. External dependency, non-determinism, cost.
- **Single-evidence claims only (OQ-04 Option A):** Rejected. Misses attack-chain context; produces lower-quality explainability.
- **Two separate sessions (OQ-06 Option B):** Rejected. Orphaned evidence rows on narrative failure. More complex caller contract.
- **Savepoints (OQ-06 Option C):** Rejected. Driver-dependent, difficult to test, no benefit over Option A.
- **Persist `AttackStory` with `status = confirmed`:** Rejected. Bypasses analyst review workflow.
- **Merge Epic 5 and Epic 6:** Rejected. MITRE mapping requires a separate design.

---

## ADR-005 — Documentation-First and Epic Lifecycle Governance

**Date:** 2026-06-11 (Governance v2)  
**Status:** ACCEPTED

### Context
Epics 1–3 were implemented without a formal per-epic document. This made it difficult to audit scope decisions, track open questions, and verify that all completion criteria were met before tagging. The documentation baseline pass (2026-06-11) produced `governance_rules.md`, `project_state.md`, `decisions.md`, `roadmap.md`, and `correlation.md` retroactively. Going forward, retroactive documentation is not acceptable.

### Decision
Adopt a Documentation-First rule (Rule 0) and a mandatory six-stage Epic Lifecycle (Rule 1):

```
Design → Implementation → Testing → Review → Documentation → Tag
```

Every epic from Epic 4 onwards must have a dedicated document at `docs/epics/epic_XX_name.md` committed to `main` **before** any design approval, branch creation, or implementation work. The epic document is the gate that unlocks each subsequent lifecycle stage.

Required sections in every epic document:
- Status, Goal, Background and Context, Design Proposal, Implementation Plan, Test Plan, Open Questions, Technical Debt Introduced, Completion Checklist, Approval.

### Consequences
- **Positive:** Every epic has a traceable, auditable record of its scope, design rationale, and completion state.
- **Positive:** Reviewers have a single document to check against during Stage 4 (Review).
- **Positive:** The `## Approval` section creates an explicit written gate before implementation begins.
- **Negative:** Adds a documentation step before every epic. For small epics this may feel heavyweight; the trade-off is accepted in favour of auditability.
- **Negative:** Epics 1–3 do not have retroactive epic documents. This is noted as a known gap; backfilling is optional and lower priority than forward compliance.

### Alternatives Rejected
- **Informal design notes in MR descriptions:** Rejected because MR descriptions are not version-controlled as first-class documents and are harder to audit.
- **Wiki-based epic tracking:** Rejected because the wiki is not part of the repository and cannot be reviewed in an MR.

---

## ADR-008 — MITRE ATT&CK Static Mapping Rules

**Date:** 2026-06-13 (Epic 6 completion)  
**Status:** ACCEPTED

### Context
Epic 6 requires mapping `AttackStory` evidence to MITRE ATT&CK techniques. We needed a mechanism that is deterministic, avoids external API dependencies for v0.6.0, and preserves the single-transaction session contract (ADR-007).

### Decision
Implement a static rule registry (`MITRE_RULES`) that maps `EvidenceType` and optional JSONB data conditions to a canonical `technique_id`. `MitreMapper` resolves the evidence, applies the rules, deduplicates by technique, and calculates confidence. The mapper calls `session.flush()` but not `commit()`.

### Consequences
- **Positive:** Deterministic mapping that runs entirely in-memory without external calls.
- **Positive:** Respects the transaction boundary constraint (ADR-006/007).
- **Positive:** Guarantees provenance by explicitly validating evidence existence before mapping.
- **Negative:** TD-11: `StoryMitreMapping.evidence_ids` array lacks database-level foreign key enforcement.
- **Negative:** TD-12: The initial static registry covers only 10 rules, under-covering the ATT&CK matrix in production.

### Alternatives Rejected
- **LLM-based technique selection:** Rejected for v0.6.0 to maintain determinism and avoid API costs.
- **Database-driven rule registry:** Rejected as over-engineering for the initial release; a static Python list is easier to review and version control.

---

## ADR-009 — EvidenceItem Typed Contract

**Date:** 2026-06-14
**Status:** ACCEPTED

### Context
TD-02 identified that `EvidenceCluster.evidence_items` is typed as `List[Dict[str, Any]]` with no inner schema. The shape of each item is enforced only by convention, meaning a malformed extractor dict would not be caught until runtime (at persistence time). We evaluated three approaches: validation-only (Option A), validation schema only (Option A+), and a fully typed EvidenceItem contract (Option B).

### Decision
Introduce `EvidenceItem` as a first-class Pydantic model. Change `EvidenceCluster.evidence_items` from `List[Dict[str, Any]]` to `List[EvidenceItem]`. Establish a typed contract throughout the correlation layer.

### Consequences
- **Positive:** Fully resolves TD-02 and removes reliance on convention-based evidence structures.
- **Positive:** Improves maintainability and refactoring safety.
- **Positive:** Aligns the correlation layer with existing typed contracts used throughout the Timeline and Narrative engines.
- **Negative:** Larger implementation scope compared to validation-only approaches.
- **Negative:** Introduces an ongoing schema synchronization responsibility (TD-15) between the ORM model and the Pydantic model.

### Alternatives Rejected
- **Option A (Validation-Only):** Rejected. While it solves the late-validation failure mode, it leaves the underlying contract untyped and therefore only partially addresses the technical debt.
- **Option A+ (Validation Schema Only):** Rejected. It combines much of the maintenance cost of Option B while retaining the downstream limitations of Option A, adding an abstraction without fully utilizing it.
- **Option C (Full Typed Pipeline):** Rejected. It is a breaking change for the core Epic 2 extractor contract, requiring high migration effort across all existing test fixtures, which violates the Epics 1-5 feature freeze.

---

## ADR-010 — Epic 9 REST API Layer

**Date:** 2026-06-15
**Status:** ACCEPTED

### Context
Epic 9 introduces the first external HTTP interface for Aranetra. The existing investigation engines are complete and must remain unchanged. The API layer needs to expose the current pipeline through a stable surface without refactoring internal engine contracts or transaction ownership.

### Decision
Implement a FastAPI-based REST API layer as a thin orchestration boundary over the existing engine stack.

1. `POST /investigations` accepts raw alert payloads. `source_alert_id` is strictly server-generated; client-supplied provenance identifiers are rejected.
2. Investigation execution is synchronous in v0.9.0.
3. Non-health endpoints require API key authentication.
4. Existing UUID primary keys are exposed as opaque identifiers.
5. Pagination and filtering are deferred in v0.9.0.
6. The API layer orchestrates existing engines only and does not alter their contracts.
7. `GET /investigations/{id}/timeline` is a derived projection from persisted evidence, not a persisted replay (adhering to ADR-006).

### Consequences
- **Positive:** Small implementation scope.
- **Positive:** Strong portfolio/demo value.
- **Positive:** Reuses the existing architecture without changing core pipeline boundaries.
- **Positive:** Easy to test because the API wraps deterministic in-process components.
- **Negative:** Long-running investigations may eventually require async processing.
- **Negative:** API key authentication is not suitable for multi-user deployments.
- **Negative:** Pagination and search are deferred, which limits collection-style querying in v0.9.0.

### Alternatives Rejected
- Alert-reference-only ingestion: Rejected because Epic 9 should not depend on a separate alert retrieval surface that does not yet exist.
- Async-first architecture: Rejected because it adds jobs, polling, retries, and persistence complexity beyond the scope of v0.9.0.
- JWT/OAuth2-first authentication: Rejected because it requires identity-provider integration and adds unnecessary platform overhead for the initial release.
- Public identifier abstraction layer: Rejected because existing UUIDs are sufficient as opaque identifiers for v0.9.0 and introducing a second ID system adds avoidable complexity.
- Pagination/filtering in v0.9.0: Rejected because there is no collection-heavy API surface yet, so the added implementation cost does not justify the benefit.

---

## ADR-011 — Asynchronous Investigation Pipeline

**Date:** 2026-06-19  
**Status:** PROPOSED

### Context
Aranetra v0.9.x processes security alerts synchronously within the REST API request lifecycle. This creates temporal context challenges, high latencies due to expensive LLM narrative generation, concurrency race conditions, and availability limitations on ingestion.

### Decision
Decouple alert ingestion from investigation processing. 
1. The `POST /investigations` API endpoint performs ingestion and validation only, returning `202 Accepted` and placing the extracted evidence into a pending queue.
2. Background workers periodically consume pending evidence, evaluate ownership, and execute the investigation pipeline asynchronously.

### Consequences
- **Positive:** API resilience is improved, batch efficiency reduces LLM token costs, and exclusive locks on UUIDs prevent concurrent race conditions.
- **Negative:** Increased operational complexity and a brief processing delay (seconds to minutes) before UI narratives update.

---

## ADR-012 — Investigation Ownership Model

**Date:** 2026-06-18  
**Status:** ACCEPTED

### Context
When a stateful background worker batches pending evidence from multiple alerts, it must assign new evidence to the correct active investigation. Unstructured assignment can cause investigation hijacking, story explosion, non-determinism, or untraceable silent merges.

### Decision
Adopt **Model B: Hard Match + Scoring** for investigation ownership.
New evidence is eligible to be appended to an active investigation only when it satisfies at least one **Hard Match condition**:
- **HM-01 (IOC Match):** Shared exact file hash or IP address.
- **HM-02 (Attack Chain Match):** Next sequential stage of a JSON chain rule on the same host.
- **HM-03 (Direct Process Lineage):** Parent-child process linkage.

When multiple candidates qualify, they are scored based on forensic weight (HM-03/+50, HM-01:hash/+50, HM-01:ip/+40, HM-02/+30) and dimensional context (Same User/+10, Same Host/+10). Ties are resolved deterministically by `updated_at` (desc) and UUID (lexicographical asc). Every assignment must create an append-only `InvestigationOwnershipAssignment` audit record.

### Consequences
- **Positive:** Eliminates investigation hijacking, limits story explosion, ensures fully deterministic tie-breaking, and creates a complete audit trail.
- **Negative:** Sub-second collisions resolve to arbitrary but deterministic UUID assignments, and candidate discovery depends on database index performance for matching fields.

---

## ADR-013 — Role-Based Access Control (RBAC) and Token-Based Authentication

**Date:** 2026-06-30  
**Status:** PROPOSED

### Context
Aranetra v1.1.0 uses a single shared static `X-API-Key` for REST API authentication, and lacks authorization checks. Anyone with the API key has full permissions. In a production SOC platform, all actions must be attributed to specific users, and access must respect the principle of least privilege. Furthermore, the database already defines `actor_type_enum` ('system', 'analyst', 'manager'), which needs to be enforced at the API layer.

### Decision
1. **User Identity & Storage:** Introduce a `users` table storing `id` (UUID), `username` (unique), `password_hash` (argon2 or bcrypt), `role` (`system`, `analyst`, `manager`), and lifecycle flags.
2. **Token-Based Auth:** Replace the static `X-API-Key` with OAuth2 Password Flow. The `/auth/token` endpoint will issue short-lived JWT access tokens (15-minute expiry) and database-persisted refresh tokens.
3. **Role-Based Access Control (RBAC):** FastAPI security dependencies will parse user identities and roles:
   - `system` role: Permitted to call ingestion (`POST /investigations`) and poller endpoints.
   - `analyst` role: Permitted to read, triage, assign, and query investigations.
   - `manager` role: Permitted to execute high-privilege lifecycle changes (e.g., closed, mitigated, false_positive states) and manage system users.
4. **Audit Attribution:** Record the user's `username` or `id` in the `actor_id` column of `InvestigationStateTransition` and audit logs.

### Consequences
- **Positive:** Full non-repudiation and compliance. Individual actions are signed by user identity.
- **Positive:** Aligns API logic with existing database schemas (`actor_type_enum`).
- **Negative:** Adds complexity to the database (user tables, refresh token tables) and frontend (auth state, login views, token refresh handlers).

---

## ADR-014 — Rate Limiting and Operational Hardening

**Date:** 2026-06-30  
**Status:** PROPOSED

### Context
The current application configuration has defaults that are unsafe for production, exposes raw stack trace dumps during uncaught database/internal failures, lacks secure HTTP response headers, and has no rate limiting.

### Decision
1. **Rate Limiting:** Implement token-bucket rate limiting (using `slowapi`) targeting sensitive endpoints:
   - `/auth/token` (login): Strict limit (e.g., 5 requests per minute per IP).
   - `POST /investigations` (ingestion): Rate-limited to prevent pipeline/LLM exhaustion.
2. **Secure Headers Middleware:** Add secure HTTP headers on all API responses:
   - `Content-Security-Policy` (CSP)
   - `Strict-Transport-Security` (HSTS)
   - `X-Content-Type-Options: nosniff`
   - `X-Frame-Options: DENY`
   - `Referrer-Policy: strict-origin-when-cross-origin`
3. **Global Exception Boundary:** Implement a custom global exception handler middleware in FastAPI. Any uncaught engine or database exception is intercepted, logged with its full traceback, and returned as a sanitized RFC 7807 problem details JSON payload, preventing information disclosure.
4. **Secure Configuration Constraints:** In production, the settings validator must reject `WAZUH_CHECKPOINT_FILE` and `WAZUH_LOCK_FILE` if they point to the ephemeral `/tmp` directory. They must point to secure, persistent directories.

### Consequences
- **Positive:** Protects the platform from denial-of-service, data tampering, and information leakage.
- **Positive:** Enhances deployment robustness in containerized/orchestrated environments.
- **Negative:** Rate limiting introduces memory/state tracking overhead (e.g., memory cache or Redis dependency).

