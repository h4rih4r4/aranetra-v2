# Epic 11 — Wazuh Integration

**Status:** IN PROGRESS  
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

### Phase B2: Wazuh Alert Normalization (IN PROGRESS)
- Create `WazuhAlertNormalizer` to convert raw Wazuh alert dicts to `EvidenceItem`.
- Validate required fields (ID, rule, timestamp).
- Handle malformed inputs gracefully with domain exceptions (`WazuhValidationError`).
- Preserve all metadata including original alert string ID and raw payload.

---

## Test Plan

### Unit Tests
- Test connection and retry policy.
- Test normalizer validation: missing ID, missing rule, missing timestamp, invalid type.
- Test normalizer conversion: process alert, network alert, unknown rule return empty.
- Test metadata preservation in `data`.

### Integration Tests
- Validate normalizer integration with `EvidenceExtractorFactory`.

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
- [ ] Phase C ingestion scheduler and collection (Future)

---

## Approval

- **Role:** SOC Platform Architect  
- **Decision:** APPROVED
