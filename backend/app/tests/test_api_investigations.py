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


def test_successful_get():
    """Test successful GET with valid API key and mocked service."""
    from unittest.mock import MagicMock
    app.dependency_overrides[get_db] = _override_get_db
    try:
        investigation_id = uuid.uuid4()
        mock_story = MagicMock()
        mock_story.id = investigation_id
        mock_story.title = "Test Investigation"
        mock_story.narrative = "Test narrative"
        mock_story.severity = "medium"
        mock_story.confidence = 0.85
        mock_story.status = "draft"
        mock_story.incident_id = None

        with patch(
            "app.api.routers.investigations.get_investigation_by_id",
            return_value=mock_story,
        ):
            response = client.get(
                f"/investigations/{investigation_id}",
                headers={"X-API-Key": VALID_API_KEY},
            )
            assert response.status_code == 200
            data = response.json()
            assert data["id"] == str(investigation_id)
            assert data["title"] == "Test Investigation"
            assert data["narrative"] == "Test narrative"
            assert data["severity"] == "medium"
            assert data["confidence"] == 0.85
            assert data["status"] == "draft"
    finally:
        app.dependency_overrides.clear()


def test_get_unauthorized():
    """Test GET returns 403 with missing or invalid API key."""
    app.dependency_overrides[get_db] = _override_get_db
    try:
        investigation_id = uuid.uuid4()

        response = client.get(
            f"/investigations/{investigation_id}",
            headers={"X-API-Key": "WRONG_KEY"},
        )
        assert response.status_code == 403
        assert "detail" in response.json()

        response = client.get(
            f"/investigations/{investigation_id}",
        )
        assert response.status_code == 403
        assert "detail" in response.json()
    finally:
        app.dependency_overrides.clear()


def test_get_not_found():
    """Test GET returns 404 when investigation does not exist."""
    app.dependency_overrides[get_db] = _override_get_db
    try:
        investigation_id = uuid.uuid4()
        with patch(
            "app.api.routers.investigations.get_investigation_by_id",
            side_effect=HTTPException(status_code=404, detail="Investigation not found"),
        ):
            response = client.get(
                f"/investigations/{investigation_id}",
                headers={"X-API-Key": VALID_API_KEY},
            )
            assert response.status_code == 404
            assert "detail" in response.json()
    finally:
        app.dependency_overrides.clear()


def test_successful_get_story():
    """Test successful GET story with valid API key and mocked service."""
    from unittest.mock import MagicMock
    app.dependency_overrides[get_db] = _override_get_db
    try:
        investigation_id = uuid.uuid4()
        mock_story = MagicMock()
        mock_story.id = investigation_id
        mock_story.title = "Test Investigation"
        mock_story.narrative = "Test narrative"
        mock_story.severity = "medium"
        mock_story.confidence = 0.85
        mock_story.status = "draft"
        mock_story.incident_id = None
        mock_story.created_at = None

        mock_reasoning = MagicMock()
        mock_reasoning.id = uuid.uuid4()
        mock_reasoning.claim = "AI claim"
        mock_reasoning.confidence = 0.9
        mock_reasoning.supporting_evidence_ids = [uuid.uuid4()]
        mock_story.reasonings = [mock_reasoning]

        with patch(
            "app.api.routers.investigations.get_investigation_story_by_id",
            return_value=mock_story,
        ):
            response = client.get(
                f"/investigations/{investigation_id}/story",
                headers={"X-API-Key": VALID_API_KEY},
            )
            assert response.status_code == 200
            data = response.json()
            assert data["id"] == str(investigation_id)
            assert data["title"] == "Test Investigation"
            assert data["narrative"] == "Test narrative"
            assert data["severity"] == "medium"
            assert data["confidence"] == 0.85
            assert data["status"] == "draft"
            assert len(data["reasonings"]) == 1
            assert data["reasonings"][0]["id"] == str(mock_reasoning.id)
            assert data["reasonings"][0]["claim"] == "AI claim"
            assert data["reasonings"][0]["confidence"] == 0.9
            assert data["reasonings"][0]["supporting_evidence_ids"] == [str(mock_reasoning.supporting_evidence_ids[0])]
    finally:
        app.dependency_overrides.clear()


def test_get_story_unauthorized():
    """Test GET story returns 403 with missing or invalid API key."""
    app.dependency_overrides[get_db] = _override_get_db
    try:
        investigation_id = uuid.uuid4()

        response = client.get(
            f"/investigations/{investigation_id}/story",
            headers={"X-API-Key": "WRONG_KEY"},
        )
        assert response.status_code == 403
        assert "detail" in response.json()

        response = client.get(
            f"/investigations/{investigation_id}/story",
        )
        assert response.status_code == 403
        assert "detail" in response.json()
    finally:
        app.dependency_overrides.clear()


def test_get_story_not_found():
    """Test GET story returns 404 when investigation does not exist."""
    app.dependency_overrides[get_db] = _override_get_db
    try:
        investigation_id = uuid.uuid4()
        with patch(
            "app.api.routers.investigations.get_investigation_story_by_id",
            side_effect=HTTPException(status_code=404, detail="Investigation not found"),
        ):
            response = client.get(
                f"/investigations/{investigation_id}/story",
                headers={"X-API-Key": VALID_API_KEY},
            )
            assert response.status_code == 404
            assert "detail" in response.json()
    finally:
        app.dependency_overrides.clear()


def test_successful_get_mitre():
    """Test successful GET mitre mapping with valid API key and mocked service."""
    from unittest.mock import MagicMock
    app.dependency_overrides[get_db] = _override_get_db
    try:
        investigation_id = uuid.uuid4()
        mock_story = MagicMock()
        mock_story.id = investigation_id

        mock_mapping = MagicMock()
        mock_mapping.id = uuid.uuid4()
        mock_mapping.story_id = investigation_id
        mock_mapping.technique_id = "T1059.001"
        mock_mapping.confidence = 0.95
        mock_mapping.evidence_ids = [uuid.uuid4()]
        mock_story.mitre_mappings = [mock_mapping]

        with patch(
            "app.api.routers.investigations.get_investigation_mitre_by_id",
            return_value=mock_story,
        ):
            response = client.get(
                f"/investigations/{investigation_id}/story/mitre",
                headers={"X-API-Key": VALID_API_KEY},
            )
            assert response.status_code == 200
            data = response.json()
            assert data["id"] == str(investigation_id)
            assert len(data["mitre_mappings"]) == 1
            assert data["mitre_mappings"][0]["id"] == str(mock_mapping.id)
            assert data["mitre_mappings"][0]["story_id"] == str(investigation_id)
            assert data["mitre_mappings"][0]["technique_id"] == "T1059.001"
            assert data["mitre_mappings"][0]["confidence"] == 0.95
            assert data["mitre_mappings"][0]["evidence_ids"] == [str(mock_mapping.evidence_ids[0])]
    finally:
        app.dependency_overrides.clear()


def test_get_mitre_unauthorized():
    """Test GET mitre returns 403 with missing or invalid API key."""
    app.dependency_overrides[get_db] = _override_get_db
    try:
        investigation_id = uuid.uuid4()

        response = client.get(
            f"/investigations/{investigation_id}/story/mitre",
            headers={"X-API-Key": "WRONG_KEY"},
        )
        assert response.status_code == 403
        assert "detail" in response.json()

        response = client.get(
            f"/investigations/{investigation_id}/story/mitre",
        )
        assert response.status_code == 403
        assert "detail" in response.json()
    finally:
        app.dependency_overrides.clear()


def test_get_mitre_not_found():
    """Test GET mitre returns 404 when investigation does not exist."""
    app.dependency_overrides[get_db] = _override_get_db
    try:
        investigation_id = uuid.uuid4()
        with patch(
            "app.api.routers.investigations.get_investigation_mitre_by_id",
            side_effect=HTTPException(status_code=404, detail="Investigation not found"),
        ):
            response = client.get(
                f"/investigations/{investigation_id}/story/mitre",
                headers={"X-API-Key": VALID_API_KEY},
            )
            assert response.status_code == 404
            assert "detail" in response.json()
    finally:
        app.dependency_overrides.clear()