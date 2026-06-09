from typing import Dict, Any, Optional, List
from .extractors.process import ProcessExtractor
from .extractors.network import NetworkExtractor
from .extractors.file import FileExtractor
from .extractors.registry import RegistryExtractor

class EvidenceExtractorFactory:
    """
    Central dispatcher to route raw Wazuh alerts to the appropriate Evidence extractor.
    """

    def __init__(self):
        # We instantiate the extractors once
        self.process = ProcessExtractor()
        self.network = NetworkExtractor()
        self.file = FileExtractor()
        self.registry = RegistryExtractor()

    def process_alert(self, alert: Dict[str, Any], source_alert_id: str) -> List[Dict[str, Any]]:
        """
        Parses a Wazuh alert and returns a list of evidence dictionaries.
        Returns a list because a single complex alert might theoretically yield multiple evidence types,
        though typically it returns one.
        """
        evidence_list = []
        rule_id = str(alert.get("rule", {}).get("id", ""))
        
        # Simple routing based on known Wazuh / Sysmon rule IDs
        # In a real production system, this could use a more robust mapping config.
        
        # Sysmon 1 (Process creation) or Auditd execve
        if rule_id in ["61603", "92651", "80792"]:
            evidence_list.append(self.process.extract(alert, source_alert_id))
            
        # Sysmon 3 (Network) or Suricata/Zeek connections
        elif rule_id in ["61605", "86601", "86602"]:
            evidence_list.append(self.network.extract(alert, source_alert_id))
            
        # Syscheck (FIM) or Sysmon 11 (File creation)
        elif rule_id.startswith("55") or rule_id == "61613":
            evidence_list.append(self.file.extract(alert, source_alert_id))
            
        # Sysmon 12, 13, 14 (Registry)
        elif rule_id in ["61614", "61615", "61616"]:
            evidence_list.append(self.registry.extract(alert, source_alert_id))
            
        return evidence_list
