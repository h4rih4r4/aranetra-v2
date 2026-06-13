# Epic 5 — AI Narrative Engine

---

## Status

**COMPLETE** — Epic fully implemented, tested, and documented.

Lifecycle stage: **Stage 5 (Documentation)**

### Review History

| Date | Action | Notes |
|------|--------|-------|
| 2026-06-11 | Document created | Contract audit performed against all upstream models and schemas. Initial design submitted for review. |
| 2026-06-11 | Round 1 review feedback | Three blocking items identified: OQ-01 (cluster_ids), OQ-04 (AIClient), OQ-06 (session ownership). |
| 2026-06-11 | Round 2 responses committed | OQ-01, OQ-04, OQ-06 resolved with full alternative analysis. See §Design Review Responses below. ADR-007 updated. |
| 2026-06-11 | Round 3 design correction | OQ-01 reverted to Option A. `cluster_ids` JSONB column, migration `002_narrative_schema`, and `StoryEvidence` ORM change removed. Rationale: `cluster_ids` are ephemeral UUIDs with no DB representation; storing them provides no queryable value to Epic 6. TD-09 accepted as carried-forward debt. |
| 2026-06-11 | Implementation plan reviewed | Modified-files count corrected (4 documentation files). Empty-timeline behaviour decided: `ValueError`. TD-06 provenance clarified. |
| 2026-06-11 | Stage 1 approved | All nine approval conditions verified. Approval table filled. Implementation branch authorised. |

---

## Goal

Consume an `InvestigationTimelineSchema` produced by the Timeline Engine (Epic 4) and generate a persisted, human-readable `AttackStory` that an analyst can review, approve, or reject.

The AI Narrative Engine must:

1. Accept an `InvestigationTimelineSchema` as its sole input.
2. Generate a human-readable `narrative` (plain-text prose describing the attack sequence).
3. Derive a `severity` classification (`critical`, `high`, `medium`, `low`, `informational`) from the evidence.
4. Derive a `confidence` score (`0.0`–1.0) reflecting certainty in the narrative.
5. Persist a complete `AttackStory` row to the database, including `title`, `narrative`, `severity`, `confidence`, and initial `status = draft`.
6. Populate `StoryEvidence` join rows linking the story to every `evidence.id` in the timeline, preserving `sequence_order`.
7. Populate at least one `StoryReasoning` row per narrative claim, each carrying `supporting_evidence_ids` that trace back to specific `Evidence` PKs.
8. Preserve the full provenance chain: `alerts.id → evidence.source_alert_id → StoryEvidence.evidence_id → StoryReasoning.supporting_evidence_ids`.
9. Resolve **TD-06** — `InvestigationTimelineSchema` is currently ephemeral; Epic 5 is the first consumer that gives it a durable DB anchor via `AttackStory`.
10. Leave `StoryMitreMapping` rows empty. MITRE mapping is the responsibility of Epic 6.

---

## Design Review Responses

This section records formal responses to blocking design review feedback. It is append-only.

---

### OQ-01 — cluster_ids Persistence

**Question:** Should `cluster_ids` from each `TimelineEntrySchema` be stored in the DB? If so, where?

#### Alternatives Evaluated

**Option A — Discard `cluster_ids`; accept TD-09**

`cluster_ids` are used by `AIClient` during narrative generation but are not written to any DB column. After the session ends, the correlation dimension context is lost.

| Dimension | Assessment |
|-----------|------------|
| Provenance | No impact on the `alerts → evidence → story` chain. `cluster_ids` are not part of the formal provenance chain defined in ADR-004. |
| Explainability | Moderate loss. An analyst cannot query which correlation dimension (host, user, IOC, attack chain) contributed to a given evidence item in a story. |
| Epic 6 MITRE Mapping | **Significant loss.** Epic 6 maps evidence to MITRE techniques. Knowing that an evidence item was part of an `ATTACK_CHAIN` cluster (e.g., `Process->Network`) is directly relevant to technique selection. Without `cluster_ids`, Epic 6 must re-derive this from the `evidence` table alone, losing `correlation_type` and `correlation_key` entirely. |
| Backward compatibility | No schema change. No migration. Fully backward compatible. |
| Database schema | No change. |
| Testing complexity | Lowest. No new column to test. |

**Option B — Add `cluster_ids JSONB` column to `story_evidence`**

Add a nullable `cluster_ids` JSONB column to `story_evidence`. `StoryPersister` writes the `cluster_ids` list from each `TimelineEntrySchema` entry into this column. Requires migration `002_narrative_schema`.

| Dimension | Assessment |
|-----------|------------|
| Provenance | Strengthens provenance: each `StoryEvidence` row now records which correlation clusters contributed to that evidence item. |
| Explainability | Strong. Analysts can query `story_evidence.cluster_ids` to understand why a specific evidence item was included in the story. |
| Epic 6 MITRE Mapping | **Significant benefit.** Epic 6 can read `cluster_ids` from `story_evidence` to inform technique selection. An `ATTACK_CHAIN` cluster maps naturally to a multi-stage MITRE technique. |
| Backward compatibility | Requires a new migration. `story_evidence` gains one nullable column. Existing `StoryEvidence` ORM model must be updated to add the column. `test_models.py` is unaffected (it does not assert column count). |
| Database schema | One new nullable JSONB column on `story_evidence`. One new Alembic migration (`002_narrative_schema`). |
| Testing complexity | Moderate. New column must be tested in `test_story_evidence_rows_match_timeline_entries`. |

**Option C — Store `cluster_ids` in a separate `story_evidence_clusters` table**

Create a new join table `story_evidence_clusters(story_id, evidence_id, cluster_id)` with one row per cluster per evidence item.

| Dimension | Assessment |
|-----------|------------|
| Provenance | Strongest. Each cluster contribution is a first-class row, queryable individually. |
| Explainability | Strongest. Fully normalised. |
| Epic 6 MITRE Mapping | Maximum benefit. Epic 6 can join on `cluster_id` and look up `correlation_type` from the in-memory cluster context. |
| Backward compatibility | Requires a new table and migration. More invasive than Option B. |
| Database schema | New table, new migration, new ORM model. |
| Testing complexity | Highest. New model, new relationships, new tests. |

#### Decision: Option A — Discard `cluster_ids`; accept TD-09

**Rationale (revised in Round 3):** Option B was initially accepted on the grounds that Epic 6 needs correlation dimension context. On further review, this reasoning is flawed. The `cluster_ids` values stored in `TimelineEntrySchema` are **ephemeral UUIDs** generated at correlation time by `EvidenceCluster.create()`. They have no corresponding DB row. Storing them in `story_evidence.cluster_ids` would create a JSONB column of unresolvable foreign keys — a schema smell that provides no queryable value.

What Epic 6 actually needs is `correlation_type` (e.g., `ATTACK_CHAIN`) and `correlation_key` (e.g., `Process->Network`), not the cluster UUID. Those fields are not carried on `TimelineEntrySchema` and are not available to Epic 5 without modifying the Epic 4 contract. That modification is out of scope for Epic 5.

Epic 6 can derive sufficient technique context from `evidence.type` (persisted in the `evidence` table, queryable via `StoryEvidence.evidence_id`) for v0.6.0. If richer correlation context is needed, it must be addressed in a dedicated refactor epic that modifies `TimelineEntrySchema` to carry `correlation_type` and `correlation_key` alongside `cluster_ids`.

**`RuleBasedAIClient` is unaffected.** It reads `cluster_ids` from the in-memory `TimelineEntrySchema` during generation. No DB persistence is needed for the client to function.

**Impact on this epic:**
- No migration required.
- `StoryEvidence` ORM model is not modified.
- `StoryPersister` does not write `cluster_ids`.
- `NarrativeValidator` does not validate `cluster_ids`.
- TD-09 is accepted as carried-forward technical debt.
- Database Impact Analysis updated: no migration, no model changes.

---

### OQ-04 — AIClient Architecture

**Question:** What is the concrete `AIClient` implementation, and how does `RuleBasedAIClient` produce per-claim `supporting_evidence_ids`?

#### Alternatives Evaluated

**Option A — `RuleBasedAIClient`: evidence-type-driven template engine**

A deterministic, stateless client that generates narrative text and claims from the `EvidenceType` and structured fields of each `TimelineEntrySchema` entry. Each evidence item maps to exactly one claim. `supporting_evidence_ids` for each claim is `[entry.evidence_id]` — the single evidence item that generated the claim.

Claim generation rules (examples):
- `EvidenceType.process` → claim: `"Process '{process_name}' executed on host '{host_id}' at {timestamp}."`; `supporting_evidence_ids: [evidence_id]`
- `EvidenceType.network` → claim: `"Network connection to {ip_address} observed from host '{host_id}'."`; `supporting_evidence_ids: [evidence_id]`
- `EvidenceType.file` → claim: `"File '{file_path}' was modified on host '{host_id}'."`; `supporting_evidence_ids: [evidence_id]`
- `EvidenceType.registry` → claim: `"Registry key '{file_path}' was modified by '{process_name}'."`; `supporting_evidence_ids: [evidence_id]`

Severity is derived from the highest-severity evidence type present (attack chain > network + process > file/registry). Confidence is set to a fixed value per evidence type (e.g., `process: 0.7`, `network: 0.8`, `attack_chain cluster: 0.9`).

| Dimension | Assessment |
|-----------|------------|
| Provenance | Perfect. Each claim maps to exactly one `evidence_id`. `supporting_evidence_ids` is always a singleton drawn from `timeline.entries`. |
| Explainability | Strong. Every claim is traceable to a specific evidence row. |
| Epic 6 MITRE Mapping | Good. Evidence type + claim text provides sufficient context for technique mapping. |
| Backward compatibility | No external dependencies. Fully self-contained. |
| Database schema | No impact. |
| Testing complexity | Low. Deterministic output makes assertions straightforward. `test_rule_based_client_deterministic` is trivially satisfied. |

**Option B — `RuleBasedAIClient` with multi-evidence claims**

Same template engine, but some claims aggregate multiple evidence items. For example, a `Process->Network` attack chain cluster generates a single claim: `"Process '{process_name}' initiated a network connection to {ip_address}."` with `supporting_evidence_ids: [process_evidence_id, network_evidence_id]`.

| Dimension | Assessment |
|-----------|------------|
| Provenance | Strong. Multi-evidence claims are richer and more accurate. |
| Explainability | Stronger than Option A. Claims reflect actual attack sequences, not isolated events. |
| Epic 6 MITRE Mapping | Best. Multi-evidence claims map directly to multi-step MITRE techniques (e.g., T1059 + T1071). |
| Backward compatibility | No external dependencies. |
| Database schema | No impact. |
| Testing complexity | Moderate. Multi-evidence claim generation requires `cluster_ids` to identify which entries belong to the same attack chain. Depends on OQ-01 resolution (Option B chosen). |

**Option C — External LLM API (OpenAI / Anthropic)**

The client calls an external LLM API with the timeline as a structured prompt. The LLM returns free-form narrative text and a structured JSON block of claims with evidence IDs.

| Dimension | Assessment |
|-----------|------------|
| Provenance | Weak without strict output parsing. The LLM may hallucinate evidence IDs. `NarrativeValidator` must reject any `supporting_evidence_id` not in `timeline.entries`. |
| Explainability | Potentially rich, but non-deterministic. Same input may produce different claims on re-run. |
| Epic 6 MITRE Mapping | Potentially excellent if the LLM is prompted to suggest techniques. But unverifiable without a separate validation step. |
| Backward compatibility | Introduces an external API dependency. Pipeline fails if the API is unavailable. |
| Database schema | No impact on schema, but requires audit logging (OQ-03) to be resolved. |
| Testing complexity | High. Requires mocking the external API in all unit tests. Non-determinism makes integration tests fragile. |

#### Decision: Option B — `RuleBasedAIClient` with multi-evidence claims, using `cluster_ids`

**Rationale:** Option A is simpler but produces lower-quality narratives that treat each evidence item in isolation, missing the attack-chain context that is the primary value of the correlation engine. Option B uses the `cluster_ids` data (now persisted per OQ-01 resolution) to generate richer, multi-evidence claims that reflect actual attack sequences. Option C is deferred — it introduces external dependencies and non-determinism that are not acceptable for v0.5.0.

**Concrete `RuleBasedAIClient` design:**

1. Group `TimelineEntrySchema` entries by shared `cluster_ids` that have `correlation_type = ATTACK_CHAIN`.
2. For each attack-chain group, generate one multi-evidence claim covering the full sequence.
3. For remaining ungrouped entries, generate one single-evidence claim per entry.
4. Derive `severity` from the presence of attack-chain clusters (present → `high`; network-only → `medium`; file/registry-only → `low`; process-only → `medium`).
5. Derive `confidence` as the arithmetic mean of per-claim confidences (resolves OQ-02).
6. Generate `title` as: `"[Severity] Attack Detected on {primary_host_id} at {first_timestamp}"`.

**Impact on this epic:**
- `client.py` must implement `BaseAIClient` and `RuleBasedAIClient`.
- `RuleBasedAIClient` depends on `cluster_ids` being available on each `TimelineEntrySchema` entry (already present in the schema).
- OQ-02 is resolved: confidence = arithmetic mean of claim confidences.
- TD-07 is partially resolved: `RuleBasedAIClient` is deterministic. The risk of non-determinism applies only to future LLM clients.

---

### OQ-06 — Transaction and Session Ownership

**Question:** Should Epic 4 and Epic 5 share a single database session/transaction, or use separate sessions? What are the exact FK visibility guarantees?

#### Alternatives Evaluated

**Option A — Single session, single transaction (current proposal)**

One `Session` is opened by the caller. `TimelineEngine.build()` and `NarrativeEngine.generate()` both receive the same session. Evidence rows are flushed (not committed) by `EvidencePersister`. `StoryPersister` then inserts `StoryEvidence` rows referencing those flushed-but-uncommitted `evidence.id` values. The caller commits once at the end.

```
session = Session()
try:
    timeline = timeline_engine.build(clusters, session)   # flush evidence
    story    = narrative_engine.generate(timeline, session) # flush story + story_evidence
    session.commit()                                        # single commit
except:
    session.rollback()                                      # rolls back everything
    raise
finally:
    session.close()
```

| Dimension | Assessment |
|-----------|------------|
| Provenance | Strong. A single transaction guarantees atomicity: either the full pipeline (evidence + story) commits, or nothing does. No orphaned evidence rows. |
| Explainability | No impact. |
| Epic 6 MITRE Mapping | No impact. |
| Backward compatibility | Consistent with ADR-006 (Epic 4 session contract). No changes to existing code. |
| Database schema | No impact. |
| Testing complexity | Low for unit tests (mock session). Moderate for integration tests (must verify single-transaction rollback). |
| FK visibility | **Within a single PostgreSQL session, flushed rows are visible to subsequent queries in the same transaction.** `StoryEvidence.evidence_id` FK references flushed `evidence.id` values. PostgreSQL enforces FK constraints at statement time (not commit time) by default, but within the same transaction, the flushed rows satisfy the FK. This is safe. |
| Re-entrancy risk | **Present.** If the pipeline is re-run after a partial failure (e.g., process crash after flush but before commit), the evidence rows were never committed and do not exist. Re-running is safe — `EvidencePersister` will re-insert them. No orphan risk. |

**Option B — Two sessions: commit evidence first, then generate narrative**

The caller uses two separate sessions. Session 1 runs `TimelineEngine.build()` and commits. Session 2 runs `NarrativeEngine.generate()` and commits.

```
# Session 1
with Session() as s1:
    timeline = timeline_engine.build(clusters, s1)
    s1.commit()   # evidence rows committed

# Session 2
with Session() as s2:
    story = narrative_engine.generate(timeline, s2)
    s2.commit()   # story rows committed
```

| Dimension | Assessment |
|-----------|------------|
| Provenance | Weaker atomicity. If Session 2 fails, evidence rows are committed but no story exists. Orphaned evidence rows accumulate. |
| Explainability | No impact. |
| Epic 6 MITRE Mapping | No impact. |
| Backward compatibility | Requires the caller to manage two sessions. More complex caller contract. |
| Database schema | No impact. |
| Testing complexity | Higher. Two sessions require two fixtures in integration tests. |
| FK visibility | Guaranteed. Evidence rows are committed before `StoryEvidence` FKs reference them. No ambiguity. |
| Re-entrancy risk | **Higher.** A crash between Session 1 commit and Session 2 start leaves committed evidence rows with no associated story. These rows are valid but orphaned. A re-run would create duplicate evidence rows (de-duplication key collision in `EvidencePersister`). |

**Option C — Single session with explicit savepoints**

One session, but with SQLAlchemy savepoints (`session.begin_nested()`) to allow partial rollback of the narrative phase without rolling back the evidence phase.

| Dimension | Assessment |
|-----------|------------|
| Provenance | Complex. Partial rollback means evidence rows survive a narrative failure. This is the same orphan problem as Option B. |
| Explainability | No impact. |
| Epic 6 MITRE Mapping | No impact. |
| Backward compatibility | Introduces savepoint complexity not present in any prior epic. |
| Database schema | No impact. |
| Testing complexity | Highest. Savepoint behaviour is driver-dependent and difficult to test reliably. |
| FK visibility | Same as Option A within the outer transaction. |

#### Decision: Option A — Single session, single transaction

**Rationale:** Option A provides the strongest atomicity guarantee: the entire pipeline (evidence + story) either commits or rolls back together. There are no orphaned evidence rows. The FK visibility concern raised in Round 1 review is resolved: within a single PostgreSQL session, flushed rows are visible to subsequent statements in the same transaction, and FK constraints are satisfied. Option B introduces orphan risk and a more complex caller contract. Option C adds savepoint complexity with no benefit over Option A.

**Explicit session contract (replaces the vague statement in the original design):**

1. The caller opens exactly one `Session`.
2. The caller passes the same session to both `TimelineEngine.build()` and `NarrativeEngine.generate()`.
3. Both engines call `session.flush()` internally to obtain PKs. Neither calls `session.commit()`.
4. The caller calls `session.commit()` after both engines return successfully.
5. If either engine raises, the caller calls `session.rollback()`. This rolls back all flushed evidence rows and all flushed story rows atomically.
6. The caller calls `session.close()` in a `finally` block.
7. No module-level session state is permitted. Each pipeline invocation uses a fresh session.

**FK visibility guarantee (explicit):** Within a single PostgreSQL session, rows flushed by `EvidencePersister` are visible to subsequent `INSERT` statements in the same transaction. `StoryEvidence.evidence_id` FKs referencing flushed `evidence.id` values are valid. PostgreSQL defers FK constraint checking to statement execution time within the transaction, not to commit time. This is standard PostgreSQL behaviour and does not require `DEFERRABLE` constraints.

**Impact on this epic:**
- Session Boundary section updated with the explicit 7-rule contract.
- R-03 (session boundary risk) is resolved by this decision.
- A new integration test `test_full_rollback_single_transaction` must verify that a failure in `NarrativeEngine` rolls back both evidence and story rows.

---

## Background and Context

### What exists after Epic 4

After Epic 4, the pipeline produces:

- Persisted `Evidence` rows in the `evidence` table, each with a non-nullable `source_alert_id` FK and a DB-assigned `id` PK.
- An in-memory `InvestigationTimelineSchema` Pydantic object containing an ordered, de-duplicated list of `TimelineEntrySchema` items. Each entry carries:
  - `sequence_order` (1-indexed integer)
  - `evidence_id` (UUID — FK to `evidence.id`)
  - `source_alert_id` (UUID — FK to `alerts.id`)
  - `timestamp` (datetime)
  - `type` (`EvidenceType` enum member)
  - `host_id`, `user_id` (Optional[str])
  - `cluster_ids` (List[str] — union of `EvidenceCluster.cluster_id` values)
  - `data` (Dict[str, Any] — evidence-specific JSONB spillover)

The `InvestigationTimelineSchema` object is **ephemeral** — it exists only in memory for the duration of the calling process. Epic 5 is the first component that gives it a durable anchor in the database.

### What the DB already contains (from Epic 1 / migration 001_initial)

All tables and ENUMs required by Epic 5 already exist in the database. No migration is required unless Epic 5 introduces new columns or tables (see §Database Impact Analysis).

**Tables relevant to Epic 5:**

| Table | Purpose | Key constraints |
|-------|---------|----------------|
| `attack_stories` | Primary analyst-facing investigation object | `title` NOT NULL, `narrative` NOT NULL, `severity` NOT NULL (enum), `confidence` NOT NULL (float) |
| `story_evidence` | Join table: story ↔ evidence, with sequence | Composite PK (`story_id`, `evidence_id`); both FKs NOT NULL; `sequence_order` NOT NULL |
| `story_reasoning` | Explainability: AI claims with evidence provenance | `story_id` FK NOT NULL; `claim` NOT NULL; `confidence` NOT NULL; `supporting_evidence_ids` ARRAY NOT NULL |
| `story_mitre_mappings` | MITRE technique mappings (Epic 6 scope) | `story_id` FK NOT NULL; `technique_id` NOT NULL; `evidence_ids` ARRAY NOT NULL |
| `evidence` | Persisted evidence rows (written by Epic 4) | `source_alert_id` FK NOT NULL; `type` NOT NULL; `timestamp` NOT NULL |
| `alerts` | Stub table for legacy alert provenance | `id` PK only |
| `incidents` | Stub table; `AttackStory.incident_id` FK (nullable) | Optional link |

**ENUMs already created:**

| ENUM name | Values |
|-----------|--------|
| `story_status_enum` | `draft`, `reviewing`, `confirmed`, `rejected`, `escalated`, `open`, `investigating`, `contained`, `resolved` |
| `incident_severity_enum` | `critical`, `high`, `medium`, `low`, `informational` |
| `evidence_type_enum` | `process`, `network`, `auth`, `file`, `registry`, `dns` |

---

## Upstream Dependencies

| Component | Version | Contract |
|-----------|---------|----------|
| `TimelineEngine` | Epic 4 / v0.4.0 | Produces `InvestigationTimelineSchema`. Caller must commit or roll back the session after `build()` returns. |
| `EvidencePersister` | Epic 4 / v0.4.0 | Evidence rows already inserted and flushed before `InvestigationTimelineSchema` is returned. `evidence_id` on every `TimelineEntrySchema` is a valid, committed PK. |
| `InvestigationTimelineSchema` | `backend/app/schemas/timeline.py` | Immutable input contract. Epic 5 must not modify this schema. |
| `TimelineEntrySchema` | `backend/app/schemas/timeline.py` | Each entry carries `evidence_id`, `source_alert_id`, `sequence_order`, `cluster_ids`, `type`, `timestamp`, `data`. All required fields are non-optional. |

---

## Downstream Dependencies

| Component | Epic | What it needs from Epic 5 |
|-----------|------|---------------------------|
| MITRE ATT&CK Mapping | Epic 6 | A persisted `AttackStory.id`; `StoryEvidence` rows populated with `evidence_id` and `sequence_order`; `StoryMitreMapping` table empty but schema intact. |
| REST API Layer | Epic 9 | `AttackStory` rows queryable by `id`, `status`, `severity`. |
| Production Hardening | Epic 10 | No new schema surprises; session management correct. |

---

## Existing Contracts To Preserve

This section is the result of the pre-design contract audit. Every item below is a hard constraint derived directly from existing source files. Epic 5 must not violate any of them.

### Database Contracts (from `001_initial_schema.py` and ORM models)

#### `attack_stories` table

| Field | Type | Constraint | Source |
|-------|------|-----------|--------|
| `id` | UUID | PK, auto-generated | `AttackStory.id` |
| `title` | String(500) | NOT NULL | `AttackStory.title` |
| `narrative` | Text | NOT NULL | `AttackStory.narrative` |
| `severity` | `incident_severity_enum` | NOT NULL | `AttackStory.severity` |
| `confidence` | Float | NOT NULL | `AttackStory.confidence` |
| `status` | `story_status_enum` | default `draft` | `AttackStory.status` |
| `incident_id` | UUID FK → `incidents.id` | nullable | `AttackStory.incident_id` |
| `created_at` | DateTime(tz) | server default now() | auto |
| `updated_at` | DateTime(tz) | server default now(), onupdate | auto |

**Epic 5 must supply:** `title` (NOT NULL), `narrative` (NOT NULL), `severity` (NOT NULL, must be a valid `IncidentSeverity` enum value), `confidence` (NOT NULL, float 0.0–1.0). `status` defaults to `draft` — Epic 5 must not override this to a non-`draft` value on creation.

#### `story_evidence` table

| Field | Type | Constraint | Source |
|-------|------|-----------|--------|
| `story_id` | UUID FK → `attack_stories.id` | PK component, NOT NULL | `StoryEvidence.story_id` |
| `evidence_id` | UUID FK → `evidence.id` | PK component, NOT NULL | `StoryEvidence.evidence_id` |
| `sequence_order` | Integer | NOT NULL | `StoryEvidence.sequence_order` |

**Epic 5 must supply:** one `StoryEvidence` row per `TimelineEntrySchema.evidence_id`, using `TimelineEntrySchema.sequence_order` as `sequence_order`. The `evidence_id` FK must reference a row that already exists in `evidence` (guaranteed by Epic 4's `EvidencePersister`). Duplicate `(story_id, evidence_id)` pairs are rejected by the composite PK constraint.

#### `story_reasoning` table

| Field | Type | Constraint | Source |
|-------|------|-----------|--------|
| `id` | UUID | PK, auto-generated | `StoryReasoning.id` |
| `story_id` | UUID FK → `attack_stories.id` | NOT NULL | `StoryReasoning.story_id` |
| `claim` | Text | NOT NULL | `StoryReasoning.claim` |
| `confidence` | Float | NOT NULL | `StoryReasoning.confidence` |
| `supporting_evidence_ids` | ARRAY(UUID) | NOT NULL | `StoryReasoning.supporting_evidence_ids` |

**Epic 5 must supply:** at least one `StoryReasoning` row per `AttackStory`. Each `claim` must be non-empty. Each `supporting_evidence_ids` array must be non-empty and must contain only UUIDs that exist in the `evidence` table. The array must not be `NULL` (DB constraint).

#### `story_mitre_mappings` table

**Epic 5 must NOT populate this table.** MITRE mapping is Epic 6 scope. The table schema must remain unchanged. Epic 5 must not add, modify, or delete any `StoryMitreMapping` rows.

#### `evidence` table

Epic 5 must not write to the `evidence` table. Evidence rows are written exclusively by `EvidencePersister` (Epic 4). Epic 5 reads `evidence_id` values from `TimelineEntrySchema` and uses them as FKs in `story_evidence` and `story_reasoning`. It must not insert, update, or delete `Evidence` rows.

### Foreign Key Constraints

| FK | From | To | Nullable |
|----|------|----|----------|
| `evidence.source_alert_id` | `evidence` | `alerts.id` | NOT NULL |
| `story_evidence.story_id` | `story_evidence` | `attack_stories.id` | NOT NULL (PK) |
| `story_evidence.evidence_id` | `story_evidence` | `evidence.id` | NOT NULL (PK) |
| `story_reasoning.story_id` | `story_reasoning` | `attack_stories.id` | NOT NULL |
| `story_mitre_mappings.story_id` | `story_mitre_mappings` | `attack_stories.id` | NOT NULL |
| `attack_stories.incident_id` | `attack_stories` | `incidents.id` | nullable |

### ORM Relationship Contracts

| Relationship | Cascade | Direction |
|---|---|---|
| `AttackStory.evidence_mappings` | `all, delete-orphan` | one-to-many → `StoryEvidence` |
| `AttackStory.mitre_mappings` | `all, delete-orphan` | one-to-many → `StoryMitreMapping` |
| `AttackStory.reasonings` | `all, delete-orphan` | one-to-many → `StoryReasoning` |
| `StoryEvidence.story` | none | many-to-one → `AttackStory` |

**Epic 5 must not modify any of these relationships or their cascade rules.**

### Enum Contracts

| Enum | Valid values | Used in |
|------|-------------|--------|
| `StoryStatus` | `draft`, `reviewing`, `confirmed`, `rejected`, `escalated`, `open`, `investigating`, `contained`, `resolved` | `AttackStory.status` |
| `IncidentSeverity` | `critical`, `high`, `medium`, `low`, `informational` | `AttackStory.severity` |
| `EvidenceType` | `process`, `network`, `auth`, `file`, `registry`, `dns` | `Evidence.type`, `TimelineEntrySchema.type` |

Epic 5 must not add, remove, or rename any enum values. Enum changes require a DB migration and a separate design decision.

### Schema Contracts (Pydantic — from Epic 4)

| Schema | Contract |
|--------|----------|
| `InvestigationTimelineSchema` | Read-only input. Epic 5 must not modify this class. |
| `TimelineEntrySchema` | Read-only input. All fields (`evidence_id`, `source_alert_id`, `sequence_order`, `cluster_ids`, `type`, `timestamp`, `data`) must be consumed, not discarded. |
| `PersistedEvidence` | Not consumed by Epic 5 directly — already resolved into `TimelineEntrySchema` by Epic 4. |

---

## Provenance Requirements

These requirements are non-negotiable and derive from ADR-004. Epic 5 extends the provenance chain established in Epics 1–4.

**Full chain:**

```
alerts.id
  └─► evidence.source_alert_id          (DB FK, NOT NULL — Epic 1)
       └─► TimelineEntrySchema.source_alert_id  (in-memory — Epic 4)
            └─► StoryEvidence.evidence_id        (DB FK, NOT NULL — Epic 5)
                 └─► StoryReasoning.supporting_evidence_ids  (ARRAY, NOT NULL — Epic 5)
                      └─► StoryMitreMapping.evidence_ids  (ARRAY, NOT NULL — Epic 6)
```

**Requirements:**

1. Every `StoryEvidence` row written by Epic 5 must reference an `evidence_id` that exists in the `evidence` table. This is guaranteed by Epic 4 if the session is committed before Epic 5 runs.
2. Every `StoryReasoning.supporting_evidence_ids` array must contain only UUIDs that exist in the `evidence` table. The array must not be empty.
3. `source_alert_id` must be traceable from any `StoryReasoning` claim: given a `supporting_evidence_ids` UUID, querying `evidence.source_alert_id` must return the originating `alerts.id`.
4. Epic 5 must not discard `TimelineEntrySchema.source_alert_id`. It must be available for audit queries even if not stored directly in `story_evidence` (which has no `source_alert_id` column).
5. `cluster_ids` from each `TimelineEntrySchema` must be preserved in the narrative generation context so the AI can reason about correlation dimensions. Whether `cluster_ids` are stored in the DB is an open question (OQ-01).

---

## Explainability Requirements

These requirements derive from the `StoryReasoning` model (Epic 1) and the project's stated goal of AI auditability.

1. **Every narrative claim must be backed by evidence.** Each `StoryReasoning` row represents one discrete claim made by the AI (e.g., *"The process executed a suspicious command line"*). The `supporting_evidence_ids` array must contain the `evidence_id` values that justify that claim.
2. **Confidence must be per-claim.** `StoryReasoning.confidence` is a per-row float, not a single story-level value. The AI must produce a confidence score for each individual claim, not just for the story as a whole.
3. **Claims must be non-empty text.** `StoryReasoning.claim` is `NOT NULL` and `Text`. Empty strings are a contract violation.
4. **The overall story confidence** (`AttackStory.confidence`) must be derived from the individual claim confidences, not set arbitrarily. The derivation method (e.g., mean, minimum, weighted) is an open question (OQ-02).
5. **No claim may reference a non-existent evidence ID.** `supporting_evidence_ids` must be validated before insert.
6. **The narrative must be reproducible.** Given the same `InvestigationTimelineSchema`, the narrative engine must produce a deterministic or near-deterministic output. Stochastic AI outputs must be seeded or logged for audit purposes (OQ-03).

---

## Design Proposal

> This section describes the proposed design for Stage 1 review. It is subject to change based on reviewer feedback before Stage 2 begins.

### Core Principle

Epic 5 is a **three-phase pipeline**:

1. **Narrative generation phase:** An `AIClient` (abstracted interface) receives the `InvestigationTimelineSchema` and returns a structured `NarrativeResult` containing: `title`, `narrative`, `severity`, `confidence`, and a list of `ClaimResult` objects (each with `claim`, `confidence`, `supporting_evidence_ids`).
2. **Validation phase:** A `NarrativeValidator` checks that all `supporting_evidence_ids` exist in the timeline, that no claim is empty, and that the severity is a valid enum value.
3. **Persistence phase:** A `StoryPersister` writes the `AttackStory`, `StoryEvidence`, and `StoryReasoning` rows within a single transaction. The caller owns the session lifecycle.

### Module Layout

```
backend/app/engine/investigation/
    narrative/
        __init__.py
        engine.py          # NarrativeEngine — central orchestrator
        client.py          # AIClient — abstract interface + concrete implementation
        validator.py       # NarrativeValidator — validates NarrativeResult before persist
        persister.py       # StoryPersister — writes AttackStory, StoryEvidence, StoryReasoning
backend/app/schemas/
    narrative.py           # NarrativeResult, ClaimResult Pydantic schemas (internal)
backend/app/tests/
    test_narrative.py      # Unit and integration tests
```

### NarrativeEngine (orchestrator)

```python
class NarrativeEngine:
    def generate(
        self,
        timeline: InvestigationTimelineSchema,
        db_session: Session,
    ) -> AttackStory:
        ...
```

- Calls `AIClient.generate(timeline)` → returns `NarrativeResult`.
- Calls `NarrativeValidator.validate(result, timeline)` → raises on violation.
- Calls `StoryPersister.persist(result, timeline, db_session)` → returns persisted `AttackStory` instance.
- Does not commit. The caller owns the transaction.

### AIClient (abstraction boundary)

```python
class BaseAIClient(ABC):
    @abstractmethod
    def generate(self, timeline: InvestigationTimelineSchema) -> NarrativeResult:
        ...
```

- The concrete implementation is an open question (OQ-04): it may call an LLM API, a local model, or a rule-based generator.
- The abstraction ensures the rest of the pipeline is testable with a mock client.
- The client must be stateless and deterministic for a given input (or log its seed/parameters for audit).

### NarrativeValidator

- Validates that every `supporting_evidence_id` in every `ClaimResult` exists in `timeline.entries` (by `evidence_id`).
- Validates that no `claim` is empty.
- Validates that `severity` is a valid `IncidentSeverity` value.
- Validates that `confidence` is in `[0.0, 1.0]`.
- Raises a descriptive `ValueError` on any violation. Does not silently skip.

### StoryPersister

- Creates one `AttackStory` instance with `status = StoryStatus.draft`.
- Creates one `StoryEvidence` row per `TimelineEntrySchema` entry, using `entry.evidence_id` and `entry.sequence_order`. Does **not** write `cluster_ids` to any column.
- Creates one `StoryReasoning` row per `ClaimResult`.
- Adds a defensive uniqueness check on `evidence_id` values before insert to guard against composite PK violations (R-05).
- Calls `session.add()` for all instances, then `session.flush()` to obtain the `AttackStory.id` PK.
- Does not call `session.commit()`. The caller commits.
- Does not write to `story_mitre_mappings`.
- Does not write to `evidence`.

### Session Boundary

**Resolved by OQ-06 (Round 2 review).** Single session, single transaction. See §Design Review Responses — OQ-06 for the full analysis.

**Explicit contract (7 rules):**

1. The caller opens exactly one `Session`.
2. The caller passes the same session to both `TimelineEngine.build()` and `NarrativeEngine.generate()`.
3. Both engines call `session.flush()` internally to obtain PKs. Neither calls `session.commit()`.
4. The caller calls `session.commit()` after both engines return successfully.
5. If either engine raises, the caller calls `session.rollback()`. This rolls back all flushed evidence rows and all flushed story rows atomically.
6. The caller calls `session.close()` in a `finally` block.
7. No module-level session state is permitted. Each pipeline invocation uses a fresh session.

```python
session = Session()
try:
    timeline = timeline_engine.build(clusters, session)    # flush: evidence rows
    story    = narrative_engine.generate(timeline, session) # flush: story + story_evidence + story_reasoning
    session.commit()                                        # single atomic commit
except Exception:
    session.rollback()                                      # rolls back ALL flushed rows
    raise
finally:
    session.close()
```

**FK visibility guarantee:** Within a single PostgreSQL session, rows flushed by `EvidencePersister` are visible to subsequent `INSERT` statements in the same transaction. `StoryEvidence.evidence_id` FKs referencing flushed `evidence.id` values are valid. PostgreSQL enforces FK constraints at statement execution time within the transaction. No `DEFERRABLE` constraints are required.

---

## Data Flow

```
InvestigationTimelineSchema  (in-memory, from TimelineEngine.build())
        │
        ▼
NarrativeEngine.generate(timeline, db_session)
        │
        ├──► AIClient.generate(timeline)
        │           │
        │           └── returns NarrativeResult
        │                   ├── title: str
        │                   ├── narrative: str
        │                   ├── severity: IncidentSeverity
        │                   ├── confidence: float
        │                   └── claims: List[ClaimResult]
        │                           ├── claim: str
        │                           ├── confidence: float
        │                           └── supporting_evidence_ids: List[UUID]
        │
        ├──► NarrativeValidator.validate(result, timeline)
        │           └── raises ValueError on any contract violation
        │
        ├──► StoryPersister.persist(result, timeline, db_session)
        │           ├── INSERT attack_stories (title, narrative, severity, confidence, status=draft)
        │           ├── INSERT story_evidence (story_id, evidence_id, sequence_order) x N
        │           ├── INSERT story_reasoning (story_id, claim, confidence, supporting_evidence_ids) x M
        │           └── session.flush() → AttackStory.id assigned
        │
        ▼
AttackStory instance  (flushed, not committed)
        │
        ▼
caller: session.commit()
        │
        ▼
(Epic 6) MITRE ATT&CK Mapping reads AttackStory.id + StoryEvidence rows
```

---

## Schema Impact Analysis

### New Pydantic Schemas (`backend/app/schemas/narrative.py`)

These are internal schemas used between `AIClient`, `NarrativeValidator`, and `StoryPersister`. They are not part of the public API contract.

```python
class ClaimResult(BaseModel):
    claim: str                              # Non-empty. Maps to StoryReasoning.claim.
    confidence: float                       # 0.0–1.0. Maps to StoryReasoning.confidence.
    supporting_evidence_ids: List[uuid.UUID]  # Non-empty. Maps to StoryReasoning.supporting_evidence_ids.

class NarrativeResult(BaseModel):
    title: str                              # Non-empty. Maps to AttackStory.title.
    narrative: str                          # Non-empty prose. Maps to AttackStory.narrative.
    severity: IncidentSeverity              # Must be valid enum value.
    confidence: float                       # 0.0–1.0. Maps to AttackStory.confidence.
    claims: List[ClaimResult]               # At least one required.
```

### Existing Pydantic Schemas — NOT modified

| Schema | Status |
|--------|--------|
| `InvestigationTimelineSchema` | Read-only input. Not modified. |
| `TimelineEntrySchema` | Read-only input. Not modified. |
| `EvidenceCluster` | Not consumed by Epic 5. Not modified. |

---

## Database Impact Analysis

### New DB tables required: **NO**

All tables required by Epic 5 (`attack_stories`, `story_evidence`, `story_reasoning`) already exist from migration `001_initial`.

### New migration required: **NO**

No new columns, tables, or ENUMs are introduced by this epic. The `cluster_ids` JSONB column proposed in Round 2 has been removed (see OQ-01 Round 3 correction). Epic 5 writes only to existing columns in existing tables.

### Existing model changes required: **NO**

| Model | Change |
|-------|--------|
| `AttackStory` | Not modified. Used as-is. |
| `StoryEvidence` | Not modified. Used as-is. |
| `StoryReasoning` | Not modified. Used as-is. |
| `StoryMitreMapping` | Not modified. Not populated by Epic 5. |
| `Evidence` | Not modified. Not written by Epic 5. |
| `Alert` | Not modified. |
| `Incident` | Not modified. |

### AttackStory schema changes required: **NO**

All required fields (`title`, `narrative`, `severity`, `confidence`, `status`) are already present. Epic 5 populates them without schema changes.

### Explainability schema changes required: **NO**

`StoryReasoning` already has `claim`, `confidence`, and `supporting_evidence_ids`. No new columns are needed.

---

## API Impact Analysis

Epic 5 does not introduce a REST API. That is Epic 9 scope. Epic 5 is a pure engine layer.

The `NarrativeEngine.generate()` method is the public interface of this epic. It is called by:
- Integration tests in `test_narrative.py`.
- Future: an API endpoint (Epic 9) or a background task runner.

No existing API endpoints are affected because no REST API exists yet.

---

## Backward Compatibility Analysis

### Files that will NOT be modified

| File | Reason |
|------|--------|
| `backend/app/models/attack_story.py` | Used as-is. No changes. |
| `backend/app/models/explainability.py` | Used as-is. No changes. |
| `backend/app/models/evidence.py` | Read-only from Epic 5's perspective. |
| `backend/app/models/stubs.py` | Not touched. |
| `backend/app/schemas/timeline.py` | Read-only input contract. Not modified. |
| `backend/app/schemas/correlation.py` | Not consumed by Epic 5. |
| `backend/app/engine/investigation/timeline/` | All Timeline Engine files unchanged. |
| `backend/app/engine/investigation/extractors/` | All extractor files unchanged. |
| `backend/app/engine/investigation/correlator.py` | Unchanged. |
| `backend/app/engine/investigation/correlation/` | All correlator files unchanged. |
| `backend/alembic/versions/001_initial_schema.py` | No migration changes. |
| `backend/app/tests/test_timeline.py` | Unchanged. |
| `backend/app/tests/test_extractor.py` | Unchanged. |
| `backend/app/tests/test_correlation.py` | Unchanged. |
| `backend/app/tests/test_models.py` | Unchanged. |

### Risks to existing tests

- `test_models.py` creates `AttackStory` objects directly. Epic 5 does not change the model, so these tests are unaffected.
- `StoryPersister` inserts into `attack_stories`, `story_evidence`, and `story_reasoning`. These tables are not written to by any existing test via the narrative path, so no conflicts.

---

## Technical Debt Impact

### Resolved by this Epic

| ID | Description | How Resolved |
|----|-------------|-------------|
| TD-06 | `InvestigationTimelineSchema` is ephemeral; no durable anchor | `StoryPersister` creates an `AttackStory` row that anchors the timeline via `StoryEvidence` FKs. The timeline is no longer lost if the process restarts after Epic 5 runs. |

### Introduced by this Epic

| ID | Severity | Description |
|----|----------|-------------|
| TD-07 | LOW | `RuleBasedAIClient` produces lower-quality narratives than an LLM. Accepted for v0.5.0. Future LLM integration requires implementing `BaseAIClient` and resolving OQ-03 (audit logging). |
| TD-08 | LOW | `StoryReasoning.supporting_evidence_ids` is an `ARRAY(UUID)` with no FK enforcement at the DB level. Validation is enforced only by `NarrativeValidator` in application code. |
| TD-09 | LOW | `cluster_ids` from `TimelineEntrySchema` are used in memory by `RuleBasedAIClient` but are not persisted. Epic 6 cannot query correlation dimension context (e.g., `ATTACK_CHAIN`, `Process->Network`) from the DB. Resolution requires a future refactor epic that modifies `TimelineEntrySchema` to carry `correlation_type` and `correlation_key` alongside `cluster_ids`, and adds a typed column to `story_evidence`. Accepted as carried-forward debt for v0.5.0. |

### Not Resolved by this Epic (carried forward)

| ID | Severity | Description |
|----|----------|-------------|
| TD-01 | HIGH | `auth` and `dns` extractors missing. |
| TD-02 | MEDIUM | `evidence_items` untyped in `EvidenceCluster`. |
| TD-04 | LOW | `test_models.py` requires live PostgreSQL without skip guard. |
| TD-05 | LOW | `AttackChainCorrelator` only evaluates 2-stage rules. |

---

## Risks

| ID | Severity | Risk | Mitigation |
|----|----------|------|------------|
| R-01 | ~~HIGH~~ **RESOLVED** | `AIClient` concrete implementation was undefined. | **Resolved by OQ-04:** `RuleBasedAIClient` is the default for v0.5.0. Deterministic, no external dependencies. |
| R-02 | HIGH | `StoryReasoning.supporting_evidence_ids` has no DB-level FK enforcement. A bug in `NarrativeValidator` could allow phantom UUIDs to be stored, breaking the provenance chain. | `NarrativeValidator` must cross-reference every UUID against `timeline.entries`. Add a unit test that explicitly verifies rejection of unknown UUIDs. |
| R-03 | ~~MEDIUM~~ **RESOLVED** | Session boundary ambiguity. | **Resolved by OQ-06:** Single session, single transaction. 7-rule contract documented. Full rollback on any failure. |
| R-04 | MEDIUM | `AttackStory.narrative` is `Text` (unbounded). A runaway generator could produce an extremely large narrative. | Enforce 50,000-character maximum in `NarrativeValidator` (OQ-05 resolved). |
| R-05 | MEDIUM | `StoryEvidence` composite PK `(story_id, evidence_id)`. Duplicate `evidence_id` in timeline causes PK violation. | `TimelineAssembler` de-duplicates by `(source_alert_id, type, timestamp, host_id)` — not by `evidence_id`. Add a defensive uniqueness check in `StoryPersister` before insert. |
| R-06 | ~~LOW~~ **RESOLVED** | `AttackStory.confidence` derivation unspecified. | **Resolved by OQ-04/OQ-02:** Arithmetic mean of `ClaimResult.confidence` values. |
| R-07 | LOW | `cluster_ids` not persisted (TD-09). Epic 6 must derive correlation context from `evidence.type` alone. | Accepted for v0.6.0. `evidence.type` is sufficient for broad technique selection. Richer context requires a future refactor epic. |
| ~~R-08~~ | ~~MEDIUM~~ **REMOVED** | `StoryEvidence.cluster_ids` JSONB validation risk. | **Removed:** `cluster_ids` column not added (OQ-01 Round 3 correction). Risk eliminated. |
| R-09 | LOW | `RuleBasedAIClient` severity derivation is heuristic. An attack chain cluster always maps to `high` severity, but a short `Process->Network` chain may not warrant `high` in all contexts. | Accepted for v0.5.0. Severity override by analyst is supported via `StoryStatus` workflow. Revisit in Epic 10. |

---

## Open Questions

| ID | Question | Must resolve before | Recommendation |
|----|----------|--------------------|-----------------|
| OQ-01 | Should `cluster_ids` from each `TimelineEntrySchema` be stored in the DB? | **RESOLVED** | **Decision: Option A — discard; accept TD-09.** `cluster_ids` are ephemeral UUIDs with no DB representation. Storing them provides no queryable value to Epic 6. Epic 6 uses `evidence.type` for technique selection. See §Design Review Responses — OQ-01 (Round 3 correction). |
| OQ-02 | How should `AttackStory.confidence` be derived? | **RESOLVED** | **Decision:** Arithmetic mean of `ClaimResult.confidence` values. Implemented in `RuleBasedAIClient`. |
| OQ-03 | How is narrative reproducibility guaranteed? | Open — resolve before Stage 2 | `RuleBasedAIClient` is deterministic by design. For future LLM clients: log model name, version, and parameters alongside each `AttackStory`. Mechanism (new column vs. audit table) deferred to the LLM integration epic. |
| OQ-04 | What is the concrete `AIClient` implementation? | **RESOLVED** | **Decision: `RuleBasedAIClient` with multi-evidence claims using `cluster_ids`.** See §Design Review Responses — OQ-04. |
| OQ-05 | What is the maximum narrative length? | **RESOLVED** | **Decision:** 50,000 characters. Enforced in `NarrativeValidator`. |
| OQ-06 | Session ownership: single transaction or two? | **RESOLVED** | **Decision: Option A — single session, single transaction.** 7-rule contract documented. See §Design Review Responses — OQ-06. |
| OQ-07 | Should `AttackStory.incident_id` be populated by Epic 5? | **RESOLVED** | **Decision:** Leave `NULL`. Incident linking is an analyst workflow. |

---

## Alternatives Considered

| Option | Assessment |
|--------|------------|
| **Generate narrative without persisting `AttackStory`** | Rejected. `StoryEvidence.evidence_id` is a non-nullable FK that requires a `story_id`. Without an `AttackStory` row, `StoryEvidence` cannot be written. The provenance chain breaks. |
| **Persist `AttackStory` with `status = confirmed` immediately** | Rejected. The `story_status_enum` includes `draft` as the default for a reason: analyst review is required before confirmation. Epic 5 must not bypass the review workflow. |
| **Merge Epic 5 and Epic 6 (narrative + MITRE mapping in one epic)** | Rejected. MITRE mapping requires a separate design (technique ID lookup, confidence scoring per technique, evidence provenance per technique). Merging would make the epic too large and untestable as a unit. |
| **Use a single `StoryReasoning` row for the entire narrative** | Rejected. `StoryReasoning` is designed for per-claim granularity. A single row would make the explainability layer useless for audit purposes. |
| **Store `cluster_ids` in `StoryReasoning` instead of `story_evidence`** | Deferred. `cluster_ids` are per-evidence-item, not per-claim. Storing them on `story_evidence` is more semantically correct. Resolve in OQ-01. |
| **Validate `supporting_evidence_ids` at the DB level via FK array** | PostgreSQL does not support FK constraints on array elements. Application-level validation in `NarrativeValidator` is the only option. Noted as TD-08. |

---

## Test Plan

All tests in `backend/app/tests/test_narrative.py`. Unit tests must not require a live PostgreSQL instance. Integration tests must be marked `@pytest.mark.integration`.

### Unit Tests (no DB required)

| Test | Description |
|------|-------------|
| `test_narrative_validator_rejects_empty_claim` | `NarrativeValidator` raises `ValueError` if any `ClaimResult.claim` is empty. |
| `test_narrative_validator_rejects_unknown_evidence_id` | `NarrativeValidator` raises `ValueError` if any `supporting_evidence_id` is not in `timeline.entries`. |
| `test_narrative_validator_rejects_invalid_severity` | `NarrativeValidator` raises `ValueError` if `severity` is not a valid `IncidentSeverity` value. |
| `test_narrative_validator_rejects_confidence_out_of_range` | `NarrativeValidator` raises `ValueError` if `confidence` is outside `[0.0, 1.0]`. |
| `test_narrative_validator_rejects_empty_claims_list` | `NarrativeValidator` raises `ValueError` if `claims` is empty. |
| `test_narrative_validator_rejects_empty_supporting_ids` | `NarrativeValidator` raises `ValueError` if any `supporting_evidence_ids` list is empty. |
| `test_narrative_validator_passes_valid_result` | `NarrativeValidator` does not raise for a well-formed `NarrativeResult`. |
| `test_narrative_engine_two_phase_order` | Using mocks: `AIClient.generate()` is called before `NarrativeValidator.validate()`, which is called before `StoryPersister.persist()`. |
| `test_narrative_engine_propagates_client_error` | If `AIClient.generate()` raises, `StoryPersister.persist()` is never called. |
| `test_narrative_engine_propagates_validator_error` | If `NarrativeValidator.validate()` raises, `StoryPersister.persist()` is never called. |
| `test_story_persister_creates_draft_status` | `StoryPersister` always sets `status = StoryStatus.draft`. |
| `test_story_persister_does_not_write_mitre_mappings` | After `StoryPersister.persist()`, no `StoryMitreMapping` rows are created. |
| `test_story_persister_story_evidence_sequence_order` | `StoryEvidence.sequence_order` matches `TimelineEntrySchema.sequence_order` for each entry. |
| `test_story_persister_reasoning_evidence_ids_subset_of_timeline` | Every UUID in every `StoryReasoning.supporting_evidence_ids` is present in `timeline.entries`. |
| `test_rule_based_client_deterministic` | Given the same `InvestigationTimelineSchema`, `RuleBasedAIClient.generate()` returns the same `NarrativeResult`. |

### Integration Tests (PostgreSQL required — `@pytest.mark.integration`)

| Test | Description |
|------|-------------|
| `test_attack_story_persisted_with_correct_fields` | After `StoryPersister.persist()` + commit, `AttackStory` row has correct `title`, `narrative`, `severity`, `confidence`, `status=draft`. |
| `test_story_evidence_rows_match_timeline_entries` | One `StoryEvidence` row per `TimelineEntrySchema` entry; `evidence_id` and `sequence_order` match. |
| `test_story_reasoning_rows_created` | At least one `StoryReasoning` row per `AttackStory`; `supporting_evidence_ids` non-empty. |
| `test_no_mitre_mappings_created` | Zero `StoryMitreMapping` rows after Epic 5 runs. |
| `test_rollback_on_validator_failure` | If `NarrativeValidator` raises after evidence is persisted, rolling back leaves zero `AttackStory`, `StoryEvidence`, and `StoryReasoning` rows. |
| `test_full_rollback_single_transaction` | After both evidence and story rows are flushed, a `FailingStoryPersister` raises before commit. Rolling back removes all four row types (Evidence, AttackStory, StoryEvidence, StoryReasoning) atomically. Verifies ADR-007 single-transaction atomicity. |
| `test_full_pipeline_extractor_to_story` | End-to-end: two alerts → extractor → correlator → timeline engine → narrative engine → persisted `AttackStory` with correct provenance chain. |
| `test_provenance_chain_intact` | For each `StoryReasoning.supporting_evidence_ids` UUID, querying `evidence.source_alert_id` returns a non-null `alerts.id`. |

---

## Completion Checklist

All items must be checked before the implementation MR may be merged and the epic tagged.

### Stage 1: Design
- [x] `docs/epics/epic_05_ai_narrative_engine.md` created and committed to `main`
- [x] Contract audit performed against all upstream models and schemas
- [x] ADR-007 added to `docs/decisions.md`
- [x] `docs/roadmap.md` updated to `DESIGN REVIEW`
- [x] OQ-01 resolved: Option A — discard `cluster_ids`; TD-09 accepted as carried-forward debt
- [x] OQ-02 resolved: arithmetic mean of claim confidences
- [x] OQ-04 resolved: `RuleBasedAIClient` with multi-evidence claims (uses `cluster_ids` in memory only)
- [x] OQ-05 resolved: 50,000-character narrative limit
- [x] OQ-06 resolved: single session, single transaction; 7-rule contract documented
- [x] OQ-07 resolved: `incident_id` left NULL
- [ ] OQ-03 resolved: narrative reproducibility / audit logging for future LLM clients (non-blocking for v0.5.0)
- [x] `## Approval` section completed with written approval, name, date, and MR reference

### Stage 2: Implementation
- [x] `backend/app/engine/investigation/narrative/` directory created
- [x] `NarrativeEngine` implemented in `engine.py`
- [x] `BaseAIClient` abstract class and `RuleBasedAIClient` implemented in `client.py`
- [x] `NarrativeValidator` implemented in `validator.py` (including 50,000-char limit; no `cluster_ids` validation required)
- [x] `StoryPersister` implemented in `persister.py` (including duplicate `evidence_id` guard; no `cluster_ids` write)
- [x] `NarrativeResult` and `ClaimResult` Pydantic schemas created in `backend/app/schemas/narrative.py`
- [x] `source_alert_id` provenance chain preserved end-to-end (ADR-004 compliance verified)
- [x] `StoryPersister` does not write to `story_mitre_mappings`
- [x] `StoryPersister` does not write to `evidence`
- [x] `AttackStory.status` always set to `draft` on creation
- [x] No placeholder code, `TODO` stubs, or commented-out blocks

### Stage 3: Testing
- [x] All unit tests in `test_narrative.py` passing (no live DB required)
- [x] All integration tests marked `@pytest.mark.integration`
- [x] Full unit test suite passing
- [x] `test_narrative_validator_rejects_unknown_evidence_id` passing
- [x] `test_rollback_on_validator_failure` passing (integration)
- [x] `test_full_rollback_single_transaction` passing (integration)
- [x] `test_provenance_chain_intact` passing (integration)
- [x] `test_no_mitre_mappings_created` passing

### Stage 4: Review
- [x] MR opened on branch `epic/5-ai-narrative-engine`
- [x] Independent reviewer approved MR
- [x] Reviewer confirmed epic document is accurate and complete
- [x] Reviewer confirmed `story_mitre_mappings` is not written
- [x] GitLab MR approval recorded

### Stage 5: Documentation
- [x] This epic document updated to reflect final delivered state
- [x] `docs/project_state.md` updated: version `v0.5.0`, Epic 5 added to completed list, TD-06 removed, TD-07/TD-08/TD-09 added
- [x] `docs/decisions.md` updated with Narrative Engine ADR
- [x] `docs/roadmap.md` updated to `COMPLETE` for Epic 5

### Stage 6: Tag
- [ ] Release tag `v0.5.0` created on `main`
- [ ] Tag annotation references: Epic 5, `docs/epics/epic_05_ai_narrative_engine.md`
- [ ] No migration reference required (no new tables or columns)

---

## Approval

| Field | Value |
|-------|-------|
| Approved by | Project lead (aranetra-v2) |
| Date | 2026-06-11 |
| MR / commit reference | Design committed directly to `main` across multiple review rounds. Final approval commit: `docs: approve Epic 5 AI Narrative Engine — Stage 1 design approved`. |
| Notes | Nine approval conditions verified: OQ-01 Option A (no migration, no ORM change); OQ-04 `RuleBasedAIClient` with multi-evidence claims; OQ-06 single session / single transaction with 7-rule contract; empty-timeline behaviour decided (`ValueError`); no migration required; no ORM model changes; provenance chain `alerts.id → evidence → StoryEvidence → StoryReasoning` intact; explainability requirements preserved (per-claim `StoryReasoning`, non-empty `supporting_evidence_ids`); Epic 6 compatibility preserved (`StoryEvidence` rows with `evidence_id` + `sequence_order` available for MITRE mapping). |

**Status: APPROVED**
