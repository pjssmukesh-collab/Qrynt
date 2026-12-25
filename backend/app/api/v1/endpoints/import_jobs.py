from fastapi import APIRouter, HTTPException, Query, status

from app.api.deps import AnyAuthenticatedUser, DbSession
from app.schemas.ingestion import ImportJobListResponse, ImportJobResponse, JobStatus
from app.services.exceptions import AccessDeniedError, ResourceNotFoundError
from app.services.ingestion_service import get_import_job, list_import_jobs

router = APIRouter(prefix="/import-jobs", tags=["Import Jobs"])


@router.get(
    "",
    response_model=ImportJobListResponse,
    summary="List import jobs",
)
def get_jobs(
    db: DbSession,
    current_user: AnyAuthenticatedUser,
    dataset_id: str | None = Query(default=None),
    status_filter: JobStatus | None = Query(default=None, alias="status"),
) -> ImportJobListResponse:
    jobs = list_import_jobs(
        db,
        dataset_id=dataset_id,
        status_filter=status_filter,
        current_user=current_user,
    )
    return ImportJobListResponse(
        items=[ImportJobResponse.model_validate(job) for job in jobs],
        total=len(jobs),
    )


@router.get(
    "/{job_id}",
    response_model=ImportJobResponse,
    summary="Get import job status",
)
def get_job_detail(
    job_id: str,
    db: DbSession,
    current_user: AnyAuthenticatedUser,
) -> ImportJobResponse:
    try:
        job = get_import_job(db, job_id, current_user=current_user)
        return ImportJobResponse.model_validate(job)
    except ResourceNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(exc),
        ) from exc
    except AccessDeniedError as exc:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=str(exc),
        ) from exc
