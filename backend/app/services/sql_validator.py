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
_SELECT_INTO_RE = re.compile(
    r"\bselect\b[\s\S]*?\binto\s+(?:temporary\s+|temp\s+|unlogged\s+)?(?:\"|[a-zA-Z_])",
    re.IGNORECASE,
)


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

    if _SELECT_INTO_RE.search(masked):
        errors.append("SELECT INTO statements are not permitted.")

    return SqlValidationResult(
        is_valid=len(errors) == 0,
        normalized_sql=normalized,
        errors=errors,
    )


_CLAUSE_STOPWORDS = {
    "where",
    "on",
    "using",
    "inner",
    "left",
    "right",
    "full",
    "outer",
    "cross",
    "natural",
    "join",
    "group",
    "order",
    "having",
    "limit",
    "offset",
    "union",
    "intersect",
    "except",
    "set",
    "fetch",
    "for",
    "window",
    "values",
}

_IDENT = r'(?:"([^"]+)"|([a-zA-Z_][a-zA-Z0-9_]*))'
_TABLE_REF_RE = re.compile(
    rf'(?:{_IDENT}\.)?{_IDENT}(?:\s+(?:as\s+)?{_IDENT})?',
    re.IGNORECASE,
)
_FROM_OR_JOIN_RE = re.compile(r"\b(from|join)\b", re.IGNORECASE)
_CTE_NAME_RE = re.compile(
    rf'(?:with|,)\s+{_IDENT}\s+as\s*\(',
    re.IGNORECASE,
)
_QUALIFIED_COL_RE = re.compile(
    rf'{_IDENT}\s*\.\s*(?:"([^"]+)"|([a-zA-Z_][a-zA-Z0-9_]*)|(\*))'
)


def _extract_tables_and_aliases(
    sql: str,
) -> tuple[list[str], dict[str, str], set[str], set[str]]:
    """Extract referenced tables, alias->table map, schema names, and CTE names."""
    cte_names = {
        (m.group(1) or m.group(2)).lower()
        for m in _CTE_NAME_RE.finditer(sql)
        if (m.group(1) or m.group(2))
    }

    tables: list[str] = []
    alias_to_table: dict[str, str] = {}
    schemas_seen: set[str] = set()

    pos = 0
    length = len(sql)
    while pos < length:
        kw_match = _FROM_OR_JOIN_RE.search(sql, pos)
        if not kw_match:
            break
        kw = kw_match.group(1).lower()
        cursor = kw_match.end()

        while cursor < length:
            while cursor < length and sql[cursor].isspace():
                cursor += 1
            if cursor >= length or sql[cursor] == "(":
                break

            ref_match = _TABLE_REF_RE.match(sql, cursor)
            if not ref_match:
                break

            schema_part = ref_match.group(1) or ref_match.group(2)
            table_part = ref_match.group(3) or ref_match.group(4)
            alias_part = ref_match.group(5) or ref_match.group(6)

            if not table_part or table_part.lower() in _CLAUSE_STOPWORDS:
                break

            if alias_part and alias_part.lower() in _CLAUSE_STOPWORDS:
                # Don't consume a SQL keyword like WHERE/ON/JOIN as an alias
                alias_part = None
                advance_match = re.match(
                    rf'(?:{_IDENT}\.)?{_IDENT}', sql[cursor:], re.IGNORECASE
                )
                cursor += advance_match.end() if advance_match else ref_match.end() - cursor
            else:
                cursor = ref_match.end()

            is_cte = table_part.lower() in cte_names and not schema_part
            if not is_cte:
                if schema_part:
                    schemas_seen.add(schema_part.lower())
                qualified = f"{schema_part}.{table_part}" if schema_part else table_part
                if qualified not in tables:
                    tables.append(qualified)

                canonical_lower = qualified.lower()
                alias_to_table[table_part.lower()] = canonical_lower
                alias_to_table[canonical_lower] = canonical_lower
                if alias_part:
                    alias_to_table[alias_part.lower()] = canonical_lower

            if kw != "from":
                break

            while cursor < length and sql[cursor].isspace():
                cursor += 1
            if cursor < length and sql[cursor] == ",":
                cursor += 1
                continue
            break

        pos = max(cursor, kw_match.end())

    return tables, alias_to_table, schemas_seen, cte_names


def extract_referenced_tables(sql: str) -> list[str]:
    """Extract table names referenced in FROM/JOIN/comma-join clauses, excluding CTE names."""
    tables, _, _, _ = _extract_tables_and_aliases(sql)
    return tables


def validate_sql_against_schema(
    raw_sql: str,
    allowed_tables: set[str] | None = None,
    allowed_columns_by_table: dict[str, set[str]] | None = None,
) -> SqlValidationResult:
    """Validate read-only SQL safety, table references, aliases, and qualified columns."""
    base = validate_read_only_sql(raw_sql)
    if not base.is_valid:
        return base

    if not allowed_tables and not allowed_columns_by_table:
        return base

    unquoted_literals = _SINGLE_QUOTED_RE.sub(" '' ", base.normalized_sql)
    referenced, alias_to_table, schemas_seen, cte_names = _extract_tables_and_aliases(
        unquoted_literals
    )

    if allowed_tables:
        allowed_lower = {t.lower() for t in allowed_tables}
        allowed_bare = {t.split(".")[-1].lower() for t in allowed_tables}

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

    if allowed_columns_by_table:
        col_map: dict[str, set[str]] = {}
        for tbl_key, cols in allowed_columns_by_table.items():
            lowered_cols = {c.lower() for c in cols}
            col_map[tbl_key.lower()] = lowered_cols
            col_map[tbl_key.split(".")[-1].lower()] = lowered_cols

        col_errors: list[str] = []
        for match in _QUALIFIED_COL_RE.finditer(unquoted_literals):
            qualifier = (match.group(1) or match.group(2) or "").lower()
            col_name = match.group(3) or match.group(4) or match.group(5) or ""

            if not qualifier or not col_name or col_name == "*":
                continue
            # Skip schema.table references (e.g. ingested.ds_orders)
            if qualifier in schemas_seen and f"{qualifier}.{col_name.lower()}" in {
                t.lower() for t in referenced
            }:
                continue
            if qualifier in cte_names:
                continue

            if qualifier not in alias_to_table:
                col_errors.append(
                    f"Unknown table or alias '{qualifier}' in column reference '{qualifier}.{col_name}'."
                )
                continue

            canonical_table = alias_to_table[qualifier]
            known_cols = col_map.get(canonical_table) or col_map.get(
                canonical_table.split(".")[-1]
            )
            if known_cols is not None and col_name.lower() not in known_cols:
                col_errors.append(
                    f"Column '{col_name}' does not exist on table '{canonical_table}'."
                )

        if col_errors:
            return SqlValidationResult(
                is_valid=False,
                normalized_sql=base.normalized_sql,
                errors=col_errors,
            )

    return base
