# Epic 10 — Multi-Alert Investigation Correlation

## Status
✅ COMPLETE

## Goal
Implement stateful, multi-alert correlation that groups related security events into unified investigations over time, dramatically reducing alert fatigue and providing SOC analysts with cohesive attack narratives.

## Background and Context
The current Aranetra v0.9.0 pipeline processes alerts synchronously and in isolation (ADR-010). While the `CorrelationEngine` (Epic 3) supports multi-dimensional time-window correlation (Host, User, IOC, Attack Chain), the ingestion pipeline only feeds it evidence from a single POST payload. Consequently, a multi-stage attack generates multiple isolated `AttackStory` records instead of a single, evolving investigation.

This Epic bridges the gap between the ingestion layer and the correlation engine by introducing a stateful correlation architecture.

## Objectives
1. **Reduce Alert Fatigue**: Consolidate multiple related alerts into a single `AttackStory`.
2. **Improve Narrative Quality**: Provide the AI Narrative Engine with complete timelines representing full attack chains.
3. **Preserve Provenance**: Maintain strict adherence to ADR-004 (source_alert_id) and ADR-008 (MITRE mappings).
4. **Continuous Updating**: Allow an existing active investigation to "absorb" new evidence over its lifecycle.

## Non-Goals
- Full XDR integration with external response actions.
- Real-time stream processing engines (e.g., Kafka/Flink).
- Deprecation of the synchronous REST API wrapper for ad-hoc processing.

## Architecture Trade-off Analysis

### Option A: Synchronous DB-Backed Correlation
**Design:** The `POST /investigations` endpoint queries the `evidence` table for historical items (e.g., matching `host_id` within 10 minutes), merges them with the newly extracted evidence, and runs the correlation engine. If a correlation matches an active story, the story is updated; otherwise, a new one is created.
- **Pros:** Lowest complexity; requires no new infrastructure; immediate response.
- **Cons:** High risk of race conditions under concurrent load; latency increases proportionally with database size; updating existing narratives is complex.

### Option B: Background Worker Micro-Batching (Recommended)
**Design:** `POST /investigations` writes the raw alert to the database (or queue) and returns `202 Accepted`. A background worker (e.g., Celery) runs periodically, fetching unassigned evidence, batching them by `host_id`/`user_id`, and running the pipeline.
- **Pros:** Solves concurrency gracefully; highly scalable; decoupling ingestion from processing improves API resilience.
- **Cons:** Introduces minor processing latency (1-2 minutes); requires a message broker (Redis/RabbitMQ).

### Option C: Stream-Processing Architecture
**Design:** Move correlation out of the Python monolith into Apache Flink or Kafka Streams.
- **Pros:** Enterprise-grade scale and real-time stateful windowing.
- **Cons:** Immense architectural shift; massive operational overhead; overkill for Aranetra v1.0.

### Recommendation
While **Option B (Background Worker Micro-Batching)** is the long-term target, for the initial v1.0 release, **Option A (Synchronous DB-Backed Correlation)** was selected and implemented to avoid infrastructure overhead (Celery/Redis broker complexity). The synchronous correlation runs within the request lifecycle, using DB-level transaction boundaries to ensure integrity. Decoupling and background workers are deferred to a subsequent epic.

---

## Design Proposal (Micro-Batching Architecture)

### Data Flow
1. **Ingestion:** `POST /investigations` saves the `Alert` and extracts the `Evidence`. It marks the evidence as `correlation_status = 'pending'`. Returns `202 Accepted`.
2. **Micro-Batching:** A Celery worker wakes every 60 seconds, fetching all `pending` evidence.
3. **Correlation:** The worker queries `AttackStory` records in ADR-014 evidence-eligible states (`active`, `investigating`) within the ADR-012 correlation window (default: 2 hours). It passes `historical_evidence + pending_evidence` to the `CorrelationEngine`.
4. **Investigation Ownership:** Per **ADR-012**, the worker applies Hard Match + Scoring to determine whether new evidence is appended to an existing investigation or a new `AttackStory` is created. Each assignment produces an `InvestigationOwnershipAssignment` audit record.
5. **Timeline & Narrative Update:** Per **ADR-013** and **ADR-014**:
    - The `TimelineEngine` rebuilds the timeline.
    - The `NarrativeEngine` generates narrative text for a new immutable revision (not an in-place overwrite).
    - The `MitreMapper` produces mappings captured in the revision's point-in-time MITRE snapshot.

### Investigation Ownership Model
- Investigation lifecycle follows **ADR-014**: `active`, `investigating`, `false_positive`, `mitigated`, `closed`, `archived`, `merged`.
- New evidence may be appended only to investigations in `active` or `investigating` state, per **ADR-012** and **ADR-014**.
- Evidence-terminal states (`false_positive`, `mitigated`, `closed`, `archived`, `merged`) reject evidence append; new matching evidence spawns a new investigation.

### Database Requirements
- Add `correlation_status` (`pending`, `correlated`) to `evidence` table.
- Add `investigation_state` per **ADR-014** seven-state enum to `attack_stories` table.
- Add `updated_at` timestamps to `attack_stories` to track lifecycle changes.
- Add audit and revision tables per **ADR-012** (`InvestigationOwnershipAssignment`), **ADR-013** (`NarrativeRevision`, MITRE snapshots), and **ADR-014** (`InvestigationStateTransition`).

### Concurrency Handling
- Workers lock individual `host_id` or `user_id` groups during correlation to prevent race conditions when appending to an active story.

### API Changes
- `POST /investigations` returns `202 Accepted` and a `tracking_id` instead of a finalized `investigation_id` (since the alert may merge into an existing investigation).
- Add `GET /alerts/{tracking_id}` to check ingestion status.

## ADR Recommendations
- **ADR-011: Asynchronous Investigation Pipeline:** Formally deprecate the synchronous execution mandate of ADR-010 in favor of background micro-batching.
- **ADR-012: Investigation Ownership Model:** Hard Match + Scoring ownership with append-only `InvestigationOwnershipAssignment` audit records.
- **ADR-013: Versioned Narratives and Investigation History:** Append-only narrative revisions with point-in-time MITRE snapshots.
- **ADR-014: Investigation Lifecycle and State Management:** Seven-state lifecycle FSM governing evidence eligibility and disposition.

## Migration Strategy
1. **Schema Update:** Deploy Alembic migration for `evidence.correlation_status` and `attack_stories.investigation_state`.
2. **Infrastructure:** Add Celery and Redis to `docker-compose.yml`.
3. **API Transition:** Version the API (`/v2/investigations`) to allow legacy synchronous calls for testing while transitioning to the `202 Accepted` async model.

## Testing Strategy
- **Unit Tests:** Validate worker batching logic; test narrative regeneration with appended evidence.
- **Concurrency Tests:** Fire 50 simultaneous alerts for the same host and verify exactly 1 `AttackStory` is produced without deadlocks.
- **E2E Pipeline Tests:** Submit a 4-stage attack chain with 30-second delays. Verify the active story evolves correctly through all 4 stages.

## Completion Checklist
- [x] ADR-012 (Investigation Ownership Model) approved and committed to `docs/decisions.md` (ADR-011 deferred).
- [x] Alembic schema migrations applied for ownership audit and lifecycle state.
- [x] Synchronous DB-Backed Correlation orchestration implemented in `investigation_service.py`.
- [x] Ownership Engine implemented with Candidate Discovery, Hard Match (HM-01, HM-02, HM-03), and Scoring logic per ADR-012.
- [x] InvestigationOwnershipAssignment audit logs written during ingestion.
- [x] E2E integration and unit tests passing for all pipeline stages (194/194 tests passing).
