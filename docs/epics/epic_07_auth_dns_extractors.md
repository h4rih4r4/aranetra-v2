# Epic 7 — Auth and DNS Extractor Coverage

## Status
COMPLETE

## Goal
Implement `AuthExtractor` and `DnsExtractor` to resolve TD-01, ensuring that authentication and DNS-related Wazuh alerts are correctly parsed into `Evidence` objects and successfully ingested into the investigation pipeline.

## Background and Context
During Epic 1, the `EvidenceType` enum declared `auth` and `dns` types. However, Epic 2 only delivered extractors for `process`, `network`, `file`, and `registry`. As recorded in `docs/project_state.md` (TD-01, HIGH severity), any incoming alerts matching these types are currently silently dropped by the `EvidenceExtractorFactory`. 

This epic will fulfill the missing extraction capabilities. Doing so will also activate the dormant `Auth->Process` correlation rule in the `AttackChainCorrelator`, allowing the system to detect and build attack stories around initial access and lateral movement.

## Goals and Non-Goals
### Goals
- Implement `AuthExtractor` for authentication events (e.g., failed logins, successful logons).
- Implement `DnsExtractor` for DNS query events (e.g., Sysmon EventID 22).
- Register both extractors in `EvidenceExtractorFactory`.
- Resolve TD-01.
- Update downstream engines (Narrative and MITRE) to prevent unhandled evidence types from causing silent quality regressions.

### Non-Goals
- Do not introduce `EvidenceItem` schema enforcement (this is deferred to Epic 8).
- Do not add new `EvidenceType` enum values.
- Do not modify the existing `CorrelationEngine` logic (the `Auth->Process` rule will activate automatically).
- Do not change database schemas.

## Design Proposal & Implementation Plan

Modifications to Epic 2 (Factory) and Epic 5 (Narrative Engine) are authorized under the feature-freeze exception because they resolve HIGH-severity technical debt TD-01.

### 1. Extractor Implementation
- **`AuthExtractor`**: Inherits from `BaseExtractor`. Will parse fields like `srcip`, `dstuser`, `logon_type`, and `status` from Wazuh rules typically associated with authentication (e.g., rule groups `syslog`, `sshd`, `pam`, `windows_logon`).
- **`DnsExtractor`**: Inherits from `BaseExtractor`. Will parse `query`, `record_type`, and `response` from DNS events (e.g., Sysmon EventID 22).

### 2. Factory Registration
- Update `EvidenceExtractorFactory` to route relevant Wazuh rule IDs to the new extractors.

### 3. Downstream Pipeline Updates
To ensure quality across the pipeline:
- **Narrative Engine**: Update `RuleBasedAIClient` (`backend/app/engine/investigation/narrative/client.py`) to include `elif entry.type == EvidenceType.auth:` and `elif entry.type == EvidenceType.dns:` branches. Adjust the severity heuristic to appropriately score auth and DNS events. Auth->Process chains must not automatically escalate to High severity without additional suspicious indicators.
- **MITRE Mapping**: Update the static rule registry (`backend/app/engine/investigation/mitre/rules.py`) with at least one rule for `auth` (e.g., T1078 - Valid Accounts) and `dns` (e.g., T1071.004 - Application Layer Protocol: DNS) to prevent zero-mapping stories.

### 4. Correlation Activation
- No code changes required in `AttackChainCorrelator`. The existing `Auth->Process` rule in `chain_rules.json` will naturally begin firing once `auth` evidence enters the correlation window.

## Test Plan
### Unit Tests
- `test_auth_extractor_success`: Verify parsing of standard auth alerts (e.g., SSH login failure).
- `test_dns_extractor_success`: Verify parsing of Sysmon DNS queries.
- `test_factory_routing`: Ensure `EvidenceExtractorFactory` correctly instantiates the new extractors for their respective rule IDs.
- `test_narrative_auth_dns_branches`: Verify `RuleBasedAIClient` outputs correct narratives and severities for the new types.
- `test_mitre_auth_dns_rules`: Verify the new static MITRE rules correctly map to `auth` and `dns` evidence.

### In-Memory End-to-End Tests
- Ingest raw `auth` and `dns` alerts and pass them through the full in-memory pipeline (Extractor → Correlator → TimelineAssembler → AI Client → Mitre Rules) without requiring a live PostgreSQL instance, validating the logical flow of the new evidence types.

## Open Questions
1. Which specific Wazuh rule IDs should be mapped to `AuthExtractor` and `DnsExtractor` for the v0.7.0 MVP?
2. Should failed authentication events be treated differently in severity scoring than successful logins?
3. Does the DnsExtractor require a whitelist/blacklist strategy to suppress high-volume internal DNS noise before persistence?

## Technical Debt Introduced
- None anticipated. This epic resolves TD-01.

## Rollback Plan
If production deployment reveals parsing failures or excessive noise from DNS events:
- Revert the `EvidenceExtractorFactory` routing rules for the problematic rule IDs, effectively dropping the alerts as was done in v0.6.0, until parsing logic is fixed.

## Completion Checklist
- [x] `docs/epics/epic_07_auth_dns_extractors.md` exists and is committed to `main`
- [x] `AuthExtractor` implemented
- [x] `DnsExtractor` implemented
- [x] Factory routing updated for `auth` and `dns`
- [x] `RuleBasedAIClient` updated with `auth` and `dns` branches
- [x] MITRE rule registry updated with `auth` and `dns` techniques
- [x] Unit tests added
- [x] In-memory E2E tests verify pipeline flow
- [x] TD-01 marked as resolved in `docs/project_state.md`
- [x] `docs/project_state.md` and `docs/roadmap.md` updated to reflect completion
- [x] `HANDOVER.md` updated
- [x] Approval section populated

## Approval
**Reviewer:** Antigravity

**Date:** 2026-06-13

**MR:** N/A
