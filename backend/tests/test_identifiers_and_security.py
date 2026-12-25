from app.core.security import decrypt_secret, encrypt_secret
from app.services.identifiers import (
    deduplicate_columns,
    make_target_table_name,
    sanitize_identifier,
)


def test_encrypt_and_decrypt_secret() -> None:
    plaintext = "super-secret-db-password!@#"
    ciphertext = encrypt_secret(plaintext)
    assert ciphertext is not None
    assert ciphertext != plaintext
    assert decrypt_secret(ciphertext) == plaintext
    assert encrypt_secret(None) is None
    assert decrypt_secret("") is None


def test_sanitize_and_deduplicate_identifiers() -> None:
    assert sanitize_identifier("Customer Name (USD)") == "customer_name_usd"
    assert sanitize_identifier("123 Total") == "c_123_total"
    assert sanitize_identifier("   !!!   ", fallback="col") == "col"

    cols = deduplicate_columns(["Amount", "amount", "Unnamed: 2", "1st_val", "amount"])
    assert cols == ["amount", "amount_2", "column_3", "c_1st_val", "amount_3"]
    assert len(set(cols)) == len(cols)


def test_make_target_table_name_length_and_uniqueness() -> None:
    long_name = "A" * 120
    table_name = make_target_table_name(long_name, "12345678-abcd-efgh")
    assert table_name.startswith("ds_")
    assert len(table_name) <= 63


def test_production_requires_valid_credential_encryption_key() -> None:
    import pytest
    from cryptography.fernet import Fernet
    from app.core.config import Settings
    from app.core.security import validate_security_configuration

    # Development allows fallback key
    validate_security_configuration(
        Settings(APP_ENV="development", CREDENTIAL_ENCRYPTION_KEY=None)
    )

    # Production without key must fail fast
    with pytest.raises(ValueError, match="CREDENTIAL_ENCRYPTION_KEY"):
        validate_security_configuration(
            Settings(APP_ENV="production", CREDENTIAL_ENCRYPTION_KEY=None)
        )

    # Production with invalid key must fail fast
    with pytest.raises(ValueError, match="CREDENTIAL_ENCRYPTION_KEY"):
        validate_security_configuration(
            Settings(APP_ENV="production", CREDENTIAL_ENCRYPTION_KEY="not-a-fernet-key")
        )

    # Production without JWT_SECRET_KEY must fail fast
    valid_key = Fernet.generate_key().decode("utf-8")
    with pytest.raises(ValueError, match="JWT_SECRET_KEY"):
        validate_security_configuration(
            Settings(
                APP_ENV="production",
                CREDENTIAL_ENCRYPTION_KEY=valid_key,
                JWT_SECRET_KEY=None,
            )
        )

    # Production with valid Fernet key and JWT_SECRET_KEY succeeds
    validate_security_configuration(
        Settings(
            APP_ENV="production",
            CREDENTIAL_ENCRYPTION_KEY=valid_key,
            JWT_SECRET_KEY="prod-jwt-secret-key",
        )
    )
