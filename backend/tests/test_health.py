from unittest.mock import MagicMock

from fastapi.testclient import TestClient
from sqlalchemy.exc import OperationalError

from app.core.config import Settings, get_settings
from app.db.session import get_db
from app.main import app


def test_root_endpoint() -> None:
    """Root endpoint should return application metadata."""
    default_settings = Settings(_env_file=None)
    assert default_settings.APP_NAME == "Qrynt"
    assert default_settings.APP_VERSION == "1.0.0"

    active_settings = get_settings()
    client = TestClient(app)
    response = client.get("/")
    assert response.status_code == 200
    data = response.json()
    assert data["app"] == active_settings.APP_NAME
    assert data["version"] == active_settings.APP_VERSION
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


def test_security_headers_present() -> None:
    """API responses should include standard HTTP security headers."""
    client = TestClient(app)
    response = client.get("/")
    assert response.status_code == 200
    assert response.headers.get("x-content-type-options") == "nosniff"
    assert response.headers.get("x-frame-options") == "DENY"
    assert response.headers.get("referrer-policy") == "strict-origin-when-cross-origin"
