from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator


class ToolCallTrace(BaseModel):
    """Structured record of a single tool invocation by the AI agent."""

    tool_name: str
    arguments: dict[str, Any] = Field(default_factory=dict)
    status: Literal["success", "error", "blocked"]
    summary: str
    duration_ms: float = 0.0


class AgentResultPreview(BaseModel):
    """Structured table results returned by an executed query."""

    columns: list[str] = Field(default_factory=list)
    rows: list[dict[str, Any]] = Field(default_factory=list)
    row_count: int = 0
    truncated: bool = False


class AgentAskRequest(BaseModel):
    """Natural-language question sent to the AI Data Analyst agent."""

    question: str = Field(min_length=3, max_length=2000)
    session_id: str | None = None
    dataset_ids: list[str] | None = None
    auto_execute: bool = True

    @field_validator("question")
    @classmethod
    def strip_question(cls, value: str) -> str:
        cleaned = value.strip()
        if len(cleaned) < 3:
            raise ValueError("Question must be at least 3 characters.")
        return cleaned


class AgentExecuteReviewedRequest(BaseModel):
    """Execute a reviewed/edited SQL query inside an existing agent session."""

    message_id: str
    sql: str = Field(min_length=1, max_length=10000)
    max_rows: int | None = Field(default=None, ge=1, le=500)


class AgentMessageResponse(BaseModel):
    """Single message in an AI Data Analyst conversation."""

    model_config = ConfigDict(from_attributes=True)

    id: str
    session_id: str
    role: Literal["user", "assistant"]
    content: str
    generated_sql: str | None = None
    execution_status: str | None = None
    row_count: int | None = None
    execution_time_ms: float | None = None
    error_message: str | None = None
    tool_calls: list[ToolCallTrace] = Field(default_factory=list)
    result_preview: AgentResultPreview | None = None
    created_at: datetime


class AgentSessionSummary(BaseModel):
    """Lightweight session metadata for listing conversations."""

    model_config = ConfigDict(from_attributes=True)

    id: str
    title: str
    created_at: datetime
    updated_at: datetime


class AgentSessionListResponse(BaseModel):
    """List of AI Data Analyst conversation sessions."""

    items: list[AgentSessionSummary]
    total: int


class AgentSessionDetailResponse(BaseModel):
    """Full conversation session with ordered messages and tool traces."""

    session: AgentSessionSummary
    messages: list[AgentMessageResponse]


class AgentAskResponse(BaseModel):
    """Response returned after an AI Data Analyst turn."""

    session_id: str
    user_message: AgentMessageResponse
    assistant_message: AgentMessageResponse
