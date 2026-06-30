"""End-to-end integration tests for Wazuh scheduler and health endpoint."""

import itertools
import json
import os
import tempfile
import time
from unittest.mock import MagicMock, patch

import pytest
from fastapi.testclient import TestClient

from app.config import settings
from app.main import app


@pytest.fixture
def wazuh_env():
    with tempfile.TemporaryDirectory() as tmpdir:
        checkpoint_file = os.path.join(tmpdir, "wazuh_checkpoint.json")
        lock_file = os.path.join(tmpdir, "wazuh_poller.lock")

        with patch.object(settings, "WAZUH_ENABLED", True), \
             patch.object(settings, "WAZUH_POLL_INTERVAL", 0.1), \
             patch.object(settings, "WAZUH_CHECKPOINT_FILE", checkpoint_file), \
             patch.object(settings, "WAZUH_LOCK_FILE", lock_file):
            yield {"checkpoint": checkpoint_file, "lock": lock_file}


@pytest.fixture
def mock_wazuh_client():
    with patch("app.integrations.wazuh.client.WazuhIndexerClient") as MockClient:
        mock_instance = MagicMock()
        mock_instance.search_alerts_raw.side_effect = itertools.cycle([
            [
                {
                    "_id": "test-hit-1",
                    "_index": "wazuh-alerts-4.x-2023.10.10",
                    "_source": {
                        "id": "test-hit-1",
                        "timestamp": "2023-10-10T12:00:00.000Z",
                        "rule": {"id": "61603"},
                        "agent": {"id": "001"}
                    },
                    "sort": [1696939200000, "test-hit-1"]
                }
            ],
            [] # End pagination
        ])
        MockClient.return_value = mock_instance
        yield mock_instance


@pytest.fixture
def mock_ingestion_service():
    with patch("app.api.services.wazuh_ingestion_service.WazuhIngestionService") as MockService:
        mock_instance = MagicMock()
        MockService.return_value = mock_instance
        yield mock_instance


def test_wazuh_health_endpoint_disabled():
    """Verify health endpoint shows disabled when WAZUH_ENABLED is False."""
    with patch.object(settings, "WAZUH_ENABLED", False):
        with TestClient(app) as client:
            response = client.get("/health/wazuh")
            assert response.status_code == 200
            data = response.json()
            assert data["status"] == "disabled"
            assert data["scheduler_running"] is False
            assert data["last_poll_result"] is None


def test_wazuh_scheduler_lifecycle_and_health(wazuh_env, mock_wazuh_client, mock_ingestion_service):
    """Verify startup, poll cycle execution, checkpointing, health reporting, and shutdown."""
    with TestClient(app) as client:
        # Scheduler should be running immediately after startup
        response = client.get("/health/wazuh")
        assert response.status_code == 200
        data = response.json()
        assert data["status"] == "ok"
        assert data["scheduler_running"] is True

        # Wait briefly for a poll cycle to complete (interval is 0.1s)
        time.sleep(0.3)

        # Check health again to verify poll results were recorded
        response = client.get("/health/wazuh")
        data = response.json()
        
        assert data["status"] == "ok"
        assert data["last_poll_result"] is not None
        assert data["last_poll_result"]["alerts_retrieved"] == 1
        assert data["last_poll_result"]["pages_fetched"] == 1
        assert data["last_poll_result"]["fatal"] is False

        # Verify checkpoint advancement
        assert os.path.exists(wazuh_env["checkpoint"])
        with open(wazuh_env["checkpoint"], "r") as f:
            cp_data = json.load(f)
            assert cp_data["search_after"] == [1696939200000, "test-hit-1"]

        # Verify ingestion callback was invoked
        # The mock instance itself is the callable passed to on_evidence
        mock_ingestion_service.assert_called()

    # After exiting the TestClient context manager, shutdown hook runs
    assert not app.state.wazuh_scheduler.is_running()
