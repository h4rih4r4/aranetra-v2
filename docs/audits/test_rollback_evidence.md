# Epic 6 Readiness Assessment — MITRE ATT&CK Mapping

Generated: 2026-06-12

---

## Prompt

Perform an Epic 6 readiness assessment. Read all governance and project docs, inspect MITRE-related models/schemas/code, and determine deliverables, existing assets, dependencies, open questions, risks, technical debt, and whether a design document exists.

---

## Process

### Step 1: Read all four governance/project documents

Files read:
- `docs/project_state.md` — current version, active work, technical debt
- `docs/roadmap.md` — epic list, Epic 6 status
- `docs/decisions.md` — ADRs, especially ADR-007 references to Epic 6
- `docs/governance_rules.md` — Rule 0 (Documentation First), Rule 1 (Epic Lifecycle)

### Step 2: Search for all MITRE-related code

Searched for: `StoryMitreMapping`, `mitre_mappings`, `technique_id`, `MITRE` across all Python and Markdown files.

### Step 3: Read the StoryMitreMapping model and Alembic migration

Files read:
- `backend/app/models/attack_story.py` — StoryMitreMapping class (lines 61–72)
- `backend/alembic/versions/001_initial_schema.py` — story_mitre_mappings table (lines 85–92)

### Step 4: Check for existing Epic 6 design document

Glob result: `docs/epics/epic_06*` — **0 files found**. No design document exists.

### Step 5: Compile findings

---

## Current State

- **Current version:** `v0.5.0` (Epic 5 complete)
- **Epic 6 status:** `📄 NEEDS EPIC DOC` (per `roadmap.md` line 75)
- **Epic 6 target version:** `v0.6.0`
- **Epic 6 design document:** Does not exist (`docs/epics/epic_06_mitre_mapping.md` not found)
- **Governance Rule 0:** No design or implementation work may begin until the epic document exists on `main`
- **Epic 6 is explicitly blocked** by governance until the design document is created

---

## Existing Assets

### Database Table: `story_mitre_mappings` (Already Created)

**Schema (from `001_initial_schema.py` lines 85–92):**
```sql
CREATE TABLE story_mitre_mappings (
    id            UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    story_id      UUID NOT NULL REFERENCES attack_stories(id),
    technique_id  VARCHAR(20) NOT NULL,    -- e.g. T1059.001
    confidence    FLOAT NOT NULL,
    evidence_ids  ARRAY(UUID) NOT NULL     -- Provenance array
);
```

**ORM Model (from `attack_story.py` lines 61–72):**
```python
class StoryMitreMapping(Base):
    __tablename__ = 'story_mitre_mappings'
    id = Column(UUID, primary_key=True, default=uuid.uuid4)
    story_id = Column(UUID, ForeignKey('attack_stories.id'), nullable=False)
    technique_id = Column(String(20), nullable=False)  # e.g. T1059.001
    confidence = Column(Float, nullable=False)
    evidence_ids = Column(ARRAY(UUID), nullable=False)  # Provenance
    story = relationship("AttackStory", back_populates="mitre_mappings")
```

**Relationship:**
- `AttackStory.mitre_mappings` — one-to-many → `StoryMitreMapping`, cascade `all, delete-orphan`
- Defined in `attack_story.py` line 46

**Indexes:** None on `story_mitre_mappings` (may need one on `story_id` for query performance)

### Existing Test Coverage

| Test | File | What it verifies |
|------|------|------------------|
| `test_story_mitre_mapping` | `test_models.py` line 79 | Can construct a `StoryMitreMapping` ORM instance |
| `test_story_persister_does_not_write_mitre_mappings` | `test_narrative.py` line 311 | `StoryPersister` does NOT populate `story_mitre_mappings` |
| `test_no_mitre_mappings_created` | `test_narrative.py` line 483 | After Epic 5 pipeline, zero `StoryMitreMapping` rows exist |

**All three tests confirm:** the table exists, the ORM model works, and Epic 5 correctly leaves it empty for Epic 6 to populate.

### Governance Documentation References

| Document | What it says about Epic 6 |
|----------|--------------------------|
| `roadmap.md` line 74–78 | Epic 6 — MITRE ATT&CK Mapping, status `NEEDS EPIC DOC`, target `v0.6.0` |
| `project_state.md` line 131–139 | Active Work section: Epic 6, NEEDS EPIC DOC, no branch, no epic doc |
| `decisions.md` line 177 | ADR-007: "StoryPersister must not write to story_mitre_mappings. MITRE mapping is Epic 6 scope." |
| `epic_05_ai_narrative_engine.md` line 39 | Goal 10: "Leave StoryMitreMapping rows empty. MITRE mapping is the responsibility of Epic 6." |

---

## Dependencies

### Upstream Data (Produced by Epic 4 and Epic 5)

| Data | Source | How Epic 6 Accesses It |
|------|--------|----------------------|
| `AttackStory.id` | Epic 5 via `StoryPersister.persist()` | `story_mitre_mappings.story_id` FK |
| `AttackStory.narrative` | Epic 5 via `RuleBasedAIClient.generate()` | Read to understand attack context |
| `AttackStory.severity` | Epic 5 | Read to inform technique confidence |
| `StoryEvidence.evidence_id` | Epic 5 via `StoryPersister.persist()` | FK to `evidence.id` |
| `StoryEvidence.sequence_order` | Epic 5 | Chronological context |
| `StoryReasoning.claim` | Epic 5 | Narrative claims to map to techniques |
| `StoryReasoning.supporting_evidence_ids` | Epic 5 | Evidence IDs backing each claim |
| `Evidence.type` | Epic 4 via `EvidencePersister.persist()` | Core input for technique selection (TD-09 workaround) |
| `Evidence.process_name`, `ip_address`, `file_path`, `hash`, `data` | Epic 4 via extractors | Detailed evidence fields for technique discrimination |
| `Evidence.source_alert_id` | Epic 1 | Provenance chain |

### Key Constraint from TD-09

Epic 6 **cannot** use `cluster_ids` for technique selection because they are not persisted. Epic 6 must derive technique context from:
- `Evidence.type` (process, network, file, registry)
- `StoryReasoning.claim` text
- `StoryEvidence.sequence_order` (temporal ordering)
- `Evidence.data` JSONB (detailed fields like `command_line`, `destination_ip`)

This is explicitly documented in:
- `decisions.md` line 187: "Epic 6 cannot reconstruct correlation dimension context from the `evidence` table alone because `cluster_ids` are discarded (TD-09)"
- `epic_05_ai_narrative_engine.md` line 773: R-07 "Epic 6 must derive correlation context from `evidence.type` alone"

---

## Open Questions

### Must Resolve Before Implementation

| ID | Question | Context |
|----|----------|---------|
| OQ-1 | Should Epic 6 use a static MITRE ATT&CK mapping table, or an external API? | A static table is simpler and deterministic (consistent with `RuleBasedAIClient` philosophy). An external API (e.g., MITRE's CTID) adds complexity. |
| OQ-2 | What is the confidence derivation formula for technique mapping? | Each `StoryMitreMapping.confidence` must be derived from evidence type, claim text, and supporting evidence count. Formula TBD. |
| OQ-3 | Should `evidence_ids` in `StoryMitreMapping` be populated from `StoryReasoning.supporting_evidence_ids`, or from a separate mapping? | The provenance chain requires `evidence_ids` to reference real `evidence.id` PKs. Source: either the reasoning's `supporting_evidence_ids` or a new mapping step. |
| OQ-4 | Should `story_mitre_mappings` get a `technique_name` column for human readability? | Current schema only has `technique_id` (e.g., T1059.001). Analysts may need the technique name (e.g., "Command and Scripting Interpreter: PowerShell"). |
| OQ-5 | Should Epic 6 populate `AttackStory.status` from `draft` to `reviewing` after MITRE mapping? | ADR-007 sets status to `draft`. Epic 6 could advance it, or leave status changes to the analyst workflow. |
| OQ-6 | Should `story_mitre_mappings` have an index on `story_id` for query performance? | Currently no index exists on `story_mitre_mappings`. Queries by `story_id` will be slow without one. |

### Resolved by Existing Decisions

| ID | Decision | Source |
|----|----------|--------|
| R-01 | `StoryPersister` must not write to `story_mitre_mappings` | ADR-007, line 177 |
| R-02 | `story_mitre_mappings` table schema already exists from `001_initial` | `001_initial_schema.py` line 85 |
| R-03 | Epic 6 must not modify `StoryMitreMapping` ORM model | `epic_05` §Existing Contracts |
| R-04 | `cluster_ids` are not available; use `evidence.type` instead | TD-09, ADR-007 OQ-01 |

---

## Risks

| ID | Severity | Risk | Mitigation |
|----|----------|------|------------|
| R-01 | HIGH | No MITRE technique knowledge base exists in the codebase. Epic 6 must either embed a static mapping table or integrate an external service. | Recommend static mapping for v0.6.0 (deterministic, no external dependency). Defer external API to Epic 10. |
| R-02 | MEDIUM | TD-09: `cluster_ids` not available. Epic 6 must derive technique context from `evidence.type` alone, which is less precise than using attack chain cluster context. | Accept for v0.6.0. `evidence.type` is sufficient for broad technique selection (e.g., process → T1059, network → T1071). Document as known limitation. |
| R-03 | MEDIUM | `evidence_ids` in `StoryMitreMapping` is an `ARRAY(UUID)` with no DB-level FK enforcement (same pattern as TD-08). Phantom UUIDs could break provenance. | Validate `evidence_ids` in the mapping engine before insert. Add integration test verifying provenance chain integrity. |
| R-04 | LOW | `story_mitre_mappings` has no index on `story_id`. Queries by story will scan the full table. | Add index in Alembic migration `002_mitre_schema` if query performance matters. |
| R-05 | LOW | Technique confidence derivation is subjective. Different approaches (rule-based, ML, LLM) may produce different results. | Accept for v0.6.0. Use rule-based confidence derivation consistent with `RuleBasedAIClient` philosophy. |

---

## Technical Debt Impact

### Resolved by Epic 6

| ID | Description | How Resolved |
|----|-------------|-------------|
| TD-09 | `cluster_ids` not persisted; correlation context lost after session | Partially resolved: Epic 6 derives technique context from `evidence.type` + `StoryReasoning.claim` text. Full resolution requires a future refactor epic. |

### Introduced by Epic 6

| ID | Severity | Description |
|----|----------|-------------|
| TD-10 | LOW | Static MITRE mapping table is limited to known techniques. New ATT&CK techniques require code changes. External API integration deferred to Epic 10. |
| TD-11 | LOW | `story_mitre_mappings.evidence_ids` has no DB-level FK enforcement (same pattern as TD-08). Application-level validation only. |

### Not Resolved (Carried Forward)

| ID | Severity | Description |
|----|----------|-------------|
| TD-01 | HIGH | `auth` and `dns` extractors missing |
| TD-02 | MEDIUM | `evidence_items` untyped in `EvidenceCluster` |
| TD-05 | LOW | `AttackChainCorrelator` only evaluates 2-stage rules |
| TD-07 | LOW | `RuleBasedAIClient` quality lower than future LLM |
| TD-08 | LOW | `supporting_evidence_ids` lacks DB-level FK enforcement |

---

## Recommended Epic 6 Design

### Goal

Map `AttackStory` evidence to MITRE ATT&CK techniques. Populate `StoryMitreMapping` rows with `technique_id`, `confidence`, and `evidence_ids` provenance arrays.

### Scope

1. **MITRE Technique Mapper** — A new engine component that reads `AttackStory` + `StoryEvidence` + `StoryReasoning` + `Evidence` and produces `StoryMitreMapping` rows.
2. **Static Technique Table** — A JSON/Python mapping of `EvidenceType` + evidence fields → MITRE technique IDs.
3. **Confidence Derivation** — Rule-based confidence scoring per technique.
4. **Persistence** — `StoryMitreMapper` writes to `story_mitre_mappings` via the existing session.
5. **Provenance** — Each `StoryMitreMapping.evidence_ids` must reference valid `evidence.id` PKs.
6. **No new DB tables or migrations** — `story_mitre_mappings` already exists.

### Module Layout (Proposed)

```
backend/app/engine/investigation/
    mitre/
        __init__.py
        engine.py          # MitreMappingEngine — orchestrator
        mapper.py          # TechniqueMapper — static mapping rules
        persister.py       # MitrePersister — writes StoryMitreMapping rows
backend/app/tests/
    test_mitre.py          # Unit and integration tests
```

### Key Design Decisions Required

| Decision | Options | Recommendation |
|----------|---------|----------------|
| Mapping source | Static JSON table vs. external API | Static JSON (deterministic, no external dep) |
| Input | `AttackStory` + `StoryEvidence` + `Evidence` | Query by `story_id`, join through `story_evidence` → `evidence` |
| Output | List of `StoryMitreMapping` rows | One row per technique per story |
| Confidence formula | Rule-based (evidence type weight × claim confidence) | Arithmetic: `evidence_type_weight × claim_confidence` |
| Provenance | `evidence_ids` from `StoryReasoning.supporting_evidence_ids` | Use the existing provenance chain |

### Session Contract

Same as Epic 5 (ADR-007): single session, single transaction. `MitreMappingEngine` accepts a session, flushes but does not commit. Caller owns the transaction.

---

## Approval Readiness

### Governance Prerequisites

| Requirement | Status |
|-------------|--------|
| Epic document exists at `docs/epics/epic_06_mitre_mapping.md` | **NOT MET** — file does not exist |
| Epic document committed to `main` | **NOT MET** |
| All required sections present (Status, Goal, Background, Design, Implementation, Test Plan, Open Questions, Technical Debt, Completion Checklist, Approval) | **NOT MET** |
| ADR entry in `docs/decisions.md` for Epic 6 | **NOT MET** |
| `docs/roadmap.md` updated to `DESIGN REVIEW` | **NOT MET** (currently `NEEDS EPIC DOC`) |
| Written approval in `## Approval` section | **NOT MET** |

### Verdict

**NOT READY for implementation.** Governance Rule 0 blocks all work until `docs/epics/epic_06_mitre_mapping.md` exists on `main` with written approval.

### Recommended Next Steps

1. Create `docs/epics/epic_06_mitre_mapping.md` following the governance template (all 10 required sections)
2. Add ADR-008 to `docs/decisions.md` covering: static technique mapping, confidence derivation, session contract
3. Update `docs/roadmap.md` to `DESIGN REVIEW`
4. Obtain written approval
5. Open feature branch `epic/6-mitre-mapping`
