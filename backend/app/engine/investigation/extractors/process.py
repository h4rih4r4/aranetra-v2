from typing import Dict, Any, Optional
from app.models.evidence import EvidenceType
from .base import BaseExtractor

class ProcessExtractor(BaseExtractor):
    """Extracts process execution evidence (e.g., Sysmon EventID 1, auditd)."""

    @property
    def evidence_type(self) -> EvidenceType:
        return EvidenceType.process

    def _extract_user_id(self, alert: Dict[str, Any]) -> Optional[str]:
        data = alert.get("data", {})
        win = data.get("win", {}).get("eventdata", {})
        # Sysmon user
        user = win.get("user")
        if user:
            return user
        # Auditd user
        audit = data.get("audit", {})
        return audit.get("user", {}).get("name") or audit.get("auid")

    def _extract_process_name(self, alert: Dict[str, Any]) -> Optional[str]:
        data = alert.get("data", {})
        win = data.get("win", {}).get("eventdata", {})
        # Sysmon Image path
        image = win.get("image")
        if image:
            return image.split("\\")[-1] if "\\" in image else image
        
        # Auditd exe
        audit = data.get("audit", {})
        exe = audit.get("exe")
        if exe:
            return exe.split("/")[-1] if "/" in exe else exe
        return None

    def _extract_ip_address(self, alert: Dict[str, Any]) -> Optional[str]:
        return None

    def _extract_file_path(self, alert: Dict[str, Any]) -> Optional[str]:
        data = alert.get("data", {})
        win = data.get("win", {}).get("eventdata", {})
        image = win.get("image")
        if image:
            return image
        audit = data.get("audit", {})
        return audit.get("exe")

    def _extract_hash(self, alert: Dict[str, Any]) -> Optional[str]:
        data = alert.get("data", {})
        win = data.get("win", {}).get("eventdata", {})
        hashes = win.get("hashes", "")
        # hashes usually looks like "MD5=...,SHA256=..."
        for h in hashes.split(","):
            if h.startswith("SHA256="):
                return h.split("=")[1]
        return None

    def _extract_data(self, alert: Dict[str, Any]) -> Dict[str, Any]:
        data = alert.get("data", {})
        win = data.get("win", {}).get("eventdata", {})
        audit = data.get("audit", {})
        
        payload = {}
        if win:
            payload["command_line"] = win.get("commandLine")
            payload["parent_process"] = win.get("parentImage")
            payload["parent_command_line"] = win.get("parentCommandLine")
            payload["process_id"] = win.get("processId")
            payload["parent_process_id"] = win.get("parentProcessId")
            payload["hashes"] = win.get("hashes")
        elif audit:
            payload["command_line"] = audit.get("command")
            payload["process_id"] = audit.get("pid")
            payload["parent_process_id"] = audit.get("ppid")
            
        return {k: v for k, v in payload.items() if v is not None}
