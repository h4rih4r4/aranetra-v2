from typing import Dict, Any, Optional
from app.models.evidence import EvidenceType
from .base import BaseExtractor

class RegistryExtractor(BaseExtractor):
    """Extracts registry evidence (e.g., Sysmon EventIDs 12, 13, 14)."""

    @property
    def evidence_type(self) -> EvidenceType:
        return EvidenceType.registry

    def _extract_user_id(self, alert: Dict[str, Any]) -> Optional[str]:
        data = alert.get("data", {})
        win = data.get("win", {}).get("eventdata", {})
        return win.get("user")

    def _extract_process_name(self, alert: Dict[str, Any]) -> Optional[str]:
        data = alert.get("data", {})
        win = data.get("win", {}).get("eventdata", {})
        image = win.get("image")
        if image:
            return image.split("\\")[-1] if "\\" in image else image
        return None

    def _extract_ip_address(self, alert: Dict[str, Any]) -> Optional[str]:
        return None

    def _extract_file_path(self, alert: Dict[str, Any]) -> Optional[str]:
        # Using file_path to store the TargetObject (the registry key)
        data = alert.get("data", {})
        win = data.get("win", {}).get("eventdata", {})
        return win.get("targetObject")

    def _extract_hash(self, alert: Dict[str, Any]) -> Optional[str]:
        return None

    def _extract_data(self, alert: Dict[str, Any]) -> Dict[str, Any]:
        data = alert.get("data", {})
        win = data.get("win", {}).get("eventdata", {})
        
        payload = {}
        if win:
            payload["event_type"] = win.get("eventType")
            payload["target_object"] = win.get("targetObject")
            payload["details"] = win.get("details")  # For Event 13 this is the new value
            payload["new_name"] = win.get("newName") # For Event 14
            payload["process_id"] = win.get("processId")
            payload["image"] = win.get("image")
            
        return {k: v for k, v in payload.items() if v is not None}
