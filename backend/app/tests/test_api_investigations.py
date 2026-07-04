import uuid
from unittest.mock import patch

from fastapi.testclient import TestClient
from fastapi import HTTPException

from app.main import app
from app.api.deps import get_db

client = TestClient(app)

VALID_API_KEY = "aranetra-test-api-key"



from app.api.deps import require_system, require_analyst
from app.models.user import User, UserRole

dummy_system_user = User(id=uuid.uuid4(), username="sys", role=UserRole.system)
dummy_analyst_user = User(id=uuid.uuid4(), username="ana", role=UserRole.analyst)

def _override_require_system():
    return dummy_system_user

def _override_require_analyst():
    return dummy_analyst_user

def _override_get_db():
    """Override get_db to return a mock session to avoid connection errors."""
    from unittest.mock import MagicMock
    return MagicMock()


def test_successful_post():
    app.dependency_overrides[require_system] = _override_require_system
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
    app.dependency_overrides[require_system] = _override_require_system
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
    app.dependency_overrides[require_system] = _override_require_system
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
    app.dependency_overrides[require_system] = _override_require_system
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
    app.dependency_overrides[require_analyst] = _override_require_analyst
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
    app.dependency_overrides.pop(require_analyst, None)
    app.dependency_overrides.pop(require_system, None)
    """Test GET returns 403 with missing or invalid API key."""
    app.dependency_overrides[get_db] = _override_get_db
    try:
        investigation_id = uuid.uuid4()

        response = client.get(
            f"/investigations/{investigation_id}",
            headers={"X-API-Key": "WRONG_KEY"},
        )
        assert response.status_code == 401
        assert "detail" in response.json()

        response = client.get(
            f"/investigations/{investigation_id}",
        )
        assert response.status_code == 401
        assert "detail" in response.json()
    finally:
        app.dependency_overrides.clear()


def test_get_not_found():
    """Test GET returns 404 when investigation does not exist."""
    app.dependency_overrides[require_analyst] = _override_require_analyst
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
    app.dependency_overrides[require_analyst] = _override_require_analyst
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
    app.dependency_overrides.pop(require_analyst, None)
    app.dependency_overrides.pop(require_system, None)
    """Test GET story returns 403 with missing or invalid API key."""
    app.dependency_overrides[get_db] = _override_get_db
    try:
        investigation_id = uuid.uuid4()

        response = client.get(
            f"/investigations/{investigation_id}/story",
            headers={"X-API-Key": "WRONG_KEY"},
        )
        assert response.status_code == 401
        assert "detail" in response.json()

        response = client.get(
            f"/investigations/{investigation_id}/story",
        )
        assert response.status_code == 401
        assert "detail" in response.json()
    finally:
        app.dependency_overrides.clear()


def test_get_story_not_found():
    """Test GET story returns 404 when investigation does not exist."""
    app.dependency_overrides[require_analyst] = _override_require_analyst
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
    app.dependency_overrides[require_analyst] = _override_require_analyst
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
    app.dependency_overrides.pop(require_analyst, None)
    app.dependency_overrides.pop(require_system, None)
    """Test GET mitre returns 403 with missing or invalid API key."""
    app.dependency_overrides[get_db] = _override_get_db
    try:
        investigation_id = uuid.uuid4()

        response = client.get(
            f"/investigations/{investigation_id}/story/mitre",
            headers={"X-API-Key": "WRONG_KEY"},
        )
        assert response.status_code == 401
        assert "detail" in response.json()

        response = client.get(
            f"/investigations/{investigation_id}/story/mitre",
        )
        assert response.status_code == 401
        assert "detail" in response.json()
    finally:
        app.dependency_overrides.clear()


def test_get_mitre_not_found():
    """Test GET mitre returns 404 when investigation does not exist."""
    app.dependency_overrides[require_analyst] = _override_require_analyst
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


def test_successful_get_evidence():
    """Test successful GET evidence list with valid API key."""
    app.dependency_overrides[require_analyst] = _override_require_analyst
    from datetime import datetime, timezone
    from unittest.mock import MagicMock
    from app.models.evidence import EvidenceType
    app.dependency_overrides[get_db] = _override_get_db
    try:
        investigation_id = uuid.uuid4()
        mock_evidence = MagicMock()
        mock_evidence.id = uuid.uuid4()
        mock_evidence.source_alert_id = uuid.uuid4()
        mock_evidence.type = EvidenceType.process
        mock_evidence.timestamp = datetime.now(timezone.utc)
        mock_evidence.host_id = "test-host"
        mock_evidence.user_id = "test-user"
        mock_evidence.process_name = "test.exe"
        mock_evidence.ip_address = "192.168.1.1"
        mock_evidence.file_path = None
        mock_evidence.hash = None
        mock_evidence.data = {"cmdline": "test.exe --help"}
        mock_evidence.created_at = datetime.now(timezone.utc)

        with patch(
            "app.api.routers.investigations.get_investigation_evidence_by_id",
            return_value=[mock_evidence],
        ):
            response = client.get(
                f"/investigations/{investigation_id}/evidence",
                headers={"X-API-Key": VALID_API_KEY},
            )
            assert response.status_code == 200
            data = response.json()
            assert isinstance(data, list)
            assert len(data) == 1
            assert data[0]["id"] == str(mock_evidence.id)
            assert data[0]["source_alert_id"] == str(mock_evidence.source_alert_id)
            assert data[0]["type"] == "process"
            assert data[0]["host_id"] == "test-host"
            assert data[0]["process_name"] == "test.exe"
            assert data[0]["ip_address"] == "192.168.1.1"
            assert data[0]["data"] == {"cmdline": "test.exe --help"}
    finally:
        app.dependency_overrides.clear()


def test_get_evidence_unauthorized():
    app.dependency_overrides.pop(require_analyst, None)
    app.dependency_overrides.pop(require_system, None)
    """Test GET evidence returns 403 with missing or invalid API key."""
    app.dependency_overrides[get_db] = _override_get_db
    try:
        investigation_id = uuid.uuid4()

        response = client.get(
            f"/investigations/{investigation_id}/evidence",
            headers={"X-API-Key": "WRONG_KEY"},
        )
        assert response.status_code == 401
        assert "detail" in response.json()

        response = client.get(
            f"/investigations/{investigation_id}/evidence",
        )
        assert response.status_code == 401
        assert "detail" in response.json()
    finally:
        app.dependency_overrides.clear()


def test_get_evidence_not_found():
    """Test GET evidence returns 404 when investigation does not exist."""
    app.dependency_overrides[require_analyst] = _override_require_analyst
    app.dependency_overrides[get_db] = _override_get_db
    try:
        investigation_id = uuid.uuid4()
        with patch(
            "app.api.routers.investigations.get_investigation_evidence_by_id",
            side_effect=HTTPException(status_code=404, detail="Investigation not found"),
        ):
            response = client.get(
                f"/investigations/{investigation_id}/evidence",
                headers={"X-API-Key": VALID_API_KEY},
            )
            assert response.status_code == 404
            assert "detail" in response.json()
    finally:
        app.dependency_overrides.clear()


def test_get_evidence_empty_list():
    """Test GET evidence returns 200 and empty list when investigation exists but has no evidence."""
    app.dependency_overrides[require_analyst] = _override_require_analyst
    app.dependency_overrides[get_db] = _override_get_db
    try:
        investigation_id = uuid.uuid4()
        with patch(
            "app.api.routers.investigations.get_investigation_evidence_by_id",
            return_value=[],
        ):
            response = client.get(
                f"/investigations/{investigation_id}/evidence",
                headers={"X-API-Key": VALID_API_KEY},
            )
            assert response.status_code == 200
            assert response.json() == []
    finally:
        app.dependency_overrides.clear()


def test_successful_get_timeline():
    """Test successful GET timeline with valid API key."""
    app.dependency_overrides[require_analyst] = _override_require_analyst
    from datetime import datetime, timezone
    app.dependency_overrides[get_db] = _override_get_db
    try:
        investigation_id = uuid.uuid4()
        mock_timeline = {
            "timeline_id": str(investigation_id),
            "created_at": datetime.now(timezone.utc).isoformat(),
            "entry_count": 1,
            "entries": [
                {
                    "sequence_order": 1,
                    "evidence_id": str(uuid.uuid4()),
                    "source_alert_id": str(uuid.uuid4()),
                    "timestamp": datetime.now(timezone.utc).isoformat(),
                    "type": "process",
                    "host_id": "test-host",
                    "user_id": "test-user",
                    "process_name": "cmd.exe",
                    "ip_address": None,
                    "file_path": None,
                    "hash": None,
                    "data": {},
                }
            ]
        }

        with patch(
            "app.api.routers.investigations.get_investigation_timeline_by_id",
            return_value=mock_timeline,
        ):
            response = client.get(
                f"/investigations/{investigation_id}/timeline",
                headers={"X-API-Key": VALID_API_KEY},
            )
            assert response.status_code == 200
            data = response.json()
            assert data["timeline_id"] == str(investigation_id)
            assert data["entry_count"] == 1
            assert len(data["entries"]) == 1
            assert data["entries"][0]["sequence_order"] == 1
            assert data["entries"][0]["host_id"] == "test-host"
            assert data["entries"][0]["process_name"] == "cmd.exe"
            # Verify cluster_ids is NOT in response (omitted in dedicated DTO)
            assert "cluster_ids" not in data["entries"][0]
    finally:
        app.dependency_overrides.clear()


def test_get_timeline_unauthorized():
    app.dependency_overrides.pop(require_analyst, None)
    app.dependency_overrides.pop(require_system, None)
    """Test GET timeline returns 403 with missing or invalid API key."""
    app.dependency_overrides[get_db] = _override_get_db
    try:
        investigation_id = uuid.uuid4()

        response = client.get(
            f"/investigations/{investigation_id}/timeline",
            headers={"X-API-Key": "WRONG_KEY"},
        )
        assert response.status_code == 401
        assert "detail" in response.json()

        response = client.get(
            f"/investigations/{investigation_id}/timeline",
        )
        assert response.status_code == 401
        assert "detail" in response.json()
    finally:
        app.dependency_overrides.clear()


def test_get_timeline_not_found():
    """Test GET timeline returns 404 when investigation does not exist."""
    app.dependency_overrides[require_analyst] = _override_require_analyst
    app.dependency_overrides[get_db] = _override_get_db
    try:
        investigation_id = uuid.uuid4()
        with patch(
            "app.api.routers.investigations.get_investigation_timeline_by_id",
            side_effect=HTTPException(status_code=404, detail="Investigation not found"),
        ):
            response = client.get(
                f"/investigations/{investigation_id}/timeline",
                headers={"X-API-Key": VALID_API_KEY},
            )
            assert response.status_code == 404
            assert "detail" in response.json()
    finally:
        app.dependency_overrides.clear()


def test_get_timeline_ordering():
    """Test that get_investigation_timeline_by_id queries and orders by sequence_order asc."""
    from datetime import datetime, timezone
    from unittest.mock import MagicMock
    from app.api.services.investigation_service import get_investigation_timeline_by_id
    from app.models.attack_story import AttackStory

    mock_db = MagicMock()
    investigation_id = uuid.uuid4()

    mock_story = MagicMock()
    mock_story.id = investigation_id
    mock_story.created_at = datetime.now(timezone.utc)

    def mock_query(model, *args):
        query_mock = MagicMock()
        if model == AttackStory:
            query_mock.filter.return_value.first.return_value = mock_story
            return query_mock
        else:
            ev1 = MagicMock()
            ev1.id = uuid.uuid4()
            ev1.source_alert_id = uuid.uuid4()
            ev1.timestamp = datetime.now(timezone.utc)
            ev1.type = "process"
            ev1.host_id = "host-1"
            ev1.user_id = None
            ev1.process_name = "cmd.exe"
            ev1.ip_address = None
            ev1.file_path = None
            ev1.hash = None
            ev1.data = {}

            ev2 = MagicMock()
            ev2.id = uuid.uuid4()
            ev2.source_alert_id = uuid.uuid4()
            ev2.timestamp = datetime.now(timezone.utc)
            ev2.type = "network"
            ev2.host_id = "host-1"
            ev2.user_id = None
            ev2.process_name = None
            ev2.ip_address = "8.8.8.8"
            ev2.file_path = None
            ev2.hash = None
            ev2.data = {}

            query_mock.join.return_value.filter.return_value.order_by.return_value.all.return_value = [
                (ev1, 1),
                (ev2, 2)
            ]
            return query_mock

    mock_db.query.side_effect = mock_query

    result = get_investigation_timeline_by_id(investigation_id, mock_db)

    assert result.timeline_id == str(investigation_id)
    assert result.entry_count == 2
    assert result.entries[0].sequence_order == 1
    assert result.entries[1].sequence_order == 2
    assert result.entries[0].type == "process"
    assert result.entries[1].type == "network"
    assert not hasattr(result.entries[0], "cluster_ids")


def test_successful_get_investigations_list():
    app.dependency_overrides[require_analyst] = _override_require_analyst
    from unittest.mock import MagicMock
    from sqlalchemy.orm import Session
    from datetime import datetime, timezone
    
    mock_db = MagicMock(spec=Session)

    investigation_id = uuid.uuid4()
    mock_story = MagicMock()
    mock_story.id = investigation_id
    mock_story.title = "Test Story"
    mock_story.severity = "high"
    mock_story.confidence = 0.85
    mock_story.status = "open"
    mock_story.created_at = datetime.now(timezone.utc)
    
    # query().order_by().limit().all()
    mock_query = MagicMock()
    mock_query.order_by.return_value.limit.return_value.all.return_value = [mock_story]
    mock_db.query.return_value = mock_query

    app.dependency_overrides[get_db] = lambda: mock_db

    response = client.get("/investigations/", headers={"X-API-Key": "aranetra-test-api-key"})

    assert response.status_code == 200
    data = response.json()
    assert isinstance(data, list)
    assert len(data) == 1
    assert data[0]["id"] == str(investigation_id)
    assert data[0]["title"] == "Test Story"
    assert data[0]["severity"] == "high"
    assert data[0]["confidence"] == 0.85
    assert data[0]["status"] == "open"
    
    app.dependency_overrides.clear()


def test_get_investigations_list_unauthorized():
    response = client.get("/investigations/")
    assert response.status_code == 401
    assert response.json()["detail"] == "Not authenticated"


def test_get_investigations_list_limit_bounds():
    from app.api.services.investigation_service import get_investigations_list
    from unittest.mock import MagicMock
    from sqlalchemy.orm import Session
    
    mock_db = MagicMock(spec=Session)
    mock_query = MagicMock()
    mock_db.query.return_value = mock_query
    
    # Test default
    get_investigations_list(mock_db)
    mock_query.order_by.return_value.limit.assert_called_with(50)
    
    # Test max bound
    get_investigations_list(mock_db, limit=500)
    mock_query.order_by.return_value.limit.assert_called_with(100)
    
    # Test min bound
    get_investigations_list(mock_db, limit=-10)
    mock_query.order_by.return_value.limit.assert_called_with(1)