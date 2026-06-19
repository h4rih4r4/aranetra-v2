# ADR-015 — MITRE Technique Lifecycle and Temporal Mapping Governance

**Date:** 2026-06-19  
**Status:** PROPOSED  
**Epic:** Epic 10 — Multi-Alert Investigation Correlation  
**Supersedes:** N/A  
**Related ADRs:** ADR-008 (MITRE Provenance Guarantees), ADR-012 (Investigation Ownership Model), ADR-013 (Versioned Narratives), ADR-014 (Investigation Lifecycle)

---

## Context

Aranetra v0.9.1 generates MITRE ATT&CK mappings statically during the `NarrativeEngine` and `MitreMapper` phases of a single, isolated alert pipeline. In this model, the MITRE mappings are an immutable snapshot representing the exact techniques observed in that single event.

Epic 10 introduces long-lived, stateful investigations that accumulate evidence over time. As an attack progresses (e.g., from Initial Access to Lateral Movement to Exfiltration), new MITRE techniques will be observed. Furthermore, early techniques (like an initial phishing payload) may cease active execution, becoming historical context for the current, active threat (like lateral movement).

The platform must govern how these techniques evolve over the lifecycle of a single investigation. We must determine if techniques accumulate indefinitely, if they age out, how confidence scores adjust as corroborating or contradictory evidence arrives, and how point-in-time snapshots of the attack are preserved for auditing and narrative versioning (ADR-013).

---

## Decision

Adopt an **Active + Historical Technique Lifecycle (Model C)** for MITRE mappings within an investigation, coupled with temporal confidence decay and immutable point-in-time snapshots tied to Narrative Revisions.

Techniques are never deleted. Instead, their state transitions based on temporal proximity to new evidence, and their confidence scores are dynamically recalculated, ensuring analysts always understand both *what the attacker is doing now* and *what the attacker did previously*.

---

## MITRE Lifecycle Model

### Approved Model: Model C (Active and Historical)

In Model C, every unique MITRE technique mapped to an investigation exists in one of two states: `active` or `historical`. When new evidence maps to a technique, it enters or refreshes the `active` state. If a technique is not supported by new evidence within a defined temporal window, it transitions to `historical`.

**Rationale:** Analysts require immediate visibility into current threat activity for active containment. A permanent union of all techniques (Model A) clutters the UI with early-stage kill-chain steps that are no longer actively executing. Model C separates current actionable intelligence from historical context without destroying the forensic timeline.

**Benefits:**
- **Analyst Focus:** Highlights current tactical objectives.
- **Forensic Integrity:** Preserves the complete kill-chain.
- **Temporal Context:** accurately reflects the evolution of an attack.

**Risks:**
- **Complexity:** Requires temporal state tracking and background decay processing.
- **UI Design:** The analyst UI must clearly delineate the two states without hiding critical historical context.

---

## Technique States

Techniques support exactly two states: `active` and `historical`.

### `active`
**Purpose:** Represents a technique actively executing or recently observed in the current phase of the investigation.
**Entry conditions:**
- New evidence is appended to the investigation that maps to this technique.
**Exit conditions:**
- No new evidence mapping to this technique is appended within a configured rolling window (e.g., 24 hours).
**Allowed transitions:**
- → `historical`
**Forbidden transitions:**
- Deletion

### `historical`
**Purpose:** Represents a technique that was definitively observed earlier in the investigation but has ceased active execution.
**Entry conditions:**
- The temporal window expires for an `active` technique.
**Exit conditions:**
- New evidence arrives mapping to this technique.
**Allowed transitions:**
- → `active` (Technique re-surfaces in the attack).
**Forbidden transitions:**
- Deletion

---

## Confidence Governance

Confidence scores reflect the system's certainty that a technique occurred, based on the volume and quality of evidence.

1. **Can confidence increase?** Yes. As multiple independent evidence items (e.g., Network + Process) corroborate the same technique, confidence increases via the defined accumulation algorithm.
2. **Can confidence decrease?** Yes, temporarily, if conflicting evidence models evaluate the data differently, though primary behavior is additive or decaying.
3. **Can confidence decay over time?** Yes. When a technique transitions to `historical`, its confidence score is subjected to a temporal decay function. This reflects that our certainty of its *current relevance* decreases, even if our certainty of its *past occurrence* remains high. The UI must distinguish between "occurrence confidence" and "current relevance."
4. **Should confidence be frozen in historical snapshots?** Yes. Narrative revisions capture the exact confidence scores at the time the revision was generated.
5. **How should analysts interpret confidence values?** Confidence indicates the strength of the evidence supporting the technique at a given point in time. A high confidence `historical` technique means it definitely happened, but is no longer actively observed.

---

## Narrative Revision Interaction

ADR-013 introduces versioned narratives. MITRE mappings must synchronize with these revisions to provide coherent point-in-time snapshots.

1. **Capturing MITRE State:** Every time a new `NarrativeRevision` is generated (e.g., due to new evidence appends), the current state (`active`/`historical`) and `confidence` of all mapped techniques are serialized and attached to that revision.
2. **Point-in-Time Snapshots:** These serialized snapshots are immutable. They represent the MITRE assessment exactly as the Narrative Engine saw it when generating the text.
3. **Historical Revision Immutability:** Historical narrative revisions and their associated MITRE snapshots cannot be changed.
4. **Relationship to Lifecycle:** The "live" MITRE mappings on the `AttackStory` continue to evolve (confidence decays, states transition) independently of the immutable snapshots attached to past narrative revisions.

---

## Investigation Lifecycle Interaction

The evolution of MITRE mappings is strictly gated by the ADR-014 Investigation Lifecycle states.

| ADR-014 State | Can Mappings Change? | Can Add New Techniques? | Can Become Historical? | Can Confidence Change? |
|---|---|---|---|---|
| `active` | YES | YES | YES | YES |
| `investigating` | YES | YES | YES | YES |
| `mitigated` | NO | NO | NO | NO (Frozen) |
| `false_positive` | NO | NO | NO | NO (Frozen) |
| `archived` | NO | NO | NO | NO (Frozen) |
| `closed` | NO | NO | NO | NO (Frozen) |
| `merged` | NO | NO | NO | NO (Frozen) |

Once an investigation enters a terminal state, all MITRE temporal processing (decay and state transitions) ceases. The mappings are frozen.

---

## Audit Requirements

To ensure full explainability and forensic integrity, the following audit artifacts must be maintained for every technique mapped to a story:

- **Technique Identifier:** The MITRE ID (e.g., T1059).
- **First Observed Timestamp:** The `created_at` of the first evidence item mapping to this technique.
- **Last Observed Timestamp:** The `created_at` of the most recent evidence item mapping to this technique.
- **State Transition Timestamp:** The exact time the technique last moved between `active` and `historical`.
- **Confidence History:** An append-only log of confidence score recalculations.
- **Evidence References:** Foreign keys to the `StoryEvidence` rows that justify the technique mapping.
- **Revision References:** Foreign keys linking the technique snapshot to specific `NarrativeRevision` IDs.

These audit records are immutable and must be retained for the lifetime of the `AttackStory`.

---

## Database Governance

### Logical Entities Required:
- `StoryMitreMapping`: Represents the live, evolving state of the technique on the story. Contains `status` (`active`/`historical`), `current_confidence`, `first_observed`, `last_observed`.
- `StoryMitreAuditLog`: Append-only table tracking every change to a `StoryMitreMapping` (state changes, confidence updates).
- `NarrativeRevisionMitreSnapshot`: A point-in-time serialization of `StoryMitreMapping` states tied to a specific narrative version.

### Retention Policy:
MITRE mappings and audit logs share the retention policy of the parent `AttackStory`. They are never purged independently.

### Historical Preservation Requirements:
The `StoryMitreAuditLog` guarantees that the platform can perfectly reconstruct the MITRE state at any millisecond during the investigation's active lifecycle.

---

## Examples

### 1. Technique First Observed
New evidence (PowerShell execution) arrives for a new investigation.
- Technique `T1059.001` is added to `StoryMitreMapping`.
- Status: `active`.
- Confidence: `Medium` (based on single evidence).
- Narrative Revision 1 is generated, storing a snapshot of `T1059.001 (active, Medium)`.

### 2. Technique Confidence Increase
30 minutes later, new evidence (Base64 decoded payload from the same PowerShell process) arrives.
- `T1059.001` `last_observed` is updated.
- Confidence recalculated to `High` (multiple corroborating evidence items).
- Narrative Revision 2 is generated, snapshotting `T1059.001 (active, High)`.

### 3. Technique Transition to Historical
24 hours pass. No new PowerShell evidence arrives.
- A background job transitions `T1059.001` status to `historical`.
- Confidence temporal decay is applied.
- Narrative Revision 3 is generated (if other activity occurred, or triggered by the state change) snapshotting `T1059.001 (historical, High-Decayed)`.

### 4. Investigation Closure
Analyst marks the investigation `closed`.
- All background decay and state transition processing halts for this story.
- `T1059.001` remains permanently in its current state (e.g., `historical`) with its final frozen confidence score.

### 5. Historical Narrative Review
An analyst views Narrative Revision 1 in the UI.
- The UI displays the MITRE mappings from the `NarrativeRevisionMitreSnapshot` for Revision 1.
- The analyst sees `T1059.001` as `active` and `Medium` confidence, exactly as it was when that narrative was written, despite the "live" state now being `historical` and `High`.

---

## Consequences

### Positive
- **Analyst Visibility:** Analysts can easily distinguish between current tactical threats and past stages of the kill-chain, reducing cognitive load.
- **Temporal Context:** The system accurately models the evolution of attacker behavior over time.
- **Forensic Integrity:** Immutable snapshots tied to narrative revisions guarantee that past assessments are never silently overwritten.

### Negative
- **Storage Growth:** The `StoryMitreAuditLog` and `NarrativeRevisionMitreSnapshot` tables will significantly increase database storage requirements per investigation.
- **Lifecycle Complexity:** Requires dedicated background jobs or trigger mechanisms to evaluate the rolling time windows and execute decay/state transitions.
- **Confidence Interpretation Challenges:** Analysts require training to understand the difference between occurrence confidence and temporal decay.

---

## Alternatives Considered

**Permanent Union Only (Model A):**
Techniques accumulate indefinitely and remain active forever.
*Rejected:* Clutters the UI and fails to provide actionable intelligence on *current* attacker behavior during long-lived incidents.

**Overwrite Model (Model B):**
Old techniques are replaced by new techniques as the attack progresses.
*Rejected:* Destroys forensic history. Attackers often revisit earlier techniques, and losing that context cripples post-incident review.

**No Confidence Evolution:**
Confidence scores are set once upon first observation and never change.
*Rejected:* Fails to leverage the multi-alert correlation engine's ability to strengthen assessments based on corroborating evidence over time.

---

## Testing Requirements

**Lifecycle Tests:**
- Verify techniques correctly transition from `active` to `historical` when the temporal window expires.
- Verify techniques transition from `historical` back to `active` when new matching evidence arrives.

**Confidence Tests:**
- Verify confidence increases when corroborating evidence is appended.
- Verify confidence temporal decay functions correctly upon transition to `historical`.

**Snapshot Tests:**
- Verify `NarrativeRevisionMitreSnapshot` accurately captures the exact state of mappings at revision creation time.
- Verify that changes to the "live" mappings do not alter historical snapshots.

**Audit Tests:**
- Verify every state transition and confidence update generates a row in `StoryMitreAuditLog`.

**Historical Retrieval Tests:**
- Verify the API can successfully retrieve a historical narrative revision alongside its exact point-in-time MITRE snapshot.

---

## Open Questions

**OQ-01: Temporal Window Duration**
The duration of the rolling window before an `active` technique becomes `historical` (e.g., 24 hours) should likely be configurable, potentially varying by technique type (e.g., persistence mechanisms might remain active longer than execution mechanisms). A future ADR or configuration specification should define this.

**OQ-02: Confidence Decay Function**
The exact mathematical function for confidence decay (linear, exponential, step-function) must be defined. A future ADR or technical design document should specify the algorithm.
