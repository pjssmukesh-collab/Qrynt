from fastapi import APIRouter, File, Form, HTTPException, Query, Response, UploadFile, status

from app.api.deps import (
    AdminOnlyUser,
    AnalystOrAdminUser,
    AnyAuthenticatedUser,
    AppSettings,
    DbSession,
)
from app.schemas.ingestion import (
    DatasetListResponse,
    DatasetOwnerUpdateRequest,
    DatasetPreviewResponse,
    DatasetResponse,
    ExcelSheetsResponse,
    ImportJobResponse,
    UploadImportResponse,
)
from app.services.exceptions import (
    AccessDeniedError,
    FileTooLargeError,
    IngestionValidationError,
    ResourceNotFoundError,
)
from app.services.file_parser import read_excel_sheet_names, validate_file_upload
from app.services.ingestion_service import (
    assign_dataset_owner,
    delete_dataset,
    get_dataset,
    get_dataset_preview,
    import_uploaded_file,
    list_datasets,
)

router = APIRouter(prefix="/datasets", tags=["Datasets"])


@router.post(
    "/excel-sheets",
    response_model=ExcelSheetsResponse,
    summary="List Excel sheets",
    description="Inspect sheet names in an uploaded Excel workbook (.xlsx or .xls) before importing.",
)
async def inspect_excel_sheets(
    settings: AppSettings,
    _user: AnalystOrAdminUser,
    file: UploadFile = File(...),
) -> ExcelSheetsResponse:
    filename = file.filename or ""
    content = await file.read()
    try:
        validate_file_upload(filename, content, settings.max_upload_size_bytes)
        sheets = read_excel_sheet_names(content, filename)
        return ExcelSheetsResponse(filename=filename, sheets=sheets)
    except FileTooLargeError as exc:
        raise HTTPException(
            status_code=status.HTTP_413_CONTENT_TOO_LARGE,
            detail=str(exc),
        ) from exc
    except IngestionValidationError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc


@router.post(
    "/upload",
    response_model=UploadImportResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Upload CSV or Excel file",
    description="Validate, parse with Pandas, and import a CSV or Excel file into PostgreSQL.",
)
async def upload_dataset(
    db: DbSession,
    settings: AppSettings,
    current_user: AnalystOrAdminUser,
    file: UploadFile = File(...),
    dataset_name: str | None = Form(default=None),
    sheet_name: str | None = Form(default=None),
) -> UploadImportResponse:
    filename = file.filename or ""
    content = await file.read()
    try:
        dataset, job = import_uploaded_file(
            db=db,
            filename=filename,
            content=content,
            settings=settings,
            dataset_name=dataset_name,
            sheet_name=sheet_name or None,
            owner_id=current_user.id if current_user else None,
        )
        return UploadImportResponse(
            dataset=DatasetResponse.model_validate(dataset),
            job=ImportJobResponse.model_validate(job),
        )
    except FileTooLargeError as exc:
        raise HTTPException(
            status_code=status.HTTP_413_CONTENT_TOO_LARGE,
            detail=str(exc),
        ) from exc
    except IngestionValidationError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc


@router.get(
    "",
    response_model=DatasetListResponse,
    summary="List imported datasets",
)
def get_datasets(
    db: DbSession,
    current_user: AnyAuthenticatedUser,
) -> DatasetListResponse:
    items = list_datasets(db, current_user=current_user)
    return DatasetListResponse(
        items=[DatasetResponse.model_validate(item) for item in items],
        total=len(items),
    )


@router.get(
    "/{dataset_id}",
    response_model=DatasetResponse,
    summary="Get dataset details",
)
def get_dataset_detail(
    dataset_id: str,
    db: DbSession,
    current_user: AnyAuthenticatedUser,
) -> DatasetResponse:
    try:
        dataset = get_dataset(db, dataset_id, current_user=current_user)
        return DatasetResponse.model_validate(dataset)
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


@router.get(
    "/{dataset_id}/preview",
    response_model=DatasetPreviewResponse,
    summary="Preview dataset rows",
)
def preview_dataset(
    dataset_id: str,
    db: DbSession,
    settings: AppSettings,
    current_user: AnyAuthenticatedUser,
    limit: int = Query(default=25, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
) -> DatasetPreviewResponse:
    try:
        return get_dataset_preview(
            db=db,
            dataset_id=dataset_id,
            limit=limit,
            offset=offset,
            settings=settings,
            current_user=current_user,
        )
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
    except IngestionValidationError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc


@router.patch(
    "/{dataset_id}/owner",
    response_model=DatasetResponse,
    summary="Assign dataset owner (Admin only)",
)
def update_dataset_owner(
    dataset_id: str,
    payload: DatasetOwnerUpdateRequest,
    db: DbSession,
    _admin: AdminOnlyUser,
) -> DatasetResponse:
    try:
        dataset = assign_dataset_owner(db, dataset_id, payload.owner_id)
        return DatasetResponse.model_validate(dataset)
    except ResourceNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(exc),
        ) from exc


@router.delete(
    "/{dataset_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete dataset",
)
def remove_dataset(
    dataset_id: str,
    db: DbSession,
    current_user: AnalystOrAdminUser,
) -> Response:
    try:
        delete_dataset(db, dataset_id, current_user=current_user)
        return Response(status_code=status.HTTP_204_NO_CONTENT)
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
