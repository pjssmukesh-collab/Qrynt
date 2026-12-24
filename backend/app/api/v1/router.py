from fastapi import APIRouter

from app.api.v1.endpoints import health

api_router = APIRouter()
api_router.include_router(health.router)

# Future v1 routers (e.g. ingestion, etl, text2sql, agents, analytics) will be registered here.
