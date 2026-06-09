from typing import List, Dict, Any
from datetime import timedelta
from collections import defaultdict
from app.schemas.correlation import EvidenceCluster, CorrelationType
from .base import BaseCorrelator

class HostCorrelator(BaseCorrelator):
    """
    Groups evidence by host_id and time window.
    Default time window is 10 minutes.
    """
    
    def __init__(self, time_window_minutes: int = 10):
        self.time_window = timedelta(minutes=time_window_minutes)

    def correlate(self, evidence_list: List[Dict[str, Any]]) -> List[EvidenceCluster]:
        # Group by host first
        by_host = defaultdict(list)
        for ev in evidence_list:
            host_id = ev.get("host_id")
            if host_id:
                by_host[host_id].append(ev)
                
        clusters = []
        for host_id, evs in by_host.items():
            # Sort chronologically
            evs_sorted = sorted(evs, key=lambda x: x["timestamp"])
            
            current_cluster = []
            for ev in evs_sorted:
                if not current_cluster:
                    current_cluster.append(ev)
                    continue
                
                # Check time window from the first item in current cluster
                if ev["timestamp"] - current_cluster[0]["timestamp"] <= self.time_window:
                    current_cluster.append(ev)
                else:
                    # Emit current cluster
                    clusters.append(
                        EvidenceCluster.create(CorrelationType.HOST, host_id, current_cluster)
                    )
                    current_cluster = [ev]
            
            if current_cluster:
                clusters.append(
                    EvidenceCluster.create(CorrelationType.HOST, host_id, current_cluster)
                )
                
        return clusters
