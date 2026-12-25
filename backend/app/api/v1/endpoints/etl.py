from fastapi import APIRouter, HTTPException, Query, status

from app.api.deps import (
    AnalystOrAdminUser,
    AnyAuthenticatedUser,
    AppSettings,
    DbSession,
)
from app.schemas.etl import (
    DataQualitySummary,
    DatasetLineageResponse,
    EtlExecuteResponse,
    EtlJobListResponse,
    EtlJobResponse,
    EtlPreviewResponse,
    EtlTransformConfig,
)
from app.services.etl_service import (
    execute_dataset_etl,
    get_dataset_lineage,
    get_dataset_quality_profile,
    get_etl_job,
    list_etl_jobs,
    preview_dataset_etl,
)
from app.services.exceptions import (
    AccessDeniedError,
    IngestionValidationError,
    ResourceNotFoundError,
)

router = APIRouter(prefix="/etl", tags=["Data Processing & ETL"])


@router.get(
    "/datasets/{dataset_id}/profile",
    response_model=DataQualitySummary,
    summary="Inspect dataset data quality",
    description="Analyze missing values, duplicates, whitespace, and inferred column types using Pandas.",
)
def profile_dataset(
    dataset_id: str,
    db: DbSession,
    current_user: AnyAuthenticatedUser,
) -> DataQualitySummary:
    try:
        return get_dataset_quality_profile(db, dataset_id, current_user=current_user)
    except ResourceNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)
        ) from exc
    except AccessDeniedError as exc:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)
        ) from exc
    except IngestionValidationError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)
        ) from exc


@router.post(
    "/datasets/{dataset_id}/preview",
    response_model=EtlPreviewResponse,
    summary="Preview dataset before and after ETL",
    description="Apply cleaning and transformation options in memory without modifying or saving any tables.",
)
def preview_etl(
    dataset_id: str,
    config: EtlTransformConfig,
    db: DbSession,
    current_user: AnalystOrAdminUser,
) -> EtlPreviewResponse:
    try:
        return preview_dataset_etl(db, dataset_id, config, current_user=current_user)
    except ResourceNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)
        ) from exc
    except AccessDeniedError as exc:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)
        ) from exc
    except IngestionValidationError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)
        ) from exc


@router.post(
    "/datasets/{dataset_id}/process",
    response_model=EtlExecuteResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Process and store cleaned dataset",
    description="Clean, validate, and transform a dataset and store the processed version separately in PostgreSQL.",
)
def run_etl(
    dataset_id: str,
    config: EtlTransformConfig,
    db: DbSession,
    settings: AppSettings,
    current_user: AnalystOrAdminUser,
) -> EtlExecuteResponse:
    try:
        return execute_dataset_etl(
            db, dataset_id, config, settings, current_user=current_user
        )
    except ResourceNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)
        ) from exc
    except AccessDeniedError as exc:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)
        ) from exc
    except IngestionValidationError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)
        ) from exc


@router.get(
    "/datasets/{dataset_id}/lineage",
    response_model=DatasetLineageResponse,
    summary="Get dataset version lineage",
    description="Return parent dataset, processed versions, and ETL job history.",
)
def dataset_lineage(
    dataset_id: str,
    db: DbSession,
    current_user: AnyAuthenticatedUser,
) -> DatasetLineageResponse:
    try:
        return get_dataset_lineage(db, dataset_id, current_user=current_user)
    except ResourceNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)
        ) from exc
    except AccessDeniedError as exc:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)
        ) from exc


@router.get(
    "/jobs",
    response_model=EtlJobListResponse,
    summary="List ETL jobs",
)
def get_etl_jobs(
    db: DbSession,
    current_user: AnyAuthenticatedUser,
    source_dataset_id: str | None = Query(default=None),
) -> EtlJobListResponse:
    jobs = list_etl_jobs(
        db, source_dataset_id=source_dataset_id, current_user=current_user
    )
    return EtlJobListResponse(
        items=[EtlJobResponse.model_validate(job) for job in jobs],
        total=len(jobs),
    )


@router.get(
    "/jobs/{job_id}",
    response_model=EtlJobResponse,
    summary="Get ETL job details",
)
def get_etl_job_detail(
    job_id: str,
    db: DbSession,
    current_user: AnyAuthenticatedUser,
) -> EtlJobResponse:
    try:
        job = get_etl_job(db, job_id, current_user=current_user)
        return EtlJobResponse.model_validate(job)
    except ResourceNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)
        ) from exc
    except AccessDeniedError as exc:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)
        ) from exc
