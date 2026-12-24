from fastapi import APIRouter, status
from fastapi.responses import JSONResponse

from app.api.deps import AppSettings, DbSession
from app.schemas.health import HealthResponse
from app.services.health import get_health_status

router = APIRouter(tags=["Health"])


@router.get(
    "/health",
    response_model=HealthResponse,
    summary="Health check",
    description="Verify backend service availability and PostgreSQL database connectivity.",
)
def health_check(db: DbSession, settings: AppSettings) -> JSONResponse:
    """Return service health and PostgreSQL connection status."""
    health = get_health_status(db=db, settings=settings)
    http_status = (
        status.HTTP_200_OK
        if health.status == "ok"
        else status.HTTP_503_SERVICE_UNAVAILABLE
    )
    return JSONResponse(status_code=http_status, content=health.model_dump(mode="json"))
