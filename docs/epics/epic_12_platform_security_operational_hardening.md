# Epic 12 — Platform Security & Operational Hardening

## Status
**Status:** ✅ COMPLETE  
**Version:** `v1.2.0`  
**Date:** 2026-06-30  
**Epic Document:** `docs/epics/epic_12_platform_security_operational_hardening.md`

---

## Goal
The primary goal of Epic 12 is to transition Aranetra from a functional laboratory prototype into a production-hardened Security Operations Centre (SOC) platform. This requires implementing robust multi-user authentication, granular Role-Based Access Control (RBAC), secure secret and configuration validation, non-repudiation audit logging, API rate limiting, and response sanitization.

---

## Background and Context
Aranetra v1.1.0 succeeded in building a fully functional security alert parsing, correlation, narrative generation, and Wazuh integration pipeline. However, its security profile is insufficient for production deployment:
1. **Single Static Key:** Authentication relies on a single shared `X-API-Key` environment variable, which prevents tracking individual analyst actions.
2. **No Role-Based Authorization:** Anyone with the API key can run ingestion, read sensitive stories, or change investigation state. In a SOC, separation of duties is mandatory.
3. **No Active Audit Trails:** The `investigation_state_transitions` table is defined but remains unwritten during state-changing operations.
4. **Information Disclosure:** Unhandled database or engine exceptions bubble up to the client, exposing details of the database schema and execution logic.
5. **Denial of Service Risks:** The API has no rate-limiting protection on sensitive authentication or alert ingestion endpoints.
6. **Ephemeral Production Paths:** Wazuh checkpoint and lock files default to the transient `/tmp` directory, risking data loss and lock collisions on system reboots in containerized environments.

---

## Design Proposal

### 1. Authentication and Token Lifecycle
To support multiple analysts and automated systems, we will replace the static API key check with OAuth2 Password Flow using JSON Web Tokens (JWT):
*   **Users:** A database-backed `users` table will store user credentials. Password hashes will be computed using Argon2id (or bcrypt if library constraints apply).
*   **Token Issuance (`/auth/token`):** Exposes a POST endpoint accepting standard form credentials. Returns a short-lived access token (JWT, 15-minute expiry) and a cryptographically secure random refresh token.
*   **Token Refresh (`/auth/refresh`):** Re-issues an access token upon validation of a persistent, unexpired, and unrevoked refresh token.
*   **Roles:** Roles will directly align with the database's existing `actor_type_enum`:
    *   `system`: Used by pollers, scrapers, and external ingestion pipelines.
    *   `analyst`: Used by security analysts for triage, notes, and investigation review.
    *   `manager`: Used by SOC managers for administrative tasks, user management, and finalizing investigation lifecycles.

```mermaid
sequenceDiagram
    participant Client as Frontend/Client
    participant API as FastAPI Router
    participant Auth as Auth Dependency
    participant DB as PostgreSQL
    
    Client->>API: POST /auth/token (username, password)
    API->>DB: Query User by Username
    DB-->>API: User Record & Hash
    API->>API: Verify Password Hash
    API->>DB: Insert Refresh Token (Hashed)
    API-->>Client: 200 OK (Access JWT [15m], Refresh Token [7d])
    
    Note over Client,API: Subsequent Requests
    Client->>API: GET /investigations/ (Authorization: Bearer <JWT>)
    API->>Auth: Verify JWT & Extracted Role
    Auth-->>API: Valid Identity (Analyst role)
    API->>DB: Fetch Investigations
    API-->>Client: 200 OK (Data)
```

### 2. Role-Based Access Control (RBAC)
FastAPI's dependency injection (`Depends`) will enforce endpoint access permissions using three helper guards:
*   `require_system`: Restricts access to ingestion and background poller status checks.
*   `require_analyst`: Grants read-only and standard triage access to investigations.
*   `require_manager`: Required for high-privilege operations (e.g. manually deleting stories, archiving investigations, or editing users).

| Endpoint | Method | Required Role | Audit Recorded |
|----------|--------|---------------|----------------|
| `/auth/token` | POST | Anonymous | No |
| `/auth/refresh` | POST | Anonymous | No |
| `/investigations/` | POST | `system` | Yes (Ownership Assignment) |
| `/investigations/` | GET | `analyst` | No |
| `/investigations/{id}` | GET | `analyst` | No |
| `/investigations/{id}/state`| PATCH | `analyst`, `manager` | Yes (State Transition) |
| `/investigations/{id}/story` | GET | `analyst` | No |
| `/users/` | POST/GET | `manager` | Yes (User Management Log) |

### 3. Non-Repudiation Audit Logging
To satisfy compliance and security forensics, every state change and access exception must be logged.
*   **State transitions:** When the status of an investigation is updated via `PATCH /investigations/{id}/state` (e.g., from `active` to `closed` or `false_positive`), a new record must be inserted into the `investigation_state_transitions` table.
*   **Attribution:** The `actor_id` field must record the active user's database ID, and the `actor_type` must match their role enum (`analyst`, `manager`).
*   **Structured Logs:** Audit logs will be piped to stdout as structured JSON messages, detailing timestamp, user IP, username, role, API path, resource UUID, and the action taken.

### 4. Operational Hardening & Middleware
We will inject three custom middlewares into the FastAPI application stack:
*   **Security Headers Middleware:** Configures HTTP response headers to protect against clickjacking, MIME-sniffing, and cross-site scripting:
    ```
    Content-Security-Policy: default-src 'self'; frame-ancestors 'none';
    Strict-Transport-Security: max-age=63072000; includeSubDomains; preload
    X-Content-Type-Options: nosniff
    X-Frame-Options: DENY
    Referrer-Policy: strict-origin-when-cross-origin
    ```
*   **Global Exception Boundary Middleware:** Captures any uncaught database, engine, or system exception. It prints a unique `Error-ID` along with the full traceback to the application logs, and returns a sanitized JSON body conforming to RFC 7807 (Problem Details) containing the `Error-ID` but omitting internal pathing, query, or SQL traces.
*   **Rate Limiting Middleware:** Integrates `slowapi` to protect endpoints from brute-force and resource-exhaustion attacks. Limit targets:
    *   `/auth/token`: 5 requests/minute per IP.
    *   `POST /investigations`: 30 requests/minute per source.

---

## Implementation Plan

### Phase 1: Authentication & User Persistence
1.  **Database Migration (Alembic):**
    *   Create a `users` table with columns: `id` (UUID, PK), `username` (VARCHAR, Unique, Indexed), `password_hash` (VARCHAR, Nullable), `role` (`actor_type_enum`), `is_active` (BOOLEAN, Default True), `created_at` (DateTime, TZ), and `updated_at` (DateTime, TZ).
    *   Create a `refresh_tokens` table with columns: `id` (UUID, PK), `user_id` (UUID, FK to `users.id`, Cascade Delete), `token_hash` (VARCHAR, Indexed), `expires_at` (DateTime, TZ), `is_revoked` (BOOLEAN, Default False), and `created_at` (DateTime, TZ).
2.  **Auth Utilities:**
    *   Implement password hashing using `passlib` with the `argon2` backend.
    *   Implement JWT creation, verification, and decoding helpers using `pyjwt`.
3.  **Auth Schemas:**
    *   Define `Token`, `TokenPayload`, `UserCreate`, `UserRead`, and `UserUpdate` DTOs.
4.  **Auth Routes:**
    *   Implement `POST /auth/token` issuing JWT Access and database Refresh tokens.
    *   Implement `POST /auth/refresh` rotating the tokens.

### Phase 2: RBAC Guards & API Key Migration
1.  **FastAPI Dependencies:**
    *   Create `get_current_user` resolving Bearer tokens.
    *   Create role verification guards: `require_role(allowed_roles: List[str])`.
2.  **Endpoint Refactoring:**
    *   Replace `get_api_key` in `backend/app/api/routers/investigations.py` with the appropriate `Depends(require_role(...))` dependency checks.
    *   Maintain compatibility with testing routes by introducing an integration-level mock dependency override system.
3.  **Frontend API Client Cleanup:**
    *   Remove static `'SECRET_API_KEY'` defaults from `frontend/src/api/client.ts`.
    *   Update client routing to capture and attach `Authorization: Bearer <JWT>` header, caching tokens in secure storage.

### Phase 3: Investigation State Auditing
1.  **State Transition Endpoint:**
    *   Implement a new endpoint: `PATCH /investigations/{id}/state`.
    *   Accepts a payload with `state` (`investigation_state_enum`) and `reason` (TEXT).
    *   Verifies authorization (`analyst` or `manager`).
2.  **Audit Persistence Service:**
    *   Update `investigation_service.py` to handle the transition logic.
    *   Insert a row into `InvestigationStateTransition` recording `story_id`, `from_state`, `to_state`, `actor_type`, `actor_id` (current user UUID), and the provided `reason`.
    *   Execute this inside the database transaction boundary, committing atomically.

### Phase 4: Operational Security Hardening
1.  **Middleware Injection:**
    *   Implement and mount `SecurityHeadersMiddleware` in `backend/app/main.py`.
    *   Mount and configure `slowapi` rate limiter in `main.py` and routers.
    *   Implement `GlobalExceptionBoundaryMiddleware` in `backend/app/main.py`.
2.  **Secure Settings Enforcement:**
    *   Update `backend/app/config.py` validator `_enforce_production_constraints`.
    *   Assert that when `ENV="production"`:
        *   `WAZUH_CHECKPOINT_FILE` is not in `/tmp/` or `/tmp` subdirectories.
        *   `WAZUH_LOCK_FILE` is not in `/tmp/` or `/tmp` subdirectories.
        *   Raise a startup error if constraints fail.
3.  **Database Connection Pooling:**
    *   Expose SQLAlchemy connection parameters in `Settings`:
        *   `DATABASE_POOL_SIZE` (default: 10, production-validated >= 20)
        *   `DATABASE_MAX_OVERFLOW` (default: 5)
        *   `DATABASE_POOL_RECYCLE` (default: 1800)

---

## Test Plan

### Unit Tests
*   **Auth Utilities:**
    *   Verify `verify_password` returns true for correct match, false for mismatch.
    *   Verify JWT encoder and decoder correctly handle signature validation, token expiry, and malformed token strings.
*   **Configuration Validation:**
    *   Verify that `Settings(ENV="production", WAZUH_CHECKPOINT_FILE="/tmp/checkpoint.json")` raises a `ValueError` during initialization.
    *   Verify that secure paths (e.g. `/var/lib/aranetra/checkpoints.json`) pass validation under production.

### Integration Tests
*   **Auth & Refresh Endpoints:**
    *   Verify `POST /auth/token` works with valid credentials and returns 401 on incorrect credentials.
    *   Verify token rotation works, revoking the old refresh token and successfully provisioning a new access token.
*   **Role-Based Access Guarding:**
    *   Verify a user with `analyst` role cannot call `POST /investigations` (returns 403 Forbidden).
    *   Verify a user with `system` role can call `POST /investigations` (returns 202/201).
    *   Verify unauthorized access returns HTTP 401 (Unauthorized) instead of the previous 403 fallback.
*   **State Transition Auditing:**
    *   Verify that calling `PATCH /investigations/{id}/state` successfully updates the `AttackStory.state` attribute.
    *   Verify that an `InvestigationStateTransition` row is created, correctly attributing the transition to the target analyst user and recording the written reason.
*   **Rate Limiting:**
    *   Mock requests in a rapid loop to `/auth/token` and assert that the 6th consecutive request within the rate window triggers a 429 Too Many Requests response.
*   **Exception Boundary Sanitization:**
    *   Trigger an intentional `SQLAlchemyError` or a division by zero inside a router and assert that the API client receives a 500 status code with an RFC 7807 JSON containing a unique tracking ID, without leaking database/system text.

---

## Open Questions
1.  **Password Hashing Library:** Should we use `passlib[argon2]` or standard `bcrypt`?
    *   *Recommendation:* Argon2id is preferred for modern SOC platforms, but `bcrypt` has fewer compilation dependencies in lean container environments. We will configure `passlib` to support both but default to Argon2.
2.  **Rate Limiting Storage:** Can we use memory-backed rate limits, or do we require Redis?
    *   *Recommendation:* Use memory-backed storage (`MemoryBackend` in slowapi) initially to minimize operational dependencies. If multi-instance horizontal scaling is introduced, we will transition to Redis via settings overrides.

---

## Technical Debt Introduced
1.  **Schema Synchronization (TD-15):** The introduction of `users` and `refresh_tokens` tables increases the schema synchronization surface. Any updates to user objects require manual coordination across schemas, migrations, and ORM models.
2.  **Auth State in Frontend:** Adding access/refresh token handling adds client-side complexity in React UI (requires secure cookies or LocalStorage token management and interception logic).

---

## Completion Checklist
*   [x] Alembic migration `006_epic12_security_hardening` successfully created and executed against Postgres.
*   [x] `users` and `refresh_tokens` schemas, models, and helper methods implemented and fully unit-tested.
*   [x] `/auth/token` and `/auth/refresh` endpoints active, verified, and integrated into FastAPI security dependencies.
*   [x] FastAPI endpoint guards configured, replacing all instances of `get_api_key` with strict role-checks.
*   [x] Audit transition tracking implemented inside `investigation_service.py` and tested under transactional rollbacks.
*   [x] Security headers, exception boundary, and rate-limiting middlewares mounted in the application lifecycle.
*   [x] Settings class updated to fail-fast on ephemeral check-pointing paths in production mode.
*   [x] All 288+ backend tests pass with auth integration mocks injected.
*   [x] Frontend client updated to use Bearer tokens instead of shared API key fallbacks.
*   [x] Documentation updated in `docs/decisions.md` (ADR-013, ADR-014), `docs/project_state.md`, and `docs/roadmap.md`.

---

## Approval
*   **Approved By:** Chief Software Architect
*   **Approval Date:** 2026-06-30
*   **Merge Request Reference:** PR-12

