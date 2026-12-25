from collections.abc import Callable
from typing import Annotated

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.core.auth import AuthTokenError, decode_access_token
from app.core.config import Settings, get_settings
from app.db.models.user import User
from app.db.session import get_db

DbSession = Annotated[Session, Depends(get_db)]
AppSettings = Annotated[Settings, Depends(get_settings)]

_bearer_scheme = HTTPBearer(auto_error=False)


def get_current_user(
    db: DbSession,
    settings: AppSettings,
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer_scheme)],
) -> User | None:
    """Authenticate Bearer JWT token and return the active User (or None only if AUTH_REQUIRED=False)."""
    if credentials is None or not credentials.credentials:
        if not settings.AUTH_REQUIRED:
            return None
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    try:
        payload = decode_access_token(credentials.credentials, settings=settings)
    except AuthTokenError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=str(exc),
            headers={"WWW-Authenticate": "Bearer"},
        ) from exc

    user = db.get(User, str(payload["sub"]))
    if user is None or not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or inactive user account.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return user


CurrentUser = Annotated[User | None, Depends(get_current_user)]


def require_roles(*allowed_roles: str) -> Callable[[CurrentUser], User | None]:
    """Dependency factory enforcing that the authenticated user has one of allowed_roles."""

    def _check_role(current_user: CurrentUser) -> User | None:
        if current_user is None:
            return None
        if current_user.role not in allowed_roles:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Insufficient permissions. Required role: {', '.join(allowed_roles)}.",
            )
        return current_user

    return _check_role


AnalystOrAdminUser = Annotated[User | None, Depends(require_roles("admin", "analyst"))]
AnyAuthenticatedUser = Annotated[
    User | None, Depends(require_roles("admin", "analyst", "viewer"))
]
AdminOnlyUser = Annotated[User | None, Depends(require_roles("admin"))]
