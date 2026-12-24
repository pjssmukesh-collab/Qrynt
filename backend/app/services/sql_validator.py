import re

from app.schemas.text2sql import SqlValidationResult

_CODE_FENCE_RE = re.compile(r"^```(?:sql)?\s*|\s*```$", re.IGNORECASE)
_SINGLE_QUOTED_RE = re.compile(r"'(?:''|[^'])*'")
_DOUBLE_QUOTED_RE = re.compile(r'"(?:""|[^"])*"')

_FORBIDDEN_KEYWORDS = (
    "insert",
    "update",
    "delete",
    "drop",
    "alter",
    "create",
    "truncate",
    "replace",
    "merge",
    "grant",
    "revoke",
    "exec",
    "execute",
    "call",
    "copy",
    "attach",
    "detach",
    "pragma",
    "vacuum",
    "reindex",
    "lock",
    "set",
    "use",
    "begin",
    "commit",
    "rollback",
    "savepoint",
    "pg_sleep",
    "pg_read_file",
    "pg_write_file",
    "pg_terminate_backend",
    "pg_cancel_backend",
    "dblink",
    "lo_import",
    "lo_export",
)

_FORBIDDEN_PATTERNS = [
    (kw, re.compile(rf"\b{kw}\b", re.IGNORECASE)) for kw in _FORBIDDEN_KEYWORDS
]
_INTO_OUTFILE_RE = re.compile(r"\binto\s+(?:outfile|dumpfile)\b", re.IGNORECASE)


def strip_sql_fences(raw_sql: str) -> str:
    """Remove optional markdown SQL code fences and trim whitespace."""
    cleaned = raw_sql.strip()
    if cleaned.startswith("```"):
        cleaned = _CODE_FENCE_RE.sub("", cleaned).strip()
    return cleaned


def _mask_quoted_segments(sql: str) -> str:
    """Replace single- and double-quoted literals with spaces for safe structural scanning."""
    masked = _SINGLE_QUOTED_RE.sub(" '' ", sql)
    masked = _DOUBLE_QUOTED_RE.sub(' "" ', masked)
    return masked


def validate_read_only_sql(raw_sql: str) -> SqlValidationResult:
    """Strictly validate that SQL is a single, read-only SELECT (or WITH ... SELECT) query."""
    cleaned = strip_sql_fences(raw_sql)
    errors: list[str] = []

    if not cleaned:
        return SqlValidationResult(
            is_valid=False,
            normalized_sql="",
            errors=["SQL query must not be empty."],
        )

    # Strip a single trailing semicolon for execution
    normalized = cleaned.rstrip()
    if normalized.endswith(";"):
        normalized = normalized[:-1].rstrip()

    if not normalized:
        return SqlValidationResult(
            is_valid=False,
            normalized_sql="",
            errors=["SQL query must not be empty."],
        )

    masked = _mask_quoted_segments(normalized)

    if "--" in masked or "/*" in masked or "*/" in masked:
        errors.append("SQL comments (-- or /* */) are not permitted.")

    if ";" in masked:
        errors.append("Multiple SQL statements are not permitted.")

    if not re.match(r"^(select|with)\b", masked, re.IGNORECASE):
        errors.append("Only read-only SELECT (or WITH ... SELECT) queries are permitted.")

    if re.match(r"^with\b", masked, re.IGNORECASE) and not re.search(
        r"\bselect\b", masked, re.IGNORECASE
    ):
        errors.append("CTE (WITH) queries must include a SELECT statement.")

    for keyword, pattern in _FORBIDDEN_PATTERNS:
        if pattern.search(masked):
            errors.append(
                f"Forbidden SQL keyword or function '{keyword.upper()}' is not allowed."
            )

    if _INTO_OUTFILE_RE.search(masked):
        errors.append("INTO OUTFILE / DUMPFILE clauses are not permitted.")

    return SqlValidationResult(
        is_valid=len(errors) == 0,
        normalized_sql=normalized,
        errors=errors,
    )
