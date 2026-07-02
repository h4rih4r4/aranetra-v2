from abc import ABC, abstractmethod
from typing import Dict, Any, Optional
from datetime import datetime, timezone
import dateutil.parser
from app.models.evidence import EvidenceType

class BaseExtractor(ABC):
    """Base class for all evidence extractors."""

    @property
    @abstractmethod
    def evidence_type(self) -> EvidenceType:
        """Return the type of evidence this extractor produces."""
        pass

    def extract(self, alert: Dict[str, Any], source_alert_id: str) -> Dict[str, Any]:
        """
        Parses a raw Wazuh alert JSON and returns a dictionary 
        that matches the kwargs expected by the Evidence model.
        """
        evidence_dict = {
            "source_alert_id": source_alert_id,
            "type": self.evidence_type,
            "timestamp": self._extract_timestamp(alert),
            "host_id": self._extract_host_id(alert),
            "user_id": self._extract_user_id(alert),
            "process_name": self._extract_process_name(alert),
            "ip_address": self._extract_ip_address(alert),
            "file_path": self._extract_file_path(alert),
            "hash": self._extract_hash(alert),
            "data": self._extract_data(alert)
        }
        return evidence_dict

    def _extract_timestamp(self, alert: Dict[str, Any]) -> datetime:
        """Extracts and parses the timestamp."""
        ts_str = alert.get("timestamp")
        if not ts_str:
            return datetime.now(timezone.utc)
        try:
            return dateutil.parser.isoparse(ts_str)
        except ValueError:
            return datetime.now(timezone.utc)

    def _extract_host_id(self, alert: Dict[str, Any]) -> Optional[str]:
        return alert.get("agent", {}).get("id") or alert.get("agent", {}).get("name")

    @abstractmethod
    def _extract_user_id(self, alert: Dict[str, Any]) -> Optional[str]:
        pass

    @abstractmethod
    def _extract_process_name(self, alert: Dict[str, Any]) -> Optional[str]:
        pass

    @abstractmethod
    def _extract_ip_address(self, alert: Dict[str, Any]) -> Optional[str]:
        pass

    @abstractmethod
    def _extract_file_path(self, alert: Dict[str, Any]) -> Optional[str]:
        pass

    @abstractmethod
    def _extract_hash(self, alert: Dict[str, Any]) -> Optional[str]:
        pass

    @abstractmethod
    def _extract_data(self, alert: Dict[str, Any]) -> Dict[str, Any]:
        """Returns the payload to be stored in the JSONB field."""
        pass
