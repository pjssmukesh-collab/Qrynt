import logging
import re

from sqlalchemy import Engine, text
from sqlalchemy.exc import SQLAlchemyError

from app.core.config import get_settings
from app.db.base import Base
from app.db import models as _models  # noqa: F401
from app.db.session import engine as default_engine

logger = logging.getLogger(__name__)

_SAFE_SCHEMA_PATTERN = re.compile(r"^[a-zA-Z_][a-zA-Z0-9_]{0,62}$")


def ensure_ingestion_schema(bind_engine: Engine, schema_name: str) -> str | None:
    """Create the target PostgreSQL schema for ingested datasets if supported."""
    if bind_engine.dialect.name != "postgresql":
        return None

    if not _SAFE_SCHEMA_PATTERN.match(schema_name):
        raise ValueError(f"Invalid INGESTION_SCHEMA name: {schema_name!r}")

    with bind_engine.begin() as conn:
        conn.execute(text(f'CREATE SCHEMA IF NOT EXISTS "{schema_name}"'))
    return schema_name


def _ensure_ownership_columns(bind_engine: Engine) -> None:
    """Idempotently add owner_id columns to existing tables during upgrades."""
    if bind_engine.dialect.name != "postgresql":
        return

    tables = ("data_sources", "datasets", "query_history", "agent_sessions")
    with bind_engine.begin() as conn:
        for table_name in tables:
            conn.execute(
                text(
                    f'ALTER TABLE "{table_name}" '
                    'ADD COLUMN IF NOT EXISTS owner_id VARCHAR(36) REFERENCES users(id) ON DELETE SET NULL'
                )
            )
            conn.execute(
                text(
                    f'CREATE INDEX IF NOT EXISTS "ix_{table_name}_owner_id" '
                    f'ON "{table_name}" (owner_id)'
                )
            )
        conn.execute(
            text(
                'ALTER TABLE "datasets" '
                'ADD COLUMN IF NOT EXISTS parent_dataset_id VARCHAR(36) REFERENCES datasets(id) ON DELETE SET NULL'
            )
        )
        conn.execute(
            text(
                'ALTER TABLE "datasets" '
                "ADD COLUMN IF NOT EXISTS dataset_kind VARCHAR(32) NOT NULL DEFAULT 'raw'"
            )
        )
        conn.execute(
            text(
                'ALTER TABLE "datasets" '
                'ADD COLUMN IF NOT EXISTS version INTEGER NOT NULL DEFAULT 1'
            )
        )


def init_db(bind_engine: Engine | None = None) -> None:
    """Initialize database metadata tables and ingestion schema."""
    target_engine = bind_engine or default_engine
    settings = get_settings()

    if target_engine.dialect.name == "postgresql":
        ensure_ingestion_schema(target_engine, settings.INGESTION_SCHEMA)
        ensure_ingestion_schema(target_engine, settings.PROCESSED_SCHEMA)

    Base.metadata.create_all(bind=target_engine)
    _ensure_ownership_columns(target_engine)
    logger.info("Database schema and metadata tables verified")


def try_init_db(bind_engine: Engine | None = None) -> bool:
    """Best-effort DB initialization during startup so health endpoint stays available."""
    try:
        init_db(bind_engine)
        return True
    except SQLAlchemyError as exc:
        logger.warning(
            "Database initialization deferred because PostgreSQL is unavailable: %s",
            exc,
        )
        return False
