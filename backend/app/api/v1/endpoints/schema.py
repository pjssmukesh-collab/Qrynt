from fastapi import APIRouter, HTTPException, status

from app.api.deps import AnalystOrAdminUser, AnyAuthenticatedUser, DbSession
from app.schemas.schema_metadata import (
    SchemaAnalyzeRequest,
    SchemaOverviewResponse,
    SchemaRelationshipCreateRequest,
    SchemaRelationshipResponse,
    SchemaRelationshipUpdateRequest,
    SchemaTableResponse,
    SchemaTableUpdateRequest,
)
from app.services.exceptions import (
    AccessDeniedError,
    IngestionValidationError,
    ResourceNotFoundError,
)
from app.services.schema_intelligence import (
    analyze_schemas,
    create_manual_relationship,
    get_schema_overview,
    get_schema_table,
    update_relationship_status,
    update_schema_table,
)

router = APIRouter(prefix="/schema", tags=["Schema Intelligence"])


@router.post(
    "/analyze",
    response_model=SchemaOverviewResponse,
    summary="Analyze imported dataset schemas",
    description="Discover tables, columns, primary/foreign keys, sample records, and cross-table relationships.",
)
def run_schema_analysis(
    db: DbSession,
    current_user: AnalystOrAdminUser,
    request: SchemaAnalyzeRequest | None = None,
) -> SchemaOverviewResponse:
    try:
        return analyze_schemas(db, request, current_user=current_user)
    except IngestionValidationError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)
        ) from exc


@router.get(
    "",
    response_model=SchemaOverviewResponse,
    summary="Get stored schema overview",
    description="Retrieve all analyzed tables, columns, and detected/confirmed relationships.",
)
def read_schema_overview(
    db: DbSession,
    current_user: AnyAuthenticatedUser,
) -> SchemaOverviewResponse:
    return get_schema_overview(db, current_user=current_user)


@router.get(
    "/tables/{table_id}",
    response_model=SchemaTableResponse,
    summary="Get table schema details",
)
def read_schema_table(
    table_id: str,
    db: DbSession,
    current_user: AnyAuthenticatedUser,
) -> SchemaTableResponse:
    try:
        table = get_schema_table(db, table_id, current_user=current_user)
        return SchemaTableResponse.model_validate(table)
    except ResourceNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)
        ) from exc
    except AccessDeniedError as exc:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)
        ) from exc


@router.patch(
    "/tables/{table_id}",
    response_model=SchemaTableResponse,
    summary="Update table or column descriptions",
)
def patch_schema_table(
    table_id: str,
    payload: SchemaTableUpdateRequest,
    db: DbSession,
    current_user: AnalystOrAdminUser,
) -> SchemaTableResponse:
    try:
        table = update_schema_table(
            db, table_id, payload, current_user=current_user
        )
        return SchemaTableResponse.model_validate(table)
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
    "/relationships",
    response_model=SchemaRelationshipResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create a manual relationship",
)
def add_relationship(
    payload: SchemaRelationshipCreateRequest,
    db: DbSession,
    current_user: AnalystOrAdminUser,
) -> SchemaRelationshipResponse:
    try:
        return create_manual_relationship(db, payload, current_user=current_user)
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


@router.patch(
    "/relationships/{relationship_id}",
    response_model=SchemaRelationshipResponse,
    summary="Review a detected relationship",
    description="Confirm, reject, or annotate a detected relationship.",
)
def review_relationship(
    relationship_id: str,
    payload: SchemaRelationshipUpdateRequest,
    db: DbSession,
    current_user: AnalystOrAdminUser,
) -> SchemaRelationshipResponse:
    try:
        return update_relationship_status(
            db, relationship_id, payload, current_user=current_user
        )
    except ResourceNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)
        ) from exc
    except AccessDeniedError as exc:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)
        ) from exc
