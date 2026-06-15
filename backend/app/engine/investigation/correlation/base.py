from abc import ABC, abstractmethod
from typing import List, Dict, Any
from app.schemas.correlation import EvidenceCluster, EvidenceItem

class BaseCorrelator(ABC):
    """Base class for all correlation engines."""

    @abstractmethod
    def correlate(self, evidence_list: List[EvidenceItem]) -> List[EvidenceCluster]:
        """
        Takes a flat list of evidence items and groups them into 
        meaningful EvidenceClusters based on the specific correlation logic.
        """
        pass
