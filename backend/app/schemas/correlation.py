from pydantic import BaseModel, Field
from typing import List, Any, Dict, Optional
from enum import Enum
import uuid
from datetime import datetime
from app.models.evidence import EvidenceType

class CorrelationType(str, Enum):
    HOST = 'host'
    USER = 'user'
    IOC = 'ioc'
    ATTACK_CHAIN = 'attack_chain'

class EvidenceItem(BaseModel):
    """A single evidence item within a correlation cluster.
    
    Mirrors the Evidence ORM model's column fields without SQLAlchemy.
    Validated at cluster creation time, before persistence.
    """
    model_config = {"extra": "allow"}

    source_alert_id: uuid.UUID
    type: EvidenceType
    timestamp: datetime
    host_id: Optional[str] = None
    user_id: Optional[str] = None
    process_name: Optional[str] = None
    ip_address: Optional[str] = None
    file_path: Optional[str] = None
    hash: Optional[str] = None
    data: Dict[str, Any] = Field(default_factory=dict)

class EvidenceCluster(BaseModel):
    cluster_id: str
    correlation_type: CorrelationType
    correlation_key: str  # e.g., the host_id, user_id, ip_address, or chain rule name
    evidence_items: List[EvidenceItem]

    @classmethod
    def create(cls, correlation_type: CorrelationType, correlation_key: str, items: List[EvidenceItem]) -> "EvidenceCluster":
        return cls(
            cluster_id=str(uuid.uuid4()),
            correlation_type=correlation_type,
            correlation_key=correlation_key,
            evidence_items=items
        )
