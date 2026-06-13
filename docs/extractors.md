# Evidence Extractors

The Evidence Extractor framework is responsible for parsing raw, highly variable Wazuh alert JSON payloads into normalized, statically typed `Evidence` objects that can be used down-stream by the correlation, timeline, and AI engines.

## Architecture

* **`EvidenceExtractorFactory`**: The central dispatcher. Uses simple rule ID routing to send raw alerts to specific extractors. Returns a list of standardized `dict` objects ready for DB insertion.
* **`BaseExtractor`**: Abstract class enforcing the extraction of core standard fields (`host_id`, `user_id`, `process_name`, `ip_address`, `file_path`, `hash`, `timestamp`).
* **Specific Extractors**: `ProcessExtractor`, `NetworkExtractor`, `FileExtractor`, `RegistryExtractor`.

## Supported Alert Mappings

| Evidence Type | Supported Wazuh / Sysmon Rule IDs | Extractor Module | Key Extracted Fields (JSONB) |
|---|---|---|---|
| **Process** (`process`) | `61603` (Sysmon 1 - Process Creation) <br> `92651`, `80792` (Auditd Execve) | `extractors/process.py` | `command_line`, `parent_process`, `process_id`, `hashes` |
| **Network** (`network`) | `61605` (Sysmon 3 - Network Connection) <br> `86601`, `86602` (Suricata/Zeek) | `extractors/network.py` | `source_ip`, `destination_ip`, `source_port`, `destination_port`, `protocol` |
| **File** (`file`) | `55*` (FIM Syscheck) <br> `61613` (Sysmon 11 - File Creation) | `extractors/file.py` | `action` (created/modified/deleted), `sha256_before`, `uid_after` |
| **Registry** (`registry`) | `61614` (Sysmon 12 - Reg Object Added/Deleted) <br> `61615` (Sysmon 13 - Reg Value Set) <br> `61616` (Sysmon 14 - Reg Key/Value Renamed) | `extractors/registry.py` | `event_type`, `target_object`, `details`, `new_name` |

### Unmapped Data Handling
Alerts that do not match the explicitly supported rule IDs will be ignored by the `EvidenceExtractorFactory` (returns an empty list). Any fields that exist in the raw alert but are not strictly captured by the custom logic remain in the `alerts.raw_data` legacy DB table, but will not be promoted to the `evidence` workflow table.
