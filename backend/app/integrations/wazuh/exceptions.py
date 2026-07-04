"""Domain exceptions for Wazuh Indexer integration."""


class WazuhError(Exception):
    """Base exception for all Wazuh Indexer integration errors."""

    pass


class WazuhConfigurationError(WazuhError):
    """Raised when mandatory credentials or configurations are missing or invalid."""

    pass


class WazuhConnectionError(WazuhError):
    """Raised when connections to the Wazuh Indexer fail."""

    pass


class WazuhAuthenticationError(WazuhError):
    """Raised when login or authorization credentials are rejected."""

    pass


class WazuhTimeoutError(WazuhError):
    """Raised when network requests time out."""

    pass


class WazuhAPIError(WazuhError):
    """Raised when the Indexer API returns a non-2xx response or malformed payload.

    Attributes:
        status_code: The HTTP status code returned by the server.
        response_body: The raw text response from the server.
    """

    def __init__(self, message: str, status_code: int | None = None, response_body: str | None = None) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.response_body = response_body


class WazuhValidationError(WazuhError):
    """Raised when validation of raw Wazuh alert fails."""

    pass


class CheckpointError(WazuhError):
    """Raised when the checkpoint file cannot be read, written, or parsed."""

    pass
