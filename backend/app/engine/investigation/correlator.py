from typing import Any

from app.schemas.correlation import EvidenceCluster, EvidenceItem

from .correlation.chain import AttackChainCorrelator
from .correlation.host import HostCorrelator
from .correlation.ioc import IOCCorrelator
from .correlation.user import UserCorrelator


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
            AttackChainCorrelator(),
        ]

    def run(self, evidence_list: list[dict[str, Any]]) -> list[EvidenceCluster]:
        """
        Runs all correlators and aggregates the resulting clusters.
        These clusters are ready to be consumed by the Timeline Engine.
        """
        # Phase 2: Convert dictionaries into EvidenceItem objects once at the gateway
        typed_evidence = [EvidenceItem(**ev) for ev in evidence_list]

        all_clusters = []
        for correlator in self.correlators:
            clusters = correlator.correlate(typed_evidence)
            all_clusters.extend(clusters)

        return all_clusters
