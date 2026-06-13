from typing import Dict, Any, Optional
from app.models.evidence import EvidenceType
from .base import BaseExtractor

class NetworkExtractor(BaseExtractor):
    """Extracts network connection evidence (e.g., Sysmon EventID 3)."""

    @property
    def evidence_type(self) -> EvidenceType:
        return EvidenceType.network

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
        data = alert.get("data", {})
        win = data.get("win", {}).get("eventdata", {})
        # Prioritize Destination IP since usually we want to know what it connected TO
        return win.get("destinationIp") or win.get("sourceIp") or alert.get("srcip") or alert.get("dstip")

    def _extract_file_path(self, alert: Dict[str, Any]) -> Optional[str]:
        return None

    def _extract_hash(self, alert: Dict[str, Any]) -> Optional[str]:
        return None

    def _extract_data(self, alert: Dict[str, Any]) -> Dict[str, Any]:
        data = alert.get("data", {})
        win = data.get("win", {}).get("eventdata", {})
        
        payload = {}
        if win:
            payload["source_ip"] = win.get("sourceIp")
            payload["destination_ip"] = win.get("destinationIp")
            payload["source_port"] = win.get("sourcePort")
            payload["destination_port"] = win.get("destinationPort")
            payload["protocol"] = win.get("protocol")
            payload["process_id"] = win.get("processId")
            payload["image"] = win.get("image")
        
        # Fallback for generic syslog / iptables / suricata
        if not win:
            payload["source_ip"] = alert.get("srcip")
            payload["destination_ip"] = alert.get("dstip")
            payload["source_port"] = alert.get("srcport")
            payload["destination_port"] = alert.get("dstport")
            payload["protocol"] = alert.get("protocol")
            
        return {k: v for k, v in payload.items() if v is not None}
