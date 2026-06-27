"""Normalizer to map raw Wazuh alerts into EvidenceItem schemas."""

import logging
import uuid
from datetime import datetime
from typing import Any, Dict, List, Optional
import dateutil.parser

from app.engine.investigation.extractor import EvidenceExtractorFactory
from app.integrations.wazuh.exceptions import WazuhValidationError
from app.models.evidence import EvidenceType
from app.schemas.correlation import EvidenceItem

logger = logging.getLogger(__name__)


class WazuhAlertNormalizer:
    """Normalizes raw Wazuh alerts into type-safe EvidenceItem schemas."""

    def __init__(self) -> None:
        self.extractor_factory = EvidenceExtractorFactory()

    def _parse_or_generate_uuid(self, alert_id: Any) -> uuid.UUID:
        """Parses the alert ID into a UUID. If not a valid UUID format, generates a deterministic UUID.

        Args:
            alert_id: The raw alert ID string or object.

        Returns:
            A uuid.UUID representation of the ID.
        """
        id_str = str(alert_id).strip()
        try:
            return uuid.UUID(id_str)
        except ValueError:
            # Generate deterministic UUID (namespace UUID) to preserve provenance mapping
            return uuid.uuid5(uuid.NAMESPACE_DNS, id_str)

    def normalize(self, alert: Dict[str, Any]) -> List[EvidenceItem]:
        """Validates a raw Wazuh alert dictionary and maps it to a list of EvidenceItem objects.

        Args:
            alert: The raw Wazuh alert dictionary.

        Returns:
            A list of normalized EvidenceItem objects.

        Raises:
            WazuhValidationError: If the raw alert is malformed or missing required fields.
        """
        # 1. Type validation
        if not isinstance(alert, dict):
            raise WazuhValidationError("Alert must be a dictionary.")

        # 2. Validate alert ID (provenance requirement)
        alert_id = alert.get("id") or alert.get("_id")
        if not alert_id:
            raise WazuhValidationError("Alert is missing a unique identifier ('id' or '_id').")

        # 3. Validate rule structure and ID
        rule = alert.get("rule")
        if not isinstance(rule, dict) or not rule.get("id"):
            raise WazuhValidationError("Alert is missing a rule identifier ('rule.id').")

        # 4. Validate timestamp presence and format
        timestamp_str = alert.get("timestamp")
        if not timestamp_str:
            raise WazuhValidationError("Alert is missing a timestamp.")

        try:
            # ISO 8601 parsing validation
            timestamp = dateutil.parser.isoparse(str(timestamp_str))
        except (ValueError, TypeError) as exc:
            raise WazuhValidationError(f"Alert has a malformed timestamp: {timestamp_str}") from exc

        # Parse alert ID into a valid UUID
        source_alert_id = self._parse_or_generate_uuid(alert_id)

        # Route through the existing extractor factory
        try:
            evidence_dicts = self.extractor_factory.process_alert(alert, str(source_alert_id))
        except Exception as exc:
            raise WazuhValidationError(f"Underlying evidence extractor failed: {exc}") from exc

        evidence_items: List[EvidenceItem] = []
        for ev_dict in evidence_dicts:
            try:
                # Merge original extracted data with target identifiers to ensure nothing is lost
                evidence_data = dict(ev_dict.get("data", {}))
                
                # Rule-specific and provenance preservation metadata
                evidence_data["rule_id"] = str(rule.get("id"))
                evidence_data["raw_alert_id"] = str(alert_id)
                evidence_data["raw_payload"] = alert

                # Construct and validate type-safe EvidenceItem
                item = EvidenceItem(
                    source_alert_id=source_alert_id,
                    type=ev_dict["type"],
                    timestamp=ev_dict["timestamp"],
                    host_id=ev_dict.get("host_id"),
                    user_id=ev_dict.get("user_id"),
                    process_name=ev_dict.get("process_name"),
                    ip_address=ev_dict.get("ip_address"),
                    file_path=ev_dict.get("file_path"),
                    hash=ev_dict.get("hash"),
                    data=evidence_data,
                )
                evidence_items.append(item)
            except Exception as exc:
                raise WazuhValidationError(f"Failed to validate normalized EvidenceItem: {exc}") from exc

        return evidence_items
