from datetime import datetime
from typing import Literal

from pydantic import BaseModel


class DatabaseStatus(BaseModel):
    """Database connectivity status."""

    status: Literal["connected", "disconnected"]
    dialect: str
    detail: str | None = None


class HealthResponse(BaseModel):
    """Health-check API response schema."""

    status: Literal["ok", "degraded"]
    app_name: str
    version: str
    environment: str
    timestamp: datetime
    database: DatabaseStatus
