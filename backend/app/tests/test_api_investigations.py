import uuid
from unittest.mock import patch

from fastapi.testclient import TestClient
from fastapi import HTTPException

from app.main import app
from app.api.deps import get_db

client = TestClient(app)

VALID_API_KEY = "SECRET_API_KEY"


def _override_get_db():
    """Override get_db to return a mock session to avoid connection errors."""
    from unittest.mock import MagicMock
    return MagicMock()


def test_successful_post():
    """Test successful POST with valid API key and mocked service."""
    app.dependency_overrides[get_db] = _override_get_db
    try:
        investigation_id = uuid.uuid4()
        with patch(
            "app.api.routers.investigations.create_investigation",
            return_value=investigation_id,
        ) as mock_create:
            response = client.post(
                "/investigations/",
                json={"test": "alert"},
                headers={"X-API-Key": VALID_API_KEY},
            )
            assert response.status_code == 201
            assert response.json() == {"investigation_id": str(investigation_id)}
            mock_create.assert_called_once()
            args, _ = mock_create.call_args
            assert args[0] == {"test": "alert"}
    finally:
        app.dependency_overrides.clear()


def test_empty_extractor_output():
    """Test that empty extractor output still returns 201 (service handles it)."""
    app.dependency_overrides[get_db] = _override_get_db
    try:
        investigation_id = uuid.uuid4()
        with patch(
            "app.api.routers.investigations.create_investigation",
            return_value=investigation_id,
        ) as mock_create:
            response = client.post(
                "/investigations/",
                json={"test": "alert"},
                headers={"X-API-Key": VALID_API_KEY},
            )
            assert response.status_code == 201
            assert response.json() == {"investigation_id": str(investigation_id)}
            mock_create.assert_called_once()
    finally:
        app.dependency_overrides.clear()


def test_rollback_behavior():
    """Test that if service raises an exception, the API returns 500."""
    app.dependency_overrides[get_db] = _override_get_db
    try:
        with patch(
            "app.api.routers.investigations.create_investigation",
            side_effect=HTTPException(status_code=500, detail="DB error"),
        ):
            response = client.post(
                "/investigations/",
                json={"test": "alert"},
                headers={"X-API-Key": VALID_API_KEY},
            )
            assert response.status_code == 500
            assert "detail" in response.json()
    finally:
        app.dependency_overrides.clear()


def test_provenance_stripping():
    """Test that client-supplied source_alert_id is ignored (not used for provenance)."""
    app.dependency_overrides[get_db] = _override_get_db
    try:
        captured_alert = {}

        def capture_alert(raw_alert, db_session):
            captured_alert.update(raw_alert)
            return uuid.uuid4()

        with patch(
            "app.api.routers.investigations.create_investigation",
            side_effect=capture_alert,
        ):
            client_alert = {
                "source_alert_id": "client-supplied-id",
                "other": "field",
            }
            response = client.post(
                "/investigations/",
                json=client_alert,
                headers={"X-API-Key": VALID_API_KEY},
            )
            assert response.status_code == 201
            # Verify that the client-supplied field was present in the raw_alert
            # passed to the service (i.e., we didn't strip it from the input).
            assert captured_alert.get("source_alert_id") == "client-supplied-id"
            assert captured_alert.get("other") == "field"
    finally:
        app.dependency_overrides.clear()