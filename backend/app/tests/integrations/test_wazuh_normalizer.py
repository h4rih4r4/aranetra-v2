"""Unit tests for the WazuhAlertNormalizer."""

import uuid
from datetime import datetime, timezone
import pytest

from app.integrations.wazuh.exceptions import WazuhValidationError
from app.integrations.wazuh.normalizer import WazuhAlertNormalizer
from app.models.evidence import EvidenceType


@pytest.fixture
def normalizer():
    return WazuhAlertNormalizer()


def test_normalize_valid_process_alert_uuid(normalizer):
    """Test normalization of a valid process alert with an existing UUID ID."""
    alert_id = "12345678-1234-5678-1234-567812345678"
    alert = {
        "id": alert_id,
        "rule": {"id": "61603", "description": "Sysmon - Event 1: Process creation"},
        "agent": {"id": "001", "name": "WIN-SRV-01"},
        "timestamp": "2026-06-09T14:02:31Z",
        "data": {
            "win": {
                "eventdata": {
                    "win": "something",
                    "user": "NT AUTHORITY\\SYSTEM",
                    "image": "C:\\Windows\\System32\\cmd.exe",
                }
            }
        }
    }

    items = normalizer.normalize(alert)
    assert len(items) == 1
    item = items[0]

    assert item.source_alert_id == uuid.UUID(alert_id)
    assert item.type == EvidenceType.process
    assert item.timestamp == datetime(2026, 6, 9, 14, 2, 31, tzinfo=timezone.utc)
    assert item.host_id == "001"
    assert item.user_id == "NT AUTHORITY\\SYSTEM"
    assert item.process_name == "cmd.exe"

    # Metadata and provenance preservation checks
    assert item.data["rule_id"] == "61603"
    assert item.data["raw_alert_id"] == alert_id
    assert item.data["raw_payload"] == alert


def test_normalize_valid_network_alert_non_uuid(normalizer):
    """Test normalization with a non-UUID string ID generates a deterministic namespace UUID."""
    alert_id = "doc-network-123"
    alert = {
        "id": alert_id,
        "rule": {"id": "61605", "description": "Sysmon - Event 3: Network connection"},
        "agent": {"name": "WIN-SRV-01"},
        "timestamp": "2026-06-09T14:05:00Z",
        "data": {
            "win": {
                "eventdata": {
                    "user": "DOM\\jsmith",
                    "destinationIp": "185.10.10.10",
                }
            }
        }
    }

    items = normalizer.normalize(alert)
    assert len(items) == 1
    item = items[0]

    # Must generate a deterministic UUID
    expected_uuid = uuid.uuid5(uuid.NAMESPACE_DNS, alert_id)
    assert item.source_alert_id == expected_uuid
    assert item.type == EvidenceType.network
    assert item.host_id == "WIN-SRV-01"
    assert item.user_id == "DOM\\jsmith"
    assert item.ip_address == "185.10.10.10"
    
    assert item.data["raw_alert_id"] == alert_id
    assert item.data["raw_payload"] == alert


def test_normalize_unsupported_rule_returns_empty(normalizer):
    """Test that valid alerts with unsupported rules return an empty list (no matching extractor)."""
    alert = {
        "id": "some-id",
        "rule": {"id": "999999", "description": "Unsupported test rule"},
        "agent": {"id": "002"},
        "timestamp": "2026-06-09T14:10:00Z"
    }

    items = normalizer.normalize(alert)
    assert items == []


def test_normalize_missing_id_raises_error(normalizer):
    """Test that missing alert ID raises WazuhValidationError."""
    alert = {
        "rule": {"id": "61603"},
        "timestamp": "2026-06-09T14:02:31Z"
    }
    with pytest.raises(WazuhValidationError, match="missing a unique identifier"):
        normalizer.normalize(alert)


def test_normalize_missing_rule_id_raises_error(normalizer):
    """Test that missing rule ID raises WazuhValidationError."""
    alert = {
        "id": "some-id",
        "timestamp": "2026-06-09T14:02:31Z"
    }
    with pytest.raises(WazuhValidationError, match="missing a rule identifier"):
        normalizer.normalize(alert)


def test_normalize_missing_timestamp_raises_error(normalizer):
    """Test that missing timestamp raises WazuhValidationError."""
    alert = {
        "id": "some-id",
        "rule": {"id": "61603"}
    }
    with pytest.raises(WazuhValidationError, match="missing a timestamp"):
        normalizer.normalize(alert)


def test_normalize_malformed_timestamp_raises_error(normalizer):
    """Test that malformed/invalid timestamp string format raises WazuhValidationError."""
    alert = {
        "id": "some-id",
        "rule": {"id": "61603"},
        "timestamp": "not-a-timestamp-string"
    }
    with pytest.raises(WazuhValidationError, match="malformed timestamp"):
        normalizer.normalize(alert)


def test_normalize_invalid_alert_type_raises_error(normalizer):
    """Test that a non-dictionary alert raises WazuhValidationError."""
    with pytest.raises(WazuhValidationError, match="must be a dictionary"):
        normalizer.normalize("not-a-dict")


def test_normalize_missing_agent_handling(normalizer):
    """Test that missing agent details map host_id to None gracefully without failing."""
    alert = {
        "id": "some-id",
        "rule": {"id": "61603"},
        "timestamp": "2026-06-09T14:02:31Z",
        "data": {
            "win": {
                "eventdata": {
                    "image": "C:\\Windows\\System32\\cmd.exe"
                }
            }
        }
    }
    items = normalizer.normalize(alert)
    assert len(items) == 1
    assert items[0].host_id is None


def test_normalize_missing_user_handling(normalizer):
    """Test that missing user details map user_id to None gracefully without failing."""
    alert = {
        "id": "some-id",
        "rule": {"id": "61603"},
        "timestamp": "2026-06-09T14:02:31Z",
        "data": {
            "win": {
                "eventdata": {
                    "image": "C:\\Windows\\System32\\cmd.exe"
                }
            }
        }
    }
    items = normalizer.normalize(alert)
    assert len(items) == 1
    assert items[0].user_id is None
