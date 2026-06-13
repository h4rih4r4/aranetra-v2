from pydantic import BaseModel
from typing import List, Any, Dict
from enum import Enum
import uuid

class CorrelationType(str, Enum):
    HOST = 'host'
    USER = 'user'
    IOC = 'ioc'
    ATTACK_CHAIN = 'attack_chain'

class EvidenceCluster(BaseModel):
    cluster_id: str
    correlation_type: CorrelationType
    correlation_key: str  # e.g., the host_id, user_id, ip_address, or chain rule name
    evidence_items: List[Dict[str, Any]]

    @classmethod
    def create(cls, correlation_type: CorrelationType, correlation_key: str, items: List[Dict[str, Any]]) -> "EvidenceCluster":
        return cls(
            cluster_id=str(uuid.uuid4()),
            correlation_type=correlation_type,
            correlation_key=correlation_key,
            evidence_items=items
        )
