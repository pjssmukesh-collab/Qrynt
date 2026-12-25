import json
import logging
from typing import Any

import httpx

from app.core.config import Settings
from app.services.exceptions import IngestionValidationError

logger = logging.getLogger(__name__)

_GEMINI_API_BASE = "https://generativelanguage.googleapis.com/v1beta/models"


class GeminiConfigurationError(IngestionValidationError):
    """Raised when Gemini API credentials are missing or invalid."""


class GeminiGenerationError(IngestionValidationError):
    """Raised when Gemini API fails to return a valid SQL response."""


def generate_sql_with_gemini(
    question: str,
    schema_context: str,
    dialect: str,
    settings: Settings,
) -> tuple[str, str]:
    """Call Gemini REST API to translate a natural-language question into SQL."""
    api_key = (settings.GEMINI_API_KEY or "").strip()
    if not api_key:
        raise GeminiConfigurationError(
            "GEMINI_API_KEY is not configured in backend/.env. "
            "Add your Gemini API key to use Text-to-SQL."
        )

    system_instruction = (
        f"You are an expert {dialect.upper()} SQL assistant for DataMind AI.\n"
        "Generate a single, accurate, read-only SELECT query that answers the user's question "
        "using ONLY the tables, columns, and relationships provided in the schema below.\n"
        "Rules:\n"
        "1. Output ONLY valid JSON with keys: \"sql\" (string) and \"explanation\" (concise string).\n"
        "2. Use ONLY SELECT (or WITH ... SELECT). Never use INSERT, UPDATE, DELETE, DROP, ALTER, CREATE, or comments.\n"
        "3. Use exact table and schema names from the schema context (quote identifiers if needed).\n"
        "4. Include a reasonable LIMIT (e.g. LIMIT 100) unless the query is an aggregation returning few rows.\n"
        f"5. Google Cloud Project context: {settings.GOOGLE_CLOUD_PROJECT_ID}."
    )

    user_prompt = (
        f"Database Dialect: {dialect}\n\n"
        f"Database Schema:\n{schema_context}\n\n"
        f"User Question:\n{question}"
    )

    payload: dict[str, Any] = {
        "system_instruction": {"parts": [{"text": system_instruction}]},
        "contents": [{"role": "user", "parts": [{"text": user_prompt}]}],
        "generationConfig": {
            "temperature": 0.1,
            "responseMimeType": "application/json",
        },
    }

    url = f"{_GEMINI_API_BASE}/{settings.GEMINI_MODEL}:generateContent"
    headers = {
        "Content-Type": "application/json",
        "x-goog-api-key": api_key,
    }

    try:
        with httpx.Client(timeout=30.0) as client:
            response = client.post(url, headers=headers, json=payload)
    except httpx.HTTPError as exc:
        logger.warning("Gemini API network error: %s", exc)
        raise GeminiGenerationError(
            f"Unable to reach Gemini API: {exc}"
        ) from exc

    if response.status_code >= 400:
        detail = response.text[:300]
        logger.warning(
            "Gemini API returned status %s: %s", response.status_code, detail
        )
        raise GeminiGenerationError(
            f"Gemini API error ({response.status_code}): check GEMINI_API_KEY and model '{settings.GEMINI_MODEL}'."
        )

    try:
        body = response.json()
        text = body["candidates"][0]["content"]["parts"][0]["text"]
        parsed = json.loads(text)
        sql = str(parsed.get("sql", "")).strip()
        explanation = str(parsed.get("explanation", "")).strip()
    except (KeyError, IndexError, TypeError, json.JSONDecodeError) as exc:
        logger.warning("Unexpected Gemini response format: %s", exc)
        raise GeminiGenerationError(
            "Gemini API returned an unexpected response format."
        ) from exc

    if not sql:
        raise GeminiGenerationError("Gemini API did not return a SQL query.")

    return sql, explanation


def call_gemini_with_tools(
    contents: list[dict[str, Any]],
    system_instruction: str,
    tool_declarations: list[dict[str, Any]],
    settings: Settings,
) -> dict[str, Any]:
    """Call Gemini REST API with native functionDeclarations tool calling."""
    api_key = (settings.GEMINI_API_KEY or "").strip()
    if not api_key:
        raise GeminiConfigurationError(
            "GEMINI_API_KEY is not configured in backend/.env. "
            "Add your Gemini API key to use the AI Data Analyst agent."
        )

    payload: dict[str, Any] = {
        "system_instruction": {"parts": [{"text": system_instruction}]},
        "contents": contents,
        "tools": [{"functionDeclarations": tool_declarations}],
        "generationConfig": {"temperature": 0.1},
    }

    url = f"{_GEMINI_API_BASE}/{settings.GEMINI_MODEL}:generateContent"
    headers = {
        "Content-Type": "application/json",
        "x-goog-api-key": api_key,
    }

    try:
        with httpx.Client(timeout=45.0) as client:
            response = client.post(url, headers=headers, json=payload)
    except httpx.HTTPError as exc:
        logger.warning("Gemini tool-calling network error: %s", exc)
        raise GeminiGenerationError(
            f"Unable to reach Gemini API: {exc}"
        ) from exc

    if response.status_code >= 400:
        detail = response.text[:300]
        logger.warning(
            "Gemini tool-calling returned status %s: %s", response.status_code, detail
        )
        raise GeminiGenerationError(
            f"Gemini API error ({response.status_code}): check GEMINI_API_KEY and model '{settings.GEMINI_MODEL}'."
        )

    try:
        body = response.json()
        return body["candidates"][0]["content"]
    except (KeyError, IndexError, TypeError) as exc:
        logger.warning("Unexpected Gemini tool-calling response: %s", exc)
        raise GeminiGenerationError(
            "Gemini API returned an unexpected response format."
        ) from exc


def explain_query_results_with_gemini(
    question: str,
    sql: str,
    columns: list[str],
    rows: list[dict[str, Any]],
    row_count: int,
    truncated: bool,
    settings: Settings,
    conversation_context: str = "",
) -> str:
    """Use Gemini to summarize SQL query results in clear, human-friendly language."""
    api_key = (settings.GEMINI_API_KEY or "").strip()
    if not api_key:
        raise GeminiConfigurationError(
            "GEMINI_API_KEY is not configured in backend/.env."
        )

    sample_rows = rows[:20]
    prompt = (
        "You are Qrynt, an intelligent AI data analyst. "
        "Explain the SQL query results below in clear, concise, non-technical language "
        "that directly answers the user's question. Mention key numbers, top items, or "
        "empty results accurately without inventing data.\n\n"
    )
    if conversation_context:
        prompt += f"Recent Conversation:\n{conversation_context}\n\n"
    prompt += (
        f"User Question: {question}\n"
        f"Executed SQL: {sql}\n"
        f"Returned Columns: {columns}\n"
        f"Total Returned Rows: {row_count} (truncated={truncated})\n"
        f"Rows (up to 20): {json.dumps(sample_rows, default=str)}"
    )

    payload: dict[str, Any] = {
        "contents": [{"role": "user", "parts": [{"text": prompt}]}],
        "generationConfig": {"temperature": 0.2},
    }

    url = f"{_GEMINI_API_BASE}/{settings.GEMINI_MODEL}:generateContent"
    headers = {
        "Content-Type": "application/json",
        "x-goog-api-key": api_key,
    }

    try:
        with httpx.Client(timeout=30.0) as client:
            response = client.post(url, headers=headers, json=payload)
        if response.status_code >= 400:
            raise GeminiGenerationError(
                f"Gemini API error ({response.status_code}) while explaining results."
            )
        body = response.json()
        return str(body["candidates"][0]["content"]["parts"][0]["text"]).strip()
    except GeminiGenerationError:
        raise
    except Exception as exc:
        logger.warning("Failed to explain results with Gemini: %s", exc)
        return (
            f"Query executed successfully and returned {row_count} row(s) "
            f"across columns: {', '.join(columns)}."
        )
