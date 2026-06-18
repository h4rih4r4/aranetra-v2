# Epic 9.1 — Investigation Discovery

## Status
📝 DESIGN REVIEW

## Problem Statement
Aranetra v0.9.0 introduced a robust REST API for ingesting alerts and retrieving detailed investigation artifacts via specific UUIDs. However, there is no endpoint to list or discover existing investigations. This creates a critical workflow gap for the Epic 10 Analyst UI, as analysts would be forced to manually input UUIDs to view data, fundamentally breaking standard SOC queue-based triage workflows.

## Goal
Implement the smallest possible backend enhancement to unblock the Epic 10 Analyst UI by providing a lightweight investigation discovery endpoint and enabling cross-origin requests.

## Scope
- Implement `GET /investigations` to return a bounded list of recent investigation summaries.
- Add FastAPI CORS middleware to allow the future Epic 10 frontend to communicate with the backend.

## Non-goals
- No pagination in v0.9.1.
- No filtering or search capabilities.
- No case-management features or analyst disposition workflows.
- No schema migrations or database architecture changes.
- No UI development (deferred to Epic 10).

## Proposed API Contract

**Endpoint**: `GET /investigations`
**Authentication**: `X-API-Key` header (consistent with Epic 9).

**Query Parameters**:
- `limit` (int): Number of results to return. Default: 50. Maximum strictly bounded (e.g., 100) to prevent payload bloat.

**Ordering**: 
- Newest first (ordered by `created_at` DESC).

**Response Schema** (List of summaries):
```json
[
  {
    "id": "uuid",
    "created_at": "datetime",
    "severity": "string",
    "confidence": "string",
    "status": "string",
    "title": "string"
  }
]
```

## CORS Considerations
CORS configuration is a backend infrastructure concern. It is explicitly included in the scope of Epic 9.1 so that the FastAPI application is natively prepared to accept requests from the Epic 10 React frontend (e.g., `http://localhost:3000`), avoiding backend modifications during a frontend-focused epic.

## Risks
- **Performance Constraints**: Fetching investigations requires querying the `AttackStory` table. Without pagination, the `limit` must be strictly enforced at the database query level to prevent massive data loading on busy SOC instances.
- **N+1 Query Temptations**: If the summary lacks critical triage fields, the Epic 10 UI might attempt to query the detail endpoint for every investigation in the list, destroying performance. The summary DTO must contain enough context (`severity`, `title`, etc.) for immediate triage decisions.

## Test Strategy
- Unit tests verifying the `GET /investigations` route logic.
- Verify `limit` enforcement (defaults and upper bounds).
- Verify chronological ordering (newest first).
- Verify `X-API-Key` authorization behavior.
- Verify CORS headers are appropriately applied.

## Completion Checklist
- [x] `docs/epics/epic_09_1_investigation_discovery.md` exists and is committed.
- [ ] Add `GET /investigations` endpoint and response DTOs.
- [ ] Add CORS middleware configuration to FastAPI app.
- [ ] Unit tests written and passing.
- [ ] `docs/roadmap.md` updated.
- [ ] `HANDOVER.md` updated.
