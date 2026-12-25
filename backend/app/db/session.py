from collections.abc import Generator
import logging

from sqlalchemy import Engine, create_engine, text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import Settings, get_settings

logger = logging.getLogger(__name__)

settings = get_settings()

engine = create_engine(
    settings.sqlalchemy_database_url,
    pool_pre_ping=True,
    pool_size=5,
    max_overflow=10,
    echo=settings.DEBUG,
)

_readonly_engine: Engine | None = None
_readonly_engine_url: str | None = None


def get_readonly_engine(active_settings: Settings | None = None) -> Engine | None:
    """Return a lazily initialized read-only SQLAlchemy engine when READONLY_DATABASE_URL is set."""
    global _readonly_engine, _readonly_engine_url
    cfg = active_settings or get_settings()
    ro_url = (cfg.READONLY_DATABASE_URL or "").strip()
    if not ro_url:
        return None

    if _readonly_engine is not None and _readonly_engine_url == ro_url:
        return _readonly_engine

    if _readonly_engine is not None:
        _readonly_engine.dispose()

    _readonly_engine = create_engine(
        ro_url,
        pool_pre_ping=True,
        pool_size=5,
        max_overflow=10,
        echo=cfg.DEBUG,
    )
    _readonly_engine_url = ro_url
    return _readonly_engine


def dispose_readonly_engine() -> None:
    """Dispose the optional read-only engine on shutdown."""
    global _readonly_engine, _readonly_engine_url
    if _readonly_engine is not None:
        _readonly_engine.dispose()
        _readonly_engine = None
        _readonly_engine_url = None

SessionLocal = sessionmaker(
    bind=engine,
    autocommit=False,
    autoflush=False,
    expire_on_commit=False,
)


def get_db() -> Generator[Session, None, None]:
    """Yield a SQLAlchemy session per request and close it afterward."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def check_db_connection(db: Session) -> tuple[bool, str | None]:
    """Verify PostgreSQL connectivity by executing a lightweight query."""
    try:
        db.execute(text("SELECT 1"))
        return True, None
    except SQLAlchemyError as exc:
        logger.warning("Database health check failed: %s", exc)
        return False, str(exc.__class__.__name__)
