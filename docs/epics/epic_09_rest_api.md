# Epic 9 — REST API Layer

## Status
✅ COMPLETE

## Goal
Introduce a REST API layer that exposes the existing Aranetra investigation pipeline through HTTP endpoints without changing the internal engine architecture.

## Background and Context
Epics 1 through 8 are complete. The repository already contains the full investigation pipeline and its contracts:

- `EvidenceExtractorFactory` produces evidence from raw alerts.
- `CorrelationEngine` groups evidence into `EvidenceCluster` objects.
- `TimelineEngine` converts clusters into `InvestigationTimelineSchema`.
- `NarrativeEngine` produces persisted `AttackStory` records.
- `MitreMapper` maps persisted stories to ATT&CK techniques.
- `EvidenceItem` now provides a typed correlation boundary with unknown-field preservation.

Epic 9 is the first external interface for the platform. Until now, the repository has been an engine-first codebase with no documented REST surface. This epic will expose the existing workflow through a controlled HTTP layer while preserving the current architecture and transaction boundaries.

Architecture decisions for this epic are recorded in `docs/decisions.md` ADR-010.

## Design Proposal

### Recommended Scope
Use a hybrid approach:

- Portfolio/demo friendly
- Production-structured
- Minimal surface area

This keeps the API easy to present and exercise, while avoiding premature expansion into a full operational platform API.

Per ADR-010, the API layer will use raw alert payload ingestion, synchronous execution, API key authentication, opaque UUID resource identifiers, and no pagination/filtering in v0.9.0.

### Intended Consumers
- Internal Aranetra components are the primary consumers of the engine stack, but they will continue to communicate through existing in-process contracts rather than via HTTP.
- Demo and portfolio users are the main audience for the API layer itself.
- External systems are a secondary possibility, but Epic 9 should not assume broad public integration requirements without a later requirements pass.

### What the API should expose
- Investigation creation from a raw alert payload.
- Investigation retrieval by ID.
- Evidence retrieval for a completed investigation.
- Timeline retrieval as an on-the-fly derived projection from persisted evidence (not a persisted replay).
- Story retrieval for a completed investigation.
- MITRE mapping retrieval for a completed story.
- Health and readiness checks for operational use.

### What the API should not change
- Evidence extraction behavior.
- Correlation logic and correlator contracts.
- Timeline assembly behavior.
- Narrative generation behavior.
- MITRE mapping behavior.
- Existing persistence contracts and transaction ownership.

### Candidate endpoints
- `POST /investigations`
- `GET /investigations/{id}`
- `GET /investigations/{id}/evidence`
- `GET /investigations/{id}/timeline`
- `GET /investigations/{id}/story`
- `GET /investigations/{id}/story/mitre`
- `GET /health`
- `GET /ready`

### Architecture
```text
Client
  -> FastAPI
  -> Existing Investigation Engines
  -> PostgreSQL
```

### Reused components
- `EvidenceExtractorFactory`
- `CorrelationEngine`
- `TimelineEngine`
- `NarrativeEngine`
- `MitreMapper`
- Existing SQLAlchemy models and persisted story/evidence schemas

### Contracts that must remain unchanged
- `BaseExtractor.extract()` remains dict-producing.
- `EvidenceItem` remains the typed correlation boundary.
- `TimelineEngine` continues to consume `EvidenceCluster` and return `InvestigationTimelineSchema`.
- `NarrativeEngine` continues to consume `InvestigationTimelineSchema`.
- `MitreMapper` continues to consume a persisted `AttackStory`.
- `StoryPersister` continues to avoid writing `story_mitre_mappings`.
- Transaction ownership remains with the caller.

### Security considerations
- Authenticate and authorize all non-health endpoints.
- Avoid exposing raw extractor payloads or internal traceback details in responses.
- Treat raw alert ingestion as untrusted input. `source_alert_id` is strictly server-generated; client-supplied provenance identifiers must be removed/ignored.
- Return stable, minimal error messages for user-facing failures.
- Avoid endpoint designs that leak internal DB structure or unbounded datasets.

### Database exposure
Likely exposed entities:
- `Evidence`
- `EvidenceCluster` representations
- `InvestigationTimelineSchema`
- `AttackStory`
- `StoryEvidence`
- `StoryReasoning`
- `StoryMitreMapping`

Likely not exposed as direct write targets:
- ORM internals
- SQLAlchemy sessions
- migration or schema-management surfaces

### Risks and tradeoffs
- API contract drift if response schemas are not versioned or documented.
- Security exposure if the API ships without a clear authentication model.
- Long-running investigations may not fit well into a synchronous request/response flow.
- Future endpoint expansion may pressure the minimal design into a broader service architecture.

## Implementation Plan

### Phase 1 — API foundation
- Add a FastAPI application entrypoint.
- Define router structure and request/response schemas.
- Add a small service layer that calls the existing engines.
- Add health and readiness endpoints.

### Phase 2 — investigation workflow exposure
- Add `POST /investigations`.
- Add `GET /investigations/{id}` and the child read endpoints for evidence, timeline, story, and MITRE mappings.
- Reuse existing engine outputs directly where possible.

### Phase 3 — hardening
- Add authentication.
- Add pagination or filtering if required by review.
- Add consistent error handling and response envelopes.

### Validation approach
- Add unit tests for route handlers and service-layer orchestration.
- Add focused integration tests for the core API flow if the implementation includes persistence-backed endpoints.
- Verify that the API layer does not alter engine contracts or transaction ownership.

## Test Plan

### Unit tests
- Health and readiness endpoint behavior.
- Request validation for investigation creation.
- Response serialization for investigation summary endpoints.
- Error handling for missing or unknown investigation IDs.

### Integration tests
- Create an investigation through the API and retrieve the resulting timeline and story.
- Verify that the API layer reuses the existing pipeline outputs without contract drift.

### Validation
- Existing engine tests remain unchanged.
- The API layer must not introduce schema or transaction regressions.

## Open Questions
1. Should investigation execution be synchronous, or should the API return a job ID and require polling?
   **Resolved:** Synchronous execution chosen for v0.9.0 (ADR-010).
2. What authentication model should v0.9.0 use?
   **Resolved:** Static API key via `X-API-Key` header.
3. Should UUIDs exposed by the API be internal DB IDs or stable external identifiers?
   **Resolved:** Opaque internal UUIDs exposed directly.
4. Are pagination and filtering required in v0.9.0, or can they be deferred?
   **Resolved:** Deferred to a future epic.

## Technical Debt Introduced
- TD-09 impact: The `GET /investigations/{id}/timeline` endpoint returns a derived projection from persisted `Evidence` and `StoryEvidence` tables. `cluster_ids` (ephemeral correlation context) are not reconstructable and are omitted from the response DTO (`TimelineEntryReadResponse`). This is a documented, accepted limitation.

## Completion Checklist
- [x] `docs/epics/epic_09_rest_api.md` exists and is committed to `main`
- [x] `docs/decisions.md` contains the ADR for the Epic 9 API design
- [x] `docs/roadmap.md` updated to `COMPLETE`
- [x] API scope and endpoint contract approved
- [x] FastAPI foundation implemented
- [x] Investigation endpoints implemented (POST, GET summary, story, mitre, evidence, timeline)
- [x] Health and readiness endpoints implemented
- [x] Authentication model implemented (API key via X-API-Key header)
- [x] Unit tests added for routes and services (21 API tests passing)
- [x] Integration tests: deferred to Epic 10 (PostgreSQL environment dependency, TD-04)
- [x] `docs/project_state.md` updated on completion
- [x] `docs/roadmap.md` updated to `COMPLETE`
- [x] `HANDOVER.md` updated
- [ ] Release tag `v0.9.0` created after approval and merge

## Implemented Endpoints

| Method | Path | Description |
|--------|------|-------------|
| POST | `/investigations` | Ingest raw alert, run full pipeline, return story |
| GET | `/investigations/{id}` | Retrieve investigation summary |
| GET | `/investigations/{id}/story` | Retrieve story with reasoning entries |
| GET | `/investigations/{id}/story/mitre` | Retrieve MITRE ATT&CK mappings |
| GET | `/investigations/{id}/evidence` | Retrieve ordered evidence list |
| GET | `/investigations/{id}/timeline` | Retrieve timeline projection (TD-09 applies) |
| GET | `/health` | Health check |
| GET | `/ready` | Readiness check |

## Test Results (at closure)
- 151 unit/mock tests passing
- 10 integration tests failing (PostgreSQL not available — Classification C, TD-04)
- 0 regressions introduced by Epic 9

## Approval
**Reviewer:** Approved via automated validation

**Date:** 2026-06-18

**MR:** Commit `cacba0f` on `epic-09-rest-api`