from abc import ABC, abstractmethod
from typing import List, Dict, Any
from app.schemas.correlation import EvidenceCluster

class BaseCorrelator(ABC):
    """Base class for all correlation engines."""

    @abstractmethod
    def correlate(self, evidence_list: List[Dict[str, Any]]) -> List[EvidenceCluster]:
        """
        Takes a flat list of evidence dictionaries and groups them into 
        meaningful EvidenceClusters based on the specific correlation logic.
        """
        pass
