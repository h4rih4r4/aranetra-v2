from typing import List, Dict, Any
from collections import defaultdict
from app.schemas.correlation import EvidenceCluster, CorrelationType
from app.models.evidence import EvidenceType
from .base import BaseCorrelator

class AttackChainCorrelator(BaseCorrelator):
    """
    Detects specific evidence sequences indicating an attack chain.
    Sequences to detect:
    - Process -> Network
    - File -> Process
    - Registry -> Process
    - Authentication -> Process
    """
    
    def correlate(self, evidence_list: List[Dict[str, Any]]) -> List[EvidenceCluster]:
        by_host = defaultdict(list)
        for ev in evidence_list:
            if ev.get("host_id"):
                by_host[ev["host_id"]].append(ev)
                
        clusters = []
        for host_id, evs in by_host.items():
            evs_sorted = sorted(evs, key=lambda x: x["timestamp"])
            
            # Simple O(N^2) lookahead window for small clusters
            # In production, this would be a more sophisticated windowed join or graph traversal
            n = len(evs_sorted)
            for i in range(n):
                ev1 = evs_sorted[i]
                for j in range(i+1, min(i+5, n)):  # Look ahead up to 4 events
                    ev2 = evs_sorted[j]
                    
                    chain_detected = False
                    chain_name = ""
                    
                    # 1. Process -> Network (same process ID if available, or just temporal)
                    if ev1["type"] == EvidenceType.process and ev2["type"] == EvidenceType.network:
                        chain_detected = True
                        chain_name = "Process->Network"
                        
                    # 2. File -> Process
                    elif ev1["type"] == EvidenceType.file and ev2["type"] == EvidenceType.process:
                        chain_detected = True
                        chain_name = "File->Process"
                        
                    # 3. Registry -> Process
                    elif ev1["type"] == EvidenceType.registry and ev2["type"] == EvidenceType.process:
                        chain_detected = True
                        chain_name = "Registry->Process"
                        
                    # 4. Authentication -> Process
                    elif ev1["type"] == EvidenceType.auth and ev2["type"] == EvidenceType.process:
                        chain_detected = True
                        chain_name = "Auth->Process"
                        
                    if chain_detected:
                        clusters.append(
                            EvidenceCluster.create(
                                CorrelationType.ATTACK_CHAIN, 
                                chain_name, 
                                [ev1, ev2]
                            )
                        )
                        
        return clusters
