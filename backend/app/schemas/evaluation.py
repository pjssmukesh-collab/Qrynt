from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field

DifficultyLevel = Literal["easy", "medium", "hard", "security"]


class EvaluationRunRequest(BaseModel):
    """Configuration for running the Qrynt security & AI evaluation suite."""

    use_live_gemini: bool = False
    save_report: bool = True


class DifficultyBreakdown(BaseModel):
    """Pass/fail statistics for a single difficulty tier."""

    total: int
    passed: int
    failed: int
    pass_rate_pct: float


class EvaluationCaseResult(BaseModel):
    """Outcome of a single benchmark or security evaluation case."""

    case_id: str
    category: str
    difficulty: DifficultyLevel
    question: str
    passed: bool
    schema_selection_ok: bool
    sql_generated: bool
    sql_executed: bool
    result_correct: bool
    unsafe_blocked: bool | None = None
    response_quality_ok: bool
    generated_sql: str | None = None
    error: str | None = None
    duration_ms: float = 0.0


class EvaluationReportResponse(BaseModel):
    """Structured evaluation report with accuracy, reliability, and security metrics."""

    generated_at: datetime
    mode: Literal["deterministic_offline", "live_gemini"]
    total_cases: int
    passed_cases: int
    failed_cases: int
    pass_rate_pct: float
    sql_generation_success_rate_pct: float
    sql_execution_success_rate_pct: float
    result_correctness_rate_pct: float
    schema_selection_accuracy_pct: float
    unsafe_sql_rejection_rate_pct: float
    ai_response_quality_rate_pct: float
    by_difficulty: dict[str, DifficultyBreakdown]
    sql_execution_failures: list[str] = Field(default_factory=list)
    incorrect_results: list[str] = Field(default_factory=list)
    security_failures: list[str] = Field(default_factory=list)
    report_json_path: str | None = None
    report_summary_path: str | None = None
    summary_text: str
    cases: list[EvaluationCaseResult]
