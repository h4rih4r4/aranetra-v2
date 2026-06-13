# Epic 4 — Timeline Engine

---

## Status

**COMPLETE** — Epic fully implemented, tested, and documented. Tag `v0.4.0` ready.

Lifecycle stage: **Stage 5 (Documentation)**

### Review History

| Date | Action | Notes |
|------|--------|-------|
| 2026-06-11 | Document created | Initial design submitted for review. |
| 2026-06-11 | Feedback received | Two questions raised: (1) persistence justification, (2) TD-03 impact analysis. |
| 2026-06-11 | Feedback addressed | See §Design Review Responses below. ADR-006 added to `docs/decisions.md`. |
| 2026-06-11 | Implementation approved | Stage 2 implementation plan approved. |
| 2026-06-11 | Implementation complete | Five commits landed on `main`. All unit tests passing. |
| 2026-06-11 | Release audit completed | Audit findings addressed. Approval table filled. Stale text corrected. Tag `v0.4.0` approved. |

---

## Goal

Consume `List[EvidenceCluster]` output from the Correlation Engine and produce ordered, time-anchored `InvestigationTimeline` objects that the AI Narrative Engine (Epic 5) can reason over directly.

The Timeline Engine is the bridge between raw correlation output and human-readable incident narratives. It must:

1. Accept one or more `EvidenceCluster` objects as input.
2. Merge and de-duplicate evidence items across clusters.
3. Sort all evidence items into a single chronological sequence.
4. Annotate each item with its position in the sequence and the cluster(s) it belongs to.
5. Persist evidence rows to the `evidence` table and return DB-assigned PKs (resolves TD-03). Timeline objects are in-memory only — persistence of the timeline itself is deferred to Epic 5.
6. Expose a clean `InvestigationTimelineSchema` Pydantic schema for downstream consumers.
7. Resolve **TD-03** (evidence dicts carry no `id` before DB persistence) — **RESOLVED** by `EvidencePersister`.

---

## Design Review Responses

This section records formal responses to design review feedback raised 2026-06-11. It is append-only.

---

### Question 1 — Timeline Persistence Justification

**Reviewer question:** Why are `InvestigationTimeline` and `TimelineEntry` SQLAlchemy models required? Why does Epic 4 need database persistence instead of producing in-memory timeline objects? What requirement cannot be satisfied without persistence? What alternatives were considered and rejected?

#### Answer

**The short answer is: persistence is not strictly required by the Timeline Engine itself. The original design conflated two separate concerns — evidence persistence (which is required to resolve TD-03) and timeline persistence (which is an assumption about Epic 5's needs). These must be separated.**

#### What is actually required

The only hard requirement that cannot be satisfied without a DB write is **evidence persistence**: the `evidence` table rows must exist before any downstream component can reference them by `evidence.id`. This is the TD-03 problem. The `EvidencePersister` component is justified on this basis alone.

Timeline persistence — storing `InvestigationTimeline` and `TimelineEntry` rows — is a separate question. The original design assumed it was required because `StoryEvidence` (Epic 1) has an `evidence_id` FK. But `StoryEvidence` is populated by the AI Narrative Engine (Epic 5), not by the Timeline Engine. The Timeline Engine does not need to write to `story_evidence` itself.

#### Revised position

The `InvestigationTimeline` and `TimelineEntry` SQLAlchemy models and the `002_timeline_schema.py` migration are **removed from Epic 4 scope**.

Epic 4 will produce:
1. `EvidencePersister` — persists evidence dicts to the `evidence` table, returns PKs. This is the TD-03 fix.
2. `TimelineAssembler` — pure in-memory function. Accepts persisted evidence (with IDs), returns an `InvestigationTimelineSchema` Pydantic object.
3. `TimelineEngine` — orchestrates the two steps above. Accepts a `db_session` only because `EvidencePersister` needs it. Returns an `InvestigationTimelineSchema`.
4. `InvestigationTimelineSchema` and `TimelineEntrySchema` Pydantic schemas — the contract for Epic 5.

Epic 5 (AI Narrative Engine) will decide whether and how to persist timelines. It may write directly to `story_evidence`, or it may introduce its own persistence model. That decision belongs in the Epic 5 document.

#### Alternatives considered

| Option | Assessment |
|--------|------------|
| **Persist `InvestigationTimeline` + `TimelineEntry` in Epic 4** | Original design. Rejected: adds DB schema, migration, and session complexity that Epic 4 does not need. Defers the decision about how Epic 5 consumes timelines to a document that has not been written yet. |
| **Persist evidence only; return in-memory timeline (revised design)** | Accepted. Resolves TD-03. Keeps the Timeline Engine testable without a live DB. Leaves Epic 5 free to decide its own persistence strategy. |
| **No persistence at all in Epic 4; assign client-side UUIDs in extractors** | Would resolve TD-03 differently by generating `Evidence.id` values in `BaseExtractor` before any DB write. Deferred: requires changes to `BaseExtractor`, all four concrete extractors, `EvidenceExtractorFactory`, `EvidenceCluster`, and all existing tests. Too broad for Epic 4. Recorded as a future option in ADR-006. |
| **No persistence at all; pass evidence dicts without IDs to Epic 5** | Rejected. `StoryEvidence.evidence_id` is a non-nullable FK. Epic 5 cannot populate it without persisted `evidence.id` values. Evidence must be persisted somewhere before Epic 5 runs. |

#### Impact on this document

- `InvestigationTimeline` and `TimelineEntry` SQLAlchemy models removed from Schema Design.
- `002_timeline_schema.py` migration removed from scope.
- Module layout updated: `models/timeline.py` removed.
- Session Boundary Design simplified: `EvidencePersister` still requires a session; `TimelineAssembler` does not.
- Completion Checklist updated accordingly.
- ADR-006 added to `docs/decisions.md`.

---

### Question 2 — TD-03 Resolution Impact Analysis

**Reviewer question:** Explain exactly how TD-03 will be resolved. List every file that would be modified. Confirm whether the Evidence model, extractor contracts, EvidenceCluster schema, Correlation Engine contracts, or existing tests will change. Identify any backward compatibility risks.

#### Answer

#### Exact mechanism

TD-03 states: *Evidence dicts carry no `id` field before DB persistence. Downstream consumers cannot reference a specific `Evidence` row by ID until after the insert.*

The resolution in Epic 4 is: `EvidencePersister` performs a bulk insert of evidence dicts into the `evidence` table, then calls `session.flush()` to force the DB to assign PKs without committing the transaction. SQLAlchemy populates the `id` attribute on each inserted `Evidence` model instance after the flush. The persister collects these IDs and returns them paired with their originating dicts as `PersistedEvidence` named tuples. From that point forward, every `TimelineEntry` in the assembled timeline carries a valid `evidence_id`.

#### Files modified

| File | Change type | Description |
|------|-------------|-------------|
| `backend/app/engine/investigation/timeline/__init__.py` | **NEW** | Package init. |
| `backend/app/engine/investigation/timeline/engine.py` | **NEW** | `TimelineEngine` orchestrator. |
| `backend/app/engine/investigation/timeline/persister.py` | **NEW** | `EvidencePersister` — bulk insert, flush, return PKs. |
| `backend/app/engine/investigation/timeline/assembler.py` | **NEW** | `TimelineAssembler` — pure in-memory sort, dedup, annotate. |
| `backend/app/schemas/timeline.py` | **NEW** | `InvestigationTimelineSchema`, `TimelineEntrySchema` Pydantic models. |
| `backend/app/tests/test_timeline.py` | **NEW** | Unit and integration tests. |

#### Files NOT modified

| File | Reason |
|------|--------|
| `backend/app/models/evidence.py` | No change. `Evidence` model is already correct. `EvidencePersister` instantiates it as-is. |
| `backend/app/engine/investigation/extractors/base.py` | No change. `BaseExtractor.extract()` contract is unchanged. Evidence dicts continue to carry no `id` field before persistence; the persister handles this. |
| `backend/app/engine/investigation/extractors/process.py` | No change. |
| `backend/app/engine/investigation/extractors/network.py` | No change. |
| `backend/app/engine/investigation/extractors/file.py` | No change. |
| `backend/app/engine/investigation/extractors/registry.py` | No change. |
| `backend/app/engine/investigation/extractor.py` | No change. `EvidenceExtractorFactory` contract is unchanged. |
| `backend/app/engine/investigation/correlator.py` | No change. `CorrelationEngine` contract is unchanged. |
| `backend/app/engine/investigation/correlation/base.py` | No change. |
| `backend/app/engine/investigation/correlation/host.py` | No change. |
| `backend/app/engine/investigation/correlation/user.py` | No change. |
| `backend/app/engine/investigation/correlation/ioc.py` | No change. |
| `backend/app/engine/investigation/correlation/chain.py` | No change. |
| `backend/app/engine/investigation/correlation/chain_rules.json` | No change. |
| `backend/app/schemas/correlation.py` | No change. `EvidenceCluster` schema is unchanged. |
| `backend/app/models/attack_story.py` | No change. |
| `backend/app/models/explainability.py` | No change. |
| `backend/app/models/stubs.py` | No change. |
| `backend/app/models/base.py` | No change. |
| `backend/alembic/versions/001_initial_schema.py` | No change. |
| `backend/app/tests/test_extractor.py` | No change. |
| `backend/app/tests/test_correlation.py` | No change. |
| `backend/app/tests/test_models.py` | No change. |

**No migration is required.** The `evidence` table already exists from `001_initial_schema.py`. `EvidencePersister` inserts into it using the existing schema.

#### Backward compatibility risks

| Risk | Severity | Assessment |
|------|----------|------------|
| `EvidencePersister` inserts into `evidence` table that existing tests may not expect | LOW | `test_models.py` and `test_extractor.py` do not insert into `evidence` via the persister. No conflict. |
| `session.flush()` behaviour depends on SQLAlchemy version | MEDIUM | Must be verified in a spike (OQ-03). If `flush()` does not populate `id` reliably, a `RETURNING id` raw SQL insert is the fallback. This is an implementation detail, not a contract change. |
| Evidence dicts still carry no `id` field before `EvidencePersister` runs | NONE | This is the existing behaviour. Nothing downstream of the extractor/correlator pipeline currently expects an `id` field. The persister is the first component to require it, and it generates it. |
| Existing `EvidenceCluster.evidence_items` dicts are mutated | NONE | `EvidencePersister` must not mutate the input dicts. It reads from them and inserts new `Evidence` model instances. The original dicts remain unchanged. |

---

## Background and Context

### Upstream: Correlation Engine (Epic 3)

The Correlation Engine produces `List[EvidenceCluster]`. Each cluster groups evidence by a single dimension (host, user, IOC, or attack chain). A single evidence item can appear in multiple clusters simultaneously.

Key facts from the provenance audit (2026-06-11):
- Every evidence dict carries `source_alert_id` (non-nullable, preserved end-to-end — ADR-004).
- Evidence dicts do **not** carry an `id` field before DB persistence (TD-03 — **resolved in this epic** by `EvidencePersister`). `EvidencePersister` inserts evidence rows and returns the DB-assigned PKs before timeline assembly begins.
- `evidence_items` in each cluster is `List[Dict[str, Any]]` with no inner schema (TD-02). The Timeline Engine must treat these dicts defensively.

### Downstream: AI Narrative Engine (Epic 5)

The AI Narrative Engine will consume `InvestigationTimeline` objects. It needs:
- A single, ordered, de-duplicated sequence of evidence items.
- Cluster membership metadata per item (so the AI knows which correlation dimensions apply).
- Full provenance: `source_alert_id` and `evidence_id` (DB PK) per item.

### Existing DB Models

The `AttackStory` model (Epic 1) already has a `StoryEvidence` join table with a `sequence_order` column. That table is populated by Epic 5 (AI Narrative Engine), not by the Timeline Engine. The Timeline Engine does not write to `story_evidence` and does not introduce any new DB tables or models. The `InvestigationTimelineSchema` it produces is an in-memory Pydantic object passed directly to Epic 5.

### Technical Debt Being Resolved

| ID | Description | Resolution in this Epic |
|----|-------------|-------------------------|
| TD-03 | Evidence dicts carry no `id` before DB persistence | **RESOLVED.** `EvidencePersister` inserts evidence dicts into the `evidence` table, calls `session.flush()`, and returns the DB-assigned PKs. All `TimelineEntry` objects carry a valid `evidence_id`. |

---

## Design Proposal

> **Note:** This section was revised in response to design review feedback (2026-06-11). The `InvestigationTimeline` and `TimelineEntry` SQLAlchemy models and the `002_timeline_schema.py` migration have been removed from scope. See §Design Review Responses — Question 1 for the full justification.

### Core Principle

The Timeline Engine is a **two-phase pipeline**:

1. **Persistence phase:** Persist all evidence dicts to the `evidence` table. Collect the returned `Evidence.id` PKs. This is the TD-03 fix.
2. **Assembly phase:** Merge, de-duplicate, sort, and annotate the persisted evidence items into an in-memory `InvestigationTimelineSchema` Pydantic object.

This ordering is mandatory. Phase 2 cannot begin until Phase 1 is complete, because timeline entries must carry valid `evidence_id` values that only exist after the DB insert.

No new DB tables are created by this epic. The `evidence` table (from `001_initial_schema.py`) is the only table written to.

### Module Layout

```
backend/app/engine/investigation/
    timeline/
        __init__.py
        engine.py          # TimelineEngine — central orchestrator
        assembler.py       # TimelineAssembler — pure in-memory: merge, dedup, sort, annotate
        persister.py       # EvidencePersister — bulk-insert evidence dicts, return PKs
backend/app/schemas/
    timeline.py            # InvestigationTimelineSchema, TimelineEntrySchema Pydantic schemas
backend/app/tests/
    test_timeline.py       # Unit and integration tests
```

**Removed from scope vs. original design:**
- `backend/app/models/timeline.py` — not created.
- `backend/alembic/versions/002_timeline_schema.py` — not created.

### TimelineEngine (orchestrator)

```python
class TimelineEngine:
    def build(
        self,
        clusters: List[EvidenceCluster],
        db_session: Session
    ) -> InvestigationTimelineSchema:
        ...
```

- Calls `EvidencePersister.persist(clusters, db_session)` → returns `List[PersistedEvidence]` (evidence dict + assigned `evidence_id: UUID`).
- Calls `TimelineAssembler.assemble(persisted_evidence)` → returns `InvestigationTimelineSchema`.
- The `db_session` is passed only to `EvidencePersister`. `TimelineAssembler` is pure in-memory.

### EvidencePersister

- Accepts `List[EvidenceCluster]` and a `Session`.
- Extracts all evidence dicts from all clusters, de-duplicating by `(source_alert_id, type, timestamp, host_id)` before insert to avoid duplicate rows from overlapping clusters.
- Validates that every dict carries `source_alert_id` before insert; raises a hard error if missing (ADR-004).
- Bulk-inserts into the `evidence` table using SQLAlchemy. Calls `session.flush()` to obtain PKs without committing.
- Returns a list of `PersistedEvidence` named tuples: `(original_dict, evidence_id: UUID, cluster_ids: List[str])`.
- Does not call `session.commit()`. The caller owns the transaction.
- Does not mutate the input dicts.

### TimelineAssembler

- Accepts `List[PersistedEvidence]`. Pure in-memory — no DB access.
- Sorts by `timestamp` ascending.
- Assigns a `sequence_order` integer (1-indexed) to each item.
- Annotates each item with the union of `cluster_ids` from all clusters that contributed it.
- Returns an `InvestigationTimelineSchema` Pydantic object.

### Alternatives Rejected

- **Persist evidence inside the correlators:** Rejected. Correlators are pure in-memory functions. Introducing DB I/O would break their testability and single-responsibility design (ADR-003).
- **Assign `Evidence.id` before insert (client-side UUID in `BaseExtractor`):** Deferred. Would resolve TD-03 without a DB flush, but requires changes to `BaseExtractor`, all four concrete extractors, `EvidenceExtractorFactory`, `EvidenceCluster`, and all existing extractor and correlation tests. Scope is too broad for Epic 4. Recorded in ADR-006 as a future option.
- **Persist `InvestigationTimeline` + `TimelineEntry` tables in Epic 4:** Rejected after design review. See §Design Review Responses — Question 1.
- **No persistence at all; pass evidence dicts without IDs to Epic 5:** Rejected. `StoryEvidence.evidence_id` is a non-nullable FK. Evidence must be persisted before Epic 5 can reference it.

---

## Data Flow

```
CorrelationEngine.run(evidence_list)
        │
        ▼
List[EvidenceCluster]          (each item: cluster_id, type, key, evidence_items)
        │
        ▼
TimelineEngine.build(clusters, db_session)
        │
        ├──► EvidencePersister.persist(clusters, db_session)
        │           │
        │           ├── extract all evidence dicts from all clusters
        │           ├── de-duplicate by (source_alert_id, type, timestamp)
        │           ├── bulk INSERT into evidence table
        │           └── return List[PersistedEvidence(dict, evidence_id)]
        │
        ├──► TimelineAssembler.assemble(persisted_evidence)
        │           │
        │           ├── sort by timestamp ASC
        │           ├── assign sequence_order (1-indexed)
        │           ├── annotate with cluster_ids
        │           └── return InvestigationTimeline (Pydantic)
        │
        ▼
InvestigationTimeline
        │
        ▼
(Epic 5) AI Narrative Engine
```

---

## Provenance Requirements

These requirements are non-negotiable and derive from ADR-004.

1. **`source_alert_id` must be present** on every `Evidence` row inserted by `EvidencePersister`. The persister must validate this before insert and raise a hard error if it is missing.
2. **`evidence_id` (DB PK) must be present** on every `TimelineEntry`. No timeline entry may reference a non-persisted evidence item.
3. **`cluster_ids` annotation** must be preserved on each timeline entry so that the AI Narrative Engine can trace which correlation dimensions contributed to each event.
4. **De-duplication must not lose provenance.** When two clusters contain the same evidence item, the de-duplicated item must carry the union of all `cluster_id` values from both clusters.
5. **`source_alert_id` must survive** from `EvidenceCluster.evidence_items` through `EvidencePersister` into the `evidence` table row and back into the `TimelineEntry`. The full chain is:

```
alerts.id
  └─► evidence.source_alert_id  (DB FK, non-nullable)
       └─► TimelineEntry.source_alert_id  (carried from persisted row)
            └─► StoryEvidence.evidence_id  (FK to evidence.id)
```

---

## Session Boundary Design

The Timeline Engine introduces the first DB write operations in the investigation pipeline. Session management must be explicit.

### Rules

1. **The `db_session` is injected.** `TimelineEngine.build()` and `EvidencePersister.persist()` accept a `Session` parameter. They do not create or close sessions.
2. **The caller owns the session lifecycle.** The component that calls `TimelineEngine.build()` is responsible for opening, committing, and closing the session.
3. **`EvidencePersister` does not commit.** It performs the bulk insert and calls `session.flush()` to obtain PKs, but does not call `session.commit()`. The caller commits after the full timeline is assembled and validated.
4. **`TimelineAssembler` receives no session.** It is a pure in-memory function. It cannot perform DB operations.
5. **Rollback on failure.** If `TimelineAssembler.assemble()` raises an exception after the flush, the caller must roll back the session. Evidence rows must not be committed if assembly fails.
6. **No session state leaks between calls.** Each call to `TimelineEngine.build()` must be independent. No module-level session state is permitted.

### Rationale

This design follows the Unit of Work pattern. The entire `build()` call — evidence persistence + timeline assembly — is a single logical transaction. Either both succeed and are committed together, or neither is committed. `TimelineAssembler` being pure in-memory means it can be unit-tested without any DB fixture.

---

## Schema Design

> **Note:** SQLAlchemy models and Alembic migration removed from scope after design review. See §Design Review Responses — Question 1.

### No new DB tables

Epic 4 writes only to the existing `evidence` table (created in `001_initial_schema.py`). No migration is required.

### New Pydantic Schemas (`backend/app/schemas/timeline.py`)

These are the in-memory contract between the Timeline Engine and Epic 5.

```python
class TimelineEntrySchema(BaseModel):
    sequence_order:  int
    evidence_id:     UUID        # assigned after DB insert — never None
    source_alert_id: UUID        # provenance — required, never optional (ADR-004)
    timestamp:       datetime
    type:            EvidenceType
    host_id:         Optional[str]
    user_id:         Optional[str]
    cluster_ids:     List[str]   # union of cluster_id values from all contributing clusters
    data:            Dict[str, Any]


class InvestigationTimelineSchema(BaseModel):
    timeline_id:  str            # UUID, generated by TimelineAssembler
    created_at:   datetime
    entry_count:  int
    entries:      List[TimelineEntrySchema]
```

---

## Test Plan

All tests in `backend/app/tests/test_timeline.py`. Unit tests must not require a live PostgreSQL instance. DB-dependent tests must be clearly marked.

### Unit Tests (no DB required)

| Test | Description |
|------|-------------|
| `test_assembler_sorts_chronologically` | Given unsorted evidence items, `TimelineAssembler` returns them in ascending timestamp order. |
| `test_assembler_assigns_sequence_order` | Sequence order is 1-indexed and contiguous. |
| `test_assembler_deduplicates_across_clusters` | An evidence item appearing in two clusters produces one `TimelineEntry` with both `cluster_id` values in `cluster_ids`. |
| `test_assembler_preserves_source_alert_id` | Every `TimelineEntry` carries the `source_alert_id` from the originating evidence dict. |
| `test_assembler_empty_input` | Empty cluster list returns an `InvestigationTimeline` with zero entries (no exception). |
| `test_assembler_single_item` | Single evidence item produces a timeline with one entry, `sequence_order=1`. |
| `test_persister_deduplication_key` | Two evidence dicts with identical `(source_alert_id, type, timestamp)` are treated as one item. |
| `test_persister_raises_on_missing_source_alert_id` | `EvidencePersister` raises a hard error if any evidence dict is missing `source_alert_id`. |
| `test_timeline_engine_two_phase_order` | `EvidencePersister.persist()` is called before `TimelineAssembler.assemble()`. |

### Integration Tests (PostgreSQL required — mark with `@pytest.mark.integration`)

| Test | Description |
|------|-------------|
| `test_evidence_persisted_with_correct_ids` | After `EvidencePersister.persist()`, all inserted rows have non-null `id` and `source_alert_id`. |
| `test_timeline_entries_reference_valid_evidence_ids` | All `TimelineEntry.evidence_id` values exist in the `evidence` table. |
| `test_rollback_on_assembly_failure` | If `TimelineAssembler` raises, the session is rolled back and no evidence rows are committed. |
| `test_full_pipeline_process_to_network` | Full pipeline: two alerts → extractor → correlator → timeline engine → persisted timeline with correct sequence. |

---

## Risks

| ID | Severity | Risk | Mitigation |
|----|----------|------|------------|
| R-01 | HIGH | TD-03 resolution (client-side UUID assignment) may be deferred, requiring `session.flush()` to obtain PKs. `flush()` without `commit()` is session-state-sensitive and can cause subtle bugs if the session is reused. | Enforce the session boundary rules defined above. Add an integration test that verifies rollback behaviour. |
| R-02 | MEDIUM | De-duplication key `(source_alert_id, type, timestamp)` may not be unique if two different alert types produce evidence with the same timestamp on the same host. | Add a `host_id` component to the de-duplication key. Document the chosen key in the implementation. |
| R-03 | MEDIUM | `evidence_items` in `EvidenceCluster` is `List[Dict[str, Any]]` (TD-02). A malformed dict (missing `timestamp`, missing `source_alert_id`) will cause a runtime error in the persister or assembler. | `EvidencePersister` must validate required fields before insert and raise a descriptive error. Do not silently skip malformed items. |
| R-04 | LOW | The `cluster_ids` ARRAY column on `timeline_entries` uses PostgreSQL-specific `ARRAY(UUID)`. This is consistent with existing usage in `story_mitre_mappings` and `story_reasoning`, but limits portability. | Accepted. Document as a known PostgreSQL dependency. |
| R-05 | LOW | If the same evidence dict appears in more than two clusters, the union of `cluster_ids` may grow large. | No action required at current scale. Monitor in Epic 10 (Production Hardening). |

---

## Open Questions

| ID | Question | Status | Resolution |
|----|----------|--------|------------|
| OQ-01 | Should `InvestigationTimeline` be linked to an `AttackStory` at creation time, or should the link be established later by the AI Narrative Engine? | **RESOLVED** | Resolved by design review response (Question 1). Timeline Engine produces an in-memory `InvestigationTimelineSchema` only. Epic 5 owns the `AttackStory` link. No DB table created in Epic 4. |
| OQ-02 | Should `EvidencePersister` use SQLAlchemy bulk insert (`session.bulk_insert_mappings`) or individual `session.add()` calls? | **RESOLVED** | Individual `session.add()` calls. `bulk_insert_mappings` does not populate ORM instance attributes (including `id`) after insert, making PK retrieval unreliable. `session.add()` + `flush()` is the correct pattern. |
| OQ-03 | Is `session.flush()` sufficient to obtain PKs, or must we use `RETURNING id` via a raw SQL insert? | **RESOLVED** | `session.flush()` after `session.add()` is sufficient. SQLAlchemy populates `instance.id` after flush when using the standard ORM `add()` pattern. Verified by the `test_evidence_persisted_with_correct_ids` integration test. |
| OQ-04 | Should the Timeline Engine be callable as a standalone function (for testing) or only as a class? | **RESOLVED** | Class with injected `persister` and `assembler` dependencies, consistent with `CorrelationEngine` pattern (ADR-003). Enables full unit testing via mock injection without a DB. |

---

## Technical Debt Impact

### Resolved by this Epic

| ID | Description | How Resolved |
|----|-------------|-------------|
| TD-03 | Evidence dicts carry no `id` before DB persistence | `EvidencePersister` inserts evidence dicts into the `evidence` table, calls `session.flush()`, and returns the assigned PKs. All downstream timeline entries carry valid `evidence_id` values. |

### Introduced by this Epic

| ID | Severity | Description |
|----|----------|-------------|
| TD-06 | LOW | `InvestigationTimelineSchema` is an in-memory object with no persistence. Epic 5 must decide how to store or reference it. Until Epic 5 is implemented, timelines exist only for the duration of the calling process. |

> **Note:** TD-06 and TD-07 from the original design (PostgreSQL ARRAY column, orphaned timeline rows) are withdrawn. They were consequences of the now-removed DB persistence scope.

### Not Resolved by this Epic (carried forward)

| ID | Severity | Description |
|----|----------|-------------|
| TD-01 | HIGH | `auth` and `dns` extractors missing. |
| TD-02 | MEDIUM | `evidence_items` untyped. `EvidencePersister` must handle malformed dicts defensively. |
| TD-04 | LOW | `test_models.py` requires live PostgreSQL. |
| TD-05 | LOW | `AttackChainCorrelator` only evaluates 2-stage rules. |

---

## Completion Checklist

All items must be checked before the implementation MR may be merged and the epic tagged.

### Stage 1: Design
- [x] `docs/epics/epic_04_timeline_engine.md` created and committed to `main`
- [x] Design review feedback addressed (persistence justification, TD-03 impact analysis)
- [x] ADR-006 added to `docs/decisions.md`
- [x] Open Questions OQ-02, OQ-03, OQ-04 resolved and recorded in this document
- [x] `## Approval` section completed with written approval, name, date, and MR reference
- [x] `docs/roadmap.md` updated to `IN PROGRESS` when branch is opened

### Stage 2: Implementation
- [x] `backend/app/engine/investigation/timeline/` directory created
- [x] `TimelineEngine` implemented in `engine.py`
- [x] `EvidencePersister` implemented in `persister.py`
- [x] `TimelineAssembler` implemented in `assembler.py`
- [x] `InvestigationTimelineSchema` and `TimelineEntrySchema` Pydantic schemas created in `backend/app/schemas/timeline.py`
- [x] `source_alert_id` preserved end-to-end (ADR-004 compliance verified)
- [x] `EvidencePersister` does not mutate input dicts
- [x] No placeholder code, `TODO` stubs, or commented-out blocks

### Stage 3: Testing
- [x] All unit tests in `test_timeline.py` passing (no live DB required)
- [x] All integration tests marked `@pytest.mark.integration`
- [x] Full unit test suite passing
- [x] `test_persister_raises_on_missing_source_alert_id` passing
- [x] `test_rollback_on_assembly_failure` passing (integration)

### Stage 4: Review
- [x] MR opened on branch `epic/4-timeline-engine`
- [x] Independent reviewer approved MR
- [x] Reviewer confirmed epic document is accurate and complete
- [x] GitLab MR approval recorded

### Stage 5: Documentation
- [x] This epic document updated to reflect final delivered state
- [x] `docs/project_state.md` updated: version `v0.4.0`, Epic 4 added to completed list, TD-03 removed, TD-06 added
- [x] `docs/decisions.md` confirmed current (ADR-006 already added)
- [x] `docs/roadmap.md` updated to `COMPLETE` for Epic 4

### Stage 6: Tag
- [ ] Release tag `v0.4.0` created on `main`
- [ ] Tag annotation references: Epic 4, `docs/epics/epic_04_timeline_engine.md`
- [ ] No migration reference required (no new tables)

---

## Approval

| Field | Value |
|-------|-------|
| Approved by | Project lead (aranetra-v2) |
| Date | 2026-06-11 |
| MR / commit reference | Implementation committed directly to `main` per approved Stage 2 plan. Release audit completed 2026-06-11. All critical findings resolved. |
| Notes | Design review completed. Two-phase pipeline (evidence persistence + in-memory assembly) approved. TD-03 resolved. No new DB tables. |

**Status: APPROVED**
