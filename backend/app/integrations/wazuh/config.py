"""Convenience wrapper for central settings.

Avoids duplicate Settings definitions and enforces app.config.settings
as the single source of truth.
"""

from app.config import settings


class WazuhSettingsWrapper:
    """Read-only accessor delegating to centralized settings."""

    @property
    def indexer_url(self) -> str:
        return settings.WAZUH_INDEXER_URL

    @property
    def username(self) -> str | None:
        return settings.WAZUH_USERNAME

    @property
    def password(self) -> str | None:
        return settings.WAZUH_PASSWORD

    @property
    def verify_tls(self) -> bool:
        return settings.WAZUH_VERIFY_TLS

    @property
    def request_timeout(self) -> float:
        return settings.WAZUH_REQUEST_TIMEOUT

    @property
    def page_size(self) -> int:
        return settings.WAZUH_PAGE_SIZE

    @property
    def enabled(self) -> bool:
        return settings.WAZUH_ENABLED

    @property
    def poll_interval(self) -> float:
        return settings.WAZUH_POLL_INTERVAL

    @property
    def checkpoint_file(self) -> str:
        return settings.WAZUH_CHECKPOINT_FILE


wazuh_settings = WazuhSettingsWrapper()
