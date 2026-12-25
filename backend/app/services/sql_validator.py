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


_FROM_JOIN_TABLE_RE = re.compile(
    r'\b(?:from|join)\s+(?:(?:"([^"]+)"|([a-zA-Z_][a-zA-Z0-9_]*))\.)?(?:"([^"]+)"|([a-zA-Z_][a-zA-Z0-9_]*))',
    re.IGNORECASE,
)
_CTE_NAME_RE = re.compile(
    r'(?:with|,)\s+(?:"([^"]+)"|([a-zA-Z_][a-zA-Z0-9_]*))\s+as\s*\(',
    re.IGNORECASE,
)


def extract_referenced_tables(sql: str) -> list[str]:
    """Extract table names referenced in FROM/JOIN clauses, excluding CTE names."""
    cte_names = {
        (m.group(1) or m.group(2)).lower()
        for m in _CTE_NAME_RE.finditer(sql)
        if (m.group(1) or m.group(2))
    }
    tables: list[str] = []
    for match in _FROM_JOIN_TABLE_RE.finditer(sql):
        schema_part = match.group(1) or match.group(2)
        table_part = match.group(3) or match.group(4)
        if not table_part:
            continue
        if table_part.lower() in cte_names and not schema_part:
            continue
        qualified = f"{schema_part}.{table_part}" if schema_part else table_part
        if qualified not in tables:
            tables.append(qualified)
    return tables


def validate_sql_against_schema(
    raw_sql: str,
    allowed_tables: set[str] | None = None,
) -> SqlValidationResult:
    """Validate read-only SQL safety and optionally verify referenced table names."""
    base = validate_read_only_sql(raw_sql)
    if not base.is_valid:
        return base

    if not allowed_tables:
        return base

    allowed_lower = {t.lower() for t in allowed_tables}
    # Also allow bare table name if schema-qualified name is in allowed_tables
    allowed_bare = {t.split(".")[-1].lower() for t in allowed_tables}

    referenced = extract_referenced_tables(base.normalized_sql)
    unknown = [
        tbl
        for tbl in referenced
        if tbl.lower() not in allowed_lower
        and tbl.split(".")[-1].lower() not in allowed_bare
    ]
    if unknown:
        return SqlValidationResult(
            is_valid=False,
            normalized_sql=base.normalized_sql,
            errors=[
                f"Unknown or unauthorized table reference(s): {', '.join(unknown)}."
            ],
        )

    return base
