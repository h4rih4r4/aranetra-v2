from fastapi.testclient import TestClient
from app.main import app
from app.api.deps import get_db
from unittest.mock import patch
import uuid

client = TestClient(app)

VALID_API_KEY = "SECRET_API_KEY"
INVALID_API_KEY = "wrong-key"


def _override_get_db():
    """Override get_db to return a mock session to avoid connection errors."""
    from unittest.mock import MagicMock
    return MagicMock()


def test_missing_api_key():
    response = client.post("/investigations/", json={})
    assert response.status_code == 403
    assert response.json()["detail"] == "Could not validate API key"


def test_invalid_api_key():
    response = client.post(
        "/investigations/",
        json={},
        headers={"X-API-Key": INVALID_API_KEY},
    )
    assert response.status_code == 403
    assert response.json()["detail"] == "Could not validate API key"


def test_valid_api_key():
    # Override DB dependency to avoid connection errors
    app.dependency_overrides[get_db] = _override_get_db
    try:
        # Mock the service to avoid actual processing and potential errors
        with patch(
            "app.api.routers.investigations.create_investigation",
            return_value=uuid.uuid4(),
        ):
            response = client.post(
                "/investigations/",
                json={"test": "alert"},
                headers={"X-API-Key": VALID_API_KEY},
            )
        # Accept any status other than 403 (since auth passed).
        # In reality, the service may succeed or fail; we just want to ensure auth works.
        assert response.status_code != 403
    finally:
        app.dependency_overrides.clear()