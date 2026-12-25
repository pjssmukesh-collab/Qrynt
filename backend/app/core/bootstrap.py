import logging

from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.auth import hash_password
from app.core.config import Settings
from app.db.models.user import User
from app.db.session import SessionLocal

logger = logging.getLogger(__name__)


def ensure_bootstrap_admin(db: Session, settings: Settings) -> User | None:
    """Create the initial admin account when BOOTSTRAP_ADMIN_EMAIL/PASSWORD are configured."""
    email = (settings.BOOTSTRAP_ADMIN_EMAIL or "").strip().lower()
    password = settings.BOOTSTRAP_ADMIN_PASSWORD or ""

    if not email or not password:
        return None

    existing = db.scalar(select(User).where(User.email == email))
    if existing is not None:
        return existing

    admin = User(
        email=email,
        hashed_password=hash_password(password),
        role="admin",
        is_active=True,
    )
    db.add(admin)
    db.commit()
    db.refresh(admin)
    logger.info("Bootstrapped initial admin user '%s'", email)
    return admin


def try_bootstrap_admin(settings: Settings) -> None:
    """Best-effort bootstrap during app startup when PostgreSQL is reachable."""
    try:
        with SessionLocal() as db:
            ensure_bootstrap_admin(db, settings)
    except SQLAlchemyError as exc:
        logger.warning("Skipping bootstrap admin check (DB unavailable): %s", exc)
