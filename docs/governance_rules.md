# Governance Rules

This document defines the mandatory process gates that every change to this repository must pass through. It applies to all contributors and all epics.

---

## Rule 0 — Documentation First

**This rule takes precedence over all others.**

No epic may enter the Design phase until its epic document exists and is committed to `main`.

- Every epic **must** have a dedicated document at `docs/epics/epic_XX_name.md` before any design, implementation, or branch work begins. `XX` is the zero-padded epic number (e.g., `epic_04_timeline_engine.md`).
- The epic document is the single source of truth for that epic's scope, design decisions, implementation plan, test plan, open questions, and completion checklist.
- A missing epic document is a hard blocker. No MR touching implementation code for that epic may be opened or merged.
- The epic document must be committed on `main` (not on the feature branch) before the feature branch is opened.

**Required sections in every `docs/epics/epic_XX_name.md`:**

```
# Epic N — <Title>

## Status
## Goal
## Background and Context
## Design Proposal
## Implementation Plan
## Test Plan
## Open Questions
## Technical Debt Introduced
## Completion Checklist
## Approval
```

The `## Approval` section must contain an explicit written approval (name, date, MR reference) before the implementation branch may be opened.

---

## Rule 1 — Epic Lifecycle

Every epic must pass through the following stages in order. No stage may be skipped.

```
Design → Implementation → Testing → Review → Documentation → Tag
```

### Stage 1: Design

- The epic document (`docs/epics/epic_XX_name.md`) must be created and committed to `main`.
- An ADR entry must be added to `docs/decisions.md` covering the key architectural choices.
- `docs/roadmap.md` must be updated to reflect the epic's new status (`DESIGN REVIEW`).
- The design must be reviewed and approved in writing before Stage 2 begins.

### Stage 2: Implementation

- All implementation work must occur on a dedicated feature branch named `epic/<n>-<short-description>`.
- Commits must be atomic and scoped. Each commit message must follow the format: `<type>: <description>` (e.g., `feat:`, `fix:`, `refactor:`, `docs:`, `test:`).
- No placeholder code, `TODO` stubs, or commented-out blocks may be merged to `main`.
- New modules must match the existing import style, naming conventions, and error-handling patterns established in the codebase.
- The `source_alert_id` provenance chain must be preserved end-to-end in any change that touches the evidence pipeline.
- `docs/roadmap.md` must be updated to `IN PROGRESS` when the branch is opened.

### Stage 3: Testing

- Every new module or function must be accompanied by unit tests in `backend/app/tests/`.
- Tests must cover the happy path, at least one edge case, and at least one failure/empty-input case.
- The full test suite must pass before a merge request is opened.
- Integration tests that require a live PostgreSQL instance must be clearly marked and must not block the unit-test suite.
- Test fixtures must not hard-code production-like secrets or connection strings.
- Test coverage must be documented in the epic document under `## Test Plan`.

### Stage 4: Review

- Every merge request must receive at least one review from a contributor who did not author the branch.
- The reviewer must verify: correctness of logic, adherence to this governance document, test coverage, and documentation completeness.
- The reviewer must confirm the epic document is complete and accurate.
- Approval must be recorded as a GitLab MR approval before merge.
- Self-merges are not permitted on `main`.

### Stage 5: Documentation

- The epic document (`docs/epics/epic_XX_name.md`) must be updated to reflect the final delivered state, including any scope changes made during implementation.
- `docs/project_state.md` must be updated: version, completed epics list, open technical debt, audit findings, next milestone, next epic.
- `docs/decisions.md` must be updated if any architectural decisions changed during implementation.
- `docs/roadmap.md` must be updated to `COMPLETE`.
- All documentation updates must be included in the same MR as the implementation. Documentation is not follow-up work.
- The `docs/` directory must never contain generated artefacts, build outputs, or temporary files.

### Stage 6: Tag

- `main` is the stable branch. Only reviewed and approved MRs may be merged into it.
- After each completed epic, a release tag must be created using semantic versioning: `v<major>.<minor>.0`.
  - Epic completions increment the minor version.
  - Hotfixes increment the patch version.
- The tag annotation must reference the completed epic, the epic document path, and the migration revision (if any).
- No tag may be created on a commit that has failing tests or unresolved audit findings.

---

## Rule 2 — Design Review (Detail)

Before any implementation work begins on a new epic or significant feature:

- An architecture proposal must be written in the epic document and cross-referenced in `docs/decisions.md`.
- The proposal must identify: the problem being solved, the chosen approach, rejected alternatives, and known trade-offs.
- The proposal must be reviewed and explicitly approved in a merge request comment before the implementation branch is opened.
- No code may be merged that was not covered by an approved design.

---

## Rule 3 — Implementation Standards

- Branch naming: `epic/<n>-<short-description>` or `fix/<short-description>`.
- Commit format: `<type>: <description>`.
- No placeholder code, `TODO` stubs, or commented-out blocks on `main`.
- Provenance: `source_alert_id` must be preserved end-to-end through the evidence pipeline.

---

## Rule 4 — Testing Standards

- Unit tests required for every new module and function.
- Coverage: happy path + at least one edge case + at least one failure/empty-input case.
- Full suite must pass before MR is opened.
- Integration tests requiring PostgreSQL must be clearly marked and must not block unit tests.
- No hard-coded secrets or connection strings in test fixtures.

---

## Rule 5 — Independent Review

- At least one reviewer who did not author the branch.
- Reviewer verifies: logic correctness, governance adherence, test coverage, documentation completeness, epic document accuracy.
- GitLab MR approval required before merge.
- Self-merges not permitted on `main`.

---

## Rule 6 — Release Tagging

- Epic completions: increment minor version (`v0.N.0`).
- Hotfixes: increment patch version (`v0.N.P`).
- Tag annotation must reference: epic number, epic document path, migration revision (if any).
- No tag on a commit with failing tests or unresolved audit findings.

---

## Rule 7 — Documentation Requirements

- Every epic must have `docs/epics/epic_XX_name.md` (Rule 0).
- `docs/project_state.md` updated on every epic completion.
- `docs/decisions.md` updated on every architectural decision or reversal.
- `docs/roadmap.md` updated on every epic status change.
- Documentation commits included in the same MR as implementation.
- `docs/` must never contain generated artefacts, build outputs, or temporary files.

---

## Epic Document Checklist (Quick Reference)

Before opening an implementation branch, verify all of the following:

- [ ] `docs/epics/epic_XX_name.md` exists and is committed to `main`
- [ ] Epic document contains all required sections
- [ ] `## Approval` section contains written approval with name, date, and MR reference
- [ ] ADR entry added or updated in `docs/decisions.md`
- [ ] `docs/roadmap.md` updated to `DESIGN REVIEW` or `IN PROGRESS`
- [ ] No implementation code committed before approval
