from fastapi import APIRouter

from app.api.v1.endpoints import (
    agent,
    auth,
    data_sources,
    datasets,
    etl,
    evaluation,
    health,
    import_jobs,
    schema,
    text2sql,
)

api_router = APIRouter()
api_router.include_router(health.router)
api_router.include_router(auth.router)
api_router.include_router(datasets.router)
api_router.include_router(data_sources.router)
api_router.include_router(import_jobs.router)
api_router.include_router(etl.router)
api_router.include_router(schema.router)
api_router.include_router(text2sql.router)
api_router.include_router(agent.router)
api_router.include_router(evaluation.router)

# Future v1 routers (e.g. analytics, dashboards) will be registered here.
