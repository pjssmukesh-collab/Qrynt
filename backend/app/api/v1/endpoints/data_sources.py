from fastapi import APIRouter, HTTPException, Response, status

from app.api.deps import AppSettings, DbSession
from app.schemas.ingestion import (
    DatabaseImportRequest,
    DatabaseTablesResponse,
    DatasetResponse,
    DataSourceCreate,
    DataSourceListResponse,
    DataSourceResponse,
    DataSourceTestRequest,
    DataSourceTestResponse,
    ImportJobResponse,
    UploadImportResponse,
)
from app.services.exceptions import (
    DatabaseConnectionError,
    IngestionValidationError,
    ResourceNotFoundError,
)
from app.services.ingestion_service import (
    create_data_source,
    delete_data_source,
    get_data_source,
    get_data_source_tables,
    import_database_table,
    list_data_sources,
    test_raw_connection,
    test_saved_data_source,
)

router = APIRouter(prefix="/data-sources", tags=["Data Sources"])


@router.post(
    "/test",
    response_model=DataSourceTestResponse,
    summary="Test database connection",
    description="Test connectivity to a PostgreSQL, MySQL, or SQLite database without saving credentials.",
)
def test_connection_endpoint(
    payload: DataSourceTestRequest,
    settings: AppSettings,
) -> DataSourceTestResponse:
    return test_raw_connection(payload, settings)


@router.post(
    "",
    response_model=DataSourceResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Save database connection",
)
def create_source(
    payload: DataSourceCreate,
    db: DbSession,
    settings: AppSettings,
) -> DataSourceResponse:
    try:
        source = create_data_source(db, payload, settings)
        return DataSourceResponse.model_validate(source)
    except DatabaseConnectionError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc


@router.get(
    "",
    response_model=DataSourceListResponse,
    summary="List saved database connections",
)
def list_sources(db: DbSession) -> DataSourceListResponse:
    sources = list_data_sources(db)
    return DataSourceListResponse(
        items=[DataSourceResponse.model_validate(s) for s in sources],
        total=len(sources),
    )


@router.get(
    "/{source_id}",
    response_model=DataSourceResponse,
    summary="Get saved database connection",
)
def get_source(source_id: str, db: DbSession) -> DataSourceResponse:
    try:
        source = get_data_source(db, source_id)
        return DataSourceResponse.model_validate(source)
    except ResourceNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(exc),
        ) from exc


@router.post(
    "/{source_id}/test",
    response_model=DataSourceTestResponse,
    summary="Test saved database connection",
)
def test_saved_source(
    source_id: str,
    db: DbSession,
    settings: AppSettings,
) -> DataSourceTestResponse:
    try:
        return test_saved_data_source(db, source_id, settings)
    except ResourceNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(exc),
        ) from exc


@router.get(
    "/{source_id}/tables",
    response_model=DatabaseTablesResponse,
    summary="List tables in external database",
)
def list_source_tables(
    source_id: str,
    db: DbSession,
    settings: AppSettings,
) -> DatabaseTablesResponse:
    try:
        return get_data_source_tables(db, source_id, settings)
    except ResourceNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(exc),
        ) from exc
    except DatabaseConnectionError as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=str(exc),
        ) from exc


@router.post(
    "/{source_id}/import",
    response_model=UploadImportResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Import table from database connection",
)
def import_from_source(
    source_id: str,
    request: DatabaseImportRequest,
    db: DbSession,
    settings: AppSettings,
) -> UploadImportResponse:
    try:
        dataset, job = import_database_table(db, source_id, request, settings)
        return UploadImportResponse(
            dataset=DatasetResponse.model_validate(dataset),
            job=ImportJobResponse.model_validate(job),
        )
    except ResourceNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(exc),
        ) from exc
    except IngestionValidationError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc
    except DatabaseConnectionError as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=str(exc),
        ) from exc


@router.delete(
    "/{source_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete saved database connection",
)
def remove_source(source_id: str, db: DbSession) -> Response:
    try:
        delete_data_source(db, source_id)
        return Response(status_code=status.HTTP_204_NO_CONTENT)
    except ResourceNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(exc),
        ) from exc
