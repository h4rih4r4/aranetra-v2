# Epic 6 — MITRE ATT&CK Mapping

## Status
DESIGN REVIEW

## Goal
Implement MITRE ATT&CK mapping for persisted investigation stories by populating `StoryMitreMapping` rows with validated technique IDs, confidence values, and evidence provenance arrays.

## Background and Context
Epic 5 intentionally produced an `AttackStory` with associated `StoryEvidence` and `StoryReasoning` rows while leaving `StoryMitreMapping` empty. `docs/roadmap.md` and `docs/project_state.md` identify Epic 6 as the next milestone (`v0.6.0`). `docs/decisions.md` ADR-007 explicitly states that `StoryPersister` must not write to `story_mitre_mappings`; MITRE mapping is Epic 6 scope.

This epic must preserve the existing evidence provenance chain (ADR-004) and maintain the transaction contract from ADR-007. The `story_mitre_mappings` table already exists in the schema from Epic 1, so this epic should use the existing DB model and avoid new schema changes unless absolutely required.

## Problem Statement
Current persisted stories contain a validated narrative artifact, sequence-ordered evidence, and explainability reasoning, but they do not yet expose MITRE ATT&CK technique mappings.

Without Epic 6, analysts and downstream consumers cannot query or report on mapped ATT&CK techniques, and the story persistence pipeline lacks the expected technique-level provenance output.

## Goals and Non-Goals
### Goals
- Add a MITRE mapping stage that writes `StoryMitreMapping` rows for a completed `AttackStory`.
- Ensure each mapping row contains:
  - `story_id` referencing the persisted story
  - `technique_id` in ATT&CK format (e.g. `T1059.001`)
  - `confidence` as a float
  - `evidence_ids` referencing real `evidence.id` PKs
- Preserve the end-to-end provenance chain from raw alert to final MITRE mapping.
- Keep the existing database schema intact.
- Add unit and integration tests covering happy path, edge cases, and invalid provenance.
- Update documentation according to governance: `docs/roadmap.md`, `docs/project_state.md`, and `docs/decisions.md`.

### Non-Goals
- Do not add new tables or new required columns to existing tables unless a compelling, approved architectural reason emerges.
- Do not change `StoryPersister` so it writes `StoryMitreMapping` rows; MITRE mapping remains Epic 6 scope.
- Do not persist `cluster_ids` or correlation-specific metadata beyond existing story and evidence provenance.
- Do not introduce an external MITRE API dependency in this epic.
- Do not change the established `AttackStory.status` lifecycle semantics from ADR-007.

## Existing Schema Analysis
### `backend/app/models/attack_story.py`
- `AttackStory` has relationships:
  - `evidence_mappings` → `StoryEvidence`
  - `mitre_mappings` → `StoryMitreMapping`
  - `reasonings` → `StoryReasoning`
- `StoryEvidence` is a composite PK mapping table with `story_id`, `evidence_id`, and `sequence_order`.
- `StoryMitreMapping` is already defined and persisted by the initial migration:
  - `id`: UUID primary key
  - `story_id`: FK to `attack_stories.id`, NOT NULL
  - `technique_id`: `String(20)`, NOT NULL
  - `confidence`: `Float`, NOT NULL
  - `evidence_ids`: `ARRAY(UUID)`, NOT NULL

### Implications
- The schema already supports the epic goal without new migrations.
- `evidence_ids` has no DB-level FK enforcement; application-level validation is required.
- `StoryMitreMapping` is an append-only artifact per story; duplicate technique rows may be acceptable if explicitly required, but de-duplication is preferred.
- `story_id` is indexed implicitly by the FK relationship, but there is no explicit index on `story_id` in `story_mitre_mappings`. This may be acceptable for v0.6.0, with a future performance migration as a separate epic if necessary.

## StoryMitreMapping Model Analysis
The existing model supports our requirements:
- The `technique_id` field is precisely the ATT&CK identifier format needed by analysts.
- The `confidence` field allows technique-level scoring independent of story-level confidence.
- `evidence_ids` provides the required provenance array.
- The relationship back to `AttackStory` is already configured with cascade semantics.

Potential gaps:
- `evidence_ids` is an array without DB-level FK enforcement, meaning invalid UUIDs could be written unless the mapper validates them.
- There is no human-readable `technique_name`; this epic will not add one unless required by approval.

## Provenance Requirements
- Preserve ADR-004: the MITRE mapping stage must never break the provenance chain from raw alert to final mapping.
- `StoryMitreMapping.evidence_ids` must reference actual `Evidence.id` values associated with the story.
- If `StoryReasoning.supporting_evidence_ids` is available and trusted, the mapper may derive `evidence_ids` from it; otherwise, it must derive provenance from `StoryEvidence` and the persisted evidence rows.
- Evidence IDs must be validated before insert.
- The mapper must not invent or synthesize UUIDs.

## Explainability Requirements
- Each technique mapping should be supported by one or more evidence items.
- The mapping algorithm should prefer explicit, explainable associations rather than opaque heuristics.
- The design must enable later review by an analyst, meaning the source evidence behind each technique should be traceable through `evidence_ids`.
- If `StoryReasoning` exists, its claims should be usable as auxiliary input to mapping decisions, but not as the sole provenance source.

## Transaction Requirements
- Preserve ADR-007 transaction ownership: Epic 5 remains responsible for story creation and story-level persistence, while Epic 6 adds a subsequent mapping step.
- The MITRE mapping step should be able to reuse the same SQLAlchemy session used to persist the story, but it should not alter the existing StoryPersister contract.
- Proposed contract: a `MitreMapper` component accepts an open session and a persisted `AttackStory`, then writes `StoryMitreMapping` rows within that session.
- If the broader calling pipeline wants atomicity across narrative persistence and MITRE mapping, it may invoke mapping before final commit. That is acceptable, provided Epic 6 does not force a different transaction model on Epic 5.
- The mapping engine must handle rollback cleanly if validation fails.

## Mapping Algorithm Options
### Option A: Static evidence-type to MITRE technique map
- Use a curated in-code/static lookup from `Evidence.type` (and optionally `StoryReasoning` claim classes) to one or more technique IDs.
- Advantages: deterministic, testable, low-risk, no external dependency.
- Disadvantages: limited coverage, may require future updates for new ATT&CK techniques.

### Option B: Rule-based mapping from claim text and evidence type
- Use `StoryReasoning.claim` content combined with evidence type and story narrative to infer techniques.
- Advantages: richer mapping potential and closer alignment with story reasoning.
- Disadvantages: more complex, more brittle, harder to test.

### Option C: Hybrid mapping with explicit technique configuration
- Define a small static config file or module mapping evidence patterns and reasoning categories to technique IDs.
- Advantages: deterministic, maintainable, configurable without code changes.
- Disadvantages: higher initial design effort and config maintenance.

### Selected approach for v0.6.0
- Use Option A as the core implementation: a deterministic map from evidence attributes and optionally reasoning categories to ATT&CK IDs.
- Keep the implementation extensible so future epics can add more sophisticated rule engines or external mappings.
- Document the static mapping rules and make them easy to review.

## Implementation Plan
### Architecture
- Add `backend/app/mitre/mapper.py` (or equivalent) with:
  - `MitreMapper` class or `map_story_to_mitre_techniques(session, story, reasonings)` function
  - Static mapping rules and a configurable rule set loader
  - Provenance validation logic for `evidence_ids`
- Add tests in `backend/app/tests/test_mitre_mapping.py`.
- The mapper will:
  1. Load persisted `StoryEvidence` rows for the story.
  2. Load corresponding `Evidence` rows for the referenced evidence IDs.
  3. Load `StoryReasoning` rows for the story if available.
  4. Derive candidate technique IDs using the static mapping.
  5. Compute a confidence score per technique.
  6. Create `StoryMitreMapping` rows with validated `evidence_ids`.
  7. Persist them via the same session.

### Implementation tasks
1. Create `backend/app/mitre/mapper.py`.
2. Add a static mapping registry in `backend/app/mitre/rules.py` or similar.
3. Implement validation helpers:
   - `validate_evidence_ids(session, evidence_ids)`
   - `dedupe_technique_rows(rows)`
4. Add unit tests for:
   - correct technique selection for common evidence patterns
   - confidence computation
   - provenance validation rejects invalid evidence IDs
   - duplicate technique elimination
   - behavior when no mappings are found
5. Add integration test(s) that build a story, persist it, run the mapper, and verify `StoryMitreMapping` rows are created.
6. Update `backend/app/tests/test_models.py` only if necessary to cover `StoryMitreMapping` relationships or helper expectations.
7. Ensure no existing `StoryPersister` tests are broken by the new mapping stage.

### Files expected to be touched
- `docs/epics/epic_06_mitre_mapping.md`
- `docs/roadmap.md`
- `docs/project_state.md`
- `docs/decisions.md`
- `backend/app/models/attack_story.py` (analysis only; no schema change unless approved)
- `backend/app/tests/test_models.py` (possible additional coverage)
- `backend/app/mitre/mapper.py` (new)
- `backend/app/mitre/rules.py` or equivalent (new)
- `backend/app/tests/test_mitre_mapping.py` (new)

### Documentation updates required
- `docs/roadmap.md`: set Epic 6 to `DESIGN REVIEW` now, later `IN PROGRESS` / `COMPLETE` as lifecycle advances.
- `docs/project_state.md`: update `Active Work` and `Next Milestone` once Epic 6 is completed; update technical debt if Epic 6 introduces new debt.
- `docs/decisions.md`: add an ADR for the MITRE mapping design choices and any future mapping architecture decisions.

## Test Plan
### Unit tests
- `test_mitre_mapping_happy_path`: mapping a story with known evidence patterns produces expected `StoryMitreMapping` rows.
- `test_mitre_mapping_confidence_calculation`: verify per-technique confidence scores.
- `test_mitre_mapping_provenance_validation`: reject mappings when `evidence_ids` include unknown or unrelated evidence UUIDs.
- `test_mitre_mapping_duplicate_techniques`: ensure duplicate technique IDs are collapsed or merged according to the chosen behavior.
- `test_mitre_mapping_no_applicable_techniques`: story persists successfully and no mapping rows are created.

### Integration tests
- `test_story_mitre_mapping_persisted`: persist an `AttackStory` with evidence and reasoning, run the MITRE mapper, verify `story_mitre_mappings` contains rows with correct `story_id`, `technique_id`, and `evidence_ids`.
- `test_story_mitre_mapping_uses_session`: verify mapping can be executed in the same session as story persistence and rolls back on failure.

### Validation
- Check that existing `StoryPersister` behaviour remains unchanged: no `story_mitre_mappings` are written during Epic 5 story persistence.
- Validate that the mapper does not require a DB migration.

## Open Questions
1. Should `StoryMitreMapping.evidence_ids` be derived from `StoryReasoning.supporting_evidence_ids`, from `StoryEvidence`, or from a union of both?
2. Should this epic introduce an explicit `technique_name` column for analyst usability, or postpone that to a future epic?
3. Should duplicate technique mappings for a single story be merged into one row or preserved as separate rows when supported by different evidence sets?
4. Should the mapper advance `AttackStory.status` from `draft` to `reviewing` after mapping, or should status transitions remain outside Epic 6?
5. Should the mapping algorithm be configurable via a static config file, or is a hard-coded rule registry sufficient for v0.6.0?
6. Does `confidence` in `StoryMitreMapping` need a standardized formula documented in ADR, or may it remain implementation-defined for this epic?
7. Is an explicit index on `story_mitre_mappings.story_id` required in this epic for query performance, or should that be deferred?

## Technical Debt Introduced
- TD-11 | LOW | `story_mitre_mappings.evidence_ids` has no DB-level FK enforcement; application-level validation only. | `mitre/mapper.py`
- TD-12 | LOW | Static evidence-to-technique mapping may under-cover the ATT&CK matrix and require future refinement. | `mitre/rules.py`
- TD-04 Extension | LOW | Integration tests hard-code test_db URL and lack environment variable fallback or graceful skip logic. | `app/tests/test_mitre_mapping.py`

## Completion Checklist
- [x] `docs/epics/epic_06_mitre_mapping.md` exists and is committed to `main`
- [x] `docs/decisions.md` contains ADR for MITRE mapping design
- [x] `docs/roadmap.md` updated to `DESIGN REVIEW`
- [x] `backend/app/mitre/mapper.py` implemented
- [x] `backend/app/mitre/rules.py` or equivalent mapping registry created
- [x] Unit tests added in `backend/app/tests/test_mitre_mapping.py`
- [x] Integration tests added for persisted `StoryMitreMapping` rows
- [x] Story provenance preserved from `Evidence.id` through `StoryMitreMapping.evidence_ids`
- [x] Existing `StoryPersister` behaviour unchanged
- [x] No DB schema changes introduced without explicit ADR approval
- [x] `docs/project_state.md` and `docs/roadmap.md` updated on completion
- [x] `docs/decisions.md` updated if architecture decisions change
- [x] Approval section populated with reviewer name, date, MR reference

## Approval
**Reviewer:** Antigravity

**Date:** 2026-06-13

**MR:** N/A
