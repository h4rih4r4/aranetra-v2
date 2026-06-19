# ADR-011 — Asynchronous Investigation Pipeline

**Date:** 2026-06-19  
**Status:** PROPOSED  
**Epic:** Epic 10 — Multi-Alert Investigation Correlation  
**Supersedes:** ADR-010 (Synchronous Execution Mandate component only)  
**Related ADRs:** ADR-010 (REST API Layer), ADR-012 (Investigation Ownership Model), ADR-013 (Versioned Narratives), ADR-014 (Investigation Lifecycle), ADR-015 (MITRE Technique Lifecycle)

---

## Context

Aranetra v0.9.x processes security alerts synchronously within the REST API request lifecycle (ADR-010). When a client calls `POST /investigations`, the platform immediately extracts evidence, runs correlation, generates timelines, generates a narrative via AI, and maps MITRE techniques before returning an HTTP response.

Epic 10 introduces stateful, multi-alert investigations designed to reduce alert fatigue by grouping related events. This creates new architectural demands that render the synchronous execution model unviable:

1. **Temporal Context:** Multi-alert correlation requires batching events over time to detect multi-stage attacks. A synchronous pipeline processes alerts in isolation as they arrive.
2. **Expensive Generation:** Re-generating versioned narratives (ADR-013) involves computationally expensive AI/LLM operations that must not block the API for long durations.
3. **Concurrency:** Multiple parallel REST requests for the same host or user could lead to race conditions, database deadlocks, or investigation hijacking.
4. **Availability:** The ingestion endpoint must accept high volumes of raw alert telemetry quickly, regardless of the downstream AI or correlation processing latency.

This ADR deprecates the synchronous processing mandate of ADR-010 in favor of a message-driven, background worker architecture to support Epic 10 micro-batching.

---

## Decision

Adopt an **Asynchronous Background Worker Architecture** with micro-batching.

The platform SHALL decouple alert ingestion from investigation processing. 
1. The `POST /investigations` API endpoint SHALL perform ingestion and validation only, returning `202 Accepted` and placing the extracted evidence into a pending queue.
2. Background workers SHALL periodically consume pending evidence, evaluate ownership, and execute the investigation pipeline asynchronously.

---

## Architecture and Components

### 1. Ingestion Layer (API)

The REST API is responsible for exactly three tasks upon receiving an alert:
1. Validating the alert schema and returning `400 Bad Request` if invalid.
2. Invoking the appropriate `EvidenceExtractorFactory` to decompose the alert into `Evidence` records.
3. Persisting the `Evidence` records to the database with `correlation_status = 'pending'`, placing them into the worker queue, and returning a `202 Accepted` response with a `tracking_id`.

No timeline generation, narrative generation, or correlation logic shall execute within the API thread.

### 2. Message Broker and Queue

The system SHALL utilize a message broker (e.g., Redis or RabbitMQ) to manage task distribution. 
- Evidence items placed into the queue must contain their primary dimensions (e.g., `host_id`, `user_id`, `hash`, `ip_address`) to allow workers to efficiently group them into micro-batches.

### 3. Background Worker (Micro-Batching)

A background worker (e.g., Celery) SHALL execute periodically (or continuously consume off the queue). 
The worker's responsibilities include:
1. **Micro-Batching:** Fetching a batch of pending evidence items and grouping them for evaluation.
2. **Candidate Discovery and Locking:** Identifying candidate `AttackStory` records based on indexable dimensions and acquiring an exclusive distributed lock on the target `AttackStory` UUID to prevent concurrent mutations.
3. **Ownership Evaluation:** Applying the Hard Match and Scoring rules defined in **ADR-012** to assign pending evidence to an existing `AttackStory` or to create a new one.
4. **Pipeline Execution:** Once all evidence for a batch is assigned to an `AttackStory`, the worker SHALL execute the `TimelineEngine`, `NarrativeEngine`, and `MitreMapper` exactly **once** for that story.
5. **Revision Generation:** Generating exactly one `NarrativeRevision` per `AttackStory` per batch cycle, compliant with **ADR-013** and **ADR-015**.
6. **State Validation:** Rejecting evidence or halting operations for investigations in non-eligible states as defined in **ADR-014**.

---

## System Requirements

### Concurrency Model

- **Locking Scope:** Candidate discovery runs lock-free. Once ADR-012 evaluation selects a winning `AttackStory`, the worker MUST acquire an exclusive distributed lock on that `AttackStory`'s UUID prior to mutating the `StoryEvidence` mappings and triggering the pipeline.
- If the lock cannot be acquired within a configured timeout, the evidence assignment is aborted and left in the `pending` state to be retried in the next batch.

### Batch Execution Rules

To prevent performance degradation and excessive LLM API costs:
- ADR-012 ownership assignment is evaluated iteratively in memory for each evidence item in the micro-batch.
- The heavy pipeline (`TimelineEngine`, `NarrativeEngine`, `MitreMapper`) MUST run exactly **once** per mutated `AttackStory` at the end of the batch cycle. Ten pending evidence items assigned to the same story in a single batch shall result in exactly one new `NarrativeRevision`.

### Idempotency Requirements

- The worker logic MUST be idempotent. If a worker crashes mid-execution and the batch is retried, the system must not create duplicate `StoryEvidence` links or duplicate `AttackStory` records.
- Evidence persistence and ownership assignment audit logging MUST occur in a single atomic database transaction before releasing the concurrency lock.

### Failure Handling and Retries

- **Transient Failures:** (e.g., LLM API timeout, DB lock timeout). The task is marked for retry with exponential backoff. The evidence remains `pending`.
- **Permanent Failures:** (e.g., un-parsable evidence due to an extractor bug). After the maximum retry threshold is exceeded, the evidence `correlation_status` transitions from `pending` to `failed`. 
- **Dead Letter Queue (DLQ):** Failed evidence items are moved to a DLQ for administrator review. They do not block subsequent processing for other evidence.

### Audit Requirements

- The worker MUST strictly produce the `InvestigationOwnershipAssignment` records mandated by ADR-012 for every evidence item it evaluates.
- Every state transition or revision generation performed by the worker MUST record `actor_type = 'system'`.
- Failed task evaluations must be logged with the corresponding `tracking_id` returned to the client during API ingestion.

---

## Consequences

### Positive
- **API Resilience:** The ingestion API is shielded from downstream LLM latency and correlation spikes.
- **Batch Efficiency:** Batching related evidence before running narrative generation drastically reduces LLM token consumption and API costs.
- **Concurrency Safety:** Explicit locking on `AttackStory` UUIDs prevents the race conditions inherent in a synchronous model.
- **Epic 10 Viability:** Multi-alert correlation is only possible with a stateful window that evaluates evidence over time.

### Negative
- **Operational Complexity:** Introduces a message broker (Redis/RabbitMQ) and background workers (Celery) into the deployment architecture.
- **Processing Latency:** Security analysts will experience a brief delay (seconds to minutes, depending on batch frequency) between an alert arriving and its narrative updating in the UI.
- **Tracing Difficulty:** Troubleshooting failures requires tracing `tracking_id` from the API response into the asynchronous worker logs.

---

## Testing Strategy

- **Idempotency Tests:** Send identical task payloads to the worker and verify that duplicate evidence and narrative revisions are not created.
- **Concurrency Tests:** Spawn multiple workers and simulate high-volume, concurrent evidence arrival mapping to the same IP address. Verify that the UUID lock prevents DB deadlocks and ensures serialized revisions.
- **Retry Tests:** Mock a transient LLM API failure during `NarrativeEngine` execution. Verify that the task is retried and eventually completes, producing a valid revision.
- **Batching Efficiency Tests:** Send 5 related evidence items in a single batch and assert that the `NarrativeEngine` is invoked exactly once.
