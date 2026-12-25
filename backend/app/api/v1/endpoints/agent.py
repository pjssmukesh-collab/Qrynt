from fastapi import APIRouter, HTTPException, Response, status

from app.api.deps import (
    AnalystOrAdminUser,
    AnyAuthenticatedUser,
    AppSettings,
    DbSession,
)
from app.schemas.agent import (
    AgentAskRequest,
    AgentAskResponse,
    AgentExecuteReviewedRequest,
    AgentMessageResponse,
    AgentSessionDetailResponse,
    AgentSessionListResponse,
    AgentSessionSummary,
)
from app.services.agent_service import (
    ask_agent,
    delete_agent_session,
    execute_reviewed_agent_sql,
    get_agent_session_detail,
    list_agent_sessions,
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

router = APIRouter(prefix="/agent", tags=["AI Data Analyst Agent"])


@router.post(
    "/ask",
    response_model=AgentAskResponse,
    summary="Ask the AI Data Analyst agent",
    description="Run the tool-calling AI agent workflow to discover relevant schemas/relationships, generate & validate SQL, optionally execute, and explain results.",
)
def ask_agent_endpoint(
    request: AgentAskRequest,
    db: DbSession,
    settings: AppSettings,
    current_user: AnyAuthenticatedUser,
) -> AgentAskResponse:
    try:
        return ask_agent(
            db=db, request=request, settings=settings, current_user=current_user
        )
    except ResourceNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)
        ) from exc
    except AccessDeniedError as exc:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)
        ) from exc
    except GeminiConfigurationError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc)
        ) from exc
    except GeminiGenerationError as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY, detail=str(exc)
        ) from exc
    except IngestionValidationError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)
        ) from exc


@router.post(
    "/sessions/{session_id}/execute",
    response_model=AgentMessageResponse,
    summary="Execute reviewed agent SQL",
    description="Validate and execute a reviewed SQL query in a session and generate a plain-language explanation.",
)
def execute_reviewed_endpoint(
    session_id: str,
    request: AgentExecuteReviewedRequest,
    db: DbSession,
    settings: AppSettings,
    current_user: AnyAuthenticatedUser,
) -> AgentMessageResponse:
    try:
        return execute_reviewed_agent_sql(
            db=db,
            session_id=session_id,
            request=request,
            settings=settings,
            current_user=current_user,
        )
    except ResourceNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)
        ) from exc
    except AccessDeniedError as exc:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)
        ) from exc
    except GeminiConfigurationError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc)
        ) from exc
    except IngestionValidationError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)
        ) from exc


@router.get(
    "/sessions",
    response_model=AgentSessionListResponse,
    summary="List AI Data Analyst sessions",
)
def get_sessions(
    db: DbSession,
    current_user: AnyAuthenticatedUser,
) -> AgentSessionListResponse:
    sessions = list_agent_sessions(db, current_user=current_user)
    return AgentSessionListResponse(
        items=[AgentSessionSummary.model_validate(s) for s in sessions],
        total=len(sessions),
    )


@router.get(
    "/sessions/{session_id}",
    response_model=AgentSessionDetailResponse,
    summary="Get AI Data Analyst session conversation",
)
def get_session(
    session_id: str,
    db: DbSession,
    current_user: AnyAuthenticatedUser,
) -> AgentSessionDetailResponse:
    try:
        return get_agent_session_detail(db, session_id, current_user=current_user)
    except ResourceNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)
        ) from exc
    except AccessDeniedError as exc:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)
        ) from exc


@router.delete(
    "/sessions/{session_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete AI Data Analyst session",
)
def remove_session(
    session_id: str,
    db: DbSession,
    current_user: AnalystOrAdminUser,
) -> Response:
    try:
        delete_agent_session(db, session_id, current_user=current_user)
        return Response(status_code=status.HTTP_204_NO_CONTENT)
    except ResourceNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)
        ) from exc
    except AccessDeniedError as exc:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)
        ) from exc
