import re
from typing import Any

from sqlalchemy import Engine, select
from sqlalchemy.orm import Session, selectinload

from app.core.config import Settings
from app.db.models.ingestion import Dataset
from app.db.models.schema_metadata import SchemaRelationship, SchemaTable
from app.db.models.text2sql import QueryHistory
from app.schemas.schema_metadata import SchemaAnalyzeRequest
from app.schemas.text2sql import TextToSqlExecuteRequest
from app.services.gemini_client import generate_sql_with_gemini
from app.services.schema_intelligence import analyze_schemas
from app.services.sql_validator import validate_sql_against_schema
from app.services.text2sql_service import execute_validated_sql

_TOKEN_RE = re.compile(r"[a-z0-9_]+")
_STOPWORDS = {
    "the",
    "a",
    "an",
    "of",
    "in",
    "on",
    "for",
    "to",
    "by",
    "and",
    "or",
    "with",
    "show",
    "me",
    "all",
    "top",
    "get",
    "list",
    "find",
    "what",
    "is",
    "are",
    "how",
    "many",
    "much",
    "from",
    "only",
    "data",
}


def _get_bind_engine(db: Session) -> Engine:
    bind = db.get_bind()
    if not isinstance(bind, Engine):
        return bind.engine
    return bind


def _qualified_name(table: SchemaTable, dialect: str) -> str:
    if dialect == "postgresql" and table.schema_name:
        return f'"{table.schema_name}"."{table.table_name}"'
    return f'"{table.table_name}"'


def _tokenize(text: str) -> set[str]:
    tokens = set(_TOKEN_RE.findall(text.lower()))
    expanded: set[str] = set()
    for tok in tokens:
        if tok in _STOPWORDS or len(tok) < 2:
            continue
        expanded.add(tok)
        if tok.endswith("s") and len(tok) > 3:
            expanded.add(tok[:-1])
    return expanded


def _score_table(table: SchemaTable, query_tokens: set[str]) -> int:
    if not query_tokens:
        return 1
    score = 0
    table_tokens = _tokenize(
        f"{table.display_name} {table.table_name} {table.description or ''}"
    )
    score += 4 * len(query_tokens & table_tokens)
    for col in table.columns:
        col_tokens = _tokenize(f"{col.column_name} {col.description or ''}")
        score += 2 * len(query_tokens & col_tokens)
    return score


def retrieve_relevant_schema_tool(
    db: Session,
    question: str,
    dataset_ids: list[str] | None = None,
    max_tables: int = 6,
    owner_id: str | None = None,
) -> dict[str, Any]:
    """Tool 1: Retrieve only the relevant database tables, columns, and types for a question."""
    stmt = (
        select(SchemaTable)
        .options(selectinload(SchemaTable.columns))
        .order_by(SchemaTable.created_at.desc())
    )
    if owner_id is not None:
        owned_ds_ids = select(Dataset.id).where(Dataset.owner_id == owner_id)
        stmt = stmt.where(SchemaTable.dataset_id.in_(owned_ds_ids))
    if dataset_ids:
        stmt = stmt.where(SchemaTable.dataset_id.in_(dataset_ids))
    all_tables = list(db.scalars(stmt).all())

    if not all_tables:
        ds_stmt = select(Dataset).where(Dataset.status == "completed")
        if owner_id is not None:
            ds_stmt = ds_stmt.where(Dataset.owner_id == owner_id)
        if dataset_ids:
            ds_stmt = ds_stmt.where(Dataset.id.in_(dataset_ids))
        if db.scalars(ds_stmt).first() is not None:
            from app.db.models.user import User

            fake_user = db.get(User, owner_id) if owner_id else None
            analyze_schemas(
                db,
                SchemaAnalyzeRequest(dataset_ids=dataset_ids)
                if dataset_ids
                else None,
                current_user=fake_user,
            )
            all_tables = list(db.scalars(stmt).all())

    if not all_tables:
        return {
            "tables": [],
            "allowed_table_names": [],
            "schema_text": "",
            "dialect": _get_bind_engine(db).dialect.name,
            "summary": "No analyzed datasets found in the database.",
        }

    query_tokens = _tokenize(question)
    scored = sorted(
        all_tables,
        key=lambda t: (_score_table(t, query_tokens), t.row_count),
        reverse=True,
    )

    # Keep tables with positive score (or top max_tables if none matched explicitly)
    positive = [t for t in scored if _score_table(t, query_tokens) > 0]
    selected = (positive or scored)[:max_tables]

    # Include 1-hop related tables via non-rejected SchemaRelationship so JOINs never miss target tables
    selected_ids = {t.id for t in selected}
    table_by_id = {t.id: t for t in all_tables}
    rels = list(
        db.scalars(
            select(SchemaRelationship).where(
                SchemaRelationship.status != "rejected",
                (SchemaRelationship.source_table_id.in_(selected_ids))
                | (SchemaRelationship.target_table_id.in_(selected_ids)),
            )
        ).all()
    )
    for rel in rels:
        if len(selected) >= max_tables + 2:
            break
        for neighbor_id in (rel.source_table_id, rel.target_table_id):
            if neighbor_id not in selected_ids and neighbor_id in table_by_id:
                selected.append(table_by_id[neighbor_id])
                selected_ids.add(neighbor_id)

    dialect = _get_bind_engine(db).dialect.name
    allowed_names: list[str] = []
    allowed_columns_by_table: dict[str, list[str]] = {}
    schema_lines: list[str] = []
    tables_payload: list[dict[str, Any]] = []

    for tbl in selected:
        qname = _qualified_name(tbl, dialect)
        canonical_name = (
            f"{tbl.schema_name}.{tbl.table_name}"
            if dialect == "postgresql" and tbl.schema_name
            else tbl.table_name
        )
        allowed_names.append(canonical_name)
        allowed_columns_by_table[canonical_name] = [c.column_name for c in tbl.columns]
        schema_lines.append(
            f"Table {qname} (dataset: '{tbl.display_name}', rows: {tbl.row_count})"
        )
        cols_info: list[dict[str, Any]] = []
        for col in tbl.columns:
            flags = []
            if col.is_primary_key:
                flags.append("PK")
            if col.is_foreign_key:
                flags.append("FK")
            flag_str = f" [{'/'.join(flags)}]" if flags else ""
            samples = col.sample_values[:3] if col.sample_values else []
            schema_lines.append(
                f"  - {col.column_name}: {col.data_type} ({col.semantic_type}){flag_str}"
                f" [unique={col.unique_count}, nulls={col.null_count}, samples={samples}]"
            )
            cols_info.append(
                {
                    "name": col.column_name,
                    "data_type": col.data_type,
                    "semantic_type": col.semantic_type,
                    "is_primary_key": col.is_primary_key,
                    "is_foreign_key": col.is_foreign_key,
                }
            )
        schema_lines.append("")
        tables_payload.append(
            {
                "id": tbl.id,
                "display_name": tbl.display_name,
                "table_name": tbl.table_name,
                "qualified_name": qname,
                "row_count": tbl.row_count,
                "columns": cols_info,
            }
        )

    return {
        "tables": tables_payload,
        "table_ids": [t.id for t in selected],
        "allowed_table_names": allowed_names,
        "allowed_columns_by_table": allowed_columns_by_table,
        "schema_text": "\n".join(schema_lines).strip(),
        "dialect": dialect,
        "summary": f"Retrieved {len(selected)} relevant table(s) out of {len(all_tables)} available.",
    }


def discover_relationships_tool(
    db: Session,
    table_ids: list[str],
) -> dict[str, Any]:
    """Tool 2: Discover primary/foreign key relationships and JOIN paths between tables."""
    if not table_ids:
        return {"relationships": [], "relationships_text": "", "summary": "No tables provided."}

    tables = list(
        db.scalars(select(SchemaTable).where(SchemaTable.id.in_(table_ids))).all()
    )
    table_map = {t.id: t for t in tables}
    dialect = _get_bind_engine(db).dialect.name

    rels = list(
        db.scalars(
            select(SchemaRelationship).where(
                SchemaRelationship.source_table_id.in_(table_ids),
                SchemaRelationship.target_table_id.in_(table_ids),
                SchemaRelationship.status != "rejected",
            )
        ).all()
    )

    rel_items: list[dict[str, Any]] = []
    lines: list[str] = []
    for rel in rels:
        src = table_map.get(rel.source_table_id)
        tgt = table_map.get(rel.target_table_id)
        if not src or not tgt:
            continue
        src_q = _qualified_name(src, dialect)
        tgt_q = _qualified_name(tgt, dialect)
        lines.append(
            f"  - {src_q}.{rel.source_column} -> {tgt_q}.{rel.target_column} "
            f"({rel.relationship_type}, confidence={rel.confidence}, status={rel.status})"
        )
        rel_items.append(
            {
                "source_table": src.table_name,
                "source_column": rel.source_column,
                "target_table": tgt.table_name,
                "target_column": rel.target_column,
                "relationship_type": rel.relationship_type,
                "confidence": rel.confidence,
            }
        )

    rel_text = "Relationships:\n" + "\n".join(lines) if lines else "No cross-table relationships detected."
    return {
        "relationships": rel_items,
        "relationships_text": rel_text,
        "summary": f"Found {len(rel_items)} relationship(s) for JOIN planning.",
    }


def generate_sql_tool(
    question: str,
    schema_text: str,
    relationships_text: str,
    dialect: str,
    settings: Settings,
    conversation_context: str = "",
    previous_sql: str | None = None,
    previous_error: str | None = None,
) -> dict[str, Any]:
    """Tool 3: Generate a read-only SQL query using Gemini and the retrieved schema/relationships."""
    combined_context = schema_text
    if relationships_text:
        combined_context += f"\n\n{relationships_text}"
    if conversation_context:
        combined_context += f"\n\nRecent Conversation Context (for follow-up resolution):\n{conversation_context}"

    prompt_question = question
    if previous_error and previous_sql:
        prompt_question = (
            f"{question}\n\n"
            f"The previous SQL attempt failed:\n"
            f"Previous SQL: {previous_sql}\n"
            f"Error: {previous_error}\n"
            "Generate a corrected read-only SELECT query that fixes this error."
        )

    sql, explanation = generate_sql_with_gemini(
        question=prompt_question,
        schema_context=combined_context,
        dialect=dialect,
        settings=settings,
    )
    return {
        "sql": sql,
        "explanation": explanation,
        "summary": "Generated candidate SQL query via Gemini.",
    }


def validate_sql_tool(
    sql: str,
    allowed_table_names: list[str] | None = None,
    allowed_columns_by_table: dict[str, list[str]] | None = None,
) -> dict[str, Any]:
    """Tool 4: Strictly validate read-only SELECT safety, table references, and qualified columns."""
    allowed_set = set(allowed_table_names) if allowed_table_names else None
    cols_map = (
        {k: set(v) for k, v in allowed_columns_by_table.items()}
        if allowed_columns_by_table
        else None
    )
    result = validate_sql_against_schema(
        sql,
        allowed_tables=allowed_set,
        allowed_columns_by_table=cols_map,
    )
    return {
        "is_valid": result.is_valid,
        "normalized_sql": result.normalized_sql,
        "errors": result.errors,
        "summary": (
            "SQL passed strict read-only validation."
            if result.is_valid
            else f"SQL validation failed: {'; '.join(result.errors)}"
        ),
    }


def execute_sql_tool(
    db: Session,
    sql: str,
    settings: Settings,
    question: str | None = None,
    explanation: str | None = None,
    allowed_table_names: list[str] | None = None,
    allowed_columns_by_table: dict[str, list[str]] | None = None,
    max_rows: int | None = None,
    owner_id: str | None = None,
) -> dict[str, Any]:
    """Tool 5: Execute strictly validated read-only SQL and log to QueryHistory."""
    cols_map = (
        {k: set(v) for k, v in allowed_columns_by_table.items()}
        if allowed_columns_by_table
        else None
    )
    validation = validate_sql_against_schema(
        sql,
        allowed_tables=set(allowed_table_names) if allowed_table_names else None,
        allowed_columns_by_table=cols_map,
    )
    if not validation.is_valid:
        return {
            "success": False,
            "error": "; ".join(validation.errors),
            "summary": "Execution blocked by SQL validator.",
        }

    history = QueryHistory(
        owner_id=owner_id,
        question=question or "AI Agent Query",
        generated_sql=validation.normalized_sql,
        explanation=explanation,
        dialect=_get_bind_engine(db).dialect.name,
        status="generated",
    )
    db.add(history)
    db.commit()
    db.refresh(history)

    from app.db.models.user import User

    acting_user = db.get(User, owner_id) if owner_id else None
    exec_res = execute_validated_sql(
        db=db,
        request=TextToSqlExecuteRequest(
            sql=validation.normalized_sql,
            query_id=history.id,
            max_rows=max_rows,
        ),
        settings=settings,
        current_user=acting_user,
    )
    return {
        "success": True,
        "query_id": exec_res.query_id,
        "sql": exec_res.sql,
        "columns": exec_res.columns,
        "rows": exec_res.rows,
        "row_count": exec_res.row_count,
        "truncated": exec_res.truncated,
        "execution_time_ms": exec_res.execution_time_ms,
        "summary": f"Executed query in {exec_res.execution_time_ms} ms ({exec_res.row_count} row(s)).",
    }


AGENT_TOOL_DECLARATIONS: list[dict[str, Any]] = [
    {
        "name": "retrieve_relevant_schema",
        "description": "Retrieve only the relevant database tables, columns, and data types for the user's question.",
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "question": {
                    "type": "STRING",
                    "description": "The user question or keywords to match relevant tables.",
                }
            },
            "required": ["question"],
        },
    },
    {
        "name": "discover_relationships",
        "description": "Discover primary/foreign key relationships and JOIN paths between retrieved tables.",
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "table_ids": {
                    "type": "ARRAY",
                    "items": {"type": "STRING"},
                    "description": "List of table IDs returned by retrieve_relevant_schema.",
                }
            },
            "required": ["table_ids"],
        },
    },
    {
        "name": "generate_sql",
        "description": "Generate a read-only SELECT SQL query using Gemini, retrieved schema, and relationships.",
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "question": {
                    "type": "STRING",
                    "description": "Natural-language question (incorporating any follow-up context).",
                }
            },
            "required": ["question"],
        },
    },
    {
        "name": "validate_sql",
        "description": "Strictly validate that the SQL query is read-only SELECT/WITH and references valid tables.",
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "sql": {
                    "type": "STRING",
                    "description": "The SQL query to validate.",
                }
            },
            "required": ["sql"],
        },
    },
    {
        "name": "execute_sql",
        "description": "Execute a validated read-only SELECT query and return structured rows.",
        "parameters": {
            "type": "OBJECT",
            "properties": {
                "sql": {
                    "type": "STRING",
                    "description": "The validated SELECT SQL query to execute.",
                }
            },
            "required": ["sql"],
        },
    },
]
