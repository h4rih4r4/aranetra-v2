# Correlation Engine

The Correlation Engine is responsible for grouping flat lists of `Evidence` dictionaries into meaningful `EvidenceCluster` objects. Clusters are the primary input to the Timeline Engine (Epic 4) and, subsequently, to the AI Narrative Engine.

---

## Architecture

```
List[Dict]  (evidence dicts from EvidenceExtractorFactory)
     │
     ▼
CorrelationEngine.run()
     ├── HostCorrelator.correlate()
     ├── UserCorrelator.correlate()
     ├── IOCCorrelator.correlate()
     └── AttackChainCorrelator.correlate()
     │
     ▼
List[EvidenceCluster]
```

- **`CorrelationEngine`** (`correlator.py`): Central runner. Instantiates all correlators and aggregates their output.
- **`BaseCorrelator`** (`correlation/base.py`): Abstract base class. Enforces the `correlate(evidence_list) -> List[EvidenceCluster]` contract.
- **`EvidenceCluster`** (`schemas/correlation.py`): Pydantic model. Fields: `cluster_id` (UUID), `correlation_type` (`CorrelationType` enum), `correlation_key` (string), `evidence_items` (`List[Dict[str, Any]]`).

---

## Correlators

### HostCorrelator

**File:** `correlation/host.py`  
**Strategy:** Groups evidence by `host_id`. Within each host, evidence is sorted chronologically and split into time-windowed clusters. The default window is 10 minutes, configurable via `time_window_minutes` constructor argument.  
**Correlation key:** The `host_id` string.  
**Skips:** Evidence items with no `host_id`.

### UserCorrelator

**File:** `correlation/user.py`  
**Strategy:** Groups all evidence sharing the same `user_id`, regardless of host. Items are sorted chronologically within each user cluster.  
**Correlation key:** The `user_id` string.  
**Skips:** Evidence items with no `user_id`.

### IOCCorrelator

**File:** `correlation/ioc.py`  
**Strategy:** Groups evidence by `ip_address` and separately by `hash`. A single evidence item may appear in both an IP cluster and a hash cluster if it carries both fields.  
**Correlation key:** `IP:<address>` or `HASH:<hash>`.  
**Skips:** Evidence items with neither `ip_address` nor `hash`.

### AttackChainCorrelator

**File:** `correlation/chain.py`  
**Strategy:** Detects ordered sequences of evidence types within a per-host window. Rules are loaded from `chain_rules.json` at startup. For each host, evidence is sorted chronologically and evaluated with a bounded lookahead of 4 events.  
**Correlation key:** The rule `name` from `chain_rules.json` (e.g., `Process->Network`).  
**Current limitation:** Only 2-stage rules are evaluated (TD-05).

---

## Attack Chain Rules

Rules are defined in `backend/app/engine/investigation/correlation/chain_rules.json`.

```json
[
    { "name": "Process->Network",   "stages": ["process",  "network"]  },
    { "name": "File->Process",      "stages": ["file",     "process"]  },
    { "name": "Registry->Process",  "stages": ["registry", "process"]  },
    { "name": "Auth->Process",      "stages": ["auth",     "process"]  }
]
```

Each `stages` value must be a valid `EvidenceType` string (`process`, `network`, `auth`, `file`, `registry`, `dns`). The `AttackChainCorrelator` calls `EvidenceType(stage_string)` to convert each string to the enum member before comparison, so the comparison is type-safe.

**Note:** The `Auth->Process` rule cannot currently fire because no `auth` extractor exists (TD-01).

To add a new rule, append an entry to `chain_rules.json`. No Python changes are required.

---

## EvidenceCluster Schema

```python
# backend/app/schemas/correlation.py
class EvidenceCluster(BaseModel):
    cluster_id: str                      # UUID, auto-generated
    correlation_type: CorrelationType    # HOST | USER | IOC | ATTACK_CHAIN
    correlation_key: str                 # host_id, user_id, IP:..., HASH:..., or chain name
    evidence_items: List[Dict[str, Any]] # raw evidence dicts, source_alert_id preserved
```

---

## Provenance

All correlators pass evidence dicts by reference without modification. `source_alert_id` is present in every item in `evidence_items`. See ADR-004 in `docs/decisions.md` for the formal provenance preservation requirement.

---

## Known Gaps (Technical Debt)

| ID | Description |
|----|-------------|
| TD-01 | `auth` and `dns` evidence types have no extractors; `Auth->Process` chain rule is inert. |
| TD-02 | `evidence_items` has no inner schema; item shape is enforced by convention only. |
| TD-05 | Only 2-stage chain rules are evaluated; 3+ stage rules are silently ignored. |

---

## Tests

Unit tests are in `backend/app/tests/test_correlation.py`. Coverage includes:

- `HostCorrelator` — two-host scenario, time-window grouping.
- `UserCorrelator` — cross-host user grouping.
- `IOCCorrelator` — IP and hash cluster separation.
- `AttackChainCorrelator` — `Process->Network` and `File->Process` detection.
- Rule file loading and custom rule injection via `rules_path` override.
