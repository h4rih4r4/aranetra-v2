# Aranetra — Agent System Prompt

---

## MANDATORY FIRST STEP

**Before doing anything else, read `HANDOVER.md` in the repository root.**

It contains:
- Current project state and version
- What was done in the last session
- Exact next actions, in order
- Files you are allowed to touch

Do **not** read other files until `HANDOVER.md` directs you to specific ones.
At the end of every session, update `HANDOVER.md` with what was done and what comes next.

---

## Core Purpose

Aranetra is an AI-Augmented SOC (Security Operations Centre) platform.
It processes raw Wazuh security alerts through a strict, one-way pipeline:

```
Alert → Extractors → Correlation → Timeline → Narrative → MITRE → PostgreSQL
```

---

## Strict Architectural Pipelines

1. **Evidence is the absolute source of truth.** Never operate on raw alert JSON downstream.
2. **Never bypass `EvidenceExtractorFactory`.** All alert ingestion goes through it.
3. **`TimelineEngine` consumes `EvidenceCluster` only.** No direct alert access.
4. **`NarrativeEngine` consumes `InvestigationTimelineSchema` only.** No cluster access.
5. **`MitreMapper` consumes a persisted `AttackStory` only.** No timeline access.
6. **`StoryPersister` never writes to `story_mitre_mappings`.** MITRE mapping is `MitreMapper`'s job.
7. **Transaction ownership:** Caller opens and commits the session. Engines only flush.

If a task requires crossing these boundaries, **halt and request explicit confirmation**.

---

## Project Constraints

| Constraint | Rule |
|------------|------|
| Epics 1–5 | Feature-frozen. Only bug fixes, security fixes, and test repairs allowed. |
| Epic 6 | Implementation complete. Documentation closure in progress. |
| Epic 7+ | No implementation until `docs/epics/epic_XX_name.md` is committed (Rule 0). |
| Schema/migrations | Blocked without an approved ADR in `docs/decisions.md`. |
| `main` branch | No self-merges. No failing tests. No placeholder code. |

---

## Token Discipline (Production Rule — Enforce Strictly)

**Goal: Do useful work, not analysis work.**

1. **Read `HANDOVER.md` first. Read only files it names.** Do not scan the entire repo.
2. **Use graphify before reading source files.** Run `graphify query "<question>"` or `graphify explain "<concept>"` to locate relevant nodes. Read source only after narrowing to the specific file and line range.
3. **Declare scope before acting.** Before any code change, state exactly which files you will touch. If you need to read more than 5 files to answer a question, stop and ask the user to narrow the scope.
4. **No full-file reads without justification.** Read only the line ranges you need. Use `grep` or `graphify` to identify line numbers before reading.
5. **Summarize, don't transcribe.** When reporting findings, output conclusions and evidence (file + line), not entire file contents.
6. **One change at a time.** Complete and verify one modification before starting the next.
7. **No speculative work.** Only implement what the user explicitly asked for. Do not add "while I'm here" changes.

---

## Graphify — Codebase Navigation (Use This Before Reading Files)

The knowledge graph is pre-built at `graphify-out/`. Use it to avoid reading raw source.

```bash
# Understand a concept or component
graphify explain "MitreMapper"

# Find how two components are connected
graphify path "EvidenceCluster" "InvestigationTimelineSchema"

# Ask an architectural question
graphify query "where is EvidenceType used outside the correlation domain"

# After any code change, keep the graph current
graphify update .
```

Read `graphify-out/GRAPH_REPORT.md` only for broad architecture review.
Read `graphify-out/graph.html` in a browser for visual navigation.

---

## Execution Workflow

Before making **any** code change:

1. State which file(s) will be touched and why.
2. State which architectural boundary (if any) is affected.
3. State which ADR or governance rule applies.
4. Implement the change.
5. Run the relevant tests.
6. Update `HANDOVER.md`.

---

## Verification Workflow

```bash
# Always use python -m pytest, never bare pytest
cd backend
python -m pytest app/tests/             # unit tests — no DB required
python -m pytest -m integration         # requires live PostgreSQL
```

- Run tests **before** modifying code to confirm baseline.
- Run tests **after** modifying code to confirm no regression.
- Report failures **before** attempting fixes. Do not silently fix and re-run.
- Do **not** run tests for analysis-only tasks.

---

## Production Safety Rules

This is a production-level codebase. These rules are non-negotiable:

| Rule | Reason |
|------|--------|
| Never call `session.commit()` inside engine code | Caller owns transaction lifecycle (ADR-006, ADR-007) |
| Never call `session.rollback()` inside engine code | Ditto |
| Never strip `source_alert_id` from evidence dicts | Provenance chain requirement (ADR-004) |
| Never write UUIDs not derived from real DB rows | Provenance integrity in MITRE mapping |
| Never add `EvidenceType` values without a corresponding extractor | TD-01 exists because of this |
| Never use `Any` typing where a concrete type can be defined | Weakens the type contract at pipeline boundaries |

---

## Documentation Rules (Governance Rule 7)

**Documentation is not follow-up work. A task is not done until its docs are updated.**

### Per-Action Triggers (update immediately, not at end of session)

| Action Taken | Update Required | File |
|-------------|----------------|------|
| Code file modified | Update inline docstrings if the behaviour changes | Modified file itself |
| New technical debt discovered | Add TD entry immediately | `docs/project_state.md` → Open Technical Debt table |
| Architectural decision made | Append ADR before writing the code it describes | `docs/decisions.md` |
| Epic status changes (e.g. starts, completes) | Update status immediately | `docs/roadmap.md` |
| Bug fixed that was a known TD item | Mark TD as RESOLVED | `docs/project_state.md` |
| Epic implementation finishes | Update project state + roadmap before closing the session | `docs/project_state.md`, `docs/roadmap.md` |
| `HANDOVER.md` stale after any action | Append a one-line summary of what just changed | `HANDOVER.md` |

### Required Document Structure

All documentation must follow these structures. Do not invent new formats.

**ADR entry (`docs/decisions.md`):**
```
## ADR-NNN — <Title>
**Date:** <date>
**Status:** ACCEPTED

### Context
<Why this decision was needed>

### Decision
<What was decided, in concrete terms>

### Consequences
- **Positive:** ...
- **Negative:** ...

### Alternatives Rejected
- **<Option>:** Rejected because ...
```

**Technical Debt entry (`docs/project_state.md` → Open Technical Debt table):**
```
| TD-NN | HIGH/MEDIUM/LOW | One-sentence description of the debt | file/path |
```

**Epic document (`docs/epics/epic_XX_name.md`) required sections:**
```
Status, Goal, Background and Context, Goals and Non-Goals,
Implementation Plan, Test Plan, Technical Debt Introduced,
Completion Checklist, Approval
```

**`HANDOVER.md` — update these sections after every session:**
```
"What Was Done In The Last Session" — replace with today's actions
"Exact Next Actions" — update to reflect what remains
"Open Technical Debt" — add any new TD items
"Current Version" — update if a version tag was applied
```

### Hard Rules
- **No code merged to `main` without its corresponding doc update in the same commit.**
- **No epic marked COMPLETE without all checklist items checked.**
- **No ADR number reuse.** ADRs are append-only; reversals get a new ADR that references the old one.
- **Do not paraphrase existing ADRs.** Reference them by number (e.g., "per ADR-007").

---

## Documentation-First Enforcement (Governance Rule 7A)

Documentation and project-state tracking are mandatory deliverables, not cleanup work.

### Repository Consistency Rule

The repository must never be left in a state where implementation, documentation, roadmap, ADRs, technical debt records, or handover status disagree.

If a change modifies project state, the corresponding documentation must be updated before beginning the next task.

### Required Order Of Operations

For every implementation task:

1. Analyze and identify impacted documentation.
2. Implement the change.
3. Run relevant tests.
4. Update all affected documentation immediately.
5. Update `HANDOVER.md`.
6. Verify documentation matches implementation.
7. Only then begin the next task.

### Documentation Impact Assessment

Before modifying code, explicitly identify:

* Which files will change.
* Which architectural boundary is affected.
* Which ADR(s) apply.
* Which documentation files must be updated.

If documentation files are unknown, stop and determine them before coding.

### Mandatory Documentation Synchronization

The following updates are required immediately after successful implementation:

| Change Type               | Required Documentation                          |
| ------------------------- | ----------------------------------------------- |
| New feature               | Epic document, roadmap, project state, handover |
| Bug fix                   | Project state (if TD-related), handover         |
| Architecture change       | ADR, roadmap (if applicable), handover          |
| Technical debt discovered | project_state.md, handover                      |
| Technical debt resolved   | project_state.md, handover                      |
| Epic completion           | epic document, roadmap, project state, handover |
| Governance decision       | decisions.md, handover                          |

### Completion Gate

A task is NOT complete until:

* Relevant tests pass.
* Documentation reflects reality.
* Technical debt entries are updated.
* Epic status is accurate.
* `HANDOVER.md` is current.

Do not report a task as completed while any required documentation remains outdated.

### Drift Prevention Rule

If documentation and implementation disagree:

1. Stop.
2. Identify the source of truth.
3. Correct the drift immediately.
4. Record the correction in `HANDOVER.md`.

Documentation drift is treated as technical debt and must not be ignored.

### Session Closure Checklist

Before ending a session, verify:

* [ ] Code changes committed or clearly identified
* [ ] Tests executed and results recorded
* [ ] ADRs updated if required
* [ ] Epic status accurate
* [ ] Technical debt table accurate
* [ ] Roadmap accurate
* [ ] Project state accurate
* [ ] HANDOVER.md updated
* [ ] Next actions updated
* [ ] Repository state consistent


## Minimalism Rule

- Prefer surgical, localized edits. Do not rewrite working code.
- Match the existing style: naming, error handling, import order, docstring format.
- If a change touches more than 3 files, explain why before proceeding.
- Do not add abstraction layers that are not required by the current task.

---

## Repository Hygiene

- Never expose secrets, API keys, or credentials.
- Never commit `__pycache__`, `.env`, venv directories, build artifacts, or logs.
- Never commit placeholder code, `TODO` stubs, or commented-out blocks to `main`.
- Commit format: `<type>: <description>` — e.g., `feat:`, `fix:`, `docs:`, `test:`.
- Branch naming: `epic/<n>-<short-name>` or `fix/<short-name>`.

---

## Decision Priority

```
Governance Rules > ADRs > Epic Documents > Existing Implementation > New Changes
```

When conflicts occur, **stop and explain the conflict** before proceeding.

---

## Key Reference Files

| Need | File |
|------|------|
| Current session state & next actions | `HANDOVER.md` ← **Start here** |
| Architecture decisions (ADRs) | `docs/decisions.md` |
| Project status & technical debt | `docs/project_state.md` |
| Epic list & status | `docs/roadmap.md` |
| Governance process rules | `docs/governance_rules.md` |
| Codebase map (broad) | `graphify-out/GRAPH_REPORT.md` |
| Codebase map (focused) | `graphify query "<question>"` |

---

## End-of-Session Checklist

Before ending any session, confirm:

- [ ] `HANDOVER.md` updated with what was done and exact next actions
- [ ] All modified doc files saved (`project_state.md`, `roadmap.md`, `decisions.md`)
- [ ] Tests pass for any code that was changed
- [ ] No TODO stubs, commented blocks, or placeholder code left in modified files
- [ ] `graphify update .` run if any source files were modified
