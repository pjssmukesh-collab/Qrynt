from datetime import datetime, timezone

from sqlalchemy.orm import Session

from app.core.config import Settings
from app.db.session import check_db_connection
from app.schemas.health import DatabaseStatus, HealthResponse


def get_health_status(db: Session, settings: Settings) -> HealthResponse:
    """Build application and PostgreSQL database health status."""
    is_connected, error_detail = check_db_connection(db)

    db_status = DatabaseStatus(
        status="connected" if is_connected else "disconnected",
        dialect="postgresql",
        detail=error_detail,
    )

    return HealthResponse(
        status="ok" if is_connected else "degraded",
        app_name=settings.APP_NAME,
        version=settings.APP_VERSION,
        environment=settings.APP_ENV,
        timestamp=datetime.now(timezone.utc),
        database=db_status,
    )
