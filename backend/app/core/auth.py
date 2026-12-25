import base64
import hashlib
import hmac
import json
import os
import time
from typing import Any

from app.core.config import Settings, get_settings

_DEV_JWT_FALLBACK_SECRET = "qrynt-local-dev-jwt-secret-change-in-production"
_PBKDF2_ITERATIONS = 200_000


class AuthTokenError(ValueError):
    """Raised when a JWT access token is malformed, expired, or has an invalid signature."""


def hash_password(password: str) -> str:
    """Hash a plaintext password using PBKDF2-HMAC-SHA256 with a random 16-byte salt."""
    salt = os.urandom(16)
    digest = hashlib.pbkdf2_hmac(
        "sha256",
        password.encode("utf-8"),
        salt,
        _PBKDF2_ITERATIONS,
    )
    salt_b64 = base64.urlsafe_b64encode(salt).decode("ascii")
    hash_b64 = base64.urlsafe_b64encode(digest).decode("ascii")
    return f"pbkdf2_sha256${_PBKDF2_ITERATIONS}${salt_b64}${hash_b64}"


def verify_password(password: str, stored_hash: str) -> bool:
    """Verify a plaintext password against a stored PBKDF2-HMAC-SHA256 hash."""
    try:
        scheme, iter_str, salt_b64, hash_b64 = stored_hash.split("$", 3)
        if scheme != "pbkdf2_sha256":
            return False
        iterations = int(iter_str)
        salt = base64.urlsafe_b64decode(salt_b64.encode("ascii"))
        expected = base64.urlsafe_b64decode(hash_b64.encode("ascii"))
    except Exception:
        return False

    candidate = hashlib.pbkdf2_hmac(
        "sha256",
        password.encode("utf-8"),
        salt,
        iterations,
    )
    return hmac.compare_digest(candidate, expected)


def _b64url_encode(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")


def _b64url_decode(encoded: str) -> bytes:
    padding = "=" * (-len(encoded) % 4)
    return base64.urlsafe_b64decode((encoded + padding).encode("ascii"))


def get_jwt_secret(settings: Settings | None = None) -> str:
    """Return configured JWT signing secret or fail fast in production."""
    active = settings or get_settings()
    configured = (active.JWT_SECRET_KEY or "").strip()
    if configured:
        return configured

    if active.APP_ENV.lower() == "production":
        raise ValueError(
            "JWT_SECRET_KEY must be configured when APP_ENV is 'production'."
        )
    return _DEV_JWT_FALLBACK_SECRET


def create_access_token(
    subject: str,
    role: str,
    settings: Settings | None = None,
    expires_minutes: int | None = None,
) -> tuple[str, int]:
    """Create a signed HS256 JWT access token and return (token, expires_in_seconds)."""
    active = settings or get_settings()
    ttl_minutes = expires_minutes or active.JWT_ACCESS_TOKEN_EXPIRE_MINUTES
    expires_in = ttl_minutes * 60
    now = int(time.time())

    header = {"alg": "HS256", "typ": "JWT"}
    payload: dict[str, Any] = {
        "sub": subject,
        "role": role,
        "iat": now,
        "exp": now + expires_in,
    }

    header_b64 = _b64url_encode(
        json.dumps(header, separators=(",", ":"), sort_keys=True).encode("utf-8")
    )
    payload_b64 = _b64url_encode(
        json.dumps(payload, separators=(",", ":"), sort_keys=True).encode("utf-8")
    )
    signing_input = f"{header_b64}.{payload_b64}".encode("ascii")
    secret = get_jwt_secret(active).encode("utf-8")
    signature = hmac.new(secret, signing_input, hashlib.sha256).digest()
    return f"{header_b64}.{payload_b64}.{_b64url_encode(signature)}", expires_in


def decode_access_token(
    token: str, settings: Settings | None = None
) -> dict[str, Any]:
    """Verify HS256 signature and expiration of a JWT access token."""
    active = settings or get_settings()
    parts = token.split(".")
    if len(parts) != 3:
        raise AuthTokenError("Malformed JWT token.")

    header_b64, payload_b64, sig_b64 = parts
    signing_input = f"{header_b64}.{payload_b64}".encode("ascii")
    secret = get_jwt_secret(active).encode("utf-8")
    expected_sig = hmac.new(secret, signing_input, hashlib.sha256).digest()

    try:
        provided_sig = _b64url_decode(sig_b64)
        header = json.loads(_b64url_decode(header_b64).decode("utf-8"))
        payload = json.loads(_b64url_decode(payload_b64).decode("utf-8"))
    except Exception as exc:
        raise AuthTokenError("Unable to decode JWT token.") from exc

    if header.get("alg") != "HS256":
        raise AuthTokenError("Unsupported JWT signing algorithm.")

    if not hmac.compare_digest(provided_sig, expected_sig):
        raise AuthTokenError("Invalid JWT signature.")

    exp = payload.get("exp")
    if not isinstance(exp, (int, float)) or int(time.time()) >= int(exp):
        raise AuthTokenError("JWT token has expired.")

    if not payload.get("sub"):
        raise AuthTokenError("JWT token is missing subject.")

    return payload
