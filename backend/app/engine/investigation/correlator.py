from typing import List, Dict, Any
from app.schemas.correlation import EvidenceCluster
from .correlation.host import HostCorrelator
from .correlation.user import UserCorrelator
from .correlation.ioc import IOCCorrelator
from .correlation.chain import AttackChainCorrelator

class CorrelationEngine:
    """
    Central framework for running multiple correlation strategies 
    across a set of raw Evidence dictionaries.
    """
    def __init__(self):
        self.correlators = [
            HostCorrelator(time_window_minutes=10),
            UserCorrelator(),
            IOCCorrelator(),
            AttackChainCorrelator()
        ]

    def run(self, evidence_list: List[Dict[str, Any]]) -> List[EvidenceCluster]:
        """
        Runs all correlators and aggregates the resulting clusters.
        These clusters are ready to be consumed by the Timeline Engine.
        """
        all_clusters = []
        for correlator in self.correlators:
            clusters = correlator.correlate(evidence_list)
            all_clusters.extend(clusters)
            
        return all_clusters
