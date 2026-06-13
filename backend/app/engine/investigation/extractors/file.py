from typing import Dict, Any, Optional
from app.models.evidence import EvidenceType
from .base import BaseExtractor

class FileExtractor(BaseExtractor):
    """Extracts file integrity and creation evidence (e.g., FIM, Sysmon EventID 11)."""

    @property
    def evidence_type(self) -> EvidenceType:
        return EvidenceType.file

    def _extract_user_id(self, alert: Dict[str, Any]) -> Optional[str]:
        # FIM syscheck
        syscheck = alert.get("syscheck", {})
        if "uname_after" in syscheck:
            return syscheck.get("uname_after")
            
        # Sysmon 11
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
        syscheck = alert.get("syscheck", {})
        if "path" in syscheck:
            return syscheck.get("path")
            
        data = alert.get("data", {})
        win = data.get("win", {}).get("eventdata", {})
        return win.get("targetFilename")

    def _extract_hash(self, alert: Dict[str, Any]) -> Optional[str]:
        syscheck = alert.get("syscheck", {})
        if "sha256_after" in syscheck:
            return syscheck.get("sha256_after")
        if "md5_after" in syscheck:
            return syscheck.get("md5_after")
            
        return None

    def _extract_data(self, alert: Dict[str, Any]) -> Dict[str, Any]:
        payload = {}
        
        # FIM Syscheck
        syscheck = alert.get("syscheck")
        if syscheck:
            payload["action"] = syscheck.get("event")
            payload["path"] = syscheck.get("path")
            payload["sha256_before"] = syscheck.get("sha256_before")
            payload["sha256_after"] = syscheck.get("sha256_after")
            payload["uid_after"] = syscheck.get("uid_after")
            payload["gid_after"] = syscheck.get("gid_after")
            
        # Sysmon 11
        data = alert.get("data", {})
        win = data.get("win", {}).get("eventdata", {})
        if win:
            payload["action"] = "created"
            payload["image"] = win.get("image")
            payload["process_id"] = win.get("processId")
            payload["creation_utc_time"] = win.get("creationUtcTime")
            
        return {k: v for k, v in payload.items() if v is not None}
