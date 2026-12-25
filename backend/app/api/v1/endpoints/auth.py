from fastapi import APIRouter, HTTPException, status

from app.api.deps import AdminOnlyUser, AnyAuthenticatedUser, AppSettings, DbSession
from app.schemas.auth import (
    AdminUserUpdateRequest,
    AuthTokenResponse,
    UserListResponse,
    UserLoginRequest,
    UserRegisterRequest,
    UserResponse,
)
from app.services.auth_service import (
    AuthenticationError,
    authenticate_user,
    list_users,
    register_user,
    update_user_by_admin,
)
from app.services.exceptions import IngestionValidationError, ResourceNotFoundError

router = APIRouter(prefix="/auth", tags=["Authentication"])


@router.post(
    "/register",
    response_model=AuthTokenResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Register a new user account",
)
def register(
    payload: UserRegisterRequest,
    db: DbSession,
    settings: AppSettings,
) -> AuthTokenResponse:
    try:
        return register_user(db=db, payload=payload, settings=settings)
    except IngestionValidationError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)
        ) from exc


@router.post(
    "/login",
    response_model=AuthTokenResponse,
    summary="Sign in with email and password",
)
def login(
    payload: UserLoginRequest,
    db: DbSession,
    settings: AppSettings,
) -> AuthTokenResponse:
    try:
        return authenticate_user(db=db, payload=payload, settings=settings)
    except AuthenticationError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=str(exc),
            headers={"WWW-Authenticate": "Bearer"},
        ) from exc


@router.get(
    "/me",
    response_model=UserResponse,
    summary="Get current user profile",
)
def get_me(current_user: AnyAuthenticatedUser) -> UserResponse:
    if current_user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required.",
        )
    return UserResponse.model_validate(current_user)


@router.get(
    "/users",
    response_model=UserListResponse,
    summary="List all users (Admin only)",
)
def get_users(
    db: DbSession,
    _admin: AdminOnlyUser,
) -> UserListResponse:
    users = list_users(db)
    return UserListResponse(
        items=[UserResponse.model_validate(u) for u in users],
        total=len(users),
    )


@router.patch(
    "/users/{user_id}",
    response_model=UserResponse,
    summary="Update user role or active status (Admin only)",
)
def patch_user(
    user_id: str,
    payload: AdminUserUpdateRequest,
    db: DbSession,
    admin: AdminOnlyUser,
) -> UserResponse:
    try:
        updated = update_user_by_admin(
            db=db,
            user_id=user_id,
            payload=payload,
            acting_admin_id=admin.id if admin else None,
        )
        return UserResponse.model_validate(updated)
    except ResourceNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)
        ) from exc
    except IngestionValidationError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)
        ) from exc
