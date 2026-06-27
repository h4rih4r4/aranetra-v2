"""Synchronous client to communicate with the Wazuh Indexer (OpenSearch)."""

import logging
import time
from typing import Any, Dict, List, Optional
import httpx

from app.integrations.wazuh.config import wazuh_settings
from app.integrations.wazuh.exceptions import (
    WazuhAPIError,
    WazuhAuthenticationError,
    WazuhConfigurationError,
    WazuhConnectionError,
    WazuhTimeoutError,
)
from app.integrations.wazuh.models import HealthStatus, WazuhAlertMinimal

logger = logging.getLogger(__name__)


class _RetryPolicy:
    """Internal helper to manage exponential backoff and retry rules."""

    def __init__(self, max_attempts: int = 3, initial_delay: float = 1.0, factor: float = 2.0) -> None:
        self.max_attempts = max_attempts
        self.initial_delay = initial_delay
        self.factor = factor

    def execute(self, request_fn: Any, *args: Any, **kwargs: Any) -> httpx.Response:
        """Executes a request function with exponential backoff retries."""
        attempt = 1
        delay = self.initial_delay

        while True:
            try:
                start_time = time.perf_counter()
                response = request_fn(*args, **kwargs)
                duration = time.perf_counter() - start_time

                # Log successful requests
                logger.info(
                    "Wazuh Indexer request succeeded: endpoint=%s status_code=%d duration_ms=%.2f attempt=%d",
                    response.request.url.path,
                    response.status_code,
                    duration * 1000,
                    attempt,
                )

                # Throw error on bad status to map it via exception handling
                response.raise_for_status()
                return response

            except httpx.HTTPStatusError as exc:
                # Map credentials rejection immediately (do not retry 401/403)
                if exc.response.status_code in (401, 403):
                    raise WazuhAuthenticationError(
                        f"Authentication rejected: {exc.response.text}"
                    ) from exc

                # Retry on transient server errors (5xx)
                if exc.response.status_code >= 500:
                    if attempt >= self.max_attempts:
                        raise WazuhAPIError(
                            f"HTTP {exc.response.status_code}: {exc.response.text}",
                            status_code=exc.response.status_code,
                            response_body=exc.response.text,
                        ) from exc
                else:
                    # Client errors (4xx other than 401/403) should fail fast without retries
                    raise WazuhAPIError(
                        f"HTTP {exc.response.status_code}: {exc.response.text}",
                        status_code=exc.response.status_code,
                        response_body=exc.response.text,
                    ) from exc

            except httpx.TimeoutException as exc:
                if attempt >= self.max_attempts:
                    raise WazuhTimeoutError("Wazuh Indexer request timed out.") from exc

            except httpx.RequestError as exc:
                if attempt >= self.max_attempts:
                    raise WazuhConnectionError("Failed to connect to Wazuh Indexer.") from exc

            # Back off before retrying
            logger.warning(
                "Wazuh Indexer request failed, retrying in %.2fs: attempt=%d/%d",
                delay,
                attempt,
                self.max_attempts,
            )
            time.sleep(delay)
            attempt += 1
            delay *= self.factor


class WazuhIndexerClient:
    """Client for querying the Wazuh Indexer (OpenSearch)."""

    def __init__(self, transport: Optional[httpx.Client] = None) -> None:
        # Fail fast at instantiation time if settings are unconfigured
        if not wazuh_settings.username or not wazuh_settings.password:
            raise WazuhConfigurationError(
                "Wazuh integration is not configured. "
                "Ensure WAZUH_USERNAME and WAZUH_PASSWORD are set."
            )

        self.base_url = wazuh_settings.indexer_url.rstrip("/")
        self.verify = wazuh_settings.verify_tls
        self.timeout = wazuh_settings.request_timeout

        # Initialize transport (can be overridden/mocked in tests)
        self._client = transport or httpx.Client(
            verify=self.verify,
            timeout=self.timeout,
            auth=(wazuh_settings.username, wazuh_settings.password),
        )
        self._retry_policy = _RetryPolicy()

    def _request(self, method: str, path: str, **kwargs: Any) -> httpx.Response:
        """Helper to route request through retry policy."""
        url = f"{self.base_url}/{path.lstrip('/')}"
        return self._retry_policy.execute(self._client.request, method, url, **kwargs)

    def get_version(self) -> str:
        """Retrieve the software version signature of the indexer cluster."""
        response = self._request("GET", "/")
        try:
            data = response.json()
            return data["version"]["number"]
        except (ValueError, KeyError) as exc:
            raise WazuhAPIError("Malformed root version response from Indexer.") from exc

    def health_check(self) -> HealthStatus:
        """Run diagnostic checks against the Indexer node."""
        reachable = False
        authenticated = False
        tls_valid = True
        version: Optional[str] = None
        message: Optional[str] = None

        start_time = time.perf_counter()
        try:
            version = self.get_version()
            reachable = True
            authenticated = True
        except WazuhAuthenticationError as exc:
            reachable = True
            message = str(exc)
        except WazuhConnectionError as exc:
            # Check if it was a TLS verification failure
            message = str(exc)
            # Inspect causal chain for TLS errors
            cause = exc.__cause__
            cause_chain_str = str(cause) + " " + str(getattr(cause, "__cause__", ""))
            if cause and any(term in cause_chain_str.lower() for term in ("ssl", "cert", "verify", "tls")):
                tls_valid = False
        except WazuhError as exc:
            message = str(exc)

        latency = (time.perf_counter() - start_time) * 1000

        return HealthStatus(
            reachable=reachable,
            authenticated=authenticated,
            tls_valid=tls_valid,
            version=version,
            latency_ms=latency,
            message=message,
        )

    def get_alert_indices(self, pattern: str = "wazuh-alerts-*") -> List[str]:
        """Discover available Wazuh alert indices.

        Args:
            pattern: The index naming pattern to search for.

        Returns:
            A sorted list of index names.
        """
        response = self._request("GET", f"/_cat/indices/{pattern}?format=json")
        try:
            data = response.json()
            # _cat/indices returns a list of dicts, each with an 'index' key
            indices = [item["index"] for item in data if "index" in item]
            return sorted(indices)
        except ValueError as exc:
            raise WazuhAPIError("Malformed JSON response from Indexer when discovering indices.") from exc

    def search_alerts(self, query: dict, indices: str | List[str] = "wazuh-alerts-*", size: Optional[int] = None, search_after: Optional[list] = None) -> List[WazuhAlertMinimal]:
        """Query indexer matches from the specified indices.

        Args:
            query: The OpenSearch query DSL dictionary.
            indices: The index or list of indices to query.
            size: Page size limit (defaults to config page size).
            search_after: Pagination sort anchor.

        Returns:
            List of parsed WazuhAlertMinimal objects.
        """
        size = size or wazuh_settings.page_size
        body: Dict[str, Any] = {
            "query": query,
            "size": size,
            "sort": [{"timestamp": "asc"}, {"_id": "asc"}],
        }
        if search_after:
            body["search_after"] = search_after
            logger.debug("Querying paginated Wazuh alerts page after: %s", search_after)
        else:
            logger.debug("Querying initial page of Wazuh alerts")

        if isinstance(indices, list):
            index_path = ",".join(indices)
        else:
            index_path = indices

        logger.info("Querying Wazuh alerts from indices: %s", index_path)
        response = self._request("POST", f"/{index_path}/_search", json=body)

        try:
            data = response.json()
            hits = data.get("hits", {}).get("hits", [])
        except ValueError as exc:
            raise WazuhAPIError("Malformed JSON response from Indexer search.") from exc

        alerts = []
        for hit in hits:
            source = hit.get("_source", {})
            rule = source.get("rule", {})
            agent = source.get("agent", {})

            alert_id = source.get("id") or hit.get("_id")
            timestamp = source.get("timestamp") or ""
            rule_id = rule.get("id") or ""
            agent_id = agent.get("id") or ""
            full_log = source.get("full_log") or source.get("log") or ""

            alerts.append(
                WazuhAlertMinimal(
                    id=str(alert_id),
                    timestamp=str(timestamp),
                    rule_id=str(rule_id),
                    agent_id=str(agent_id),
                    full_log=str(full_log),
                )
            )

        logger.info("Successfully retrieved %d alerts from %s.", len(alerts), index_path)
        return alerts

    def search_alerts_raw(
        self,
        query: dict,
        indices: str | List[str] = "wazuh-alerts-*",
        size: Optional[int] = None,
        search_after: Optional[list] = None,
    ) -> List[Dict[str, Any]]:
        """Fetch raw OpenSearch hits for use by WazuhPoller.

        Unlike search_alerts(), this preserves the full ``_source`` dict
        (needed by WazuhAlertNormalizer) and the ``sort`` values from each hit
        (needed to build the search_after anchor for the next page).

        The caller is responsible for extracting ``hit['_source']`` for
        normalization and ``hit['sort']`` for checkpoint advancement.

        Args:
            query: OpenSearch query DSL dictionary.
            indices: Index or list of indices to query.
            size: Page size (defaults to config page_size).
            search_after: Sort anchor from the previous page, or None for the first page.

        Returns:
            List of raw hit dicts, each containing '_id', '_source', and 'sort'.
        """
        size = size or wazuh_settings.page_size
        body: Dict[str, Any] = {
            "query": query,
            "size": size,
            "sort": [{"timestamp": "asc"}, {"_id": "asc"}],
        }
        if search_after:
            body["search_after"] = search_after
            logger.debug("search_alerts_raw: paginating after anchor: %s", search_after)
        else:
            logger.debug("search_alerts_raw: fetching first page")

        index_path = ",".join(indices) if isinstance(indices, list) else indices
        logger.debug("search_alerts_raw: querying index=%s size=%d", index_path, size)

        response = self._request("POST", f"/{index_path}/_search", json=body)
        try:
            data = response.json()
            hits = data.get("hits", {}).get("hits", [])
        except ValueError as exc:
            raise WazuhAPIError("Malformed JSON response from Indexer search.") from exc

        # Inject _id into _source so the normalizer can read it as a fallback identifier
        result: List[Dict[str, Any]] = []
        for hit in hits:
            source = dict(hit.get("_source", {}))
            source["_id"] = hit.get("_id")
            result.append({
                "_id": hit.get("_id"),
                "_index": hit.get("_index"),
                "_source": source,
                "sort": hit.get("sort", []),
            })

        logger.debug("search_alerts_raw: received %d hits from %s", len(result), index_path)
        return result

    def close(self) -> None:
        """Close connection pools."""
        self._client.close()

    def __enter__(self) -> "WazuhIndexerClient":
        return self

    def __exit__(self, exc_type: Any, exc_val: Any, exc_tb: Any) -> None:
        self.close()
