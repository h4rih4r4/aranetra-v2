"""Wazuh Indexer Integration package."""

from app.integrations.wazuh.client import WazuhIndexerClient
from app.integrations.wazuh.exceptions import (
    WazuhError,
    WazuhConfigurationError,
    WazuhConnectionError,
    WazuhAuthenticationError,
    WazuhTimeoutError,
    WazuhAPIError,
)
from app.integrations.wazuh.models import HealthStatus, WazuhAlertMinimal

__all__ = [
    "WazuhIndexerClient",
    "HealthStatus",
    "WazuhAlertMinimal",
    "WazuhError",
    "WazuhConfigurationError",
    "WazuhConnectionError",
    "WazuhAuthenticationError",
    "WazuhTimeoutError",
    "WazuhAPIError",
]
