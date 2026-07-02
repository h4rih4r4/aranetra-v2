# Epic 13 — Project Cleanup and CI/CD Hardening

## Status
**Status:** 📝 DESIGN REVIEW
**Version:** `v1.3.0` (target)
**Date:** 2026-07-02
**Epic Document:** `docs/epics/epic_13_project_cleanup_and_cicd_hardening.md`

---

## Goal

Resolve accumulated technical debt in the test harness and development toolchain. Transition the
Aranetra backend from ad-hoc local testing to a strict, automated CI/CD-ready state by:

1. Eliminating `datetime.utcnow()` deprecation warnings across the entire codebase.
2. Refactoring misdirected test fixtures that construct early-pipeline objects where downstream
   schemas are expected (TD-13).
3. Making integration tests portable across CI environments via environment-variable-driven
   database configuration (TD-04).
4. Introducing Ruff (linting/formatting) and Mypy (static typing) with strict, enforced
   configurations.

---

## Background and Context

Aranetra reached production-ready security status with Epic 12 (`v1.2.0`). Despite this, the
repository retains several structural hygiene issues that increase maintenance risk:

- **Deprecation noise:** `datetime.utcnow()` is deprecated since Python 3.12 and scheduled for
  removal. The current test run emits 100+ deprecation warnings, masking genuine new warnings.
- **Test portability (TD-04):** Integration tests hardcode PostgreSQL connection strings and
  terminate with a `Connection Refused` traceback in environments without a live DB instance.
  This prevents clean CI execution.
- **Fixture mismatch (TD-13):** `test_narrative.py` and `test_mitre_mapping.py` directly
  instantiate `EvidenceCluster` objects (a Correlation Engine output) when they should be
  constructing or injecting `InvestigationTimelineSchema` objects (the Timeline Engine output).
  This couples downstream engine tests to an upstream schema they do not own.
- **No static analysis gate:** The codebase has no enforced linting or type-checking pass.
  Typing regressions and style drift go undetected until runtime.

---

## Design Proposal

### Datetime Migration

Replace every call to `datetime.utcnow()` with `datetime.now(timezone.utc)` throughout:

- `backend/app/engine/` (extractors, correlation, ownership, narrative)
- `backend/app/models/`
- `backend/app/tests/`

This is a mechanical substitution with no behavioural change. The returned datetime objects will
be timezone-aware (`UTC`) rather than naive, which is the correct and future-safe form.

**ADR impact:** None. This is a corrective fix to comply with the Python standard library;
no architectural decision is required.

### Test Fixture Refactoring (TD-13)

Create a shared `conftest.py` fixture `make_timeline_schema` that builds a valid
`InvestigationTimelineSchema` instance. Inject this into:

- `backend/app/tests/test_narrative.py`
- `backend/app/tests/test_mitre_mapping.py`

This removes the direct dependency on `EvidenceCluster` from those test files and aligns them
with the pipeline boundary they actually test (Timeline → Narrative, Timeline → MITRE).

No production code changes are required; only test files are modified.

### Integration Test Harness (TD-04)

Update the test database session fixture (currently in `test_models.py` and any integration
fixture that calls `get_db`) to read `TEST_DATABASE_URL` from the environment. When the
variable is absent, integration tests must call `pytest.skip()` gracefully rather than raising
`Connection Refused`.

Apply `@pytest.mark.integration` to all tests that require a live database. The CI pipeline can
selectively run or skip this marker.

**Note:** SQLite is not a suitable fallback because the production schema uses PostgreSQL-specific
types (UUID, ARRAY). PostgreSQL must remain the only supported backend; portability is achieved
via environment configuration, not dialect switching.

### Toolchain: Ruff and Mypy

Introduce `pyproject.toml` at `backend/pyproject.toml` with:

- **Ruff:** Target Python 3.12, enable `E`, `F`, `I`, `UP`, `B`, `S` rule sets. Autofix
  formatting deviations. `ruff format` must pass cleanly.
- **Mypy:** Strict mode (`--strict`). Pipeline boundary types (`EvidenceItem`, `EvidenceCluster`,
  `InvestigationTimelineSchema`) must carry explicit type annotations. `Any` is disallowed on
  module-exported signatures.

All linting and typing violations surfaced by the tool introduction must be resolved before
Epic 13 is considered complete.

**Rollback strategy:** If Mypy strict mode surfaces typing holes that require changes beyond
the planned scope (more than 5 production files touched outside test files), the implementer
must halt, document the discovered debt as new TD entries, and request scope clarification from
the architect before proceeding. The Mypy configuration can be relaxed per-module using
`# type: ignore` comments as a temporary measure, with each suppression tracked as a new TD item.

---

## Implementation Plan

Phases must be executed in order. Each phase must have its tests passing before the next begins.

### Phase 1 — Datetime Cleanup
- Search for all `datetime.utcnow()` occurrences in `backend/`.
- Replace with `datetime.now(timezone.utc)`.
- Verify `python -m pytest app/tests/ -W error` produces zero `DeprecationWarning` instances
  related to datetime.
- Files expected to change: `base.py` (extractors), `candidate_discovery.py`, `engine.py`
  (ownership), and several test files.

### Phase 2 — Test Fixture Refactoring (TD-13)
- Add `make_timeline_schema` fixture to `backend/app/tests/conftest.py`.
- Replace direct `EvidenceCluster` construction in `test_narrative.py` and
  `test_mitre_mapping.py` with calls to `make_timeline_schema`.
- Run `python -m pytest app/tests/test_narrative.py app/tests/test_mitre_mapping.py -v`.
- Zero failures required before moving to Phase 3.

### Phase 3 — Integration Test Harness (TD-04)
- Add `@pytest.mark.integration` marker to all tests touching the database.
- Register the marker in `pyproject.toml` or `pytest.ini`.
- Update the DB fixture to read `TEST_DATABASE_URL`; call `pytest.skip()` when absent.
- Verify `python -m pytest app/tests/ -m "not integration"` completes without DB connection.

### Phase 4 — Static Analysis Enforcement
- Create `backend/pyproject.toml` with Ruff and Mypy configuration.
- Run `ruff check app --select E,F,I,UP,B,S` and fix all violations.
- Run `ruff format app` and commit formatting changes.
- Run `mypy app --strict` and fix all errors (or document suppressions as TD items).
- Final verification: all three tools pass cleanly in a single `make lint` or equivalent
  script invocation.

---

## Test Plan

### Phase 1 Tests
- `python -m pytest app/tests/ -W error::DeprecationWarning` — must produce zero datetime
  deprecation warnings.
- Spot-check five representative test files to confirm warning elimination.

### Phase 2 Tests
- Full run of `test_narrative.py` and `test_mitre_mapping.py`.
- Assert that no test file directly imports `EvidenceCluster` solely for fixture construction.

### Phase 3 Tests
- `python -m pytest app/tests/ -m "not integration"` — must complete cleanly without a running
  database.
- `python -m pytest app/tests/ -m integration` (with `TEST_DATABASE_URL` set) — must pass all
  integration tests.

### Phase 4 Tests
- `ruff check app` — zero violations.
- `ruff format app --check` — zero formatting deviations.
- `mypy app --strict` — zero errors (or all suppressions documented as TD items).
- Full suite: `python -m pytest app/tests/ -W error` — zero failures, zero warnings.

### Regression Guard
No production behaviour changes. The full unit test suite must pass at 296+ tests with zero
failures after every phase.

---

## Open Questions

1. **Mypy scope:** Should Mypy be applied to the full `app/` tree including tests, or only
   to production modules?
   - **Recommendation:** Apply to production modules only initially (`app/` excluding
     `app/tests/`). Test files can be added in a follow-up.

2. **Pre-commit hooks:** Should `ruff` and `mypy` be enforced via `.pre-commit-config.yaml`?
   - **Recommendation:** Yes, add a `.pre-commit-config.yaml` to `backend/` so local
     developers get the same enforcement as CI.

---

## Technical Debt Introduced

None. This epic is a net debt-reduction initiative. It resolves TD-04 and TD-13.

Any Mypy suppressions added as a temporary measure must each be logged as new TD items with
severity LOW at creation time.

---

## Completion Checklist
- [ ] `datetime.utcnow()` replaced globally in `backend/`.
- [ ] `python -m pytest app/tests/ -W error::DeprecationWarning` produces zero datetime warnings.
- [ ] `make_timeline_schema` fixture added to `conftest.py`.
- [ ] `test_narrative.py` and `test_mitre_mapping.py` refactored to use `make_timeline_schema`.
- [ ] `@pytest.mark.integration` applied to all DB-dependent tests.
- [ ] `TEST_DATABASE_URL` env var respected; integration tests skip gracefully when absent.
- [ ] `backend/pyproject.toml` created with Ruff and Mypy configuration.
- [ ] `ruff check app` passes with zero violations.
- [ ] `ruff format app --check` passes with zero deviations.
- [ ] `mypy app --strict` passes (or all suppressions are logged as TD items).
- [ ] Full suite `python -m pytest app/tests/` passes at 296+ tests, zero failures.
- [ ] `docs/project_state.md` updated: TD-04 and TD-13 marked RESOLVED.
- [ ] `docs/roadmap.md` updated to COMPLETE.
- [ ] `HANDOVER.md` updated with session summary and next actions.
- [ ] Version tag `v1.3.0` applied after merge.

---

## Approval
- **Approved By:** Chief Software Architect
- **Approval Date:** 2026-07-02
- **Merge Request Reference:** TBD
