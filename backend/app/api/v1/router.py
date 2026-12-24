from fastapi import APIRouter

from app.api.v1.endpoints import (
    data_sources,
    datasets,
    etl,
    health,
    import_jobs,
    schema,
    text2sql,
)

api_router = APIRouter()
api_router.include_router(health.router)
api_router.include_router(datasets.router)
api_router.include_router(data_sources.router)
api_router.include_router(import_jobs.router)
api_router.include_router(etl.router)
api_router.include_router(schema.router)
api_router.include_router(text2sql.router)

# Future v1 routers (e.g. agents, analytics) will be registered here.
