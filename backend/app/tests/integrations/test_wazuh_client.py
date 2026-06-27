"""Unit tests for the Wazuh Indexer client."""

import pytest
from unittest.mock import MagicMock, patch
import httpx

from app.integrations.wazuh.client import WazuhIndexerClient
from app.integrations.wazuh.exceptions import (
    WazuhAPIError,
    WazuhAuthenticationError,
    WazuhConfigurationError,
    WazuhConnectionError,
    WazuhTimeoutError,
)
from app.integrations.wazuh.config import wazuh_settings


@pytest.fixture
def mock_settings():
    """Mock the centralized settings for Wazuh."""
    with patch("app.integrations.wazuh.client.wazuh_settings") as mock_set:
        mock_set.indexer_url = "https://wazuh-indexer.test:9200"
        mock_set.username = "test-user"
        mock_set.password = "test-pass"
        mock_set.verify_tls = True
        mock_set.request_timeout = 5.0
        mock_set.page_size = 100
        yield mock_set


@pytest.fixture
def mock_httpx_client():
    """Create a mocked httpx.Client."""
    client = MagicMock(spec=httpx.Client)
    # Ensure client context manager works
    client.__enter__.return_value = client
    return client


def test_client_fails_fast_on_missing_config(mock_settings):
    """Test that initialization raises WazuhConfigurationError if config is missing."""
    mock_settings.username = None
    mock_settings.password = None

    with pytest.raises(WazuhConfigurationError) as exc_info:
        WazuhIndexerClient()

    assert "Wazuh integration is not configured" in str(exc_info.value)


def test_client_get_version_success(mock_settings, mock_httpx_client):
    """Test successful retrieval of version from indexer."""
    mock_response = MagicMock(spec=httpx.Response)
    mock_response.status_code = 200
    mock_response.json.return_value = {"version": {"number": "2.8.0"}}
    mock_response.request.url.path = "/"
    mock_httpx_client.request.return_value = mock_response

    client = WazuhIndexerClient(transport=mock_httpx_client)
    version = client.get_version()

    assert version == "2.8.0"
    mock_httpx_client.request.assert_called_once_with(
        "GET", "https://wazuh-indexer.test:9200/"
    )


def test_client_get_version_malformed_json(mock_settings, mock_httpx_client):
    """Test that malformed JSON response raises WazuhAPIError."""
    mock_response = MagicMock(spec=httpx.Response)
    mock_response.status_code = 200
    mock_response.json.side_effect = ValueError("Invalid JSON")
    mock_response.request.url.path = "/"
    mock_httpx_client.request.return_value = mock_response

    client = WazuhIndexerClient(transport=mock_httpx_client)

    with pytest.raises(WazuhAPIError) as exc_info:
        client.get_version()

    assert "Malformed root version response" in str(exc_info.value)


def test_client_authentication_failure(mock_settings, mock_httpx_client):
    """Test that 401/403 errors map directly to WazuhAuthenticationError."""
    # Build standard HTTPStatusError manually
    request = httpx.Request("GET", "https://wazuh-indexer.test:9200/")
    response = httpx.Response(401, request=request, text="Unauthorized")
    
    mock_httpx_client.request.side_effect = httpx.HTTPStatusError(
        "Unauthorized", request=request, response=response
    )

    client = WazuhIndexerClient(transport=mock_httpx_client)

    with pytest.raises(WazuhAuthenticationError) as exc_info:
        client.get_version()

    assert "Authentication rejected" in str(exc_info.value)
    # Authentication errors must fail fast immediately and NOT trigger retries
    assert mock_httpx_client.request.call_count == 1


@patch("time.sleep", return_value=None)  # Avoid delays in test run
def test_client_connection_failure_retries(mock_sleep, mock_settings, mock_httpx_client):
    """Test that connection errors trigger retries before raising WazuhConnectionError."""
    request = httpx.Request("GET", "https://wazuh-indexer.test:9200/")
    mock_httpx_client.request.side_effect = httpx.RequestError(
        "Connection refused", request=request
    )

    client = WazuhIndexerClient(transport=mock_httpx_client)

    with pytest.raises(WazuhConnectionError) as exc_info:
        client.get_version()

    assert "Failed to connect to Wazuh Indexer" in str(exc_info.value)
    # Default is 3 attempts
    assert mock_httpx_client.request.call_count == 3


@patch("time.sleep", return_value=None)
def test_client_timeout_retries(mock_sleep, mock_settings, mock_httpx_client):
    """Test that socket timeouts trigger retries before raising WazuhTimeoutError."""
    request = httpx.Request("GET", "https://wazuh-indexer.test:9200/")
    mock_httpx_client.request.side_effect = httpx.TimeoutException(
        "Request timed out", request=request
    )

    client = WazuhIndexerClient(transport=mock_httpx_client)

    with pytest.raises(WazuhTimeoutError) as exc_info:
        client.get_version()

    assert "Wazuh Indexer request timed out" in str(exc_info.value)
    assert mock_httpx_client.request.call_count == 3


def test_client_health_check_success(mock_settings, mock_httpx_client):
    """Test that health_check reports reachable and authenticated on success."""
    mock_response = MagicMock(spec=httpx.Response)
    mock_response.status_code = 200
    mock_response.json.return_value = {"version": {"number": "2.8.0"}}
    mock_response.request.url.path = "/"
    mock_httpx_client.request.return_value = mock_response

    client = WazuhIndexerClient(transport=mock_httpx_client)
    status = client.health_check()

    assert status.reachable is True
    assert status.authenticated is True
    assert status.tls_valid is True
    assert status.version == "2.8.0"
    assert status.latency_ms >= 0


def test_client_health_check_tls_error(mock_settings, mock_httpx_client):
    """Test that TLS verification failures are detected in health check."""
    request = httpx.Request("GET", "https://wazuh-indexer.test:9200/")
    # Cause has 'verify' and 'ssl' related signatures
    ssl_exc = ssl_exc = Exception("ssl verification failed / cert invalid")
    req_exc = httpx.RequestError("TLS alert verification error", request=request)
    req_exc.__cause__ = ssl_exc
    
    mock_httpx_client.request.side_effect = req_exc

    client = WazuhIndexerClient(transport=mock_httpx_client)
    status = client.health_check()

    assert status.reachable is False
    assert status.authenticated is False
    assert status.tls_valid is False
    assert status.version is None


def test_client_search_alerts_success(mock_settings, mock_httpx_client):
    """Test successful alerts search query with proper request payload body mapping."""
    mock_response = MagicMock(spec=httpx.Response)
    mock_response.status_code = 200
    mock_response.json.return_value = {
        "hits": {
            "hits": [
                {
                    "_id": "doc-1",
                    "_source": {
                        "id": "alert-123",
                        "timestamp": "2026-06-27T12:00:00Z",
                        "rule": {"id": "1001"},
                        "agent": {"id": "agent-01"},
                        "full_log": "Process created",
                    },
                },
                # Fallback mapping validation
                {
                    "_id": "doc-2",
                    "_source": {
                        "timestamp": "2026-06-27T12:05:00Z",
                        "rule": {},
                        "agent": {},
                        "log": "Fallback log field",
                    },
                },
            ]
        }
    }
    mock_response.request.url.path = "/wazuh-alerts-*/_search"
    mock_httpx_client.request.return_value = mock_response

    client = WazuhIndexerClient(transport=mock_httpx_client)
    query = {"match_all": {}}
    alerts = client.search_alerts(query=query, size=10, search_after=["anchor-1", "anchor-2"])

    assert len(alerts) == 2
    
    # Assert item 1
    assert alerts[0].id == "alert-123"
    assert alerts[0].timestamp == "2026-06-27T12:00:00Z"
    assert alerts[0].rule_id == "1001"
    assert alerts[0].agent_id == "agent-01"
    assert alerts[0].full_log == "Process created"

    # Assert item 2 (fallback triggers)
    assert alerts[1].id == "doc-2"
    assert alerts[1].timestamp == "2026-06-27T12:05:00Z"
    assert alerts[1].rule_id == ""
    assert alerts[1].agent_id == ""
    assert alerts[1].full_log == "Fallback log field"

    # Assert POST body contains sorting and search_after parameters
    called_args, called_kwargs = mock_httpx_client.request.call_args
    assert called_args[0] == "POST"
    assert "wazuh-alerts-*/_search" in called_args[1]
    
    posted_json = called_kwargs["json"]
    assert posted_json["query"] == query
    assert posted_json["size"] == 10
    assert posted_json["sort"] == [{"timestamp": "asc"}, {"_id": "asc"}]
    assert posted_json["search_after"] == ["anchor-1", "anchor-2"]


def test_client_get_alert_indices_success(mock_settings, mock_httpx_client):
    """Test successful discovery of Wazuh alert indices."""
    mock_response = MagicMock(spec=httpx.Response)
    mock_response.status_code = 200
    mock_response.json.return_value = [
        {"health": "green", "status": "open", "index": "wazuh-alerts-4.x-2023.10.01"},
        {"health": "green", "status": "open", "index": "wazuh-alerts-4.x-2023.10.02"},
    ]
    mock_httpx_client.request.return_value = mock_response

    client = WazuhIndexerClient(transport=mock_httpx_client)
    indices = client.get_alert_indices()

    assert len(indices) == 2
    assert indices == [
        "wazuh-alerts-4.x-2023.10.01",
        "wazuh-alerts-4.x-2023.10.02",
    ]
    mock_httpx_client.request.assert_called_once_with(
        "GET", "https://wazuh-indexer.test:9200/_cat/indices/wazuh-alerts-*?format=json"
    )


def test_client_get_alert_indices_malformed(mock_settings, mock_httpx_client):
    """Test that malformed JSON response raises WazuhAPIError on index discovery."""
    mock_response = MagicMock(spec=httpx.Response)
    mock_response.status_code = 200
    mock_response.json.side_effect = ValueError("Invalid JSON")
    mock_httpx_client.request.return_value = mock_response

    client = WazuhIndexerClient(transport=mock_httpx_client)

    with pytest.raises(WazuhAPIError) as exc_info:
        client.get_alert_indices()

    assert "Malformed JSON response" in str(exc_info.value)


def test_client_search_alerts_multiple_indices(mock_settings, mock_httpx_client):
    """Test search alerts with multiple indices properly formatting URL."""
    mock_response = MagicMock(spec=httpx.Response)
    mock_response.status_code = 200
    mock_response.json.return_value = {"hits": {"hits": []}}
    mock_httpx_client.request.return_value = mock_response

    client = WazuhIndexerClient(transport=mock_httpx_client)
    alerts = client.search_alerts(query={"match_all": {}}, indices=["idx-1", "idx-2"])

    assert len(alerts) == 0
    called_args, _ = mock_httpx_client.request.call_args
    assert called_args[0] == "POST"
    assert "idx-1,idx-2/_search" in called_args[1]


def test_client_search_alerts_empty(mock_settings, mock_httpx_client):
    """Test search alerts handles empty hits properly."""
    mock_response = MagicMock(spec=httpx.Response)
    mock_response.status_code = 200
    mock_response.json.return_value = {"hits": {"hits": []}}
    mock_httpx_client.request.return_value = mock_response

    client = WazuhIndexerClient(transport=mock_httpx_client)
    alerts = client.search_alerts(query={"match_all": {}})

    assert len(alerts) == 0
