from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

QueryStatus = Literal["generated", "executed", "failed", "rejected"]


class TextToSqlGenerateRequest(BaseModel):
    """Natural-language question to translate into a read-only SQL query."""

    question: str = Field(min_length=3, max_length=2000)
    dataset_ids: list[str] | None = None

    @field_validator("question")
    @classmethod
    def strip_question(cls, value: str) -> str:
        cleaned = value.strip()
        if len(cleaned) < 3:
            raise ValueError("Question must be at least 3 characters.")
        return cleaned


class SqlValidationResult(BaseModel):
    """Result of strict read-only SQL validation."""

    is_valid: bool
    normalized_sql: str
    errors: list[str] = Field(default_factory=list)


class TextToSqlGenerateResponse(BaseModel):
    """Generated SQL query and explanation returned for user review before execution."""

    query_id: str
    question: str
    sql: str
    explanation: str | None = None
    dialect: str
    tables_referenced: list[str] = Field(default_factory=list)
    validation: SqlValidationResult


class TextToSqlValidateRequest(BaseModel):
    """Request to validate a SQL query before execution."""

    sql: str = Field(min_length=1, max_length=10000)


class TextToSqlExecuteRequest(BaseModel):
    """Request to execute a reviewed read-only SQL query."""

    sql: str = Field(min_length=1, max_length=10000)
    query_id: str | None = None
    max_rows: int | None = Field(default=None, ge=1, le=500)


class TextToSqlExecuteResponse(BaseModel):
    """Structured read-only query results."""

    query_id: str | None = None
    sql: str
    columns: list[str]
    rows: list[dict[str, Any]]
    row_count: int
    truncated: bool = False
    execution_time_ms: float


class QueryHistoryResponse(BaseModel):
    """Saved Text-to-SQL query history entry."""

    model_config = ConfigDict(from_attributes=True)

    id: str
    owner_id: str | None = None
    question: str
    generated_sql: str
    executed_sql: str | None = None
    explanation: str | None = None
    dialect: str
    status: QueryStatus
    row_count: int | None = None
    execution_time_ms: float | None = None
    error_message: str | None = None
    created_at: datetime


class QueryHistoryListResponse(BaseModel):
    """List of recent Text-to-SQL queries."""

    items: list[QueryHistoryResponse]
    total: int
