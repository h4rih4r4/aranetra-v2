"""Static MITRE ATT&CK mapping rule registry for Epic 6.

Each Rule associates an EvidenceType (and optional data JSONB field conditions)
with a canonical MITRE ATT&CK technique_id.

ADR-008: Rules are deterministic, immutable at runtime, and code-reviewed.
A future epic may introduce a config-driven loader via a RuleLoader interface.
"""

from __future__ import annotations

from typing import Any, Dict, NamedTuple, Optional

from app.models.evidence import EvidenceType


class Rule(NamedTuple):
    """A single MITRE ATT&CK mapping rule.

    Attributes:
        evidence_type: The EvidenceType to match.
        technique_id: The MITRE ATT&CK technique ID (e.g. 'T1059.001').
        data_conditions: Optional dict of data JSONB field conditions.
            When None, matches any evidence of the given type.
            When set, all conditions must be satisfied (logical AND).
            Supported operators:
              - exact match: {"field": "value"}
              - "$contains": {"field": {"$contains": "substring"}}
              - "$suffix":   {"field": {"$suffix": "suffix"}}
    """

    evidence_type: EvidenceType
    technique_id: str
    data_conditions: Optional[Dict[str, Any]] = None


def _data_matches(entry_data: Dict[str, Any], conditions: Dict[str, Any]) -> bool:
    """Check whether an evidence data dict satisfies all data conditions.

    Returns True if every condition key is present in entry_data and
    satisfies the appropriate operator check.
    """
    for field, expected in conditions.items():
        actual = entry_data.get(field)
        if actual is None:
            return False

        if isinstance(expected, dict):
            # Operator-based condition
            for operator, operand in expected.items():
                if operator == "$contains":
                    if operand not in str(actual):
                        return False
                elif operator == "$suffix":
                    if not str(actual).endswith(operand):
                        return False
                else:
                    # Unknown operator — no match
                    return False
        else:
            # Exact match
            if actual != expected:
                return False

    return True


# ---------------------------------------------------------------------------
# Static rule registry
# ---------------------------------------------------------------------------
# Rules are ordered by specificity: more specific (data-conditioned) rules
# come first so they are evaluated preferentially in iteration. A single
# evidence item may match multiple rules; each match produces a technique hit.
#
# These rules are illustrative for v0.6.0 and will be refined as real-world
# extractor output patterns are validated.

MITRE_RULES: list[Rule] = [
    # Process — command-line indicators
    Rule(
        evidence_type=EvidenceType.process,
        technique_id="T1059.001",
        data_conditions={"command_line": {"$contains": "-EncodedCommand"}},
    ),
    Rule(
        evidence_type=EvidenceType.process,
        technique_id="T1059.001",
        data_conditions={"command_line": {"$contains": "powershell"}},
    ),
    Rule(
        evidence_type=EvidenceType.process,
        technique_id="T1204.002",
        data_conditions={"image_path": {"$suffix": "Downloads"}},
    ),
    Rule(
        evidence_type=EvidenceType.process,
        technique_id="T1569.002",
        data_conditions={"command_line": {"$contains": "wmic"}},
    ),
    # Process — generic (no data conditions)
    Rule(
        evidence_type=EvidenceType.process,
        technique_id="T1059",
        data_conditions=None,
    ),
    # Network
    Rule(
        evidence_type=EvidenceType.network,
        technique_id="T1043",
        data_conditions=None,
    ),
    # File
    Rule(
        evidence_type=EvidenceType.file,
        technique_id="T1070.004",
        data_conditions={"file_path": {"$contains": ".evtx"}},
    ),
    Rule(
        evidence_type=EvidenceType.file,
        technique_id="T1565.001",
        data_conditions={"file_path": {"$contains": "boot.ini"}},
    ),
    Rule(
        evidence_type=EvidenceType.file,
        technique_id="T1070",
        data_conditions=None,
    ),
    # Registry
    Rule(
        evidence_type=EvidenceType.registry,
        technique_id="T1112",
        data_conditions=None,
    ),
    # Auth
    Rule(
        evidence_type=EvidenceType.auth,
        technique_id="T1078",
        data_conditions={"status": "success"},
    ),
    Rule(
        evidence_type=EvidenceType.auth,
        technique_id="T1110",
        data_conditions={"status": "failed"},
    ),
    # DNS
    Rule(
        evidence_type=EvidenceType.dns,
        technique_id="T1071.004",
        data_conditions=None,
    ),
]