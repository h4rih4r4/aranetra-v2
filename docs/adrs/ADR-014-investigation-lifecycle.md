# ADR-014 — Investigation Lifecycle and State Management

**Date:** 2026-06-18  
**Status:** PROPOSED  
**Epic:** Epic 10 — Multi-Alert Investigation Correlation  
**Supersedes:** N/A  
**Related ADRs:** ADR-003 (Correlation Engine Design), ADR-010 (REST API Layer), ADR-011 (Asynchronous Pipeline Architecture), ADR-012 (Investigation Ownership Model), ADR-013 (Versioned Narratives and Investigation History)

---

## Context

Aranetra v0.9.1 creates a new `AttackStory` for every alert submitted via `POST /investigations`. Stories are created in `draft` status and are never updated. There is no concept of investigation lifecycle: an `AttackStory` cannot be triaged, escalated, invalidated, or closed.

Epic 10 introduces stateful investigations that absorb evidence over time. This creates a lifecycle governance requirement that did not previously exist.

The key problems are:

1. **Evidence eligibility:** Not all investigations should accept new evidence indefinitely. A closed investigation must not be silently re-opened by a background worker appending new evidence.
2. **Analyst-system conflict:** If an analyst has marked an investigation as a false positive, the system must not contradict that decision by re-correlating new evidence into it.
3. **Inactivity staleness:** Investigations that receive no new evidence for extended periods must be automatically aged out to prevent the active pool from growing unboundedly.
4. **Auditability:** Every state change — whether triggered by the system, an analyst, or an API caller — must be logged with sufficient fidelity to reconstruct the investigation's full history.
5. **Workflow correctness:** The lifecycle must reflect real SOC operating practice: triage, investigation, escalation, remediation, and post-incident review each represent distinct workflow phases that require different platform behaviours.

ADR-012 defines which investigations may receive new evidence. This ADR defines which lifecycle states make an investigation eligible to be considered by ADR-012 at all. The two ADRs are complementary and must be applied in sequence by the Epic 10 worker.

---

## Decision

Adopt a **seven-state investigation lifecycle** with a strict finite state machine governing all transitions. Each state defines a clear evidence eligibility posture, a set of permitted actors for transitions, and a set of mandatory audit fields.

The lifecycle is:

```
active → investigating → mitigated → closed
active → false_positive → closed
active → archived
active / investigating → merged
```

**Evidence-terminal states** (`false_positive`, `mitigated`, `closed`, `archived`, `merged`) cannot accept new evidence via ADR-012. **Lifecycle-terminal states** (`closed`, `merged`) cannot be re-entered by any transition. A narrowly scoped **reopen** operation exists for `false_positive` and `archived` states only, subject to strict audit and evidence requirements defined below. Lead-analyst transition `mitigated` → `investigating` is permitted but is not a reopen operation.

---

## State Definitions

### `active`
**Purpose:** The default state for a newly created investigation. The investigation is open, untriaged, and accepting new evidence via the ADR-012 ownership rules.

**Entry conditions:**
- Automatically assigned at investigation creation time.
- Assigned to a reopened investigation (from `false_positive` or `archived`) after reopen criteria are satisfied.

**Exit conditions (allowed transitions):**
- → `investigating`: An analyst claims the investigation.
- → `false_positive`: An analyst invalidates the investigation.
- → `archived`: The system detects inactivity beyond the configured archival window (default: 7 days).
- → `merged`: An analyst merges this investigation into another.

**Evidence eligibility:** `YES`. ADR-012 ownership rules are evaluated normally.

---

### `investigating`
**Purpose:** An analyst has claimed ownership of the investigation. Active triage, analysis, and containment work is in progress.

**Entry conditions:**
- Analyst explicitly claims the investigation via API.
- Analyst `id` is recorded on the investigation record at claim time.

**Exit conditions (allowed transitions):**
- → `mitigated`: Analyst confirms the incident is real and containment has been applied.
- → `false_positive`: Analyst determines the investigation is invalid.
- → `merged`: Analyst merges this investigation into another.
- → `active`: Analyst releases the claim (unclaims).

**Evidence eligibility:** `YES`. ADR-012 ownership rules continue to be evaluated. New evidence is appended. The analyst is notified via the API that new evidence has arrived.

---

### `mitigated`
**Purpose:** The incident has been confirmed as a true positive and active containment or remediation has been applied. Post-incident review is pending.

**Entry conditions:**
- Analyst in state `investigating` transitions manually.
- A mandatory `MitigationSummary` note is required. Transition is rejected if this field is absent.

**Exit conditions (allowed transitions):**
- → `closed`: Lead analyst or manager completes post-incident review and formally closes the investigation.
- → `investigating`: Lead analyst determines mitigation was incomplete and reopens for further analysis.

**Evidence eligibility:** `NO`. The investigation has been remediated. New evidence matching this investigation's dimensions must create a new investigation. This prevents a closed incident from silently absorbing evidence from a re-infection or a copycat campaign.

---

### `false_positive`
**Purpose:** An analyst has determined that the investigation was triggered by benign activity and represents no real threat.

**Entry conditions:**
- Analyst in state `active` or `investigating` transitions manually.
- A mandatory `FalsePositiveReason` note is required. Transition is rejected if this field is absent.
- A manager confirmation is recommended but not mandatory for v1.0 (flagged in Open Questions, OQ-01).

**Exit conditions (allowed transitions):**
- → `closed`: After a configurable cooling-off period (default: 48 hours) with no reopen, the system automatically transitions to `closed`.
- → `investigating`: Reopen operation (see Reopen Policy). Requires new corroborating evidence.

**Evidence eligibility:** `NO`. Any new evidence that matches this investigation under ADR-012 rules must create a new investigation.

---

### `closed`
**Purpose:** The investigation lifecycle is complete. All analyst work, post-incident review, and documentation are finalised.

**Entry conditions:**
- Lead analyst or manager transitions from `mitigated` after completing post-incident review.
- System auto-transitions from `false_positive` after the cooling-off period has elapsed without a reopen.

**Exit conditions:** **NONE. Terminal state.**

**Evidence eligibility:** `NO`. Cannot be modified. Cannot be reopened.

---

### `archived`
**Purpose:** The system has automatically aged out an investigation that received no new evidence and no analyst activity within the inactivity window. The investigation is not formally resolved or invalidated; it has simply become stale.

**Entry conditions:**
- System detects that `updated_at` is older than the configured inactivity window (default: 7 days).
- No analyst is currently in the `investigating` state on this investigation. Active investigations owned by an analyst are not auto-archived.
- System generates a mandatory audit log entry recording the archival reason and timestamp.

**Exit conditions (allowed transitions):**
- → `investigating`: Reopen operation (see Reopen Policy). Requires new corroborating evidence.

**Evidence eligibility:** `NO`. Archived investigations do not accept new evidence. New matching evidence must create a new investigation.

---

### `merged`
**Purpose:** An analyst has determined that two investigations represent the same underlying incident and has consolidated them into a single parent investigation.

**Entry conditions:**
- Analyst explicitly triggers a merge operation, supplying a `parent_investigation_id`.
- The target parent investigation must be in `active` or `investigating` state.
- The parent investigation must not be the same investigation being merged (self-merge is rejected).
- All evidence from the merged investigation is re-assigned to the parent under a new `StoryEvidence` join. The merged investigation's own `AttackStory` record is preserved for audit but its timeline is considered superseded.
- A mandatory `MergeReason` note is required.

**Exit conditions:** **NONE. Terminal state.**

**Evidence eligibility:** `NO`. The investigation's identity is retired. Its evidence has been transferred to the parent.

---

## Full Evidence Eligibility Matrix

| State | New Evidence Appended | ADR-012 Rules Evaluated | Correlation Continues |
|---|---|---|---|
| `active` | YES | YES | YES |
| `investigating` | YES | YES | YES |
| `mitigated` | NO | NO | NO |
| `false_positive` | NO | NO | NO |
| `closed` | NO | NO | NO |
| `archived` | NO | NO | NO |
| `merged` | NO | NO | NO |

---

## Reopen Policy

Reopening is available for `false_positive` and `archived` states only. `closed` and `merged` are permanently terminal and cannot be reopened under any circumstances.

**Conditions for Reopen:**
1. The reopen must be triggered by an analyst or lead analyst. The system may not automatically reopen investigations.
2. A mandatory `ReopenReason` text field must be supplied.
3. The reopening analyst must provide at least one of the following justifications:
   - A new `Evidence` record that satisfies an ADR-012 Hard Match condition against the investigation's existing evidence (e.g., a new IOC match).
   - A `ThreatIntelligenceReference` linking the investigation's known IOCs to a newly published threat intelligence feed entry.
4. Upon reopen, state transitions to `investigating` (not `active`), ensuring the reopening analyst is immediately the owner.

**Audit requirements for reopen:**
- `reopened_by` (analyst ID)
- `reopened_at` (timestamp)
- `reopen_reason` (free text, minimum 20 characters)
- `corroborating_evidence_id` or `threat_intel_reference` (at least one required)

---

## Automation Policy

| Transition | Trigger | Actor | Conditions |
|---|---|---|---|
| `active` → `archived` | Inactivity timer | System | `updated_at` older than 7 days; no active analyst claim |
| `false_positive` → `closed` | Cooling-off timer | System | 48 hours elapsed since transition to `false_positive`; no reopen action |
| `active` → `investigating` | Explicit claim | Analyst | — |
| `investigating` → `active` | Unclaim | Analyst | — |
| `investigating` → `mitigated` | Manual | Analyst | `MitigationSummary` note required |
| `investigating` → `false_positive` | Manual | Analyst | `FalsePositiveReason` note required |
| `active/investigating` → `merged` | Manual | Analyst | `parent_investigation_id` + `MergeReason` required |
| `mitigated` → `closed` | Manual | Lead Analyst or Manager | Post-incident review confirmation |
| `mitigated` → `investigating` | Manual | Lead Analyst | Mitigation determined incomplete |
| `archived/false_positive` → `investigating` | Reopen | Analyst | Reopen criteria in Reopen Policy must be satisfied |

---

## Audit and Governance Requirements

**Required fields on every `AttackStory` record:**
- `investigation_state` (current state enum value)
- `created_at` (immutable, set at creation)
- `updated_at` (updated on every state change or evidence append)
- `claimed_by` (analyst ID, nullable; set on `investigating` entry, cleared on unclaim)
- `closed_at` (nullable; set on transition to `closed`)

**Required fields on every `InvestigationStateTransition` audit log entry:**
- `story_id` (UUID FK to `attack_stories`)
- `from_state`
- `to_state`
- `transitioned_at` (timestamp)
- `actor_type` (`system`, `analyst`, `manager`)
- `actor_id` (nullable for system transitions)
- `reason` (free text; mandatory for `false_positive`, `mitigated`, `merged`, and reopen)

The `InvestigationStateTransition` table is **append-only**. No row may be modified or deleted. This table is the definitive audit trail for any compliance or forensic review of how an investigation evolved.

---

## Examples

### Example 1: Normal Investigation Lifecycle
1. Alert submitted → `AttackStory` created in `active`.
2. Second alert matches via ADR-012 HM-01 → evidence appended.
3. Analyst claims investigation → transitions to `investigating`.
4. Analyst confirms ransomware activity → transitions to `mitigated` with `MitigationSummary` note.
5. Lead analyst completes post-incident report → transitions to `closed`.

### Example 2: False Positive Workflow
1. Alert submitted → `AttackStory` created in `active`.
2. Analyst reviews → determines it is an internal vulnerability scan → transitions to `false_positive` with `FalsePositiveReason = "Authorized Tenable scan from 10.0.0.5 per CAB-2023-00481"`.
3. 48-hour cooling-off period elapses with no reopen → system automatically transitions to `closed`.
4. All future evidence matching that host and IP within the correlation window creates a **new** investigation, not an evidence append.

### Example 3: Mitigated Incident Workflow
1. Six-alert attack chain is absorbed into a single investigation over 10 minutes via ADR-012.
2. Analyst claims investigation and conducts forensic analysis.
3. Malware is eradicated, affected hosts are reimaged → `mitigated`.
4. 24 hours later, lead analyst reviews timeline and MITRE mappings → `closed`.

### Example 4: Reopened Investigation
1. Investigation transitions to `false_positive` (analyst assessed alert as benign scanner).
2. 6 hours later, Threat Intelligence feed publishes a bulletin linking the scanner IP to a known APT.
3. Lead analyst triggers reopen, supplying `threat_intel_reference = "APT-TI-2026-0441"` and `reopen_reason`.
4. Investigation transitions to `investigating`. Original analyst is notified. ADR-012 rules resume for future evidence.

### Example 5: Investigation Merge Workflow
1. Two separate investigations exist: INV-A (Auth alert on host-001) and INV-B (Process alert on host-001, same user).
2. Analyst determines both represent the same credential stuffing + execution campaign.
3. Analyst merges INV-A into INV-B. INV-A transitions to `merged`. INV-A's evidence is re-joined under INV-B's `StoryEvidence` rows.
4. INV-B's pipeline re-runs on the combined evidence set. Per ADR-013, INV-B receives a new `investigation_merged` narrative revision; INV-A's revision chain is frozen at `merged`.

---

## Consequences

### Positive
- **SOC Workflow Alignment:** The seven states map directly to the recognised phases of a real SOC investigation workflow: triage, analysis, containment, closure, and archival. Analysts work within a model that reflects their operational reality rather than an artificial simplification.
- **Automation Compatibility:** The inactivity archival and false-positive cooling-off rules reduce manual overhead without removing analyst authority.
- **Auditability:** The `InvestigationStateTransition` append-only log provides a complete, tamper-evident history of every decision made about every investigation, satisfying incident response documentation requirements.
- **ADR-012 Compatibility:** The eligibility matrix is a direct gate over ADR-012 rule evaluation. The two ADRs are cleanly separated: this ADR defines who is eligible; ADR-012 defines how to assign among the eligible.

### Negative
- **Operational Overhead:** Seven states with mandatory audit notes and approval chains introduce friction compared to a simple two-state model. This friction is intentional but must be reflected in UI and API design.
- **Timer Complexity:** The inactivity archival and cooling-off timers require a reliable scheduled job infrastructure. If the scheduler fails, investigations will remain in `false_positive` indefinitely rather than closing.
- **Merge Evidence Re-assignment:** The merge operation re-assigns `StoryEvidence` rows and re-runs the narrative engine. This is a non-trivial operation with potential for partial failure that requires careful transaction management.

---

## Alternatives Considered

**Active / Closed only:** Rejected. No distinction between false positives and confirmed incidents. No triage phase. No support for analyst claiming. Provides no audit trail beyond creation and closure. Incompatible with SOC operating practice.

**Active / Resolved / Closed only:** Rejected. This was the initial Epic 10 proposal. It conflates false positives with real incidents (both become "resolved"), has no mechanism for analyst claiming, no inactivity handling, and no merge capability. It provides insufficient auditability for real-world compliance requirements.

**Fully analyst-managed lifecycle (no automation):** Rejected. Without automatic archival, the active investigation pool grows unboundedly. Without automatic false-positive closure, the cooling-off period becomes an operational convention rather than an enforced policy. Both degrade correlation quality over time.

**Fully automated lifecycle (no analyst transitions):** Rejected. An automated platform that can close or invalidate investigations without analyst authority is incompatible with the SOC operating model, where a human analyst is the authoritative decision-maker for all case dispositions.

---

## Testing Requirements

**Unit Tests:**
- State machine correctly permits only allowed transitions for each state.
- State machine rejects all forbidden transitions with a typed error.
- `MitigationSummary` note enforcement: transition to `mitigated` is rejected when note is absent.
- `FalsePositiveReason` note enforcement: transition to `false_positive` is rejected when note is absent.
- `MergeReason` enforcement: merge operation is rejected when note is absent.
- Reopen minimum character count enforced on `reopen_reason`.

**Integration Tests:**
- Full lifecycle path: `active → investigating → mitigated → closed`. Verify correct audit trail entries.
- False positive path: `active → false_positive → closed (auto)`. Verify cooling-off timer fires correctly.
- Evidence eligibility: Evidence submitted while investigation is in `closed` state must create a new investigation, not append.
- Inactivity archival: Mock clock advance past 7-day window for `active` investigation; verify system transitions to `archived` and logs audit entry.

**Lifecycle Transition Tests:**
- Verify `active` investigation with claimed analyst is not auto-archived despite inactivity window.
- Verify `mitigated` investigation does not accept new evidence.
- Verify `merged` terminal state cannot receive evidence or transitions.

**Reopening Tests:**
- Reopen of `closed` investigation is rejected.
- Reopen of `merged` investigation is rejected.
- Reopen of `archived` investigation without corroborating evidence is rejected.
- Reopen of `false_positive` with valid `threat_intel_reference` succeeds and produces `InvestigationStateTransition` record.

**Merge Tests:**
- Merge into a `closed` parent is rejected.
- Self-merge (same investigation as source and parent) is rejected.
- Successful merge produces correct `StoryEvidence` re-assignment and `merged` terminal state on source.

**Audit Validation Tests:**
- Every transition (system and analyst) produces exactly one `InvestigationStateTransition` row.
- `InvestigationStateTransition` rows cannot be deleted or modified (enforce via DB constraint or ORM rule test).

---

## Open Questions

**OQ-01: Manager Approval for False Positive**  
This ADR recommends but does not mandate manager confirmation before marking an investigation `false_positive`. In high-compliance environments (e.g., financial services, healthcare), mandatory dual-approval for false positive disposition may be required. A future ADR should define the RBAC and approval-chain model for Aranetra.

**OQ-02: Inactivity Window Configuration**  
The 7-day archival window and 48-hour false positive cooling-off period are defaults. Different SOC environments have different SLA and retention policies. These values should be configurable per deployment. A future configuration management ADR should formalise this.

**OQ-03: Evidence Ownership After Merge**  
When INV-A is merged into INV-B, the merged investigation's `StoryEvidence` rows are re-assigned to INV-B. If INV-B is later closed and new evidence arrives that would have matched INV-A's original IOCs, the ADR-012 lookup will not find INV-A (terminal state). It will correctly create a new investigation. However, the semantic relationship between the closed INV-B and the new investigation is lost. A future ADR should consider cross-investigation IOC inheritance.

**OQ-04: Notification and Alerting**  
When new evidence is appended to an `investigating`-state investigation (i.e., one owned by an analyst), the analyst should be notified. This ADR does not specify the notification mechanism. A future ADR should define analyst notification contracts.
