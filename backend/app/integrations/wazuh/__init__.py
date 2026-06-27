"""Wazuh Indexer Integration package."""

from app.integrations.wazuh.client import WazuhIndexerClient
from app.integrations.wazuh.exceptions import (
    WazuhError,
    WazuhConfigurationError,
    WazuhConnectionError,
    WazuhAuthenticationError,
    WazuhTimeoutError,
    WazuhAPIError,
    WazuhValidationError,
)
from app.integrations.wazuh.models import HealthStatus, WazuhAlertMinimal
from app.integrations.wazuh.normalizer import WazuhAlertNormalizer

__all__ = [
    "WazuhIndexerClient",
    "WazuhAlertNormalizer",
    "HealthStatus",
    "WazuhAlertMinimal",
    "WazuhError",
    "WazuhConfigurationError",
    "WazuhConnectionError",
    "WazuhAuthenticationError",
    "WazuhTimeoutError",
    "WazuhAPIError",
    "WazuhValidationError",
]
