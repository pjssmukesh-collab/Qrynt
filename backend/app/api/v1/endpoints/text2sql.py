from fastapi import APIRouter, HTTPException, Query, status

from app.api.deps import AnyAuthenticatedUser, AppSettings, DbSession
from app.schemas.text2sql import (
    QueryHistoryListResponse,
    QueryHistoryResponse,
    SqlValidationResult,
    TextToSqlExecuteRequest,
    TextToSqlExecuteResponse,
    TextToSqlGenerateRequest,
    TextToSqlGenerateResponse,
    TextToSqlValidateRequest,
)
from app.services.exceptions import (
    AccessDeniedError,
    IngestionValidationError,
    ResourceNotFoundError,
)
from app.services.gemini_client import (
    GeminiConfigurationError,
    GeminiGenerationError,
)
from app.services.sql_validator import validate_read_only_sql
from app.services.text2sql_service import (
    execute_validated_sql,
    generate_sql_from_question,
    get_query_history_item,
    list_query_history,
)

router = APIRouter(prefix="/text2sql", tags=["Text-to-SQL"])


@router.post(
    "/generate",
    response_model=TextToSqlGenerateResponse,
    summary="Generate SQL from natural language",
    description="Translate a natural-language question into a validated read-only SQL query using Gemini without executing it.",
)
def generate_sql(
    request: TextToSqlGenerateRequest,
    db: DbSession,
    settings: AppSettings,
    current_user: AnyAuthenticatedUser,
) -> TextToSqlGenerateResponse:
    try:
        return generate_sql_from_question(
            db=db, request=request, settings=settings, current_user=current_user
        )
    except GeminiConfigurationError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=str(exc),
        ) from exc
    except GeminiGenerationError as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=str(exc),
        ) from exc
    except IngestionValidationError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc


@router.post(
    "/validate",
    response_model=SqlValidationResult,
    summary="Validate read-only SQL",
    description="Check that a SQL query is a safe, single read-only SELECT statement.",
)
def validate_sql(
    request: TextToSqlValidateRequest,
    _user: AnyAuthenticatedUser,
) -> SqlValidationResult:
    return validate_read_only_sql(request.sql)


@router.post(
    "/execute",
    response_model=TextToSqlExecuteResponse,
    summary="Execute validated read-only SQL",
    description="Strictly validate and execute a read-only SELECT query against PostgreSQL.",
)
def execute_sql(
    request: TextToSqlExecuteRequest,
    db: DbSession,
    settings: AppSettings,
    current_user: AnyAuthenticatedUser,
) -> TextToSqlExecuteResponse:
    try:
        return execute_validated_sql(
            db=db, request=request, settings=settings, current_user=current_user
        )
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


@router.get(
    "/history",
    response_model=QueryHistoryListResponse,
    summary="List Text-to-SQL query history",
)
def get_history(
    db: DbSession,
    current_user: AnyAuthenticatedUser,
    limit: int = Query(default=30, ge=1, le=100),
) -> QueryHistoryListResponse:
    items = list_query_history(db, limit=limit, current_user=current_user)
    return QueryHistoryListResponse(
        items=[QueryHistoryResponse.model_validate(item) for item in items],
        total=len(items),
    )


@router.get(
    "/history/{query_id}",
    response_model=QueryHistoryResponse,
    summary="Get Text-to-SQL query history item",
)
def get_history_item(
    query_id: str,
    db: DbSession,
    current_user: AnyAuthenticatedUser,
) -> QueryHistoryResponse:
    try:
        item = get_query_history_item(db, query_id, current_user=current_user)
        return QueryHistoryResponse.model_validate(item)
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
