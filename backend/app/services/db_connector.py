from dataclasses import dataclass
import logging
import time

import pandas as pd
from sqlalchemy import Engine, MetaData, Table, create_engine, inspect, select, text
from sqlalchemy.engine import URL
from sqlalchemy.exc import SQLAlchemyError

from app.schemas.ingestion import (
    DatabaseTableColumn,
    DatabaseTableInfo,
    DataSourceTestResponse,
    DbType,
)
from app.services.exceptions import DatabaseConnectionError

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class ConnectionConfig:
    """Resolved connection configuration for an external database."""

    db_type: DbType
    database_name: str
    host: str | None = None
    port: int | None = None
    username: str | None = None
    password: str | None = None
    ssl_mode: str | None = None
    connect_timeout_seconds: int = 10


def _build_engine(config: ConnectionConfig) -> Engine:
    """Create a short-lived SQLAlchemy engine safely using URL.create."""
    connect_args: dict[str, object] = {}
    query: dict[str, str] = {}

    if config.db_type == "postgresql":
        driver = "postgresql+psycopg"
        connect_args["connect_timeout"] = config.connect_timeout_seconds
        if config.ssl_mode:
            query["sslmode"] = config.ssl_mode
        url = URL.create(
            drivername=driver,
            username=config.username,
            password=config.password,
            host=config.host,
            port=config.port,
            database=config.database_name,
            query=query,
        )
    elif config.db_type == "mysql":
        driver = "mysql+pymysql"
        connect_args["connect_timeout"] = config.connect_timeout_seconds
        if config.ssl_mode == "require":
            connect_args["ssl"] = {"ssl_mode": "REQUIRED"}
        url = URL.create(
            drivername=driver,
            username=config.username,
            password=config.password,
            host=config.host,
            port=config.port,
            database=config.database_name,
        )
    elif config.db_type == "sqlite":
        url = URL.create(
            drivername="sqlite",
            database=config.database_name,
        )
    else:
        raise DatabaseConnectionError(f"Unsupported database type: {config.db_type}")

    return create_engine(url, pool_pre_ping=True, connect_args=connect_args)


def _safe_error_message(exc: Exception, password: str | None) -> str:
    """Format a database error message without leaking credentials."""
    raw = str(exc).strip()
    if password:
        raw = raw.replace(password, "***")
    # Keep first line / concise detail
    first_line = raw.splitlines()[0] if raw else exc.__class__.__name__
    return first_line[:300]


def test_connection(config: ConnectionConfig) -> DataSourceTestResponse:
    """Verify connectivity to an external database and measure latency."""
    start = time.perf_counter()
    engine: Engine | None = None
    try:
        engine = _build_engine(config)
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
        latency_ms = round((time.perf_counter() - start) * 1000, 2)
        return DataSourceTestResponse(
            success=True,
            db_type=config.db_type,
            message="Connection successful.",
            latency_ms=latency_ms,
        )
    except SQLAlchemyError as exc:
        detail = _safe_error_message(exc, config.password)
        logger.warning("External %s connection test failed: %s", config.db_type, detail)
        return DataSourceTestResponse(
            success=False,
            db_type=config.db_type,
            message=f"Connection failed: {detail}",
            latency_ms=None,
        )
    except Exception as exc:
        detail = _safe_error_message(exc, config.password)
        logger.warning("Unexpected error testing %s connection: %s", config.db_type, detail)
        return DataSourceTestResponse(
            success=False,
            db_type=config.db_type,
            message=f"Connection failed: {detail}",
            latency_ms=None,
        )
    finally:
        if engine is not None:
            engine.dispose()


def _resolve_schemas(inspector: object, db_type: DbType) -> list[str | None]:
    if db_type == "postgresql":
        schemas = [
            s
            for s in inspector.get_schema_names()  # type: ignore[attr-defined]
            if s not in ("pg_catalog", "information_schema")
            and not s.startswith("pg_toast")
            and not s.startswith("pg_temp")
        ]
        return schemas or ["public"]
    return [None]


def list_remote_tables(config: ConnectionConfig) -> list[DatabaseTableInfo]:
    """Inspect an external database and return available tables and columns."""
    engine: Engine | None = None
    try:
        engine = _build_engine(config)
        inspector = inspect(engine)
        tables: list[DatabaseTableInfo] = []

        for schema_name in _resolve_schemas(inspector, config.db_type):
            table_names = inspector.get_table_names(schema=schema_name)
            for table_name in sorted(table_names):
                raw_columns = inspector.get_columns(table_name, schema=schema_name)
                columns = [
                    DatabaseTableColumn(
                        name=col["name"],
                        type=str(col["type"]),
                        nullable=bool(col.get("nullable", True)),
                    )
                    for col in raw_columns
                ]
                tables.append(
                    DatabaseTableInfo(
                        table_name=table_name,
                        schema_name=schema_name,
                        columns=columns,
                    )
                )

        return tables
    except SQLAlchemyError as exc:
        detail = _safe_error_message(exc, config.password)
        raise DatabaseConnectionError(
            f"Failed to list tables from {config.db_type} database: {detail}"
        ) from exc
    finally:
        if engine is not None:
            engine.dispose()


def read_remote_table_to_dataframe(
    config: ConnectionConfig,
    table_name: str,
    schema_name: str | None = None,
    row_limit: int | None = None,
) -> pd.DataFrame:
    """Safely reflect and read rows from an external database table into a DataFrame."""
    engine: Engine | None = None
    try:
        engine = _build_engine(config)
        inspector = inspect(engine)

        # Validate table exists before reflecting to prevent arbitrary identifier injection
        available_tables = inspector.get_table_names(schema=schema_name)
        if table_name not in available_tables:
            schema_label = f"{schema_name}." if schema_name else ""
            raise DatabaseConnectionError(
                f"Table '{schema_label}{table_name}' was not found in the source database."
            )

        metadata = MetaData()
        remote_table = Table(table_name, metadata, schema=schema_name, autoload_with=engine)

        stmt = select(remote_table)
        if row_limit is not None:
            stmt = stmt.limit(row_limit)

        with engine.connect() as conn:
            result = conn.execute(stmt)
            columns = list(result.keys())
            rows = result.fetchall()

        return pd.DataFrame(rows, columns=columns)
    except DatabaseConnectionError:
        raise
    except SQLAlchemyError as exc:
        detail = _safe_error_message(exc, config.password)
        raise DatabaseConnectionError(
            f"Failed to import table '{table_name}': {detail}"
        ) from exc
    finally:
        if engine is not None:
            engine.dispose()
