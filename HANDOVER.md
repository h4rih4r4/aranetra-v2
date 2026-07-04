# Aranetra — AI Handover Document

> **FOR ANY AI ON ANY PLATFORM:**
> Read this file first. Do not scan the codebase. Do not read other files unless this document
> explicitly tells you to. This file is the single source of truth for the current project state.
> Every session must end by updating this file.

---

## What Is This Project?

Aranetra is an AI-Augmented SOC (Security Operations Centre) Platform.
It processes raw Wazuh security alerts through a strict, sequential pipeline:

```
Raw Alert
  → EvidenceExtractorFactory   (backend/app/engine/investigation/extractor.py)
  → CorrelationEngine          (backend/app/engine/investigation/correlator.py)
  → TimelineEngine             (backend/app/engine/investigation/timeline/engine.py)
  → NarrativeEngine            (backend/app/engine/investigation/narrative/engine.py)
  → MitreMapper                (backend/app/engine/investigation/mitre/mapper.py)
  → Persisted AttackStory in PostgreSQL
```

**Do not bypass this pipeline. Do not refactor it without an ADR.**

---

## Current Version

**`v1.3.0`** — Epic 13 complete (Project Cleanup and CI/CD Hardening). Tag `v1.3.0` applied.

---

## Epic Status (Source of truth: docs/roadmap.md)

| Epic | Title | Status |
|------|-------|--------|
| 1 | Evidence-Centric Data Model | ✅ COMPLETE |
| 2 | Evidence Extractor Framework | ✅ COMPLETE |
| 3 | Correlation Engine | ✅ COMPLETE |
| 4 | Timeline Engine | ✅ COMPLETE |
| 5 | AI Narrative Engine | ✅ COMPLETE |
| 6 | MITRE ATT&CK Mapping | ✅ COMPLETE |
| 7 | Auth and DNS Extractor Coverage | ✅ COMPLETE |
| 8 | EvidenceItem Schema Enforcement | ✅ COMPLETE |
| 9 | REST API Layer | ✅ COMPLETE |
| 10 | Multi-Alert Investigation Correlation | ✅ COMPLETE |
| 11 | Wazuh Integration | ✅ COMPLETE |
| 12 | Platform Security & Operational Hardening | ✅ COMPLETE |
| 13 | Project Cleanup and CI/CD Hardening | ✅ COMPLETE |

---

## What Was Done In The Last Session

**Live Wazuh Integration End-to-End Validation + AuthExtractor Bug Fix**

1. **Connected to live Wazuh deployment:** Verified Wazuh Indexer reachability (`https://localhost:9200`), authenticated with `admin` credentials, confirmed agent `DESKTOP-AAGCUQJ` (ID 009) is enrolled and active.
2. **Configured and started Aranetra backend:** Backend running at `http://127.0.0.1:8000`. Wazuh poller scheduler confirmed active.
3. **Generated live Windows failed logon events (Event ID 4625):** Used `smbclient` to trigger repeated NTLM logon failures from Laptop A → Laptop B.
4. **Verified end-to-end ingestion pipeline:** Poller retrieved alerts from Wazuh Indexer, normalizer converted them to `EvidenceItem` dicts, `WazuhIngestionService` persisted evidence and drove the full pipeline (Correlation → Timeline → Narrative → MITRE).
5. **Identified and fixed AuthExtractor bug (TD-18):** Windows logon failure alerts carry a raw hex status code (`0xc000006d`) in `eventdata.status`. The extractor was setting `data['status'] = '0xc000006d'`, which did not match the MITRE rule requiring `status == 'failed'`, so MITRE mapping was silently skipped. **Fix:** Re-ordered status extraction logic in `backend/app/engine/investigation/extractors/auth.py` to derive `'failed'`/`'success'` from the rule description first (reliable), falling back to the raw hex only if the description is inconclusive.
6. **Verified fix:** Restarted backend, triggered another logon failure. Evidence `status='failed'` confirmed in DB. MITRE mapping `T1110` (Brute Force) created correctly.
7. **Full REST API verified:** `GET /health`, `GET /health/wazuh`, `GET /investigations/`, `GET /investigations/{id}`, `GET /investigations/{id}/timeline` — all returned correct data via JWT-authenticated requests.
8. **277 tests pass, 19 skipped** — no regressions from the `auth.py` change.

---

## Exact Next Actions (Do These In Order)

### Priority 1 — Backfill MITRE for early evidence rows
The first two evidence rows ingested before the fix (`aranetra-test-user`, `aranetra-test-user-2`) have `status=0xc000006d` in the DB and therefore did NOT produce MITRE mappings. Two options:
- **Option A (recommended):** Accept as a known data quality artefact — the story already has correct MITRE mappings from subsequent evidence. No code change required.
- **Option B:** Run a one-off migration script to update `data->>'status'` for those two rows to `'failed'` and re-run `MitreMapper.refresh_mappings()`. Requires an ADR since it touches persisted data.

### Priority 2 — Epic 14 Planning & Design
- Create epic document `docs/epics/epic_14_name.md` for the next planned platform epic before starting implementation (governance Rule 0).
- Propose schema updates/ADRs as required in `docs/decisions.md`.

---

## Architecture Rules (Non-Negotiable)

1. **Never bypass `EvidenceExtractorFactory`** for data ingestion.
2. **Never write to `story_mitre_mappings` from `StoryPersister`** — MITRE mapping is MitreMapper's job.
3. **No schema/migration changes** without an approved ADR in `docs/decisions.md`.
4. **No Epic 7+ implementation** without the epic document committed to main first (governance Rule 0).
5. **Decision priority:** Governance Rules > ADRs > Epic Docs > Existing Code > New Changes.
6. Epics 1–5 are **feature-frozen**. Only bug fixes, security fixes, and test repairs allowed.

---

## Key Files Reference

| What you need | Where it is |
|--------------|-------------|
| All architecture decisions (ADRs) | `docs/decisions.md` |
| Current project status | `docs/project_state.md` |
| Epic list and status | `docs/roadmap.md` |
| Governance rules | `docs/governance_rules.md` |
| Epic 10 spec | `docs/epics/epic_10_multi_alert_correlation.md` |
| Open technical debt | `docs/project_state.md` → "Open Technical Debt" table |
| Knowledge graph (codebase map) | `graphify-out/GRAPH_REPORT.md` (broad) or `graphify query "<question>"` (focused) |
| Test suite | `backend/app/tests/` |

---

## Open Technical Debt (Abridged)

| ID | Severity | Summary |
|----|----------|---------|
| TD-02 | MEDIUM | **RESOLVED v0.8.0** — `EvidenceItem` Pydantic model introduced |
| TD-04 | LOW | **RESOLVED v1.3.0** — Integration tests gracefully skip if TEST_DATABASE_URL is not set |
| TD-11 | LOW | `story_mitre_mappings.evidence_ids` has no DB-level FK enforcement |
| TD-12 | LOW | Static MITRE rules under-cover the ATT&CK matrix |
| TD-13 | LOW | **RESOLVED v1.3.0** — Shared timeline schema fixture in conftest.py used across tests |
| TD-14 | MEDIUM | RegistryExtractor schema drift. Maps fields to target_object/image instead of standard file_path/process_name. |
| TD-15 | LOW | `EvidenceItem` and `Evidence` ORM share the same column surface but are maintained separately (accepted trade-off, ADR-009). |
| TD-17 | LOW | Mypy type checking errors suppressed for legacy modules via overrides in pyproject.toml |
| TD-18 | LOW | **RESOLVED** — AuthExtractor now derives status from rule description before falling back to raw hex code. Two early evidence rows in live DB retain `0xc000006d` in data column (pre-fix). |

Full table: `docs/project_state.md` → "Open Technical Debt"

---

## How To Use Graphify (Codebase Navigation)

The knowledge graph is pre-built. Do not re-scan files to understand the codebase.

```bash
# Ask a question about the architecture
graphify query "how does EvidenceType flow through the pipeline"

# Find relationships between two components
graphify path "EvidenceCluster" "InvestigationTimelineSchema"

# Inspect a specific component
graphify explain "MitreMapper"

# After making code changes, update the graph
graphify update .
```

---

## Testing

```bash
cd backend
python -m pytest app/tests/          # all tests (unit only, no DB needed)
python -m pytest -m integration      # integration tests (requires PostgreSQL)
```

Always use `python -m pytest`, never bare `pytest`.

---

## End-of-Session Protocol (MANDATORY)

At the end of every session, update the following sections of this file:

1. **"What Was Done In The Last Session"** — replace with what you did today.
2. **"Exact Next Actions"** — update to reflect what remains.
3. **"Open Technical Debt"** — add any new TD items discovered.
4. **"Current Version"** — update if a version tag was applied.

Then ensure the relevant docs (`roadmap.md`, `project_state.md`, `decisions.md`) are also updated.

---

*Last updated: 2026-07-04 (Live Wazuh validation complete — AuthExtractor fix applied)*