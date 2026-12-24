from unittest.mock import MagicMock

from fastapi.testclient import TestClient
from sqlalchemy.exc import OperationalError

from app.db.session import get_db
from app.main import app


def test_root_endpoint() -> None:
    """Root endpoint should return application metadata."""
    client = TestClient(app)
    response = client.get("/")
    assert response.status_code == 200
    data = response.json()
    assert data["app"] == "DataMind AI"
    assert data["health"] == "/api/v1/health"


def test_health_check_connected() -> None:
    """Health endpoint returns 200 and connected status when DB query succeeds."""
    mock_session = MagicMock()
    mock_session.execute.return_value = 1

    app.dependency_overrides[get_db] = lambda: mock_session
    try:
        client = TestClient(app)
        response = client.get("/api/v1/health")
        assert response.status_code == 200
        data = response.json()
        assert data["status"] == "ok"
        assert data["database"]["status"] == "connected"
        assert data["database"]["dialect"] == "postgresql"
    finally:
        app.dependency_overrides.clear()


def test_health_check_disconnected() -> None:
    """Health endpoint returns 503 and degraded status when DB query fails."""
    mock_session = MagicMock()
    mock_session.execute.side_effect = OperationalError("SELECT 1", {}, Exception("down"))

    app.dependency_overrides[get_db] = lambda: mock_session
    try:
        client = TestClient(app)
        response = client.get("/api/v1/health")
        assert response.status_code == 503
        data = response.json()
        assert data["status"] == "degraded"
        assert data["database"]["status"] == "disconnected"
        assert data["database"]["dialect"] == "postgresql"
    finally:
        app.dependency_overrides.clear()
