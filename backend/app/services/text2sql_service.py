import time
from typing import Any

from sqlalchemy import Engine, select, text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session, selectinload

from app.core.config import Settings
from app.db.models.ingestion import Dataset
from app.db.models.schema_metadata import SchemaRelationship, SchemaTable
from app.db.models.text2sql import QueryHistory
from app.schemas.schema_metadata import SchemaAnalyzeRequest
from app.schemas.text2sql import (
    TextToSqlExecuteRequest,
    TextToSqlExecuteResponse,
    TextToSqlGenerateRequest,
    TextToSqlGenerateResponse,
)
from app.services.exceptions import IngestionValidationError, ResourceNotFoundError
from app.services.gemini_client import generate_sql_with_gemini
from app.services.schema_intelligence import analyze_schemas
from app.services.sql_validator import validate_read_only_sql
from app.services.table_storage import _to_json_safe_value


def _get_bind_engine(db: Session) -> Engine:
    bind = db.get_bind()
    if not isinstance(bind, Engine):
        return bind.engine
    return bind


def _qualified_table_name(table: SchemaTable, dialect: str) -> str:
    if dialect == "postgresql" and table.schema_name:
        return f'"{table.schema_name}"."{table.table_name}"'
    return f'"{table.table_name}"'


def _ensure_analyzed_tables(
    db: Session, dataset_ids: list[str] | None
) -> list[SchemaTable]:
    stmt = (
        select(SchemaTable)
        .options(selectinload(SchemaTable.columns))
        .order_by(SchemaTable.created_at.desc())
    )
    if dataset_ids:
        stmt = stmt.where(SchemaTable.dataset_id.in_(dataset_ids))
    tables = list(db.scalars(stmt).all())

    if not tables:
        # Auto-run schema discovery if completed datasets exist but haven't been analyzed yet
        ds_stmt = select(Dataset).where(Dataset.status == "completed")
        if dataset_ids:
            ds_stmt = ds_stmt.where(Dataset.id.in_(dataset_ids))
        if db.scalars(ds_stmt).first() is not None:
            analyze_schemas(
                db,
                SchemaAnalyzeRequest(dataset_ids=dataset_ids)
                if dataset_ids
                else None,
            )
            tables = list(db.scalars(stmt).all())

    return tables


def _build_schema_context(
    db: Session,
    tables: list[SchemaTable],
    dialect: str,
) -> tuple[str, list[str]]:
    lines: list[str] = []
    table_names: list[str] = []
    table_map = {t.id: t for t in tables}

    for tbl in tables:
        qname = _qualified_table_name(tbl, dialect)
        table_names.append(qname)
        desc = f" -- {tbl.description}" if tbl.description else ""
        lines.append(
            f"Table {qname} (dataset: '{tbl.display_name}', rows: {tbl.row_count}){desc}"
        )
        for col in tbl.columns:
            flags: list[str] = []
            if col.is_primary_key:
                flags.append("PK")
            if col.is_foreign_key:
                flags.append("FK")
            flag_str = f" [{'/'.join(flags)}]" if flags else ""
            samples_str = (
                f", samples={col.sample_values[:3]}" if col.sample_values else ""
            )
            lines.append(
                f"  - {col.column_name}: {col.data_type} ({col.semantic_type}){flag_str}"
                f" [unique={col.unique_count}, nulls={col.null_count}{samples_str}]"
            )
        lines.append("")

    table_ids = [t.id for t in tables]
    if table_ids:
        rels = list(
            db.scalars(
                select(SchemaRelationship).where(
                    SchemaRelationship.source_table_id.in_(table_ids),
                    SchemaRelationship.target_table_id.in_(table_ids),
                    SchemaRelationship.status != "rejected",
                )
            ).all()
        )
        if rels:
            lines.append("Relationships:")
            for rel in rels:
                src = table_map.get(rel.source_table_id)
                tgt = table_map.get(rel.target_table_id)
                if src and tgt:
                    lines.append(
                        f"  - {_qualified_table_name(src, dialect)}.{rel.source_column} "
                        f"-> {_qualified_table_name(tgt, dialect)}.{rel.target_column} "
                        f"({rel.relationship_type}, status={rel.status})"
                    )

    return "\n".join(lines).strip(), table_names


def generate_sql_from_question(
    db: Session,
    request: TextToSqlGenerateRequest,
    settings: Settings,
) -> TextToSqlGenerateResponse:
    """Build schema context, call Gemini API, validate SQL, and store query history."""
    engine = _get_bind_engine(db)
    dialect = engine.dialect.name
    tables = _ensure_analyzed_tables(db, request.dataset_ids)

    if not tables:
        raise IngestionValidationError(
            "No analyzed datasets found. Import a dataset before asking questions."
        )

    schema_context, table_names = _build_schema_context(db, tables, dialect)

    raw_sql, explanation = generate_sql_with_gemini(
        question=request.question,
        schema_context=schema_context,
        dialect=dialect,
        settings=settings,
    )

    validation = validate_read_only_sql(raw_sql)
    history = QueryHistory(
        question=request.question,
        generated_sql=validation.normalized_sql or raw_sql,
        explanation=explanation or None,
        dialect=dialect,
        status="generated" if validation.is_valid else "rejected",
        error_message="; ".join(validation.errors) if not validation.is_valid else None,
    )
    db.add(history)
    db.commit()
    db.refresh(history)

    return TextToSqlGenerateResponse(
        query_id=history.id,
        question=request.question,
        sql=validation.normalized_sql or raw_sql,
        explanation=explanation or None,
        dialect=dialect,
        tables_referenced=table_names,
        validation=validation,
    )


def execute_validated_sql(
    db: Session,
    request: TextToSqlExecuteRequest,
    settings: Settings,
) -> TextToSqlExecuteResponse:
    """Validate and execute a read-only SELECT query, returning structured results."""
    validation = validate_read_only_sql(request.sql)
    history = db.get(QueryHistory, request.query_id) if request.query_id else None

    if not validation.is_valid:
        err_msg = " ".join(validation.errors)
        if history is not None:
            history.status = "rejected"
            history.error_message = err_msg
            db.commit()
        raise IngestionValidationError(f"Unsafe or invalid SQL rejected: {err_msg}")

    max_rows = min(
        request.max_rows or settings.TEXT2SQL_MAX_ROWS,
        500,
    )
    sql_to_run = validation.normalized_sql
    engine = _get_bind_engine(db)
    start = time.perf_counter()

    try:
        if engine.dialect.name == "postgresql":
            db.execute(text("SET LOCAL TRANSACTION READ ONLY"))
            timeout_ms = settings.TEXT2SQL_TIMEOUT_SECONDS * 1000
            db.execute(text(f"SET LOCAL statement_timeout = '{timeout_ms}'"))

        # Wrap query to enforce safe row cap (+1 to detect truncation)
        bounded_sql = f"SELECT * FROM ({sql_to_run}) AS _qrynt_result LIMIT {max_rows + 1}"
        result = db.execute(text(bounded_sql))
        col_names = list(result.keys())
        fetched = result.fetchmany(max_rows + 1)
    except SQLAlchemyError as exc:
        err_msg = str(exc.__cause__ or exc).splitlines()[0][:300]
        db.rollback()
        if history is not None:
            history = db.get(QueryHistory, request.query_id)
            if history is not None:
                history.executed_sql = sql_to_run
                history.status = "failed"
                history.error_message = err_msg
                db.commit()
        raise IngestionValidationError(f"Query execution failed: {err_msg}") from exc

    elapsed_ms = round((time.perf_counter() - start) * 1000, 2)
    truncated = len(fetched) > max_rows
    rows_slice = fetched[:max_rows]
    rows: list[dict[str, Any]] = [
        {col: _to_json_safe_value(val) for col, val in zip(col_names, row)}
        for row in rows_slice
    ]

    if history is not None:
        history.executed_sql = sql_to_run
        history.status = "executed"
        history.row_count = len(rows)
        history.execution_time_ms = elapsed_ms
        history.error_message = None
        db.commit()

    return TextToSqlExecuteResponse(
        query_id=history.id if history is not None else None,
        sql=sql_to_run,
        columns=col_names,
        rows=rows,
        row_count=len(rows),
        truncated=truncated,
        execution_time_ms=elapsed_ms,
    )


def list_query_history(db: Session, limit: int = 30) -> list[QueryHistory]:
    stmt = (
        select(QueryHistory)
        .order_by(QueryHistory.created_at.desc())
        .limit(max(1, min(limit, 100)))
    )
    return list(db.scalars(stmt).all())


def get_query_history_item(db: Session, query_id: str) -> QueryHistory:
    item = db.get(QueryHistory, query_id)
    if item is None:
        raise ResourceNotFoundError(f"Query history item '{query_id}' not found.")
    return item
