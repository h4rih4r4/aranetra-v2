# Epic 8 — EvidenceItem Schema Enforcement

## Status
COMPLETE

## Goal
Introduce a typed `EvidenceItem` Pydantic model to replace `List[Dict[str, Any]]` in `EvidenceCluster.evidence_items`, resolving TD-02 by providing compile-time and runtime validation at the correlation output boundary.

## Background and Context

### TD-02 Description
`EvidenceCluster.evidence_items` is typed as `List[Dict[str, Any]]` with no inner schema. The shape of each item is enforced only by convention and code review. A malformed extractor dict would not be caught until persistence time — after flowing through all four correlators and `EvidenceCluster.create()`.

**Recorded in:** `docs/project_state.md` (Open Technical Debt table), `docs/decisions.md` ADR-003 (Correlation Engine Design, consequence listed), `docs/project_state.md` (provenance audit finding).

### Root Cause Analysis (completed 2026-06-13)
The full TD-02 root cause analysis produced the following confirmed findings:

**Confirmed findings (facts from code evidence):**

1. `EvidenceCluster.evidence_items` is typed as `List[Dict[str, Any]]` at `backend/app/schemas/correlation.py:16`.
2. All four correlators (`HostCorrelator`, `UserCorrelator`, `IOCCorrelator`, `AttackChainCorrelator`) pass raw extractor output dicts directly into `EvidenceCluster.create()` without any transformation or validation.
3. `EvidencePersister.persist()` (`timeline/persister.py:56-62`) is the first point where dict fields are read by key — and it is the only point where a missing `source_alert_id` raises a `ValueError`. Missing `type` or `timestamp` would raise a `KeyError` at the same location.
4. The dict shape produced by `BaseExtractor.extract()` contains exactly the following keys: `source_alert_id`, `type` (EvidenceType enum), `timestamp` (datetime), `host_id`, `user_id`, `process_name`, `ip_address`, `file_path`, `hash`, `data` (Dict). All optional fields are `Optional[str]`.
5. `TimelineAssembler` consumes `PersistedEvidence` (a `NamedTuple`), not `evidence_items`. It reads from `item.original_dict` — the same dict that passed through `evidence_items`.
6. `NarrativeEngine` consumes `InvestigationTimelineSchema` (fully typed Pydantic), never touches `evidence_items`.
7. `MitreMapper` queries the `evidence` table directly via SQLAlchemy, never touches `evidence_items` dicts.
8. Extractor output dicts are never mutated after creation. `EvidencePersister` creates a shallow copy (`dict(ev)`) before storing in its dedup map.
9. The five identified failure modes are all caught as runtime exceptions — none produce silent data corruption. The real cost of TD-02 is delayed detection, not silent corruption.

**Assumptions (require verification):**

1. No external code or integration boundary produces evidence dicts that feed into `evidence_items`. All evidence originates from `BaseExtractor.extract()`. This assumption holds for the current codebase but may change if future epics add alternative ingestion paths.
2. The `EvidenceItem` schema will remain structurally aligned with the `Evidence` ORM model. If the `Evidence` model gains or loses columns in a future migration, `EvidenceItem` must be updated in lockstep.
3. The correlation layer is the correct validation boundary. An alternative view is that validation should happen at the extractor boundary (when the dict is created), not at the correlation boundary (when the dict enters a typed container).

**Design decisions (must be explicitly approved before implementation):**

1. Where does the conversion from `Dict[str, Any]` to `EvidenceItem` happen? The options are: (a) in each correlator, (b) in `EvidenceCluster.create()`, or (c) in `EvidencePersister.persist()`. Each has different validation-timing and coupling implications.
2. Does `EvidenceItem` require fields such as `id` (pre-persistence UUID) that the extractors do not produce? ADR-006 explicitly deferred client-side UUID assignment. Adding an `id` field to `EvidenceItem` would reopen that decision.
3. Should `EvidenceItem` enforce non-nullable `source_alert_id` as a required field, mirroring the DB constraint? ADR-004 requires this, but the current `EvidencePersister` validates it at write time; a schema-level requirement would move validation earlier.

### Epic 8 Scope in the Roadmap
`docs/roadmap.md` lists Epic 8 as `COMPLETE` with version `v0.8.0`. Summary: "Introduce a typed `EvidenceItem` Pydantic model to replace `Dict[str, Any]` in `EvidenceCluster.evidence_items`. Resolves TD-02."

### Governance Compliance
Per Rule 0 (Documentation-First), this epic document was committed to `main` and approved before implementation began. Per governance v2 lifecycle, this document now records the completed Epic 8 implementation.

## Problem Statement

`EvidenceCluster.evidence_items` is the last untyped data structure in the investigation pipeline. Every other pipeline boundary has a typed contract:

- Extractors → `Dict[str, Any]` (by convention, Epic 2)
- Correlation → `List[EvidenceCluster]` with untyped inner items (Epic 3 — TD-02)
- Timeline → `InvestigationTimelineSchema` with typed `TimelineEntrySchema` entries (Epic 4)
- Narrative → `NarrativeResult` with typed `ClaimResult` entries (Epic 5)
- MITRE → `StoryMitreMapping` ORM rows (Epic 6)

The absence of an inner schema at the correlation boundary means:

1. A malformed extractor dict (wrong field name, wrong type, missing required field) travels undetected through all four correlators and `EvidenceCluster.create()` before failing at `EvidencePersister.persist()`.
2. New extractors added in future epics have no type-level contract to implement against. They must manually ensure their dict matches the expected shape.
3. Code clarity: `ev.get("host_id")` in correlators relies on string keys that cannot be refactored, renamed, or traced by IDE tooling.
4. ADR-004 explicitly notes: "Until TD-02 is resolved, the `source_alert_id` preservation requirement is enforced by code review and this document rather than by the type system."

## Goals and Non-Goals

### Goals
- Introduce a typed inner schema for `EvidenceCluster.evidence_items` at the correlation output boundary.
- Move validation from persistence time to correlation time — catch malformed dicts earlier.
- Preserve the existing extractor contract (`BaseExtractor.extract()` returns `Dict[str, Any]`).
- Preserve all downstream consumer contracts (`TimelineAssembler`, `NarrativeEngine`, `MitreMapper`).
- Keep the existing DB schema intact. No migrations.
- Keep the existing `PersistedEvidence` named tuple intact.
- Update all correlators and `EvidencePersister` to use the new typed interface.
- Update all test files that construct evidence dicts or access `evidence_items`.
- Resolve TD-02 in full — mark as RESOLVED in `docs/project_state.md`.

### Non-Goals
- Do not change `BaseExtractor`, any concrete extractor, or `EvidenceExtractorFactory`. Extractors remain dict-producing by design.
- Do not change `TimelineAssembler`, `NarrativeEngine`, `MitreMapper`, or any Epic 4-6 consumer. They interact with `PersistedEvidence` and `InvestigationTimelineSchema`, not with `evidence_items` directly.
- Do not add a new DB table, column, or migration.
- Do not change the `Evidence` ORM model or any SQLAlchemy mapping.
- Do not introduce client-side UUID assignment at the extractor or correlation level (per ADR-006 deferral).
- Do not add new operators or matching logic to the MITRE rule system.
- Do not change `EvidenceCluster.create()` signature — it retains `(cls, correlation_type, correlation_key, items)`.
- Do not rewrite correlator logic — only the field access pattern changes from `ev.get("host_id")` to `item.host_id`.

## Existing Implementation Analysis

### EvidenceCluster Definition
`backend/app/schemas/correlation.py:12-25`:
```python
class EvidenceCluster(BaseModel):
    cluster_id: str
    correlation_type: CorrelationType
    correlation_key: str
    evidence_items: List[Dict[str, Any]]

    @classmethod
    def create(cls, correlation_type, correlation_key, items):
        return cls(
            cluster_id=str(uuid.uuid4()),
            correlation_type=correlation_type,
            correlation_key=correlation_key,
            evidence_items=items
        )
```

### Evidence Dict Contract (current, enforced by convention)
Produced by `BaseExtractor.extract()` (`backend/app/engine/investigation/extractors/base.py:21-32`):

| Field | Type | Nullable | Source |
|---|---|---|---|
| `source_alert_id` | `uuid.UUID` (or `str`) | No | Injected by `EvidenceExtractorFactory` |
| `type` | `EvidenceType` | No | `self.evidence_type` |
| `timestamp` | `datetime` | No | `_extract_timestamp()` |
| `host_id` | `Optional[str]` | Yes | `_extract_host_id()` |
| `user_id` | `Optional[str]` | Yes | `_extract_user_id()` |
| `process_name` | `Optional[str]` | Yes | `_extract_process_name()` |
| `ip_address` | `Optional[str]` | Yes | `_extract_ip_address()` |
| `file_path` | `Optional[str]` | Yes | `_extract_file_path()` |
| `hash` | `Optional[str]` | Yes | `_extract_hash()` |
| `data` | `Dict[str, Any]` | No (default `{}`) | `_extract_data()` |

### EvidencePersister Consumption
`backend/app/engine/investigation/timeline/persister.py:56-62,88-98`:
```python
for ev in cluster.evidence_items:
    if not ev.get("source_alert_id"):
        raise ValueError(...)
    key = (str(ev["source_alert_id"]), str(ev["type"]), ev["timestamp"], str(ev.get("host_id", "")))
    ...
    instance = Evidence(
        source_alert_id=ev_dict["source_alert_id"],
        type=ev_dict["type"],
        timestamp=ev_dict["timestamp"],
        host_id=ev_dict.get("host_id"),
        user_id=ev_dict.get("user_id"),
        ...
    )
```

### Correlator Consumption
Every correlator accesses evidence items by dict keys via `.get()` or subscript:

| Correlator | File | Access Pattern |
|---|---|---|
| `HostCorrelator` | `correlation/host.py:20,27,36` | `ev.get("host_id")`, `ev["timestamp"]` |
| `UserCorrelator` | `correlation/user.py:14,20` | `ev.get("user_id")`, `ev["timestamp"]` |
| `IOCCorrelator` | `correlation/ioc.py:16-22,26,32` | `ev.get("ip_address")`, `ev.get("hash")`, `ev["timestamp"]` |
| `AttackChainCorrelator` | `correlation/chain.py:24,29,45` | `ev.get("host_id")`, `ev["timestamp"]`, `ev1["type"]` |

### Files That Would Be Affected

| File | Nature of Change | Classification |
|---|---|---|
| `backend/app/schemas/correlation.py` | Add `EvidenceItem` model, change `evidence_items` type annotation. | Core change |
| `backend/app/engine/investigation/correlation/host.py` | Access item fields as attributes instead of dict keys. | Mechanical |
| `backend/app/engine/investigation/correlation/user.py` | Same. | Mechanical |
| `backend/app/engine/investigation/correlation/ioc.py` | Same. | Mechanical |
| `backend/app/engine/investigation/correlation/chain.py` | Same. | Mechanical |
| `backend/app/engine/investigation/timeline/persister.py` | Access `EvidenceItem` attributes instead of dict `.get()`. | Mechanical |
| `backend/app/tests/test_correlation.py` | Construct `EvidenceItem` in `sample_evidence` fixture. | Test update |
| `backend/app/tests/test_narrative.py` | Construct `EvidenceItem` in `_setup_evidence` helper. | Test update |
| `backend/app/tests/test_mitre_mapping.py` | Construct `EvidenceItem` in `_setup_story_with_evidence` helper. | Test update |
| `backend/app/tests/test_timeline.py` | Construct `EvidenceItem` in inline cluster fixtures. | Test update |

### Unaffected Files (confirmed by root cause analysis)

- `backend/app/engine/investigation/extractors/*.py` — Extractors remain dict-producing.
- `backend/app/engine/investigation/extractor.py` — Factory remains dict-routing.
- `backend/app/engine/investigation/correlator.py` — `CorrelationEngine` passes `List[Dict]` to correlators; the list type changes but the engine only aggregates results.
- `backend/app/engine/investigation/timeline/assembler.py` — Consumes `PersistedEvidence` which carries `original_dict` (unchanged).
- `backend/app/engine/investigation/timeline/engine.py` — Orchestrates components, no direct item access.
- `backend/app/engine/investigation/narrative/*.py` — Consumes `InvestigationTimelineSchema` only.
- `backend/app/engine/investigation/mitre/*.py` — Queries DB directly.
- `backend/app/models/*.py` — No ORM changes.
- `backend/app/schemas/timeline.py` — `PersistedEvidence` and `TimelineEntrySchema` unchanged.

## Candidate Solutions

### Option A — Validation-Only Approach

#### Description
Add a validation function that checks evidence dicts at the correlation boundary without introducing a new type. This function is called at the top of each correlator's `correlate()` method and at `EvidenceCluster.create()`. It validates that every required key is present and has the expected type. The `evidence_items` type annotation remains `List[Dict[str, Any]]`.

#### Advantages
- Minimal code change. No new Pydantic model. No type annotation changes.
- No extractor changes. No `EvidencePersister` changes.
- All correlators remain structurally identical — only a one-line validation call is added.
- Backward compatible: existing tests that construct `Dict[str, Any]` continue to work.
- Zero migration effort.

#### Disadvantages
- Type annotation remains `List[Dict[str, Any]]`. No IDE support for field names. No refactoring support.
- Validation function is a separate concern from the type system. A new developer can still pass arbitrary dicts without compile-time feedback.
- `evidence_items` is still untyped at the Pydantic level. Downstream consumers (like `EvidencePersister`) must still use `ev.get()` and `ev["key"]` with string literals.
- Does not fully resolve TD-02 wording ("no inner schema").

---

### Option A+ — Validation Schema Only

#### Description
Introduce `EvidenceItem` as a Pydantic validation schema, but continue passing raw dictionaries throughout the pipeline. The `EvidenceItem` model is used only for validation, while `EvidenceCluster.evidence_items` preserves the `List[Dict[str, Any]]` annotation.

#### Advantages
- Better validation than pure Option A.
- Reuses Pydantic validation logic for coercion and detailed error messages.
- Limited implementation effort.

#### Disadvantages
- Introduces schema maintenance burden similar to Option B.
- Does not provide downstream type safety.
- Retains raw dictionary contracts.
- Adds abstraction without fully utilizing it.

---

### Option B — Typed EvidenceItem Contract

#### Description
Introduce a `EvidenceItem` Pydantic model in `schemas/correlation.py` that mirrors the `Evidence` ORM model's column fields (without ORM). Change `EvidenceCluster.evidence_items` from `List[Dict[str, Any]]` to `List[EvidenceItem]`. Each correlator constructs `EvidenceItem(...)` from the extractor dict before passing to `EvidenceCluster.create()`. `EvidencePersister` reads typed attributes.

#### Advantages
- Fully resolves TD-02 and removes reliance on convention-based evidence contracts.
- Aligns the correlation layer with the existing typed architecture used throughout the Timeline and Narrative engines.
- Provides stronger long-term learning value for the project.
- Improves maintainability and refactoring safety.
- Resolves ADR-004's type-system enforcement requirement.

#### Disadvantages
- Larger implementation scope.
- Additional schema synchronization responsibility (TD-15).
- Requires updates across correlation and test layers.

---

### Option C — Full Typed Pipeline

#### Description
Replace `List[Dict[str, Any]]` with `List[EvidenceItem]` as in Option B, but additionally change `BaseExtractor.extract()` to return an `EvidenceItem` instead of `Dict[str, Any]`, add an `id` field, and change `PersistedEvidence.original_dict` to hold the typed object.

#### Advantages
- End-to-end type safety. No dict escape hatches anywhere in the pipeline.
- Single source of truth for the evidence contract.

#### Disadvantages
- Changes `BaseExtractor.extract()` return type (Epic 2 core contract), violating feature freeze.
- Highest migration effort (2-3 days).
- Breaks backward compatibility across existing test fixtures.

## Design Decision

**Option A → Rejected**
While this solves the late-validation failure mode, it leaves the underlying contract untyped and therefore only partially addresses TD-02.

**Option A+ → Rejected**
The approach combines much of the maintenance cost of Option B while retaining many of the limitations of Option A, adding an abstraction without fully utilizing it.

**Option C → Rejected**
The scope is too large and requires modifying core Epic 2 extractors, which violates the Epics 1-5 feature freeze.

**Option B → Approved**
Although Option B requires more implementation effort, Epic 8 exists specifically to address the absence of an inner schema and convention-based evidence contracts. Option B is the only option that fully resolves the stated technical debt item and aligns the correlation layer with the broader typed architecture already used elsewhere in the system. For Aranetra, a learning-oriented security engineering platform, we intentionally selected Option B because it exposes the project to stronger typing, schema design, validation boundaries, and contract-driven architecture, accepting TD-15 as a conscious tradeoff.

## Implementation Summary

### Architecture
The selected solution (Option B) introduced typed evidence items at the correlation boundary. Conversion from extractor dicts to the typed representation now happens at the `CorrelationEngine` gateway. `EvidenceCluster.evidence_items` carries typed items, and `EvidencePersister` reads typed attributes.

### Implementation outcome
1. `EvidenceItem` Pydantic model was added to `backend/app/schemas/correlation.py`.
2. `EvidenceCluster.evidence_items` was updated to `List[EvidenceItem]`.
3. `CorrelationEngine` now converts extractor dicts to `EvidenceItem` objects at the gateway.
4. All correlators were migrated to the typed contract.
5. `EvidencePersister` was migrated to read typed attributes and preserve `original_dict` via `model_dump(mode='python')`.
6. Unknown extractor fields were verified to survive the full round trip through `PersistedEvidence.original_dict`.
7. TD-02 was resolved and recorded in `docs/project_state.md` and `docs/roadmap.md`.
8. TD-15 was accepted and recorded as the schema synchronization tradeoff in `docs/project_state.md` and `docs/decisions.md`.

### Files touched
- `backend/app/schemas/correlation.py`
- `backend/app/engine/investigation/correlation/host.py`
- `backend/app/engine/investigation/correlation/user.py`
- `backend/app/engine/investigation/correlation/ioc.py`
- `backend/app/engine/investigation/correlation/chain.py`
- `backend/app/engine/investigation/timeline/persister.py`
- `backend/app/tests/test_correlation.py`
- `backend/app/tests/test_narrative.py`
- `backend/app/tests/test_mitre_mapping.py`
- `backend/app/tests/test_timeline.py`

### Documentation updates completed
- `docs/project_state.md` — TD-02 marked as RESOLVED. Next milestone remains Epic 9.
- `docs/roadmap.md` — Epic 8 marked COMPLETE.
- `docs/decisions.md` — ADR-009 added and aligned with the implementation.

## Verification
### Unit tests
- Verified that `EvidenceItem` accepts valid extractor output and constructs correctly.
- Verified that `EvidenceItem` rejects missing `source_alert_id` (Pydantic validation).
- Verified that `EvidenceItem` rejects invalid `EvidenceType` values.
- Verified that `EvidenceCluster.evidence_items` accepts `List[EvidenceItem]`.
- Verified that existing correlation behavior remained unchanged after fixture migration.
- Verified that `EvidencePersister` correctly reads typed `EvidenceItem` attributes.

### Integration tests
- No new integration tests required for the schema change itself. Existing integration tests cover the full pipeline and will continue to work once fixtures are updated.

### Validation
- 120 non-integration tests passed.
- 0 non-integration failures.
- Integration tests remain dependent on PostgreSQL (TD-04).

## Open Questions

1. **Where should the dict-to-EvidenceItem conversion occur?** In each correlator (before `EvidenceCluster.create()`) or in `EvidenceCluster.create()` itself? The former keeps correlators aware of the schema; the latter would require `EvidenceCluster.create()` to accept both dicts and `EvidenceItem` objects.

2. **Should `EvidenceItem` include a pre-persistence `id` field?** Adding `id: uuid.UUID = Field(default_factory=uuid.uuid4)` would enable cross-referencing evidence items before DB write, but reopens ADR-006's deferred discussion about client-side UUID assignment. This would expand Epic 8 scope into ADR-006 territory.

3. **Should `source_alert_id` be a `uuid.UUID` or `str` in `EvidenceItem`?** The extractors currently pass it as `str(uuid)` (from `EvidenceExtractorFactory`). The `Evidence` ORM model uses `UUID(as_uuid=True)`. The type must match Pydantic's coercion rules.

4. **Should `EvidenceItem.data` have a default of `{}` or be required?** `BaseExtractor.extract()` always includes `data` (even if empty dict). `EvidencePersister` defaults to `{}`. The `Evidence` ORM model defaults to `dict`. Aligning `EvidenceItem` with the strictest contract (required, non-null) would provide the strongest validation but requires changes to any code path that might omit `data`.

5. **Should this epic introduce an explicit `EvidenceItem` factory method on `BaseExtractor`** (e.g. `BaseExtractor.to_evidence_item()`) to avoid duplicating the field mapping across all correlators? This would create a coupling between `BaseExtractor` (Epic 2) and `EvidenceItem` (Epic 8), which Option B explicitly avoids.

6. **Does the `PersistedEvidence.original_dict` escape hatch need to be replaced?** Currently it stores the original `Dict[str, Any]` for `TimelineAssembler` to read. If `EvidencePersister` receives `EvidenceItem` objects, `original_dict` would need to derive from `item.model_dump()`. This is a minor change but affects `schemas/timeline.py`.

## Risks

| Risk | Likelihood | Impact | Mitigation |
|---|---|---|---|
| **Scope creep into ADR-006 territory** | Medium | High | Explicitly mark pre-persistence UUID assignment as NON-GOAL. Document in Open Questions but keep out of implementation scope. |
| **Breaking existing tests** | Medium | Medium | All four test files must be updated in lockstep. Each test that constructs evidence dicts must switch to `EvidenceItem`. Run full test suite before committing. |
| **Option B still leaves `PersistedEvidence.original_dict` untyped** | Certain | Low | This is an intentional escape hatch. The `original_dict` is internal to the persister-assembler boundary and carries the DB-assigned `evidence_id` which `EvidenceItem` does not have. A future epic can address this. |
| **Integration test failures block validation** | High | Medium | Integration test blockers are independent of Epic 8. They exist for all test files and are tracked as TD-04. Epic 8 validation can proceed on the non-integration suite alone. |
| **Pydantic v1/v2 compatibility** | Low | Low | Both Pydantic versions support `BaseModel` with the same field syntax. The current codebase uses Pydantic v2 (evidenced by `model_dump()` not being used — but the `Field` import works in both). Use `from pydantic import BaseModel, Field` which is identical in v1 and v2. |

## Technical Debt Introduced

| ID | Severity | Description | Location |
|---|---|---|---|
| TD-15 | LOW | `EvidenceItem` Pydantic schema must remain structurally aligned with the `Evidence` ORM model. If the model gains or loses columns in a future migration, `EvidenceItem` must be updated in lockstep. | `schemas/correlation.py` |

## Completion Checklist

- [x] `docs/epics/epic_08_evidence_item_schema.md` exists and is committed to `main`
- [x] `docs/decisions.md` contains ADR-009 for EvidenceItem design
- [x] `docs/roadmap.md` updated to reflect Epic 8 status
- [x] `EvidenceItem` Pydantic model added to `backend/app/schemas/correlation.py`
- [x] `EvidenceCluster.evidence_items` type annotation updated
- [x] All correlators updated to construct `EvidenceItem` objects
- [x] `EvidencePersister` updated to read `EvidenceItem` attributes
- [x] Test fixtures in `test_correlation.py`, `test_narrative.py`, `test_mitre_mapping.py`, `test_timeline.py` updated
- [x] Full non-integration test suite passes (`120` tests, `0` failures)
- [x] Existing integration tests remain dependent on PostgreSQL (TD-04)
- [x] No DB schema changes introduced
- [x] `docs/project_state.md` — TD-02 marked as RESOLVED
- [x] `docs/roadmap.md` — Epic 8 marked COMPLETE
- [x] `docs/decisions.md` aligned with ADR-009
- [x] Closure summary records the final test outcome

## Approval
**Reviewer:** Principal Software Architect

**Date:** 2026-06-14

**MR:** Pre-implementation Design Approval

## Closure Summary
Epic 8 is complete and synchronized with the implemented state. `EvidenceItem` was introduced, the correlation gateway conversion boundary was implemented, correlators and `EvidencePersister` were migrated to the typed contract, unknown extractor fields were verified to survive the full round trip, TD-02 was resolved, and TD-15 was accepted as the documented schema synchronization tradeoff.

Verification summary:
- 120 non-integration tests passed.
- 0 non-integration failures.
- Integration tests remain dependent on PostgreSQL (TD-04).
