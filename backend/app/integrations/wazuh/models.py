"""Pydantic data models for the Wazuh Indexer integration."""

from pydantic import BaseModel


class HealthStatus(BaseModel):
    """Rich health diagnostic state of the Wazuh Indexer connection."""

    reachable: bool
    authenticated: bool
    tls_valid: bool
    version: str | None = None
    latency_ms: float
    message: str | None = None


class WazuhAlertMinimal(BaseModel):
    """Represent only the absolute minimal fields parsed from raw alert payloads in Phase A."""

    id: str
    timestamp: str
    rule_id: str
    agent_id: str
    full_log: str
