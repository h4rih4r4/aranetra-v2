from typing import List, Dict, Any
from collections import defaultdict
from app.schemas.correlation import EvidenceCluster, CorrelationType
from .base import BaseCorrelator

class IOCCorrelator(BaseCorrelator):
    """
    Groups evidence by IOCs: ip_address and hash.
    """
    
    def correlate(self, evidence_list: List[Dict[str, Any]]) -> List[EvidenceCluster]:
        by_ip = defaultdict(list)
        by_hash = defaultdict(list)
        
        for ev in evidence_list:
            ip = ev.get("ip_address")
            if ip:
                by_ip[ip].append(ev)
                
            h = ev.get("hash")
            if h:
                by_hash[h].append(ev)
                
        clusters = []
        for ip, evs in by_ip.items():
            evs_sorted = sorted(evs, key=lambda x: x["timestamp"])
            clusters.append(
                EvidenceCluster.create(CorrelationType.IOC, f"IP:{ip}", evs_sorted)
            )
            
        for h, evs in by_hash.items():
            evs_sorted = sorted(evs, key=lambda x: x["timestamp"])
            clusters.append(
                EvidenceCluster.create(CorrelationType.IOC, f"HASH:{h}", evs_sorted)
            )
            
        return clusters
