from typing import Dict, Any, Optional
import ipaddress
from app.models.evidence import EvidenceType
from .base import BaseExtractor

class AuthExtractor(BaseExtractor):
    @property
    def evidence_type(self) -> EvidenceType:
        return EvidenceType.auth

    def _extract_user_id(self, alert: Dict[str, Any]) -> Optional[str]:
        data = alert.get("data", {})
        # Windows
        target_user = data.get("win", {}).get("eventdata", {}).get("targetUserName")
        if target_user and target_user != "-":
            return target_user
        # Linux/PAM/SSHD
        dstuser = data.get("dstuser")
        if dstuser and dstuser != "-":
            return dstuser
        return None

    def _extract_process_name(self, alert: Dict[str, Any]) -> Optional[str]:
        # For SSH/PAM
        program_name = alert.get("program_name")
        if program_name and program_name != "-":
            return program_name
        return None

    def _extract_ip_address(self, alert: Dict[str, Any]) -> Optional[str]:
        data = alert.get("data", {})
        # Windows
        ip = data.get("win", {}).get("eventdata", {}).get("ipAddress")
        if not ip or ip == "-":
            # Linux
            ip = data.get("srcip")
        
        if ip and ip != "-":
            try:
                ipaddress.ip_address(ip)
                return ip
            except ValueError:
                pass
        return None

    def _extract_file_path(self, alert: Dict[str, Any]) -> Optional[str]:
        return None

    def _extract_hash(self, alert: Dict[str, Any]) -> Optional[str]:
        return None

    def _extract_data(self, alert: Dict[str, Any]) -> Dict[str, Any]:
        data = alert.get("data", {})
        extracted_data = {}
        
        # Windows specific
        eventdata = data.get("win", {}).get("eventdata", {})
        if "logonType" in eventdata:
            extracted_data["logon_type"] = eventdata["logonType"]
        if "logonProcessName" in eventdata:
            extracted_data["logon_process"] = eventdata["logonProcessName"]
            
        # Try to extract status
        rule_desc = alert.get("rule", {}).get("description", "").lower()
        if "status" in eventdata:
            extracted_data["status"] = eventdata["status"]
        elif "success" in rule_desc:
            extracted_data["status"] = "success"
        elif "fail" in rule_desc or "invalid" in rule_desc:
            extracted_data["status"] = "failed"
            
        # Domain if present
        if "targetDomainName" in eventdata:
            extracted_data["domain"] = eventdata["targetDomainName"]

        return extracted_data

