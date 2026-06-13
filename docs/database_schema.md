# Investigation Engine Database Architecture

The Phase 2.5 database layer focuses on transitioning the core workflow from an alert-centric model to an evidence-centric model.

## Core Tables

### 1. Evidence (`evidence`)
Stores the decomposed, typed artifacts extracted from raw Wazuh alerts.
* **Fields**: `id`, `source_alert_id`, `type`, `timestamp`, `host_id`, `user_id`, `process_name`, `ip_address`, `file_path`, `hash`, `data` (JSONB).

### 2. Attack Stories (`attack_stories`)
The core analyst-facing object representing an AI-investigated incident.
* **Fields**: `id`, `title`, `narrative`, `severity`, `confidence`, `status`, `incident_id`.
* **Statuses**: `draft`, `reviewing`, `confirmed`, `rejected`, `escalated`, `open`, `investigating`, `contained`, `resolved`.

### 3. Story Evidence (`story_evidence`)
Many-to-many join table mapping `evidence` to an `attack_story` with a `sequence_order` to represent the chronological timeline.

### 4. Story MITRE Mappings (`story_mitre_mappings`)
Stores the validated MITRE ATT&CK techniques associated with an Attack Story.
* **Fields**: `id`, `story_id`, `technique_id`, `confidence`, `evidence_ids` (array of provenance UUIDs).

### 5. Story Reasoning (`story_reasoning`)
The Explainability Layer. Stores claims made by the AI Investigator.
* **Fields**: `id`, `story_id`, `claim`, `confidence`, `supporting_evidence_ids` (array of provenance UUIDs).

## Legacy Stubs
To maintain referential integrity without importing the entire legacy stack, `alerts` and `incidents` are represented as stub models.
