# ADR-013 — Versioned Narratives and Investigation History

**Date:** 2026-06-18  
**Status:** PROPOSED  
**Epic:** Epic 10 — Multi-Alert Investigation Correlation  
**Supersedes:** N/A  
**Related ADRs:** ADR-005 (AI Narrative Engine), ADR-006 (Timeline Persistence Model), ADR-010 (REST API Layer), ADR-011 (Asynchronous Pipeline Architecture), ADR-012 (Investigation Ownership Model), ADR-014 (Investigation Lifecycle and State Management)

---

## Context

Aranetra v0.9.0 generates a single AI narrative per investigation at creation time. The narrative text is stored directly on the `AttackStory` record. When the investigation pipeline completes, that narrative is treated as the authoritative story. There is no history of prior narratives, no record of what changed, and no mechanism to explain why the platform's interpretation of an incident evolved.

Epic 10 introduces stateful, multi-alert investigations. Under ADR-012, eligible investigations in `active` or `investigating` state may absorb new evidence over time. Each successful evidence append triggers timeline reconstruction, narrative regeneration, and MITRE re-mapping. Severity and confidence may also change as the evidence set grows.

This creates a governance problem that neither ADR-012 nor ADR-014 resolves:

1. **Overwrite risk:** If the platform replaces the existing narrative in place, analysts lose the record of what they reviewed at triage time. Post-incident review and regulatory inquiry cannot reconstruct platform reasoning at each decision point.
2. **Forensic integrity:** Digital forensics and incident response practice require that analytical conclusions be traceable to the evidence available at the time they were formed. A single mutable narrative field violates chain-of-custody expectations for AI-generated analytical artifacts.
3. **Analyst trust:** SOC analysts must understand why a narrative changed. Silent overwrites erode confidence in the platform and increase the risk that analysts disregard AI output entirely.
4. **Lifecycle coupling:** ADR-014 defines disposition states (`false_positive`, `mitigated`, `closed`) where evidence ingestion stops but historical narrative context remains material. The platform must preserve what the narrative said when an analyst marked an investigation false positive or mitigated.
5. **MITRE coupling:** MITRE mappings evolve with each pipeline run. Narrative revisions must remain coherent with the MITRE state that existed at generation time, not the current mapping set.

ADR-012 governs **which investigation receives evidence**. ADR-014 governs **which lifecycle states permit evidence ingestion and disposition**. This ADR governs **how narrative outputs are stored, versioned, audited, and presented** as investigations evolve. The three ADRs apply in sequence during Epic 10 worker processing:

```
ADR-014 (eligibility) → ADR-012 (ownership) → Pipeline → ADR-013 (narrative revision)
```

This ADR does not modify the Narrative Engine's input contract. The `NarrativeEngine` continues to consume `InvestigationTimelineSchema` only, per existing architectural boundaries.

---

## Decision

Adopt **Model C: Versioned Narrative Revisions** as the authoritative narrative persistence model for Epic 10 and beyond.

The platform SHALL:

1. Store each generated narrative as an **append-only revision** linked to its parent `AttackStory`.
2. Never modify or delete a persisted narrative revision after creation.
3. Maintain a monotonically increasing `revision_number` per investigation, starting at `1`.
4. Capture a **point-in-time MITRE snapshot** with every revision.
5. Expose the **latest revision** as the default analyst view while preserving full revision history for review and comparison.
6. Create **disposition snapshot revisions** at ADR-014 lifecycle transitions that freeze the analytical record at decision time, even when no new evidence has arrived.

The `AttackStory.narrative` field MAY remain as a denormalized cache of the latest revision's text for backward-compatible API responses in v1.0, but it is not the authoritative audit record. The `NarrativeRevision` table is authoritative.

---

## Narrative Model Evaluation

### Model A: Fully Mutable Narrative

**Description:** Each pipeline run overwrites the existing narrative text, severity, and confidence on the `AttackStory` record. No history is retained.

**Rationale for rejection:** Incompatible with forensic investigation principles and Epic 10 audit requirements. Analysts cannot reconstruct what the platform concluded at triage. Disposition decisions under ADR-014 cannot be correlated with the narrative the analyst actually read. Regulatory and post-incident review scenarios fail.

**Benefits (acknowledged but insufficient):** Minimal storage; simplest API; no revision management overhead.

**Risks:** Silent analytical drift; loss of analyst accountability; inability to explain narrative changes; MITRE-narrative inconsistency across time.

**Verdict:** **Rejected.**

---

### Model B: Immutable Narrative

**Description:** The narrative generated at investigation creation is permanent. New evidence appends to the timeline but does not update the narrative. Analysts must manually interpret timeline growth against a static story.

**Rationale for rejection:** Incompatible with Epic 10's goal of evolving attack narratives as multi-stage incidents unfold. A static narrative misrepresents the investigation once material new evidence arrives via ADR-012 ownership assignment. Analysts would be forced to ignore the AI narrative for any investigation that grows beyond its initial alert.

**Benefits (acknowledged but insufficient):** Maximum forensic stability of the initial narrative; zero revision storage.

**Risks:** Narrative becomes stale and misleading; MITRE mappings and timeline diverge from the story; defeats Epic 10 narrative quality objective.

**Verdict:** **Rejected.**

---

### Model C: Versioned Narrative Revisions (Approved)

**Description:** Each pipeline run or governed lifecycle event produces a new immutable revision. Prior revisions remain accessible. The latest revision is the operational default; historical revisions support audit, comparison, and post-incident review.

**Rationale for approval:** Satisfies forensic traceability, analyst explainability, and Epic 10 narrative evolution simultaneously. Aligns with append-only audit patterns established by ADR-014's `InvestigationStateTransition` log. Enables point-in-time MITRE capture without retroactive mutation.

**Benefits:**
- Complete reconstructability of platform analytical output at any point in the investigation lifecycle.
- Analysts can compare revisions to understand how new evidence changed the story.
- Disposition decisions can be correlated with the exact revision visible at decision time.
- Supports compliance, legal hold, and post-incident review without external tooling.

**Risks:**
- Storage growth proportional to evidence arrival rate and investigation volume.
- API and UI complexity for revision history, comparison, and concurrency signalling.
- Operational need to manage revision generation ordering under concurrent evidence ingestion.

**Verdict:** **Approved.**

---

## Revision Policy

### When Is a New Narrative Revision Created?

A new `NarrativeRevision` row is created when any of the following **revision trigger events** occur:

| Trigger Event | Description | Actor |
|---|---|---|
| `initial_creation` | First pipeline completion for a newly created `AttackStory` | System |
| `evidence_appended` | ADR-012 ownership assigns new evidence; timeline, narrative, and MITRE pipeline re-run | System |
| `investigation_merged` | ADR-014 merge re-assigns evidence to a parent investigation; parent pipeline re-run on combined evidence set | System (analyst-initiated merge) |
| `disposition_snapshot` | Investigation transitions to `false_positive`, `mitigated`, or `closed` per ADR-014 | System (analyst-initiated lifecycle transition) |

A revision is **not** created when:

- An analyst views, annotates, or compares revisions.
- An investigation transitions to `archived` or `merged` on the **source** (child) investigation without a parent pipeline re-run.
- An investigation reopens from `false_positive` or `archived` to `investigating` — the next revision is created only when the subsequent evidence or pipeline event fires.
- An analyst claims or unclaims an investigation (`active` ↔ `investigating`) without a pipeline re-run.

### Events That Trigger Narrative Regeneration

Narrative regeneration (and therefore a new revision, subject to lifecycle rules below) is triggered only by:

1. **Initial investigation creation** — first execution of the full pipeline for a new `AttackStory`.
2. **Evidence append** — Epic 10 worker completes ADR-012 ownership assignment and re-runs `TimelineEngine → NarrativeEngine → MitreMapper` on the updated evidence set.
3. **Parent investigation merge** — ADR-014 merge operation completes evidence re-assignment to the parent; parent pipeline re-runs on the combined evidence set.
4. **Disposition snapshot** — ADR-014 lifecycle transition to `false_positive`, `mitigated`, or `closed` triggers a final pipeline re-run **or** a metadata-only snapshot revision that references the current timeline hash and re-executes narrative generation from the unchanged timeline to bind the revision to the disposition state. The disposition snapshot MUST record the lifecycle state at generation time regardless of whether narrative text changed.

Manual narrative regeneration by analysts is **prohibited** in v1.0. All revisions originate from deterministic pipeline execution or governed lifecycle events. This prevents unaudited analytical drift.

### Lifecycle States That Allow New Revisions

| State | New Revisions Permitted | Permitted Trigger Events |
|---|---|---|
| `active` | YES | `initial_creation`, `evidence_appended`, `investigation_merged` (as parent) |
| `investigating` | YES | `evidence_appended`, `investigation_merged` (as parent) |
| `false_positive` | YES (one-time) | `disposition_snapshot` on entry to state only |
| `mitigated` | YES (one-time) | `disposition_snapshot` on entry to state only |
| `closed` | YES (one-time) | `disposition_snapshot` on entry to state only |
| `archived` | NO | — |
| `merged` | NO | — |

After a disposition snapshot revision is written for `false_positive`, `mitigated`, or `closed`, no further revisions may be created for that investigation until the investigation returns to `investigating` via either ADR-014 Reopen Policy (`false_positive` or `archived` → `investigating`) or lead-analyst transition (`mitigated` → `investigating`). Once in `investigating`, `evidence_appended` and `investigation_merged` triggers resume.

For a **merged source investigation**, the revision chain is frozen at the merge event. The parent investigation in `active` or `investigating` receives a new revision via `investigation_merged`.

### Lifecycle States That Prohibit New Revisions

- **`archived`:** No evidence ingestion (ADR-014). No pipeline re-runs. Revision chain frozen until reopen.
- **`merged` (source investigation):** Investigation identity retired (ADR-014). Revision chain frozen permanently.
- **`closed`:** Terminal state (ADR-014). After the closure disposition snapshot, no further revisions.

### Modification and Deletion Policy for Old Revisions

| Operation | Permitted |
|---|---|
| Modify narrative text of an existing revision | **NO** |
| Modify metadata of an existing revision | **NO** |
| Delete an existing revision | **NO** |
| Append a new revision | **YES** (subject to lifecycle and trigger rules) |
| Append an analyst annotation linked to a revision | **YES** (separate append-only annotation records) |

Narrative revisions are **append-only** and **immutable**, consistent with ADR-014's `InvestigationStateTransition` governance model.

---

## Analyst Experience

### Default Display

The platform SHALL display the **latest revision** (highest `revision_number`) by default in all investigation views, API responses, and exports unless the analyst explicitly selects a historical revision.

The latest revision during `active` or `investigating` states reflects the most current evidence set. After closure, the latest revision is the **closure disposition snapshot**, flagged `is_closure_record = true`.

### Revision History

Analysts SHALL be able to:

- View a chronological list of all revisions for an investigation.
- See revision metadata: number, timestamp, trigger event, investigation state, evidence count, MITRE count, and generator version.
- Navigate to any historical revision in read-only mode.

### Revision Comparison

Analysts SHALL be able to compare any two revisions of the same investigation:

- Side-by-side narrative text diff.
- Metadata delta: evidence count, MITRE count, severity, confidence, investigation state.
- MITRE snapshot diff: techniques added, removed, or unchanged between revisions.

Comparison is read-only. Comparison does not create a new revision.

### Analyst Annotations

Analysts MAY attach **annotations** to any revision they can view. Annotations:

- Are stored separately from narrative text (never embedded into AI-generated narrative content).
- Are append-only; existing annotations may not be edited or deleted in v1.0.
- Record: `annotation_id`, `revision_id`, `analyst_id`, `created_at`, `annotation_text`.
- Do not trigger narrative regeneration.

Annotations support analyst accountability ("reviewed revision 3 at 14:02, escalated to IR") without contaminating the AI narrative artifact.

### Concurrent Viewing During Regeneration

When an analyst is viewing revision *N* while the system generates revision *N+1*:

1. The analyst's current view remains on revision *N* until they explicitly navigate or opt in to follow latest.
2. The UI SHALL display a non-blocking indicator: **"New narrative revision available"** with timestamp and trigger event summary.
3. The analyst MAY refresh to revision *N+1* manually or enable **auto-follow latest** (session preference).
4. The platform SHALL NOT silently replace the analyst's active revision view mid-review.

If the analyst has `auto-follow latest` enabled, the view updates to *N+1* only after generation completes successfully. Failed generation retains revision *N* as latest and surfaces an error state without partial revision creation.

---

## Audit Requirements

### Required Metadata on Every `NarrativeRevision`

| Field | Description |
|---|---|
| `revision_id` | UUID primary key |
| `story_id` | UUID FK to `attack_stories` |
| `revision_number` | Monotonic integer per investigation, starting at 1 |
| `generated_at` | UTC timestamp of revision persistence |
| `triggering_event` | Enum: `initial_creation`, `evidence_appended`, `investigation_merged`, `disposition_snapshot` |
| `investigation_state` | ADR-014 state at generation time |
| `evidence_count` | Count of evidence items in the investigation at generation time |
| `mitre_technique_count` | Count of distinct MITRE techniques in the revision's MITRE snapshot |
| `narrative_engine_version` | Version identifier of the `NarrativeEngine` generator used |
| `timeline_evidence_hash` | Deterministic hash of the ordered evidence ID set used to build the timeline |
| `narrative_text` | Full generated narrative (immutable) |
| `severity` | Severity assigned at generation time |
| `confidence` | Confidence score assigned at generation time |
| `is_closure_record` | Boolean; `true` only for the `closed` disposition snapshot revision |
| `triggering_evidence_ids` | Array of evidence UUIDs that caused this revision (empty for disposition snapshots) |
| `state_transition_id` | Nullable FK to `InvestigationStateTransition` for disposition snapshots |
| `supersedes_revision_id` | Nullable FK to prior revision (revision *N* references revision *N-1*) |

### Additional Audit Requirements

- Every revision creation MUST occur in the same database transaction as its triggering pipeline completion or disposition event. Partial revisions (narrative without MITRE snapshot) MUST NOT be committed.
- Every `evidence_appended` revision MUST reference the ADR-012 ownership audit record that justified the evidence assignment.
- Every `disposition_snapshot` revision MUST reference the ADR-014 `InvestigationStateTransition` row for the disposition.
- Every `investigation_merged` revision on the parent MUST reference the merge operation audit record and the merged source investigation ID.
- Revision creation events MUST be queryable by investigation ID, time range, trigger event, and investigation state.
- The revision chain MUST be reconstructable from revision 1 through the latest without gaps in `revision_number`.

---

## Lifecycle Interaction Matrix

For each ADR-014 investigation state:

| State | Create Revisions | View Revisions | Annotate Revisions |
|---|---|---|---|
| `active` | YES — `initial_creation`, `evidence_appended`, `investigation_merged` (parent) | YES | YES |
| `investigating` | YES — `evidence_appended`, `investigation_merged` (parent) | YES | YES |
| `false_positive` | YES — `disposition_snapshot` on entry only; then NO | YES | YES |
| `mitigated` | YES — `disposition_snapshot` on entry only; then NO | YES | YES |
| `closed` | YES — `disposition_snapshot` on entry only; then NO | YES | YES (append-only) |
| `archived` | NO | YES | YES |
| `merged` | NO — chain frozen at merge | YES | NO — view existing annotations only; no new annotations after merge |

**Notes:**

- **View** is always permitted for authorized analysts regardless of lifecycle state. Historical review of closed and merged investigations is a core compliance requirement.
- **Create** follows ADR-014 evidence eligibility: only `active` and `investigating` accept ongoing evidence-driven revisions. Disposition states receive exactly one snapshot revision at entry.
- **Annotate** on `closed` is append-only and cannot alter narrative text or trigger regeneration. **`merged` source investigations:** annotations are frozen at merge completion (view only).

---

## MITRE Interaction

### Record MITRE State at Generation Time

**YES.** Every `NarrativeRevision` MUST include an associated **MITRE snapshot** capturing the complete mapping state at generation time.

Each snapshot records, per technique mapping:

- `technique_id`
- `tactic_id`
- `confidence`
- `evidence_ids` (provenance chain per ADR-004 and ADR-008)
- `mapper_version`

### Retain Historical MITRE Mappings

**YES.** Historical revisions retain their MITRE snapshots permanently. When revision *N+1* adds or removes techniques, revision *N*'s MITRE snapshot MUST NOT be updated retroactively.

Analysts reviewing revision 2 see the MITRE mappings the platform produced when revision 2 was generated, even if revision 5 later identifies additional techniques.

### MITRE Lifecycle Changes and Narrative History

MITRE lifecycle management under Epic 10 operates as follows:

1. **Evidence-driven MITRE change:** New evidence append triggers pipeline re-run. `MitreMapper` produces updated mappings. A new narrative revision is created with a new MITRE snapshot reflecting the updated mapping set. Prior revision MITRE snapshots remain unchanged.
2. **Disposition without new evidence:** Transition to `false_positive`, `mitigated`, or `closed` triggers a disposition snapshot revision. The MITRE snapshot reflects mappings derived from the current timeline at disposition time.
3. **Merge:** Parent investigation receives a new revision. MITRE snapshot reflects mappings across the combined evidence set. Source investigation MITRE snapshots are frozen at pre-merge state.
4. **Static rule registry updates (TD-12):** If `MitreMapper` rule registry changes between revisions, `mapper_version` on each revision preserves which rule set produced each mapping. Reproducibility of historical mappings is best-effort for static rule changes; full reproducibility is deferred to Open Questions.

Narrative text and MITRE snapshots for a given revision MUST always be internally consistent: both reflect the same timeline evidence hash.

---

## Database Governance

### Required Tables

| Table | Purpose |
|---|---|
| `narrative_revisions` | Append-only store of all narrative revisions and required audit metadata |
| `narrative_revision_mitre_snapshots` | Point-in-time MITRE mapping rows linked to a specific revision |
| `narrative_annotations` | Append-only analyst annotations linked to a specific revision |
| `attack_stories` | Parent investigation record; holds `current_revision_id` pointer and denormalized latest narrative cache |

### Required Relationships

```
attack_stories (1) ──< (N) narrative_revisions
narrative_revisions (1) ──< (N) narrative_revision_mitre_snapshots
narrative_revisions (1) ──< (N) narrative_annotations
narrative_revisions (N) ──> (1) narrative_revisions [supersedes_revision_id]
narrative_revisions (N) ──> (0..1) investigation_state_transitions [disposition snapshots]
attack_stories (1) ──> (1) narrative_revisions [current_revision_id]
```

**Integrity rules:**

- `revision_number` MUST be unique per `story_id`.
- `narrative_revisions` MUST NOT support UPDATE or DELETE operations at the application or ORM layer.
- `current_revision_id` on `attack_stories` MUST reference the row with the highest `revision_number` for that story.
- MITRE snapshot rows MUST NOT exist without a parent revision.
- Disposition snapshot revisions MUST reference a valid `InvestigationStateTransition` row.

### Retention Policy

- All narrative revisions MUST be retained for the life of the parent investigation.
- After investigation reaches a terminal ADR-014 state (`closed` or `merged` source), revisions MUST be retained for a minimum configurable period (default recommendation: **7 years**) to satisfy incident response documentation and regulatory inquiry requirements.
- Retention period configuration is deployment-specific; a future ADR SHALL define tenant retention policy (see Open Questions).
- Revisions MAY be moved to cold storage tiers after the active review period, but MUST remain retrievable and immutable.

### Deletion Policy

- **Hard deletion of narrative revisions is prohibited** under all normal operations.
- Legal hold or regulatory export MAY copy revisions to external systems; the platform copy MUST remain.
- Investigation purge (if ever permitted by a future data governance ADR) MUST purge revision chains atomically with parent investigation records and MUST itself be audit-logged. No selective deletion of individual revisions is permitted.
- Analyst annotations follow the same retention and deletion policy as their parent revisions.

---

## Examples

### Example 1: Initial Narrative Creation

1. Alert submitted via Epic 10 ingestion. Worker creates new `AttackStory` in `active` state.
2. Pipeline runs: correlation → timeline → narrative → MITRE.
3. System creates `NarrativeRevision` revision_number = 1, trigger = `initial_creation`, investigation_state = `active`, evidence_count = 1, mitre_technique_count = 2.
4. Analyst opens investigation queue. Default view shows revision 1.

### Example 2: Narrative Updated After New Evidence

1. Investigation INV-447 is in `investigating` state at revision 3 (evidence_count = 4).
2. New alert arrives. ADR-012 HM-02 fires. Evidence appended.
3. Worker re-runs pipeline. Narrative now describes lateral movement stage not present in revision 3.
4. System creates revision 4, trigger = `evidence_appended`, evidence_count = 5, mitre_technique_count = 4.
5. Analyst viewing revision 3 sees indicator: "New narrative revision available (evidence appended, +1 evidence, +2 MITRE techniques)."
6. Analyst compares revision 3 vs revision 4 to understand what changed.

### Example 3: Narrative Evolution Across Multiple Attack Stages

1. T+0 min: revision 1 — single auth alert, narrative describes "suspicious login."
2. T+8 min: revision 2 — process execution evidence appended, narrative describes "credential access followed by suspicious process."
3. T+15 min: revision 3 — network egress evidence appended, narrative describes "three-stage attack chain consistent with exfiltration."
4. Each revision retains its own MITRE snapshot. Revision 1 shows 1 technique; revision 3 shows 5 techniques.
5. Post-incident review compares revisions 1 → 2 → 3 to document how the platform's understanding matured.

### Example 4: Investigation Closure

1. Investigation at revision 6 in `mitigated` state. Analyst completes post-incident review.
2. Lead analyst transitions investigation to `closed` per ADR-014.
3. System creates revision 7, trigger = `disposition_snapshot`, investigation_state = `closed`, is_closure_record = true.
4. Revision 7 links to the `InvestigationStateTransition` audit row for the closure.
5. No further revisions may be created. Default view shows revision 7 as the authoritative closed record.

### Example 5: False Positive Auto-Closure

1. Investigation at revision 3 in `false_positive` state (disposition snapshot revision 3 recorded on entry to `false_positive`).
2. 48-hour ADR-014 cooling-off period elapses with no reopen.
3. System auto-transitions investigation to `closed`.
4. System creates revision 4, trigger = `disposition_snapshot`, investigation_state = `closed`, is_closure_record = true.
5. Revision 4 links to the `InvestigationStateTransition` audit row for the `false_positive` → `closed` transition.
6. No further revisions may be created. Default view shows revision 4 as the authoritative closed record.

### Example 6: Historical Review by an Analyst

1. Compliance reviewer opens investigation INV-201 closed 18 months ago.
2. Reviewer navigates revision history: 9 revisions from initial creation through closure.
3. Reviewer selects revision 2 (state = `active`, 2 evidence items) and reads the narrative and MITRE snapshot that existed before the analyst claimed the investigation.
4. Reviewer compares revision 2 vs revision 8 (pre-closure) to document narrative evolution.
5. Reviewer adds annotation on revision 2: "Reviewed for Q2 audit — platform conclusion at triage was proportionate to evidence available."
6. Annotation is append-only and does not alter revision 2 narrative text.

---

## Consequences

### Positive

- **Auditability:** Every platform analytical conclusion is preserved with timestamp, trigger, evidence count, MITRE state, and generator version. Post-incident and regulatory review can reconstruct the platform's reasoning at any point.
- **Analyst trust:** Analysts can see why the narrative changed and compare revisions rather than discovering silent overwrites.
- **Forensic integrity:** Immutable revision chains satisfy chain-of-custody expectations for AI-generated analytical artifacts in incident response workflows.
- **ADR-014 compatibility:** Disposition snapshot revisions bind the narrative record to analyst decisions at `false_positive`, `mitigated`, and `closed` transitions.
- **MITRE consistency:** Point-in-time MITRE snapshots prevent retroactive mapping changes from corrupting historical narrative context.

### Negative

- **Storage growth:** Each evidence append and disposition event adds a full narrative text row and MITRE snapshot set. High-volume SOCs must plan storage accordingly.
- **Operational complexity:** Revision management, comparison UI, concurrency signalling, and annotation workflows add platform surface area beyond v0.9.0.
- **Revision ordering:** Concurrent evidence ingestion requires deterministic ordering and single-flight generation per investigation to prevent revision number collisions or out-of-order commits.

---

## Alternatives Considered

### Fully Mutable Narratives (Model A)

**Rejected.** See Narrative Model Evaluation. Overwriting narrative text destroys forensic history, violates analyst accountability requirements, and makes ADR-014 disposition audit incomplete.

### Fully Immutable Narratives (Model B)

**Rejected.** See Narrative Model Evaluation. Static narratives become misleading as Epic 10 investigations grow, defeating the purpose of multi-alert correlation and narrative evolution.

### Analyst-Written Narratives Only

**Description:** Disable AI narrative regeneration. Analysts manually author all narrative text; the platform stores only analyst prose.

**Rejected because:**
- Removes the core value proposition of Aranetra's AI-augmented SOC workflow established in Epic 5.
- Does not scale to high-volume alert environments.
- Shifts analytical burden entirely to analysts without addressing MITRE and timeline evolution.
- Annotations (approved in this ADR) provide analyst voice without discarding AI-generated forensic artifacts.

---

## Testing Requirements

### Revision Creation Tests

- Initial investigation creation produces exactly one revision with `revision_number = 1` and trigger `initial_creation`.
- Evidence append in `active` and `investigating` states produces a new revision with incremented `revision_number` and trigger `evidence_appended`.
- Evidence append in `closed`, `archived`, or `merged` states produces no revision (ADR-014 evidence prohibition).
- Merge into parent in `active` or `investigating` state produces parent revision with trigger `investigation_merged`.
- Disposition transitions to `false_positive`, `mitigated`, and `closed` each produce exactly one disposition snapshot revision.
- Second disposition snapshot for the same state is rejected.

### Lifecycle Interaction Tests

- Verify full lifecycle matrix: create/view/annotate permissions per ADR-014 state.
- `archived` investigation produces no new revisions until ADR-014 reopen.
- `merged` source investigation revision chain is frozen; no post-merge revisions on source.
- Reopen to `investigating` resumes evidence-driven revision creation on next pipeline run.

### Audit Validation Tests

- Every revision contains all required metadata fields.
- Disposition snapshots reference valid `InvestigationStateTransition` rows.
- `evidence_appended` revisions reference ADR-012 ownership audit records.
- `revision_number` sequence has no gaps per investigation.
- Revision rows reject UPDATE and DELETE at ORM/application layer.

### Historical Retrieval Tests

- All revisions for an investigation are retrievable in chronological order.
- Historical revision returns correct MITRE snapshot unchanged after later revisions add techniques.
- Comparison endpoint returns accurate narrative and MITRE diffs between any two revisions.
- Default API response returns latest revision; explicit `revision_id` parameter returns historical revision.

### Concurrency Tests

- Simultaneous evidence appends to the same investigation produce sequential revision numbers without collision.
- Single-flight generation lock prevents two concurrent revisions with the same `revision_number`.
- If generation fails mid-pipeline, no partial revision is persisted and prior latest revision remains authoritative.
- Analyst viewing revision *N* during generation of *N+1* does not experience silent view replacement unless `auto-follow latest` is enabled.

---

## Open Questions

**OQ-01: Tenant Retention and Data Residency Policy**  
The 7-year default retention recommendation may conflict with GDPR, sector-specific regulations, or tenant contractual requirements. A future ADR should define configurable retention, purge governance, and cross-border data residency rules for narrative revision storage.

**OQ-02: Narrative Export and Legal Hold Packaging**  
This ADR defines retention and immutability but not export formats for legal hold, e-discovery, or regulatory submission. A future ADR should define investigation export bundles including revision chains, MITRE snapshots, and annotations.

**OQ-03: LLM Prompt and Model Reproducibility**  
`narrative_engine_version` captures generator version but not LLM model weights, prompt template hash, or temperature settings. A future ADR should define reproducibility metadata sufficient to explain non-deterministic narrative differences between revisions with identical evidence.

**OQ-04: Severity and Confidence Revision History**  
This ADR captures severity and confidence on each revision. A dedicated policy for severity escalation thresholds, analyst override, and SLA correlation is deferred to ADR-014 OQ-01 (Investigation SLA policy).

**OQ-05: Automated Narrative Quality Feedback**  
Analyst thumbs-up/down or structured quality scoring on revisions is not defined. A future ADR should evaluate feedback loops for narrative engine improvement without compromising revision immutability.

**OQ-06: Cross-Investigation Narrative Context After Merge**  
When a source investigation is merged into a parent, analysts may need unified revision history spanning both investigation IDs. This ADR preserves source revisions independently. A future ADR should define merged investigation history presentation (see ADR-014 OQ-03).
