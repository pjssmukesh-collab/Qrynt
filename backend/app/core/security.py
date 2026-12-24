import base64
import hashlib
import logging

from cryptography.fernet import Fernet, InvalidToken

from app.core.config import get_settings

logger = logging.getLogger(__name__)

_DEV_FALLBACK_SEED = "datamind-ai-local-dev-key-change-in-production"


def _get_fernet() -> Fernet:
    """Build a Fernet instance from configured key or a local dev fallback."""
    settings = get_settings()
    configured_key = settings.CREDENTIAL_ENCRYPTION_KEY

    if configured_key:
        try:
            return Fernet(configured_key.encode("utf-8"))
        except Exception as exc:
            raise ValueError(
                "CREDENTIAL_ENCRYPTION_KEY must be a valid base64-encoded 32-byte Fernet key."
            ) from exc

    if settings.APP_ENV.lower() == "production":
        logger.warning(
            "CREDENTIAL_ENCRYPTION_KEY is not set in production! "
            "Configure a persistent Fernet key in environment variables."
        )

    digest = hashlib.sha256(_DEV_FALLBACK_SEED.encode("utf-8")).digest()
    fallback_key = base64.urlsafe_b64encode(digest)
    return Fernet(fallback_key)


def encrypt_secret(plaintext: str | None) -> str | None:
    """Encrypt a sensitive credential string for database storage."""
    if plaintext is None or plaintext == "":
        return None
    fernet = _get_fernet()
    return fernet.encrypt(plaintext.encode("utf-8")).decode("utf-8")


def decrypt_secret(ciphertext: str | None) -> str | None:
    """Decrypt a stored credential string."""
    if ciphertext is None or ciphertext == "":
        return None
    fernet = _get_fernet()
    try:
        return fernet.decrypt(ciphertext.encode("utf-8")).decode("utf-8")
    except InvalidToken as exc:
        raise ValueError(
            "Failed to decrypt stored database credential. Check CREDENTIAL_ENCRYPTION_KEY."
        ) from exc
