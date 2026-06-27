"""Pydantic data models for the Wazuh Indexer integration."""

from typing import Optional
from pydantic import BaseModel


class HealthStatus(BaseModel):
    """Rich health diagnostic state of the Wazuh Indexer connection."""
    reachable: bool
    authenticated: bool
    tls_valid: bool
    version: Optional[str] = None
    latency_ms: float
    message: Optional[str] = None


class WazuhAlertMinimal(BaseModel):
    """Represent only the absolute minimal fields parsed from raw alert payloads in Phase A."""
    id: str
    timestamp: str
    rule_id: str
    agent_id: str
    full_log: str
