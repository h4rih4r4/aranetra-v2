# ADR-012 — Investigation Ownership Model

**Date:** 2026-06-18  
**Status:** PROPOSED  
**Epic:** Epic 10 — Multi-Alert Investigation Correlation  
**Supersedes:** N/A  
**Related ADRs:** ADR-003 (Correlation Engine Design), ADR-010 (REST API Layer), ADR-011 (Asynchronous Pipeline Architecture), ADR-013 (Versioned Narratives and Investigation History), ADR-014 (Investigation Lifecycle and State Management)

---

## Context

Aranetra v0.9.1 processes each alert in isolation. A single `POST /investigations` request extracts evidence from one raw alert, runs the `CorrelationEngine` against that single evidence item, builds a timeline, generates a narrative, and creates a new `AttackStory`. This design satisfies all current Epic 1–9 requirements.

Epic 10 introduces multi-alert correlation: a stateful background worker batches pending evidence from multiple alerts and runs the full investigation pipeline across historical and new evidence simultaneously. This creates a new, unresolved problem: **ownership ambiguity**.

When multiple active `AttackStory` records exist for the same environment, and new evidence arrives that is dimensionally consistent with more than one of them (e.g., same `host_id`, same `user_id`), the platform must make a deterministic, auditable decision about which investigation absorbs the new evidence, or whether to create a new investigation entirely.

Without a formal ownership model, the following failure modes are possible:

* **Investigation Hijacking:** Unrelated evidence is absorbed into an existing investigation, corrupting its narrative and timeline.
* **Story Explosion:** Every alert spawns a new investigation, defeating the purpose of Epic 10 and overwhelming analysts.
* **Non-determinism:** Identical evidence submitted in different orders produces different investigation assignments.
* **Silent Merging:** Evidence is appended to an investigation without any audit trail, making it impossible to reconstruct why an assignment decision was made.

This ADR defines the ownership algorithm that the Epic 10 micro-batching worker must apply whenever it processes pending evidence.

---

## Decision

Adopt **Model B: Hard Match + Scoring** as the investigation ownership model.

New evidence is eligible to be appended to an existing `AttackStory` only when it satisfies at least one **Hard Match condition**. When multiple investigations satisfy Hard Match conditions, a **scoring tier** determines the winner. When no investigations satisfy any Hard Match condition, a **new investigation is created**.

Dimensional similarity alone (same `host_id`, same `user_id`) is explicitly insufficient for ownership assignment. This design decision is the central governance rule of this ADR.

---

## Ownership Algorithm

### Stage 1 — Candidate Discovery

The worker loads all `AttackStory` records with `investigation_state = 'active'` or `investigation_state = 'investigating'` whose `updated_at` timestamp falls within the configured correlation window (default: 2 hours). Stories in terminal states (`false_positive`, `mitigated`, `closed`, `archived`, `merged`) are excluded from candidate consideration.

### Stage 2 — Hard Match Evaluation

For each candidate investigation, the worker evaluates Hard Match conditions against the incoming evidence item. A Hard Match is a definitive, content-based link — not merely a shared dimension.

**Hard Match Rule HM-01: IOC Match**  
The incoming evidence `hash` or `ip_address` exactly matches a `hash` or `ip_address` already present in the candidate investigation's evidence set.  
*Rationale:* A shared IOC is the strongest possible forensic link between two events. Two processes sharing the same file hash are almost certainly part of the same threat actor's campaign.

**Hard Match Rule HM-02: Attack Chain Match**  
The incoming evidence `type` satisfies the next sequential stage of a JSON-configured chain rule (from `chain_rules.json`) relative to the candidate investigation's most recent evidence `type`, and both the new evidence and the candidate investigation share the same `host_id`.  
*Rationale:* An attack chain rule defines an expected temporal sequence of event types on the same host (e.g., `Auth → Process → Network`). Matching the next stage on the same host is a high-fidelity signal of causal continuity within a single incident.

**Hard Match Rule HM-03: Direct Process Lineage**  
If the incoming evidence `type` is `process` and the `data.parent_process` field exactly matches the `data.image` or `data.command_line` of a `process` evidence item already present in the candidate investigation.  
*Rationale:* Direct parent-child process linkage is a forensically deterministic relationship. A child process spawned by a known malicious parent is unambiguously part of the same incident.

If a candidate investigation satisfies **zero** Hard Match rules, it is removed from consideration. The worker proceeds to Stage 3 only with candidates that passed at least one Hard Match.

### Stage 3 — Scoring Tier (Tie-breaking only)

If exactly one candidate remains after Hard Match evaluation, that candidate is selected. No scoring is required.

If more than one candidate remains, each is scored as follows. The candidate with the highest total score wins.

| Condition | Points |
|---|---|
| HM-01: IOC Match (`hash`) | +50 |
| HM-01: IOC Match (`ip_address`) | +40 |
| HM-02: Attack Chain Match | +30 |
| HM-03: Direct Process Lineage | +50 |
| Same `user_id` | +10 |
| Same `host_id` | +10 |

Points are additive. A candidate that satisfies HM-01 (hash), HM-02, and shares the same user and host would score 100.

### Stage 4 — Tie-Break Rules

If two or more candidates achieve identical total scores after Stage 3:
1. The investigation with the most recent `updated_at` timestamp wins.
2. If `updated_at` timestamps are identical (sub-second collision), the investigation with the lexicographically smaller UUID wins.

This tie-break must be fully deterministic under all conditions.

### Stage 5 — Rejection Rules

An ownership assignment is **rejected** entirely if:
- The winning investigation is not in an eligible state (`active` or `investigating`).
- The winning investigation's `updated_at` falls outside the correlation window (evidence arrived too late to be correlated).
- The total score of the winning candidate is 0 despite having passed a Hard Match (configuration error safeguard).

### Stage 6 — New Investigation Rules

A new `AttackStory` is created in `active` state when:
1. No candidate investigations survive Stage 2 Hard Match evaluation.
2. All candidates are in terminal states.
3. The correlation window has been exceeded for all candidates.

---

## Ownership Assignment Audit Record

### Purpose

Every ownership decision — evidence appended to an existing investigation or a new investigation created — MUST produce an append-only audit record. This record is the definitive provenance artifact for why a given evidence item was assigned to a specific `AttackStory`. ADR-013 requires `evidence_appended` narrative revisions to reference this record.

### Required Fields

Every `InvestigationOwnershipAssignment` audit row MUST contain:

| Field | Description |
|---|---|
| `assignment_id` | UUID primary key |
| `evidence_id` | UUID FK to the evidence item being assigned |
| `story_id` | UUID FK to the winning `AttackStory`, or `NULL` when a new investigation is created |
| `assignment_outcome` | Enum: `appended`, `new_investigation` |
| `assigned_at` | UTC timestamp |
| `actor_type` | Always `system` for Epic 10 worker assignments |
| `candidate_story_ids` | Array of investigation UUIDs evaluated in Stage 1 |
| `hard_match_rules_fired` | Array of rule identifiers (e.g., `HM-01`, `HM-02`, `HM-03`) for the winning candidate; empty when `assignment_outcome = new_investigation` |
| `winning_score` | Integer score of the winning candidate; `0` when no candidate won |
| `correlation_window_seconds` | Configured window value applied at assignment time |
| `rejection_reason` | Nullable; populated when `assignment_outcome = new_investigation` (e.g., `no_hard_match`, `all_candidates_terminal`, `window_exceeded`) |

When `assignment_outcome = new_investigation`, the row MUST be written in the same transaction as creation of the new `AttackStory`.

When `assignment_outcome = appended`, the row MUST be written in the same transaction as the `StoryEvidence` join insert.

### Immutability Requirements

The `InvestigationOwnershipAssignment` table is **append-only**. No row MAY be modified or deleted after creation. This table is the ownership counterpart to ADR-014's `InvestigationStateTransition` log.

### Audit Requirements

- Exactly one `InvestigationOwnershipAssignment` row MUST be created per evidence item processed by the ownership algorithm.
- The row MUST be sufficient to reconstruct Stages 1–6: which candidates were considered, which Hard Match rules fired, the winning score, and the final outcome.
- ADR-013 `evidence_appended` narrative revisions MUST reference the corresponding `assignment_id`.
- Ownership assignment queries MUST be supported by `evidence_id`, `story_id`, and `assigned_at` range.

---

## Examples

### Example 1: Single Matching Investigation
New evidence: `type=network`, `ip_address=8.8.8.8`, `host_id=001`, `user_id=Alice`.  
One active investigation exists with `ip_address=8.8.8.8` in its evidence set.  
**Result:** HM-01 (IP match) fires. Score = 40 (IP) + 10 (user) + 10 (host) = 60. Evidence is appended. No new investigation created.

### Example 2: Multiple Matching Investigations
New evidence: `type=process`, `image=cmd.exe`, `host_id=001`, `user_id=Alice`.  
Two active investigations both contain `host_id=001` and `user_id=Alice`. Investigation A has a process chain where `cmd.exe` is the next valid stage. Investigation B has a matching `ip_address`.  
**Result:** Investigation A scores 30 (HM-02) + 10 (user) + 10 (host) = 50. Investigation B scores 40 (HM-01 IP) + 10 (user) + 10 (host) = 60. **Investigation B wins.**

### Example 3: No Matching Investigation
New evidence: `type=file`, `file_path=C:\temp\new_dropper.exe`, `host_id=002`.  
No active investigations contain `host_id=002`. No IOC matches. No chain rule match.  
**Result:** Hard Match evaluation fails for all candidates. **New investigation created.**

### Example 4: Hijacking Prevention
New evidence: `type=auth`, `user_id=Alice`, `host_id=001`.  
Two active investigations exist for `host_id=001`, `user_id=Alice` but neither contains a matching IOC, chain-next match, or parent process link.  
**Result:** Both candidates score only 20 points (10 user + 10 host) but satisfy **zero Hard Match rules**. Both are eliminated in Stage 2. **New investigation created.** This preserves the isolation of two unrelated incidents on the same host and prevents hijacking.

---

## Consequences

### Positive
- **Analyst Explainability:** Every ownership decision can be reconstructed from audit logs as a deterministic sequence of rule evaluations (HM-01, HM-02, HM-03, score). An analyst can always answer "why is this alert in this investigation."
- **Auditability:** The rules are static and code-reviewed, not heuristic. Given the same evidence and the same database state, the algorithm always produces the same result.
- **Hijacking Resistance:** Dimensional similarity (host, user) alone is never sufficient for merge. This is the primary defence against investigation corruption.
- **Low Story Explosion Risk:** HM-02 (Attack Chain) actively promotes grouping of causally-linked events, reducing noise.

### Negative
- **Lateral Movement Edge Case:** If a threat actor pivots from `host=001` to `host=002` using a known user credential, HM-02 will not fire (different host) and HM-01 may not fire (no shared IOC yet). This legitimate multi-host attack may produce two separate investigations. This is an accepted limitation; a future ADR may introduce cross-host chain rules.
- **Performance:** Stage 2 requires loading the evidence dimension indexes of all active investigations within the window. Without proper indexing (`evidence.hash`, `evidence.ip_address`, `story_evidence.story_id`), this query will degrade under high load.
- **JSON Rule Dependency:** HM-02 depends on `chain_rules.json` being current. An incomplete or stale rule file silently degrades correlation fidelity.

---

## Alternatives Considered

**Host-First:** Assigns evidence to the oldest active investigation matching the same `host_id`. Rejected because a compromised host frequently runs parallel unrelated processes (e.g., background crypto-miner coexisting with a targeted APT). Merging them produces an incoherent narrative and destroys MITRE accuracy.

**User-First:** Assigns evidence based on `user_id` match. Rejected because users frequently run legitimate and malicious workloads simultaneously, and a shared identity credential does not imply a shared attack campaign.

**Pure Scoring (Model A):** No Hard Match gate; all candidates score and the highest wins. Rejected because under this model, evidence with only shared `host_id` and `user_id` (score = 20) will still be assigned to the highest-scoring investigation even without any forensic link. This reliably produces investigation hijacking.

**Graph-Based Relationship Ownership (Model D):** Constructs a directed relationship graph between all active evidence nodes and uses graph traversal to determine ownership. Rejected for Aranetra v1.0 as requiring prohibitive query complexity (multi-hop JOIN traversal) and significant infrastructure (graph DB or recursive CTE chains). Deferred as a candidate for a future Enterprise Epic.

---

## Testing Requirements

**Unit Tests:**
- HM-01 fires correctly on exact hash match; does not fire on partial hash or different field.
- HM-01 fires correctly on exact `ip_address` match.
- HM-02 fires only when `host_id` matches AND the chain rule's next stage matches the incoming evidence type.
- HM-03 fires only on exact `parent_process` → `image` string match.
- Stage 3 scoring produces correct totals for all combinations.
- Tie-break rules correctly select by `updated_at`, then by UUID.

**Integration Tests:**
- Submit a 6-alert attack chain sequentially. Verify exactly 1 `AttackStory` is produced at the end.
- Submit 2 alerts sharing `host_id` and `user_id` but no IOC or chain link. Verify 2 separate `AttackStory` records are produced (hijacking prevention test).
- Submit a late-arriving alert (beyond correlation window). Verify a new investigation is created rather than merging with the expired active story.

**Concurrency Tests:**
- Fire 10 simultaneous POST requests for the same host/user/IOC combination. Verify exactly 1 `AttackStory` is produced without database constraint violations.
- Verify the distributed lock on `host_id` prevents race conditions during Stage 2 evaluation.

**Edge Cases:**
- Evidence with no `host_id` and no `user_id` and no IOC: verify new investigation is created.
- Incoming evidence matches a `merged` or `closed` investigation: verify it creates a new investigation and does not reopen the terminal story.
- All active investigations are within the window but all fail Hard Match: verify new investigation is created.

---

## Open Questions

**OQ-01: Cross-Host Attack Chains**  
HM-02 currently requires `host_id` match. Lateral movement attacks pivot between hosts. A future ADR should evaluate cross-host chain rules (e.g., `Auth on host-A → Process on host-B` where both share the same `user_id`).

**OQ-02: Correlation Window Configuration**  
The 2-hour correlation window is a placeholder. SOC environments vary widely (ransomware moves in minutes; APTs move in days). This value should be configurable per deployment and potentially per rule. A future ADR should define the window policy.

**OQ-03: Retroactive Evidence Re-Assignment**  
If a new Hard Match link is discovered after an evidence item has already been assigned to Investigation A (e.g., a later hash lookup confirms the same malware), the platform has no mechanism to re-assign the evidence. This is an accepted limitation for v1.0 and is recorded as technical debt.
