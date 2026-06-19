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

**`v0.9.0`** — Epic 9 complete (REST API Layer). Tag `v0.9.0` applied. v0.9.0 Stabilization Complete.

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
| 10 | Production Hardening | 📄 NEEDS EPIC DOC |

---

## What Was Done In The Last Session (2026-06-18)

- Authored **ADR-013 — Versioned Narratives and Investigation History** (`docs/adrs/ADR-013-versioned-narratives.md`, PROPOSED).
- Applied Epic 10 governance Priority 1 patches: ADR-012 ownership audit record, ADR-013/014 consistency fixes, Epic 10 lifecycle/ownership/narrative/checklist alignment with ADR-012/013/014.
- Prior session: `v0.9.0` stabilization complete; 147 tests passed; tag `v0.9.0` applied.

---

## Exact Next Actions (Do These In Order)

### Priority 1 — Epic 10: Multi-Alert Investigation Correlation

Epic 9 is complete. Epic 10 design ADRs in progress:
- ADR-011 (async pipeline), ADR-012 (ownership), ADR-013 (versioned narratives), ADR-014 (lifecycle) — all PROPOSED in `docs/adrs/`.
- Accept ADRs 011–014 into `docs/decisions.md` (governance Rule 3).
- Reconcile `docs/epics/epic_10_multi_alert_correlation.md` lifecycle section with ADR-014 seven-state model.

### Priority 2 — Resolve TD-14


Standardize `RegistryExtractor` fields to resolve TD-14 schema drift (can be done as a bug fix without a new epic).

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
| Epic 6 spec | `docs/epics/epic_06_mitre_mapping.md` |
| Open technical debt | `docs/project_state.md` → "Open Technical Debt" table |
| Knowledge graph (codebase map) | `graphify-out/GRAPH_REPORT.md` (broad) or `graphify query "<question>"` (focused) |
| Test suite | `backend/app/tests/` |

---

## Open Technical Debt (Abridged)

| ID | Severity | Summary |
|----|----------|---------|
| TD-02 | MEDIUM | **RESOLVED v0.8.0** — `EvidenceItem` Pydantic model introduced |
| TD-04 | LOW | Integration tests require live PostgreSQL; fail with Connection Refused in CI |
| TD-11 | LOW | `story_mitre_mappings.evidence_ids` has no DB-level FK enforcement |
| TD-12 | LOW | Static MITRE rules under-cover the ATT&CK matrix |
| TD-13 | LOW | Narrative/MITRE tests directly instantiate `EvidenceCluster` instead of `InvestigationTimelineSchema` fixtures |
| TD-14 | MEDIUM | RegistryExtractor schema drift. Maps fields to target_object/image instead of standard file_path/process_name. |
| TD-15 | LOW | `EvidenceItem` and `Evidence` ORM share the same column surface but are maintained separately (accepted trade-off, ADR-009). |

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

*Last updated: 2026-06-18*