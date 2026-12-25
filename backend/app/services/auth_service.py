from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.auth import create_access_token, hash_password, verify_password
from app.core.config import Settings
from app.db.models.user import User
from app.schemas.auth import (
    AdminUserUpdateRequest,
    AuthTokenResponse,
    UserLoginRequest,
    UserRegisterRequest,
    UserResponse,
)
from app.services.exceptions import IngestionValidationError, ResourceNotFoundError


class AuthenticationError(Exception):
    """Raised when login credentials are invalid or user is inactive."""


def register_user(
    db: Session,
    payload: UserRegisterRequest,
    settings: Settings,
) -> AuthTokenResponse:
    """Register a new analyst or viewer account and issue a JWT access token."""
    existing = db.scalar(select(User).where(User.email == payload.email))
    if existing is not None:
        raise IngestionValidationError(
            f"An account with email '{payload.email}' already exists."
        )

    user = User(
        email=payload.email,
        hashed_password=hash_password(payload.password),
        role=payload.role,
        is_active=True,
    )
    db.add(user)
    db.commit()
    db.refresh(user)

    token, expires_in = create_access_token(
        subject=user.id, role=user.role, settings=settings
    )
    return AuthTokenResponse(
        access_token=token,
        expires_in=expires_in,
        user=UserResponse.model_validate(user),
    )


def authenticate_user(
    db: Session,
    payload: UserLoginRequest,
    settings: Settings,
) -> AuthTokenResponse:
    """Verify credentials and issue a signed JWT access token."""
    user = db.scalar(select(User).where(User.email == payload.email))
    if user is None or not verify_password(payload.password, user.hashed_password):
        raise AuthenticationError("Invalid email or password.")

    if not user.is_active:
        raise AuthenticationError("User account is inactive.")

    token, expires_in = create_access_token(
        subject=user.id, role=user.role, settings=settings
    )
    return AuthTokenResponse(
        access_token=token,
        expires_in=expires_in,
        user=UserResponse.model_validate(user),
    )


def list_users(db: Session) -> list[User]:
    stmt = select(User).order_by(User.created_at.desc())
    return list(db.scalars(stmt).all())


def update_user_by_admin(
    db: Session,
    user_id: str,
    payload: AdminUserUpdateRequest,
    acting_admin_id: str | None = None,
) -> User:
    user = db.get(User, user_id)
    if user is None:
        raise ResourceNotFoundError(f"User '{user_id}' not found.")

    if acting_admin_id and user.id == acting_admin_id and payload.is_active is False:
        raise IngestionValidationError("Admins cannot deactivate their own account.")

    if payload.role is not None:
        user.role = payload.role
    if payload.is_active is not None:
        user.is_active = payload.is_active

    db.commit()
    db.refresh(user)
    return user


def scoped_owner_id(current_user: User | None) -> str | None:
    """Return user ID to filter by, or None for admins / unauthenticated dev-test mode."""
    if current_user is None or current_user.role == "admin":
        return None
    return current_user.id


def assert_owner_or_admin(
    resource_owner_id: str | None,
    current_user: User | None,
    resource_label: str = "resource",
) -> None:
    """Verify the current user owns the resource or is an admin."""
    from app.services.exceptions import AccessDeniedError

    if current_user is None or current_user.role == "admin":
        return
    if resource_owner_id is None or resource_owner_id != current_user.id:
        raise AccessDeniedError(
            f"You do not have permission to access this {resource_label}."
        )
