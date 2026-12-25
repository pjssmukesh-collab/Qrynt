from datetime import date, datetime
from decimal import Decimal
import math
from typing import Any

import pandas as pd
from sqlalchemy import (
    BigInteger,
    Boolean,
    Column,
    DateTime,
    Engine,
    Float,
    MetaData,
    Table,
    Text,
    func,
    insert,
    select,
)
from sqlalchemy.types import TypeEngine

from app.schemas.ingestion import ColumnMetadata
from app.services.identifiers import deduplicate_columns


def _infer_sql_type(series: pd.Series) -> tuple[TypeEngine[Any], str]:
    """Map a Pandas Series dtype to an appropriate SQLAlchemy column type."""
    dtype = series.dtype
    if pd.api.types.is_bool_dtype(dtype):
        return Boolean(), "BOOLEAN"
    if pd.api.types.is_integer_dtype(dtype):
        return BigInteger(), "BIGINT"
    if pd.api.types.is_float_dtype(dtype):
        return Float(), "DOUBLE PRECISION"
    if pd.api.types.is_datetime64_any_dtype(dtype):
        return DateTime(timezone=True), "TIMESTAMPTZ"
    return Text(), "TEXT"


def _to_json_safe_value(value: Any) -> Any:
    """Convert Python/Pandas/NumPy values to JSON-serializable primitives."""
    if value is None:
        return None
    if isinstance(value, float) and (math.isnan(value) or math.isinf(value)):
        return None
    try:
        if pd.isna(value):
            return None
    except (TypeError, ValueError):
        pass

    if isinstance(value, pd.Timestamp):
        return value.to_pydatetime().isoformat()
    if isinstance(value, (datetime, date)):
        return value.isoformat()
    if isinstance(value, Decimal):
        return float(value)
    if isinstance(value, (bytes, bytearray)):
        return value.decode("utf-8", errors="replace")
    if hasattr(value, "item"):
        try:
            return value.item()
        except Exception:
            return str(value)
    return value


def _to_db_value(value: Any, is_datetime: bool = False) -> Any:
    """Normalize a single cell value for safe SQLAlchemy insertion."""
    if value is None:
        return None
    if isinstance(value, float) and (math.isnan(value) or math.isinf(value)):
        return None
    try:
        if pd.isna(value):
            return None
    except (TypeError, ValueError):
        pass

    if isinstance(value, pd.Timestamp):
        return value.to_pydatetime()
    if hasattr(value, "item"):
        try:
            return value.item()
        except Exception:
            return str(value)
    if not is_datetime and isinstance(value, (dict, list)):
        return str(value)
    return value


def create_and_populate_table(
    engine: Engine,
    df: pd.DataFrame,
    table_name: str,
    schema_name: str | None,
    chunk_size: int = 1000,
) -> tuple[int, list[ColumnMetadata]]:
    """Create a target table in PostgreSQL (or SQLite in tests) and bulk insert rows."""
    effective_schema = schema_name if engine.dialect.name == "postgresql" else None
    original_names = [str(col) for col in df.columns]
    sanitized_names = deduplicate_columns(original_names)

    metadata = MetaData()
    columns: list[Column[Any]] = []
    columns_meta: list[ColumnMetadata] = []
    datetime_flags: list[bool] = []

    for orig_name, safe_name in zip(original_names, sanitized_names):
        series = df[orig_name]
        sa_type, sql_label = _infer_sql_type(series)
        is_dt = pd.api.types.is_datetime64_any_dtype(series.dtype)
        datetime_flags.append(is_dt)

        has_nulls = bool(series.isna().any())
        non_null_samples = [
            _to_json_safe_value(v) for v in series.dropna().head(3).tolist()
        ]

        columns.append(Column(safe_name, sa_type, nullable=True))
        columns_meta.append(
            ColumnMetadata(
                name=safe_name,
                original_name=orig_name,
                dtype=str(series.dtype),
                sql_type=sql_label,
                nullable=has_nulls,
                sample_values=non_null_samples,
            )
        )

    target_table = Table(table_name, metadata, *columns, schema=effective_schema)

    total_rows = len(df)
    with engine.begin() as conn:
        target_table.create(bind=conn, checkfirst=False)
        for start in range(0, total_rows, chunk_size):
            chunk_df = df.iloc[start : start + chunk_size]
            batch = [
                {
                    safe_name: _to_db_value(val, is_datetime=is_dt)
                    for safe_name, val, is_dt in zip(
                        sanitized_names, row_tuple, datetime_flags
                    )
                }
                for row_tuple in chunk_df.itertuples(index=False, name=None)
            ]
            if batch:
                conn.execute(insert(target_table), batch)

    return total_rows, columns_meta


def fetch_table_preview(
    engine: Engine,
    table_name: str,
    schema_name: str | None,
    limit: int = 25,
    offset: int = 0,
) -> tuple[list[str], list[dict[str, Any]], int]:
    """Fetch sample rows and total row count from an ingested table."""
    effective_schema = schema_name if engine.dialect.name == "postgresql" else None
    metadata = MetaData()
    table = Table(table_name, metadata, schema=effective_schema, autoload_with=engine)

    with engine.connect() as conn:
        total_rows = int(conn.execute(select(func.count()).select_from(table)).scalar() or 0)
        stmt = select(table).limit(limit).offset(offset)
        result = conn.execute(stmt)
        col_names = list(result.keys())
        rows = [
            {col: _to_json_safe_value(val) for col, val in zip(col_names, row)}
            for row in result.fetchall()
        ]

    return col_names, rows, total_rows


def drop_ingested_table(
    engine: Engine, table_name: str, schema_name: str | None
) -> None:
    """Drop an ingested data table if it exists."""
    effective_schema = schema_name if engine.dialect.name == "postgresql" else None
    metadata = MetaData()
    table = Table(table_name, metadata, schema=effective_schema)
    table.drop(bind=engine, checkfirst=True)
