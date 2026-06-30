# Epic 11 — Wazuh Integration

**Status:** COMPLETE  
**Goal:** Integrate the Wazuh Indexer (OpenSearch) with the Aranetra v2 platform to retrieve and normalize security alerts.

---

## Background and Context

Aranetra processes security alerts to discover and reconstruct attack stories. In previous epics, alerts were manually ingested via REST endpoints or mock fixtures. This Epic establishes a production-ready, live connection to a Wazuh Indexer deployment to automate telemetry ingestion.

---

## Goals and Non-Goals

### Goals
- Establish a secure, high-performance connection to Wazuh Indexer.
- Retrieve Wazuh alerts matching target criteria with pagination and resilience.
- Validate and normalize raw Wazuh alerts into type-safe `EvidenceItem` schemas.
- Preserve full provenance, timestamps, rules, user identifiers, and raw payloads.

### Non-Goals
- Ingesting alerts continuously via scheduler/daemon (this is Phase C).
- Creating new `EvidenceType` categories or modifying downstream engines.
- Refactoring `EvidenceExtractorFactory` dispatcher logic.

---

## Implementation Plan

### Phase A: Wazuh Client Foundation (COMPLETE)
- Configured connection details (TLS validation, timeouts, credentials).
- Implemented client health check.

### Phase B1: Wazuh Alert Retrieval (COMPLETE)
- Query execution with index discovery.
- Pagination using `search_after` to handle large result sets.

### Phase B2: Wazuh Alert Normalization (COMPLETE)
- Create `WazuhAlertNormalizer` to convert raw Wazuh alert dicts to `EvidenceItem`.
- Validate required fields (ID, rule, timestamp).
- Handle malformed inputs gracefully with domain exceptions (`WazuhValidationError`).
- Preserve all metadata including original alert string ID and raw payload.

### Phase C: Stateful Polling & Checkpointing (COMPLETE)
- Implement `CheckpointStore` for atomic, file-backed search_after anchor serialization.
- Implement `WazuhPoller` to execute exactly one poll cycle, normalize alerts, invoke ingestion hooks, and advance the checkpoint per page.
- Implement `PollScheduler` to control intervals, backoff, and thread lifecycle.

### Phase D: FastAPI Runtime Integration (COMPLETE)
- Integrate background `PollScheduler` into the FastAPI startup/shutdown `lifespan` event loop.
- Expose a public, unauthenticated `/health/wazuh` endpoint tracking background poller execution state and metrics.
- Implement end-to-end integration tests validating the scheduler lifespan, successful poll cycles, and checkpoint persistence.

---

## Test Plan

### Unit Tests
- Test connection and retry policy.
- Test normalizer validation: missing ID, missing rule, missing timestamp, invalid type.
- Test normalizer conversion: process alert, network alert, unknown rule return empty.
- Test metadata preservation in `data`.
- Test `CheckpointStore`: load/save, missing file, corrupted JSON, partial file, unsupported schema_version, and permission errors.
- Test `WazuhPoller`: success, callback failure, checkpoint advancement, duplicate delivery, empty pages, and authentication errors.
- Test `PollScheduler`: start/stop lifecycle, thread daemon validation, auth error permanently exits scheduler, transient error recovery, and backoff sleep.

### Integration and E2E Tests
- Validate normalizer integration with `EvidenceExtractorFactory`.
- Validate background scheduler startup/shutdown lifecycle during application lifespan.
- Validate `/health/wazuh` endpoint responses (active, disabled).
- Validate end-to-end alert ingestion, normalization, callback execution, and checkpoint persistence under repeated polling cycles.

---

## Technical Debt Introduced

None.

---

## Completion Checklist

- [x] Phase A foundation client implemented
- [x] Phase B1 alert retrieval and pagination implemented
- [x] Phase B2 alert normalizer implemented
- [x] Unit test coverage for normalizer validation and mapping
- [x] Expose normalizer and validation exceptions from integration init
- [x] Phase C ingestion scheduler and collection (COMPLETE)
- [x] Phase D FastAPI lifespan integration, health check endpoint, and E2E tests (COMPLETE)

---

## Approval

- **Role:** SOC Platform Architect  
- **Decision:** APPROVED
