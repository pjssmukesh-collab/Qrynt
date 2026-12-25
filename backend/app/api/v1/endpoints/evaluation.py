from fastapi import APIRouter, HTTPException, status

from app.api.deps import AdminOnlyUser, AppSettings
from app.schemas.evaluation import EvaluationReportResponse, EvaluationRunRequest
from app.services.evaluation import run_benchmark_evaluation
from app.services.gemini_client import GeminiConfigurationError, GeminiGenerationError

router = APIRouter(prefix="/evaluation", tags=["Security & AI Evaluation"])


@router.post(
    "/run",
    response_model=EvaluationReportResponse,
    summary="Run security and AI benchmark evaluation suite (Admin only)",
    description="Execute deterministic offline (or optional live Gemini) benchmark & security evaluation and return structured metrics.",
)
def run_evaluation(
    request: EvaluationRunRequest,
    settings: AppSettings,
    _admin: AdminOnlyUser,
) -> EvaluationReportResponse:
    try:
        return run_benchmark_evaluation(
            use_live_gemini=request.use_live_gemini,
            save_report=request.save_report,
            settings_override=settings if request.use_live_gemini else None,
        )
    except GeminiConfigurationError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc)
        ) from exc
    except GeminiGenerationError as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY, detail=str(exc)
        ) from exc
