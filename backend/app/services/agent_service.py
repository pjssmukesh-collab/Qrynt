import logging
import time
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.core.config import Settings
from app.db.models.agent import AgentMessage, AgentSession
from app.db.models.user import User
from app.schemas.agent import (
    AgentAskRequest,
    AgentAskResponse,
    AgentExecuteReviewedRequest,
    AgentMessageResponse,
    AgentResultPreview,
    AgentSessionDetailResponse,
    AgentSessionSummary,
    ToolCallTrace,
)
from app.services.agent_tools import (
    AGENT_TOOL_DECLARATIONS,
    discover_relationships_tool,
    execute_sql_tool,
    generate_sql_tool,
    retrieve_relevant_schema_tool,
    validate_sql_tool,
)
from app.services.auth_service import assert_owner_or_admin, scoped_owner_id
from app.services.exceptions import IngestionValidationError, ResourceNotFoundError
from app.services.gemini_client import (
    call_gemini_with_tools,
    explain_query_results_with_gemini,
)

logger = logging.getLogger(__name__)


def _build_conversation_context(session: AgentSession, max_turns: int = 6) -> str:
    """Format recent session messages for follow-up question resolution."""
    recent = session.messages[-max_turns:]
    if not recent:
        return ""
    lines: list[str] = []
    for msg in recent:
        if msg.role == "user":
            lines.append(f"User: {msg.content}")
        else:
            sql_note = f" | SQL: {msg.generated_sql}" if msg.generated_sql else ""
            lines.append(f"Analyst: {msg.content}{sql_note}")
    return "\n".join(lines)


def _agent_system_instruction(auto_execute: bool, dialect: str) -> str:
    mode_note = (
        "After validate_sql passes, call execute_sql, then explain the returned results "
        "in clear, simple human language."
        if auto_execute
        else "After validate_sql passes, DO NOT call execute_sql. Present the generated SQL "
        "and a brief explanation so the user can review it before execution."
    )
    return (
        f"You are Qrynt, an intelligent AI data analyst working with a {dialect.upper()} database.\n"
        "Follow this workflow using your tools:\n"
        "1. Call retrieve_relevant_schema to inspect only the tables/columns relevant to the question.\n"
        "2. Call discover_relationships with the retrieved table_ids to find PK/FK JOIN paths.\n"
        "3. Call generate_sql (or formulate a read-only SELECT query) and ALWAYS call validate_sql.\n"
        f"4. {mode_note}\n"
        "5. If validate_sql or execute_sql returns an error, inspect the error and generate a corrected "
        "read-only SELECT query (never bypass validation or attempt DML/DDL).\n"
        "6. If the user asks a follow-up question, use the conversation context to refine the previous query."
    )


def _dispatch_tool(
    tool_name: str,
    args: dict[str, Any],
    db: Session,
    settings: Settings,
    state: dict[str, Any],
    auto_execute: bool,
) -> tuple[dict[str, Any], ToolCallTrace]:
    """Execute a single named agent tool and return its output and trace."""
    start = time.perf_counter()
    status: str = "success"
    result: dict[str, Any]

    if tool_name == "retrieve_relevant_schema":
        q = str(args.get("question") or state["effective_question"])
        result = retrieve_relevant_schema_tool(
            db=db,
            question=q,
            dataset_ids=state.get("dataset_ids"),
            owner_id=state.get("owner_id"),
        )
        state["schema_text"] = result.get("schema_text", "")
        state["table_ids"] = result.get("table_ids", [])
        state["allowed_table_names"] = result.get("allowed_table_names", [])
        state["allowed_columns_by_table"] = result.get("allowed_columns_by_table", {})
        state["dialect"] = result.get("dialect", state["dialect"])
        # Return concise schema payload to Gemini
        output = {
            "tables": result["tables"],
            "table_ids": result.get("table_ids", []),
            "dialect": result["dialect"],
            "summary": result["summary"],
        }
        summary = result["summary"]

    elif tool_name == "discover_relationships":
        table_ids = args.get("table_ids") or state.get("table_ids") or []
        result = discover_relationships_tool(db=db, table_ids=list(table_ids))
        state["relationships_text"] = result.get("relationships_text", "")
        output = result
        summary = result["summary"]

    elif tool_name == "generate_sql":
        q = str(args.get("question") or state["question"])
        result = generate_sql_tool(
            question=q,
            schema_text=state.get("schema_text", ""),
            relationships_text=state.get("relationships_text", ""),
            dialect=state["dialect"],
            settings=settings,
            conversation_context=state.get("conversation_context", ""),
            previous_sql=state.get("last_sql"),
            previous_error=state.get("last_error"),
        )
        state["last_sql"] = result["sql"]
        state["last_explanation"] = result.get("explanation")
        output = result
        summary = result["summary"]

    elif tool_name == "validate_sql":
        sql_arg = str(args.get("sql") or state.get("last_sql") or "")
        result = validate_sql_tool(
            sql=sql_arg,
            allowed_table_names=state.get("allowed_table_names"),
            allowed_columns_by_table=state.get("allowed_columns_by_table"),
        )
        state["last_sql"] = result["normalized_sql"] or sql_arg
        state["last_valid"] = result["is_valid"]
        if not result["is_valid"]:
            status = "blocked"
            state["last_error"] = "; ".join(result["errors"])
        else:
            state["last_error"] = None
        output = result
        summary = result["summary"]

    elif tool_name == "execute_sql":
        if not auto_execute:
            status = "blocked"
            output = {
                "success": False,
                "error": "Execution paused for user SQL review (auto_execute=false).",
                "summary": "Skipped execution until user reviews SQL.",
            }
            summary = output["summary"]
        else:
            sql_arg = str(args.get("sql") or state.get("last_sql") or "")
            try:
                result = execute_sql_tool(
                    db=db,
                    sql=sql_arg,
                    settings=settings,
                    question=state["question"],
                    explanation=state.get("last_explanation"),
                    allowed_table_names=state.get("allowed_table_names"),
                    allowed_columns_by_table=state.get("allowed_columns_by_table"),
                    owner_id=state.get("actor_user_id"),
                )
            except IngestionValidationError as exc:
                result = {
                    "success": False,
                    "error": str(exc),
                    "summary": str(exc),
                }

            if result.get("success"):
                state["executed_result"] = result
                state["last_sql"] = result["sql"]
                state["last_error"] = None
            else:
                status = "error" if "blocked" not in result.get("summary", "").lower() else "blocked"
                state["last_error"] = result.get("error", "Execution failed.")
            output = result
            summary = result.get("summary", "Executed SQL.")
    else:
        status = "error"
        output = {"error": f"Unknown tool '{tool_name}'."}
        summary = f"Unknown tool '{tool_name}'."

    elapsed_ms = round((time.perf_counter() - start) * 1000, 2)
    trace = ToolCallTrace(
        tool_name=tool_name,
        arguments=args,
        status=status,  # type: ignore[arg-type]
        summary=summary,
        duration_ms=elapsed_ms,
    )
    return output, trace


def ask_agent(
    db: Session,
    request: AgentAskRequest,
    settings: Settings,
    current_user: User | None = None,
) -> AgentAskResponse:
    """Run the AI Data Analyst agent workflow for a user question or follow-up."""
    if request.session_id:
        session = db.scalar(
            select(AgentSession)
            .options(selectinload(AgentSession.messages))
            .where(AgentSession.id == request.session_id)
        )
        if session is None:
            raise ResourceNotFoundError(
                f"Agent session '{request.session_id}' not found."
            )
        assert_owner_or_admin(session.owner_id, current_user, "agent session")
    else:
        title = request.question[:80].strip()
        session = AgentSession(
            owner_id=current_user.id if current_user else None,
            title=title,
        )
        db.add(session)
        db.flush()
        session.messages = []

    conversation_context = _build_conversation_context(session)
    effective_question = (
        f"{conversation_context}\nFollow-up: {request.question}"
        if conversation_context
        else request.question
    )

    user_msg = AgentMessage(
        session_id=session.id,
        role="user",
        content=request.question,
    )
    db.add(user_msg)
    db.flush()

    dialect = db.get_bind().dialect.name  # type: ignore[union-attr]
    state: dict[str, Any] = {
        "question": request.question,
        "effective_question": effective_question,
        "conversation_context": conversation_context,
        "dataset_ids": request.dataset_ids,
        "owner_id": scoped_owner_id(current_user),
        "actor_user_id": current_user.id if current_user else None,
        "dialect": dialect,
        "schema_text": "",
        "relationships_text": "",
        "table_ids": [],
        "allowed_table_names": [],
        "allowed_columns_by_table": {},
        "last_sql": None,
        "last_explanation": None,
        "last_valid": False,
        "last_error": None,
        "executed_result": None,
    }

    prompt_parts = []
    if conversation_context:
        prompt_parts.append(f"Conversation History:\n{conversation_context}\n")
    prompt_parts.append(f"User Question: {request.question}")
    contents: list[dict[str, Any]] = [
        {"role": "user", "parts": [{"text": "\n".join(prompt_parts)}]}
    ]

    tool_traces: list[ToolCallTrace] = []
    final_text: str | None = None
    sql_retries = 0
    system_instruction = _agent_system_instruction(request.auto_execute, dialect)

    for _step in range(settings.AGENT_MAX_STEPS):
        model_content = call_gemini_with_tools(
            contents=contents,
            system_instruction=system_instruction,
            tool_declarations=AGENT_TOOL_DECLARATIONS,
            settings=settings,
        )
        contents.append(model_content)

        parts = model_content.get("parts", [])
        function_calls = [p["functionCall"] for p in parts if "functionCall" in p]
        text_parts = [p["text"] for p in parts if "text" in p and p["text"].strip()]

        if not function_calls:
            final_text = "\n".join(text_parts).strip() if text_parts else None
            break

        response_parts: list[dict[str, Any]] = []
        for fc in function_calls:
            fc_name = str(fc.get("name", ""))
            fc_args = dict(fc.get("args") or {})

            tool_output, trace = _dispatch_tool(
                tool_name=fc_name,
                args=fc_args,
                db=db,
                settings=settings,
                state=state,
                auto_execute=request.auto_execute,
            )
            tool_traces.append(trace)

            if trace.status in ("error", "blocked") and fc_name in (
                "validate_sql",
                "execute_sql",
            ):
                sql_retries += 1

            response_parts.append(
                {
                    "functionResponse": {
                        "name": fc_name,
                        "response": {"result": tool_output},
                    }
                }
            )

        contents.append({"role": "user", "parts": response_parts})

        if sql_retries > settings.AGENT_MAX_SQL_RETRIES:
            break

    executed = state.get("executed_result")
    generated_sql = state.get("last_sql")

    if executed is not None:
        exec_status = "executed"
        row_count = executed["row_count"]
        exec_time_ms = executed["execution_time_ms"]
        error_msg = None
        result_preview = AgentResultPreview(
            columns=executed["columns"],
            rows=executed["rows"],
            row_count=executed["row_count"],
            truncated=executed["truncated"],
        ).model_dump()
        content = (
            final_text
            or state.get("last_explanation")
            or f"Executed query and returned {row_count} row(s)."
        )
    elif not request.auto_execute and generated_sql and state.get("last_valid"):
        exec_status = "pending_review"
        row_count = None
        exec_time_ms = None
        error_msg = None
        result_preview = None
        content = (
            final_text
            or state.get("last_explanation")
            or "Generated a validated read-only SQL query. Review and click Execute to run it."
        )
    else:
        exec_status = "rejected" if state.get("last_valid") is False and state.get("last_error") else "failed"
        row_count = None
        exec_time_ms = None
        error_msg = state.get("last_error") or "The agent could not complete the query."
        result_preview = None
        content = final_text or f"Unable to complete query: {error_msg}"

    assistant_msg = AgentMessage(
        session_id=session.id,
        role="assistant",
        content=content,
        generated_sql=generated_sql,
        execution_status=exec_status,
        row_count=row_count,
        execution_time_ms=exec_time_ms,
        error_message=error_msg,
        tool_calls=[t.model_dump() for t in tool_traces],
        result_preview=result_preview,
    )
    db.add(assistant_msg)
    db.commit()
    db.refresh(user_msg)
    db.refresh(assistant_msg)

    return AgentAskResponse(
        session_id=session.id,
        user_message=AgentMessageResponse.model_validate(user_msg),
        assistant_message=AgentMessageResponse.model_validate(assistant_msg),
    )


def execute_reviewed_agent_sql(
    db: Session,
    session_id: str,
    request: AgentExecuteReviewedRequest,
    settings: Settings,
    current_user: User | None = None,
) -> AgentMessageResponse:
    """Execute user-reviewed SQL for a pending_review assistant message and explain results."""
    session = db.scalar(
        select(AgentSession)
        .options(selectinload(AgentSession.messages))
        .where(AgentSession.id == session_id)
    )
    if session is None:
        raise ResourceNotFoundError(f"Agent session '{session_id}' not found.")
    assert_owner_or_admin(session.owner_id, current_user, "agent session")

    msg = db.get(AgentMessage, request.message_id)
    if msg is None or msg.session_id != session.id or msg.role != "assistant":
        raise ResourceNotFoundError(
            f"Assistant message '{request.message_id}' not found in session."
        )

    # Find preceding user question for context
    question = "User query"
    for candidate in session.messages:
        if candidate.id == msg.id:
            break
        if candidate.role == "user":
            question = candidate.content

    # Enforce the same dataset table & column restrictions as autonomous execution
    schema_scope = retrieve_relevant_schema_tool(
        db=db,
        question=question,
        max_tables=100,
        owner_id=scoped_owner_id(current_user),
    )
    allowed_table_names = schema_scope.get("allowed_table_names") or []
    allowed_columns_by_table = schema_scope.get("allowed_columns_by_table") or {}
    if not allowed_table_names:
        raise IngestionValidationError(
            "No analyzed datasets are available for SQL execution."
        )

    start = time.perf_counter()
    exec_result = execute_sql_tool(
        db=db,
        sql=request.sql,
        settings=settings,
        question=question,
        allowed_table_names=allowed_table_names,
        allowed_columns_by_table=allowed_columns_by_table,
        max_rows=request.max_rows,
        owner_id=current_user.id if current_user else None,
    )
    elapsed_tool_ms = round((time.perf_counter() - start) * 1000, 2)

    existing_traces = list(msg.tool_calls or [])
    if not exec_result.get("success"):
        err = str(exec_result.get("error", "SQL validation failed."))
        existing_traces.append(
            ToolCallTrace(
                tool_name="execute_sql",
                arguments={"sql": request.sql},
                status="blocked",
                summary=err,
                duration_ms=elapsed_tool_ms,
            ).model_dump()
        )
        msg.tool_calls = existing_traces
        msg.execution_status = "rejected"
        msg.error_message = err
        db.commit()
        raise IngestionValidationError(err)

    explanation = explain_query_results_with_gemini(
        question=question,
        sql=exec_result["sql"],
        columns=exec_result["columns"],
        rows=exec_result["rows"],
        row_count=exec_result["row_count"],
        truncated=exec_result["truncated"],
        settings=settings,
        conversation_context=_build_conversation_context(session),
    )

    existing_traces.append(
        ToolCallTrace(
            tool_name="execute_sql",
            arguments={"sql": exec_result["sql"]},
            status="success",
            summary=exec_result["summary"],
            duration_ms=elapsed_tool_ms,
        ).model_dump()
    )
    msg.generated_sql = exec_result["sql"]
    msg.content = explanation
    msg.execution_status = "executed"
    msg.row_count = exec_result["row_count"]
    msg.execution_time_ms = exec_result["execution_time_ms"]
    msg.error_message = None
    msg.tool_calls = existing_traces
    msg.result_preview = AgentResultPreview(
        columns=exec_result["columns"],
        rows=exec_result["rows"],
        row_count=exec_result["row_count"],
        truncated=exec_result["truncated"],
    ).model_dump()

    db.commit()
    db.refresh(msg)
    return AgentMessageResponse.model_validate(msg)


def list_agent_sessions(
    db: Session, current_user: User | None = None
) -> list[AgentSession]:
    stmt = select(AgentSession).order_by(AgentSession.updated_at.desc())
    owner_filter = scoped_owner_id(current_user)
    if owner_filter is not None:
        stmt = stmt.where(AgentSession.owner_id == owner_filter)
    return list(db.scalars(stmt).all())


def get_agent_session_detail(
    db: Session, session_id: str, current_user: User | None = None
) -> AgentSessionDetailResponse:
    session = db.scalar(
        select(AgentSession)
        .options(selectinload(AgentSession.messages))
        .where(AgentSession.id == session_id)
    )
    if session is None:
        raise ResourceNotFoundError(f"Agent session '{session_id}' not found.")
    assert_owner_or_admin(session.owner_id, current_user, "agent session")

    return AgentSessionDetailResponse(
        session=AgentSessionSummary.model_validate(session),
        messages=[AgentMessageResponse.model_validate(m) for m in session.messages],
    )


def delete_agent_session(
    db: Session, session_id: str, current_user: User | None = None
) -> None:
    session = db.get(AgentSession, session_id)
    if session is None:
        raise ResourceNotFoundError(f"Agent session '{session_id}' not found.")
    assert_owner_or_admin(session.owner_id, current_user, "agent session")
    db.delete(session)
    db.commit()
