from typing import Dict, Any, Optional
import ipaddress
import re
from app.models.evidence import EvidenceType
from .base import BaseExtractor

class DnsExtractor(BaseExtractor):
    @property
    def evidence_type(self) -> EvidenceType:
        return EvidenceType.dns

    def _extract_user_id(self, alert: Dict[str, Any]) -> Optional[str]:
        data = alert.get("data", {})
        user = data.get("win", {}).get("eventdata", {}).get("user")
        if user and user != "-":
            return user
        return None

    def _extract_process_name(self, alert: Dict[str, Any]) -> Optional[str]:
        path = self._extract_file_path(alert)
        if path:
            return path.split("\\")[-1].split("/")[-1]
        return None

    def _extract_ip_address(self, alert: Dict[str, Any]) -> Optional[str]:
        data = alert.get("data", {})
        query_results = data.get("win", {}).get("eventdata", {}).get("queryResults")
        if not query_results or query_results == "-":
            return None
            
        # Simple extraction for IPv4-mapped IPv6 like "::ffff:185.10.10.10"
        if "::ffff:" in query_results:
            ipv4_mapped = query_results.split("::ffff:")[-1].split(";")[0]
            try:
                ipaddress.ip_address(ipv4_mapped)
                return ipv4_mapped
            except ValueError:
                pass
                
        # Fallback to standard IPv4 search
        ipv4_pattern = r"\b(?:[0-9]{1,3}\.){3}[0-9]{1,3}\b"
        match = re.search(ipv4_pattern, query_results)
        if match:
            try:
                ip_str = match.group()
                ipaddress.ip_address(ip_str)
                return ip_str
            except ValueError:
                pass
                
        return None

    def _extract_file_path(self, alert: Dict[str, Any]) -> Optional[str]:
        data = alert.get("data", {})
        image = data.get("win", {}).get("eventdata", {}).get("image")
        if image and image != "-":
            return image
        return None

    def _extract_hash(self, alert: Dict[str, Any]) -> Optional[str]:
        return None

    def _extract_data(self, alert: Dict[str, Any]) -> Dict[str, Any]:
        data = alert.get("data", {})
        eventdata = data.get("win", {}).get("eventdata", {})
        
        extracted = {}
        if "queryName" in eventdata:
            extracted["query"] = eventdata["queryName"]
        if "queryStatus" in eventdata:
            extracted["status"] = eventdata["queryStatus"]
        if "processId" in eventdata:
            extracted["process_id"] = eventdata["processId"]
        if "queryResults" in eventdata:
            extracted["query_results"] = eventdata["queryResults"]
            
        return extracted
