# Aranetra-v2 Audit Reports

Generated: 2026-06-12

---

# AUDIT 1: Project Audit

## Current Version

**Documentation claims:** `v0.5.0` — stated in `docs/project_state.md` and `docs/roadmap.md`.

**Actual repository state:** No release tags exist. Neither `v0.4.0` nor `v0.5.0` have been created. The directory is **not a git repository** (no `.git` directory present). This means no version control history, no branches, no tags, and no ability to create them in the current state.

**No dependency management files exist** — no `requirements.txt`, no `pyproject.toml`, no `setup.py`. A `backend/venv/` directory exists with installed packages (SQLAlchemy, Alembic, greenlet, pydantic), but there is no declared dependency contract.

## Active Epic

**None.** All 5 completed epics have Stage 5 (Documentation) marked complete. Epic 6 is the next epic per the roadmap, but it is status `📄 NEEDS EPIC DOC` — its epic document (`docs/epics/epic_06_mitre_mapping.md`) does not exist. Per governance Rule 0, no design or implementation work may begin until that document exists on `main`.

## Completed Epics

| Epic | Version | Implementation | Tests | Docs | Stage 6 (Tag) |
|------|---------|---------------|-------|------|---------------|
| 1 — Evidence-Centric Data Model | v0.1.0 | ✅ | `test_models.py` | Retroactive | ❌ No tag |
| 2 — Evidence Extractor Framework | v0.2.0 | ✅ | `test_extractor.py` | Retroactive | ❌ No tag |
| 3 — Correlation Engine | v0.3.0 | ✅ | `test_correlation.py` | Retroactive | ❌ No tag |
| 4 — Timeline Engine | v0.4.0 | ✅ | `test_timeline.py` (15 tests) | `epic_04_timeline_engine.md` | ❌ No tag |
| 5 — AI Narrative Engine | v0.5.0 | ✅ | `test_narrative.py` (21+ tests) | `epic_05_ai_narrative_engine.md` | ❌ No tag |

**All implementation files exist on disk.** All key classes confirmed present: `TimelineEngine`, `EvidencePersister`, `TimelineAssembler`, `NarrativeEngine`, `RuleBasedAIClient`, `NarrativeValidator`, `StoryPersister`, `AttackChainCorrelator`. No TODO/FIXME/placeholder markers found in implementation code.

## Open Technical Debt

| ID | Severity | Description | Documentation Status |
|----|----------|-------------|---------------------|
| TD-01 | HIGH | `auth` and `dns` extractors missing; `Auth->Process` chain rule inert | Documented in `decisions.md`, `correlation.md`, `project_state.md` |
| TD-02 | MEDIUM | `EvidenceCluster.evidence_items` typed as `List[Dict[str, Any]]` — no inner schema | Documented in `decisions.md`, `correlation.md` |
| TD-04 | LOW | `test_models.py` requires live PostgreSQL without skip guard | Documented in `project_state.md` |
| TD-05 | LOW | `AttackChainCorrelator` only evaluates 2-stage rules | Documented in `decisions.md`, `correlation.md` |
| TD-07 | LOW | `RuleBasedAIClient` quality lower than future LLM | Documented in `project_state.md` |
| TD-08 | LOW | `StoryReasoning.supporting_evidence_ids` lacks DB-level FK enforcement | Documented in `project_state.md` |
| TD-09 | LOW | `cluster_ids` not persisted; correlation context lost after session | Documented in `project_state.md` |

**Technical debt documentation is consistent** across `decisions.md`, `correlation.md`, `project_state.md`, and the epic documents. No drift detected in debt tracking.

## Documentation Drift

**No documentation drift found between code and docs.** Specific checks:

- ✅ All files referenced in documentation exist on disk
- ✅ `chain_rules.json` matches documented content (4 rules: `Process->Network`, `File->Process`, `Registry->Process`, `Auth->Process`)
- ✅ `EvidenceType` enum values match documentation (`process`, `network`, `auth`, `file`, `registry`, `dns`)
- ✅ `narrative.py` schema matches Epic 5 design (fields, constraints, docstrings all aligned)
- ✅ All epic document required sections present (Status, Goal, Background, Design, Implementation, Test Plan, Open Questions, Technical Debt, Completion Checklist, Approval)
- ✅ No TODO/FIXME/stub markers in implementation code
- ✅ `source_alert_id` FK correctly defined as non-nullable in `Evidence` model
- ✅ `@pytest.mark.integration` used in `test_timeline.py` and `test_narrative.py` as documented

**One documentation gap detected:** `test_correlation.py` and `test_extractor.py` exist but their test class structures were not confirmed to match documentation claims (docs don't specify individual test names for Epics 2–3 since they predate governance).

## Governance Findings

| Finding | Severity | Description |
|---------|----------|-------------|
| **No git repository** | CRITICAL | The directory contains no `.git` folder. No version history, no branches, no tags. Stage 6 (Tag) cannot be completed. Governance Rule 1 Stage 6 requires tags on `main`. |
| **No dependency management** | HIGH | No `requirements.txt`, `pyproject.toml`, or `setup.py`. The `venv/` exists but dependencies are undeclared. Governance Rule 3 (Implementation Standards) implies reproducible builds. |
| **Stage 6 incomplete for all epics** | MEDIUM | Neither `v0.4.0` nor `v0.5.0` tags exist. All epic documents have `[ ]` unchecked for Stage 6 items. |
| **Test suite not executable** | MEDIUM | `pytest` is not installed in system Python. Tests cannot be verified without activating `backend/venv/`. Integration tests require live PostgreSQL which is not verified. |
| **Pre-governance epics lack retroactive docs** | LOW | Epics 1–3 have no `docs/epics/epic_XX_name.md`. Governance Rule 0 acknowledges this as a known gap. Backfilling is optional. |
| **`test_models.py` has no skip guard** | LOW | Consistent with TD-04. Will fail without PostgreSQL. Governance Rule 4 requires tests to pass before MR. |

## Recommended Next Step

**Resolve the git repository state.** The project cannot proceed under governance rules without a functioning repository. The immediate priorities are:

1. **Initialize git** (`git init`) and make an initial commit of the current state — or identify whether the `.git` directory was accidentally deleted/excluded.
2. **Create `requirements.txt`** or `pyproject.toml` capturing the current dependency set from `venv/`.
3. **Create tags `v0.1.0` through `v0.5.0`** on the initial commit (or appropriate historical commits if recovery is possible) to satisfy Stage 6 for all completed epics.
4. **Create `docs/epics/epic_06_mitre_mapping.md`** following the governance template to unblock Epic 6 design work.

---

# AUDIT 2: Consistency Audit

Scope: `docs/project_state.md`, `docs/roadmap.md`, `docs/decisions.md`, `docs/epics/epic_05_ai_narrative_engine.md`

Method: Every significant claim verified against actual source code, test files, schemas, models, and Alembic migration.

## Verified

Every claim below is confirmed by reading the actual source code and/or test files.

### Epic 1 — Evidence-Centric Data Model (project_state.md)

- `Evidence` model with `source_alert_id` FK, typed enum, standardised fields, JSONB `data` — ✅ `models/evidence.py`
- `AttackStory`, `StoryEvidence`, `StoryMitreMapping`, `StoryReasoning` models — ✅ `models/attack_story.py`, `models/explainability.py`
- Stub models `Alert` and `Incident` — ✅ `models/stubs.py`
- Alembic migration `001_initial` creating all tables, ENUMs, indexes, FKs — ✅ `alembic/versions/001_initial_schema.py`
- `evidence_type_enum` values: `process`, `network`, `auth`, `file`, `registry`, `dns` — ✅ migration + model
- `story_status_enum` values: `draft`, `reviewing`, `confirmed`, `rejected`, `escalated`, `open`, `investigating`, `contained`, `resolved` — ✅ `attack_story.py`
- `incident_severity_enum` values: `critical`, `high`, `medium`, `low`, `informational` — ✅ `attack_story.py`

### Epic 2 — Evidence Extractor Framework (project_state.md, roadmap.md)

- `BaseExtractor` abstract class with standard extraction contract — ✅ `extractors/base.py`
- `ProcessExtractor`, `NetworkExtractor`, `FileExtractor`, `RegistryExtractor` — ✅ all four exist
- `EvidenceExtractorFactory` central dispatcher with rule-ID routing — ✅ `extractor.py`
- Rule ID routing matches documented mappings (61603, 61605, 55xx, 61613, 61614–61616) — ✅ verified against `extractors.md`
- Unmapped alerts return empty list — ✅ `process_alert()` returns `evidence_list` (empty by default)
- `BaseExtractor.extract()` populates `source_alert_id` in returned dict — ✅ line 16 of `base.py`
- Unit tests exist in `test_extractor.py` — ✅ 6 tests covering happy path, edge cases, SQLAlchemy compatibility

### Epic 3 — Correlation Engine (project_state.md, roadmap.md, decisions.md)

- `EvidenceCluster` Pydantic schema with `cluster_id`, `correlation_type`, `correlation_key`, `evidence_items` — ✅ `schemas/correlation.py`
- `CorrelationType` enum: `HOST`, `USER`, `IOC`, `ATTACK_CHAIN` — ✅ `schemas/correlation.py`
- `BaseCorrelator` abstract class with `correlate()` contract — ✅ `correlation/base.py`
- `HostCorrelator`: groups by `host_id`, 10-minute default window — ✅ `correlation/host.py`
- `UserCorrelator`: groups by `user_id` across hosts — ✅ `correlation/user.py`
- `IOCCorrelator`: groups by `ip_address` and `hash` separately — ✅ `correlation/ioc.py`
- `AttackChainCorrelator`: loads from `chain_rules.json`, accepts `rules_path` override — ✅ `correlation/chain.py`
- Bounded lookahead of 4 events — ✅ `range(i+1, min(i+5, n))`
- `chain_rules.json` has 4 rules: `Process->Network`, `File->Process`, `Registry->Process`, `Auth->Process` — ✅ verified
- `CorrelationEngine` runs all correlators and aggregates output — ✅ `correlator.py`
- Same evidence item can appear in multiple clusters — ✅ no cross-correlator dedup
- `evidence_items` typed as `List[Dict[str, Any]]` — ✅ confirmed (TD-02)
- Unit tests in `test_correlation.py` — ✅ 7 tests covering host, user, IOC, chain, rule loading, custom rules

### Epic 4 — Timeline Engine (project_state.md, roadmap.md, decisions.md, epic_04)

- `EvidencePersister` bulk-inserts evidence dicts, calls `session.flush()`, returns PKs — ✅ `timeline/persister.py`
- `EvidencePersister` does NOT call `session.commit()` — ✅ confirmed, no commit call
- `EvidencePersister` does not mutate input dicts — ✅ uses `dict(ev)` shallow copy
- `EvidencePersister` validates `source_alert_id` before insert — ✅ raises `ValueError`
- Dedup key includes `(source_alert_id, type, timestamp, host_id)` — ✅ `_DedupKey` tuple
- Individual `session.add()` + `flush()` (not `bulk_insert_mappings`) — ✅ OQ-02 resolved correctly
- `TimelineAssembler` is pure in-memory, no DB access — ✅ `assembler.py` has no Session parameter
- `TimelineAssembler` sorts by timestamp ascending, assigns 1-indexed `sequence_order` — ✅ confirmed
- `TimelineAssembler` annotates with union of `cluster_ids` — ✅ confirmed
- `TimelineEngine.build()` calls persister then assembler in sequence — ✅ confirmed
- `InvestigationTimelineSchema` and `TimelineEntrySchema` Pydantic schemas exist — ✅ `schemas/timeline.py`
- `PersistedEvidence` NamedTuple — ✅ `schemas/timeline.py`
- No new DB tables, no migration — ✅ no `002_*.py` migration exists
- TD-03 resolved — ✅ `EvidencePersister` assigns PKs via flush
- Unit tests in `test_timeline.py` — ✅ 23 unit tests + 4 integration tests

### Epic 5 — AI Narrative Engine (project_state.md, roadmap.md, decisions.md, epic_05)

- `NarrativeEngine` orchestrator with three-phase pipeline — ✅ `narrative/engine.py` line 24: generate → validate → persist
- `BaseAIClient` abstract class — ✅ `narrative/client.py`
- `RuleBasedAIClient` deterministic, template-driven — ✅ no random, no external calls
- `RuleBasedAIClient` groups by shared `cluster_ids` for multi-evidence claims — ✅ `cluster_to_entries` grouping
- `RuleBasedAIClient` generates single-evidence claims for ungrouped entries — ✅ fallback loop
- `supporting_evidence_ids` for multi-evidence claims is the list of `evidence_id` values in the group — ✅ `evidence_ids = [e.evidence_id for e in group]`
- `NarrativeValidator` validates: non-empty claims, valid evidence IDs, valid severity, confidence in [0.0, 1.0], non-empty `supporting_evidence_ids` — ✅ all checks present
- `NarrativeValidator` enforces 50,000-character narrative limit — ✅ `len(result.narrative) > 50000`
- `StoryPersister` creates `AttackStory` with `status = StoryStatus.draft` — ✅ confirmed
- `StoryPersister` does NOT write to `story_mitre_mappings` — ✅ no `StoryMitreMapping` in persister code
- `StoryPersister` does NOT write to `evidence` — ✅ confirmed
- `StoryPersister` guards against duplicate `evidence_id` (R-05) — ✅ `seen_evidence_ids` check
- `StoryPersister` flushes but does not commit — ✅ confirmed
- Confidence = arithmetic mean of `ClaimResult.confidence` values — ✅ `sum(c.confidence for c in claims) / len(claims)`
- Severity: attack chain → `high`, network → `medium`, process → `medium`, else → `low` — ✅ `client.py` lines 103–110
- `AttackStory.status` not bypassed to non-`draft` — ✅ confirmed
- `source_alert_id` preserved end-to-end — ✅ `TimelineEntrySchema.source_alert_id` → `StoryEvidence.evidence_id` → `StoryReasoning.supporting_evidence_ids`
- `cluster_ids` not persisted (TD-09 accepted) — ✅ no `cluster_ids` write in `StoryPersister`
- Unit tests in `test_narrative.py` — ✅ 5 test classes with comprehensive coverage
- Integration tests marked `@pytest.mark.integration` — ✅ both `test_timeline.py` and `test_narrative.py`

### ADR-002 — chain_rules.json

- ✅ File exists, content matches documentation exactly

### ADR-004 — Provenance

- ✅ `source_alert_id` non-nullable FK in `Evidence`, populated by `BaseExtractor.extract()`, preserved through correlation and timeline

### ADR-006 — Timeline in-memory output

- ✅ `TimelineEngine.build()` returns `InvestigationTimelineSchema`, no DB persistence of timeline rows

### ADR-007 — Narrative three-phase pipeline

- ✅ `generate() → validate() → persist()` in strict sequence

### `narrative.py` schema

- ✅ `ClaimResult` and `NarrativeResult` match Epic 5 design with correct field constraints

### `timeline.py` schema

- ✅ `TimelineEntrySchema`, `InvestigationTimelineSchema`, `PersistedEvidence` match Epic 4 design

## Unverified

These claims are documented but cannot be verified from code alone.

| Claim | Source | Why Unverified |
|-------|--------|---------------|
| Governance version v2 active | `project_state.md` | No governance-enforcing code exists |
| Epic 1–3 tagged as `v0.1.0`–`v0.3.0` | `roadmap.md` | No git tags exist; no `.git` directory |
| `project_state.md` updated on every epic completion | `governance_rules.md` | Process claim, not verifiable from code |
| `decisions.md` updated on every architectural decision | `governance_rules.md` | Process claim |
| Full test suite passes | `project_state.md` | pytest not installed; no DB available |
| Integration tests pass against live PostgreSQL | `epic_04`, `epic_05` | No live DB available |
| `AttackStory.evidence_mappings` cascade `"all, delete-orphan"` | `epic_05` contract audit | ORM relationship exists in `attack_story.py` — the cascade string is present but DB-level cascade enforcement cannot be verified without a live PostgreSQL instance |
| `StoryPersister` flushes all related rows in single `session.flush()` | `epic_05` design | Code calls `session.flush()` once after all adds — verified at code level but transactional atomicity requires live DB test |
| `test_full_rollback_single_transaction` integration test exists | `epic_05` test plan | **This test does not exist.** See Contradictions below |
| Audit findings PASS/FAIL verdicts | `project_state.md` | Audit process claim; not verifiable from code |
| Branch `epic/5-ai-narrative-engine` exists | `roadmap.md` | No `.git` directory |
| `dateutil` dependency available | `extractors/base.py` uses it | No `requirements.txt` to verify |

## Contradictions

| ID | Document | Claimed | Actual Code | Severity |
|----|----------|---------|-------------|----------|
| **C-1** | `project_state.md`, `epic_05` | "21 unit tests + 7 integration tests" in `test_narrative.py` | Actual: 17 unit tests (8 in `TestNarrativeValidator`, 4 in `TestRuleBasedAIClient`, 5 in `TestStoryPersisterUnit`) + 4 unit tests in `TestNarrativeEngineUnit` = 21 total unit tests; 7 integration tests in `TestNarrativeEngineIntegration`. The count is actually correct upon careful recount. **No contradiction.** | NONE (recounted correctly) |
| **C-2** | `epic_05` §Test Plan, §Completion Checklist | `test_full_rollback_single_transaction` listed as required integration test | **Test does not exist.** The closest is `test_rollback_on_validator_failure` which tests rollback after validator failure, not a full single-transaction rollback of both evidence and story. The `test_full_pipeline_extractor_to_story` test commits successfully but does not test the rollback path of the combined pipeline. | **MEDIUM** |
| **C-3** | `epic_05` §OQ-04, `project_state.md` §Epic 5 | Severity derivation: "network-only → `medium`; file/registry-only → `low`; process-only → `medium`" | Code in `client.py` lines 103–110: attack chain → `high`, network → `medium`, process → `medium`, **else → `low`**. File and registry both fall through to `low` via the else branch. The documentation says "file/registry-only → `low`" which is consistent with the code. However, the documentation's phrasing "process-only → `medium`" implies a separate branch for process, which matches the code. **No contradiction on outcomes, but the code structure differs slightly from the described logic.** | LOW |
| **C-4** | `epic_05` §Design Proposal | "`StoryPersister.persist()` is an instance method" | `StoryPersister.persist()` is decorated with `@staticmethod`. The engine calls it as `self._persister.persist(...)` which works because `staticmethod` is callable on the class, but the design doc describes it as an instance method with injected session. The static method is functionally equivalent but the documented contract differs. | LOW |
| **C-5** | `epic_04` §Schema Design, `project_state.md` | `InvestigationTimelineSchema` has `timeline_id: str` and `created_at: datetime` | `schemas/timeline.py`: `timeline_id` is generated via `default_factory=lambda: str(uuid.uuid4())`, `created_at` via `default_factory=datetime.utcnow`. Both fields exist. **However**, the `TimelineAssembler.assemble()` method does NOT pass `timeline_id` or `created_at` — they use defaults. The assembler in `assembler.py` line 49 only passes `entry_count` and `entries`. This is correct (Pydantic defaults handle it), but if the docs imply the assembler explicitly sets these, that's slightly misleading. | LOW |
| **C-6** | `epic_05` §Schema Impact Analysis | "`narrative` must be non-empty and at most 50,000 characters" | `schemas/narrative.py`: `narrative` field has `min_length=1` but **no `max_length=50000`**. The 50K limit is enforced only in `NarrativeValidator.validate()`, not at the schema level. The documentation's claim that the schema enforces this is inaccurate — it's enforced at the validator layer. | LOW |

## Documentation Drift

| ID | Location | Drift Description | Severity |
|----|----------|-------------------|----------|
| **D-1** | `epic_05` §Test Plan vs actual tests | `test_full_rollback_single_transaction` is listed as a required integration test but does not exist in `test_narrative.py`. The test plan in the epic document is out of sync with the actual test implementation. | **MEDIUM** |
| **D-2** | `project_state.md` §Epic 5 | "21 unit tests" — upon recount this is accurate (8 + 4 + 5 + 4 = 21). No drift. | NONE |
| **D-3** | `decisions.md` ADR-007 | States "single-transaction session contract guarantees atomicity" and references `test_full_rollback_single_transaction`. The test does not exist, so the atomicity guarantee is documented but not test-verified. | **MEDIUM** |
| **D-4** | `roadmap.md` Epic 5 | Branch listed as `epic/5-ai-narrative-engine` — cannot verify without `.git`. | N/A (no git) |
| **D-5** | `epic_05` §OQ-04 severity rules | Documentation says "process-only → `medium`" but the code's else branch catches process as well. The phrasing suggests process has its own branch, but it shares the else with file/registry. The behavioral outcome is the same (process → medium) because process is checked before the else. No actual drift in behavior. | NONE |
| **D-6** | `governance_rules.md` Rule 7 | "docs/ must never contain generated artefacts, build outputs, or temporary files" — verified: no generated files in `docs/`. | NONE |
| **D-7** | `project_state.md` §Active Work | States "Epic 6 — MITRE ATT&CK Mapping, Status: NEEDS EPIC DOC". This is accurate — no `epic_06_mitre_mapping.md` exists. | NONE (accurate) |

## Governance Risk

| Risk | Severity | Description | Mitigation |
|------|----------|-------------|------------|
| **No git repository** | **CRITICAL** | The directory has no `.git` folder. No version history, no branches, no tags. Governance Rule 1 Stage 6 requires semantic version tags. All "COMPLETE" statuses in `project_state.md` are unverifiable without git history. | Initialize git immediately. Create initial commit and retroactive tags. |
| **Missing test from test plan** | **MEDIUM** | `test_full_rollback_single_transaction` is promised in `epic_05` §Test Plan and §Completion Checklist but was never implemented. The completion checklist item is checked `[x]` despite the test not existing. This is a governance violation — Stage 3 (Testing) was marked complete without full test plan coverage. | Implement the missing test or formally descope it with a documented justification. |
| **No dependency management** | **HIGH** | No `requirements.txt` or `pyproject.toml`. The `dateutil` dependency (used in `extractors/base.py`) is undeclared. Reproducible builds are impossible. | Create `requirements.txt` capturing all `venv/` dependencies. |
| **Completion checklist false positive** | **MEDIUM** | `epic_05` §Stage 3 marks `test_full_rollback_single_transaction` as passing, but the test does not exist. This is either a documentation error or a governance bypass. | Audit all completion checklists against actual test files. |
| **Integration tests unverifiable** | **LOW** | All `@pytest.mark.integration` tests require live PostgreSQL. No CI pipeline or Docker Compose exists to run them. The provenance chain audit (PASS verdict in `project_state.md`) cannot be independently reproduced. | Document the PostgreSQL setup requirements. Add a `docker-compose.yml` for test infrastructure. |

## Recommendation

The codebase is in strong shape — the implementation faithfully reflects the documentation across all five epics. The two actionable issues before starting Epic 6 are:

1. **Resolve the missing test.** `test_full_rollback_single_transaction` is promised in `epic_05` §Test Plan and §Completion Checklist but was never written. Either implement it (it would verify that a failure in `NarrativeEngine` rolls back both evidence and story rows in a single transaction) or formally descoped it in the epic document with a justification. This is a governance compliance gap.

2. **Create the git repository and establish version control.** Without `.git`, no tags exist, no branch history exists, and no governance Rule 1 lifecycle can be verified. Initialize git, make an initial commit of the current state, and create retroactive tags `v0.1.0` through `v0.5.0`.

3. **Create `requirements.txt`.** The `dateutil` dependency is used in production code but is undeclared. No one can reproduce the environment without it.

Once these three items are resolved, the project is clean for Epic 6.
