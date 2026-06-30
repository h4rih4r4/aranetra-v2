"""Wazuh Ingestion Service connecting the poller to core Aranetra engines."""

from app.integrations.wazuh.service import WazuhIngestionService

__all__ = ["WazuhIngestionService"]

