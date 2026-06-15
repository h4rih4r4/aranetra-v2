from typing import List, Dict, Any
from collections import defaultdict
from app.schemas.correlation import EvidenceCluster, CorrelationType, EvidenceItem
from .base import BaseCorrelator

class UserCorrelator(BaseCorrelator):
    """
    Groups evidence by user_id across hosts.
    """
    
    def correlate(self, evidence_list: List[EvidenceItem]) -> List[EvidenceCluster]:
        by_user = defaultdict(list)
        for ev in evidence_list:
            user_id = ev.user_id
            if user_id:
                by_user[user_id].append(ev)
                
        clusters = []
        for user_id, evs in by_user.items():
            evs_sorted = sorted(evs, key=lambda x: x.timestamp)
            clusters.append(
                EvidenceCluster.create(CorrelationType.USER, user_id, evs_sorted)
            )
            
        return clusters
