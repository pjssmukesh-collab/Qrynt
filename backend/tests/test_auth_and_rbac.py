import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.auth import hash_password
from app.core.config import Settings, get_settings
from app.db.base import Base
from app.db import models as _models  # noqa: F401
from app.db.models.ingestion import Dataset
from app.db.models.user import User
from app.db.session import get_db
from app.main import app


@pytest.fixture()
def auth_client():
    """Provide a TestClient with AUTH_REQUIRED=True and an isolated SQLite DB."""
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(bind=engine)
    TestingSessionLocal = sessionmaker(
        bind=engine, autocommit=False, autoflush=False, expire_on_commit=False
    )

    def override_get_db():
        db = TestingSessionLocal()
        try:
            yield db
        finally:
            db.close()

    def override_get_settings() -> Settings:
        return Settings(
            MAX_UPLOAD_SIZE_MB=5,
            APP_ENV="test",
            AUTH_REQUIRED=True,
            JWT_SECRET_KEY="test-jwt-secret-key",
            GEMINI_API_KEY="test-gemini-key",
        )

    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_settings] = override_get_settings

    # Seed one Admin user directly
    db = TestingSessionLocal()
    admin = User(
        email="admin@qrynt.local",
        hashed_password=hash_password("AdminPass123!"),
        role="admin",
        is_active=True,
    )
    db.add(admin)
    db.commit()
    db.close()

    try:
        yield TestClient(app), TestingSessionLocal
    finally:
        app.dependency_overrides.clear()
        engine.dispose()


def _auth_header(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def test_registration_login_and_invalid_credentials(auth_client) -> None:
    client, _ = auth_client

    # Unauthenticated access to protected routes must fail with 401
    assert client.get("/api/v1/datasets").status_code == 401
    assert client.get("/api/v1/auth/me").status_code == 401

    # Self-registration as admin must be rejected (422)
    admin_reg = client.post(
        "/api/v1/auth/register",
        json={"email": "hacker@example.com", "password": "Password123", "role": "admin"},
    )
    assert admin_reg.status_code == 422

    # Register analyst
    reg_res = client.post(
        "/api/v1/auth/register",
        json={"email": "Alice@Example.com", "password": "Password123", "role": "analyst"},
    )
    assert reg_res.status_code == 201
    reg_data = reg_res.json()
    assert reg_data["user"]["email"] == "alice@example.com"
    assert reg_data["user"]["role"] == "analyst"
    assert "hashed_password" not in reg_data["user"]

    # Duplicate email rejected
    dup_res = client.post(
        "/api/v1/auth/register",
        json={"email": "alice@example.com", "password": "Password123", "role": "analyst"},
    )
    assert dup_res.status_code == 400

    # Wrong password rejected (401)
    bad_login = client.post(
        "/api/v1/auth/login",
        json={"email": "alice@example.com", "password": "WrongPassword"},
    )
    assert bad_login.status_code == 401

    # Valid login succeeds and /auth/me returns profile
    login_res = client.post(
        "/api/v1/auth/login",
        json={"email": "alice@example.com", "password": "Password123"},
    )
    assert login_res.status_code == 200
    token = login_res.json()["access_token"]

    me_res = client.get("/api/v1/auth/me", headers=_auth_header(token))
    assert me_res.status_code == 200
    assert me_res.json()["email"] == "alice@example.com"


def test_role_permissions_and_cross_user_isolation(auth_client) -> None:
    client, SessionLocal = auth_client

    # Register Analyst A, Analyst B, and Viewer C
    alice = client.post(
        "/api/v1/auth/register",
        json={"email": "alice@qrynt.io", "password": "Password123", "role": "analyst"},
    ).json()
    bob = client.post(
        "/api/v1/auth/register",
        json={"email": "bob@qrynt.io", "password": "Password123", "role": "analyst"},
    ).json()
    viewer = client.post(
        "/api/v1/auth/register",
        json={"email": "viewer@qrynt.io", "password": "Password123", "role": "viewer"},
    ).json()
    admin = client.post(
        "/api/v1/auth/login",
        json={"email": "admin@qrynt.local", "password": "AdminPass123!"},
    ).json()

    alice_h = _auth_header(alice["access_token"])
    bob_h = _auth_header(bob["access_token"])
    viewer_h = _auth_header(viewer["access_token"])
    admin_h = _auth_header(admin["access_token"])

    # Viewer cannot upload, create DB connections, or manage users (403)
    assert (
        client.post(
            "/api/v1/datasets/upload",
            headers=viewer_h,
            files={"file": ("v.csv", b"id,x\n1,2\n", "text/csv")},
        ).status_code
        == 403
    )
    assert (
        client.post(
            "/api/v1/data-sources",
            headers=viewer_h,
            json={"name": "v", "db_type": "sqlite", "database_name": "x.db"},
        ).status_code
        == 403
    )
    assert client.get("/api/v1/auth/users", headers=viewer_h).status_code == 403
    assert client.get("/api/v1/auth/users", headers=alice_h).status_code == 403

    # Alice uploads a dataset and creates a DB connection
    up_res = client.post(
        "/api/v1/datasets/upload",
        headers=alice_h,
        files={"file": ("alice_sales.csv", b"id,amount\n1,100.0\n", "text/csv")},
        data={"dataset_name": "Alice Sales"},
    )
    assert up_res.status_code == 201
    alice_ds = up_res.json()["dataset"]
    assert alice_ds["owner_id"] == alice["user"]["id"]

    src_res = client.post(
        "/api/v1/data-sources",
        headers=alice_h,
        json={"name": "Alice SQLite", "db_type": "sqlite", "database_name": "alice.db"},
    )
    assert src_res.status_code == 201
    alice_src_id = src_res.json()["id"]

    # Bob cannot list, view, preview, delete, or run ETL on Alice's dataset or DB connection
    assert client.get("/api/v1/datasets", headers=bob_h).json()["total"] == 0
    assert client.get(f"/api/v1/datasets/{alice_ds['id']}", headers=bob_h).status_code == 403
    assert client.get(f"/api/v1/datasets/{alice_ds['id']}/preview", headers=bob_h).status_code == 403
    assert client.delete(f"/api/v1/datasets/{alice_ds['id']}", headers=bob_h).status_code == 403
    assert client.post(f"/api/v1/etl/datasets/{alice_ds['id']}/preview", headers=bob_h, json={}).status_code == 403
    assert client.get(f"/api/v1/data-sources/{alice_src_id}", headers=bob_h).status_code == 403
    assert client.delete(f"/api/v1/data-sources/{alice_src_id}", headers=bob_h).status_code == 403

    # Bob cannot query Alice's table via Text-to-SQL
    bob_sql = client.post(
        "/api/v1/text2sql/execute",
        headers=bob_h,
        json={"sql": f"SELECT * FROM \"{alice_ds['target_table_name']}\""},
    )
    assert bob_sql.status_code == 400

    # Legacy unowned dataset (owner_id=None) must NOT be exposed to Alice or Viewer
    db = SessionLocal()
    legacy = Dataset(
        owner_id=None,
        name="Legacy Unowned",
        source_type="csv",
        target_table_name="ds_legacy_unowned_1",
        row_count=1,
        column_count=1,
        columns_metadata=[],
        status="completed",
    )
    db.add(legacy)
    db.commit()
    legacy_id = legacy.id
    db.close()

    assert client.get(f"/api/v1/datasets/{legacy_id}", headers=alice_h).status_code == 403
    assert client.get(f"/api/v1/datasets/{legacy_id}", headers=viewer_h).status_code == 403
    assert client.get(f"/api/v1/datasets/{legacy_id}", headers=admin_h).status_code == 200

    # Admin assigns Alice's dataset (or a copy) to Viewer, and Viewer can query it read-only
    assign_res = client.patch(
        f"/api/v1/datasets/{alice_ds['id']}/owner",
        headers=admin_h,
        json={"owner_id": viewer["user"]["id"]},
    )
    assert assign_res.status_code == 200
    assert client.get(f"/api/v1/datasets/{alice_ds['id']}/preview", headers=viewer_h).status_code == 200

    viewer_query = client.post(
        "/api/v1/text2sql/execute",
        headers=viewer_h,
        json={"sql": f"SELECT amount FROM \"{alice_ds['target_table_name']}\""},
    )
    assert viewer_query.status_code == 200
    assert viewer_query.json()["rows"][0]["amount"] == 100.0


def test_jwt_tampering_expiration_deactivation_and_bootstrap_admin(auth_client) -> None:
    from app.core.auth import create_access_token
    from app.core.bootstrap import ensure_bootstrap_admin

    client, SessionLocal = auth_client

    # Bootstrap admin creates initial admin idempotently
    db = SessionLocal()
    boot_settings = Settings(
        BOOTSTRAP_ADMIN_EMAIL="superadmin@qrynt.local",
        BOOTSTRAP_ADMIN_PASSWORD="StrongAdminPassword123!",
    )
    created = ensure_bootstrap_admin(db, boot_settings)
    assert created is not None
    assert created.role == "admin"
    assert ensure_bootstrap_admin(db, boot_settings).id == created.id
    db.close()

    # Register analyst and verify expired & tampered tokens are rejected (401)
    reg = client.post(
        "/api/v1/auth/register",
        json={"email": "tokenuser@qrynt.io", "password": "Password123", "role": "analyst"},
    ).json()
    user_id = reg["user"]["id"]
    token = reg["access_token"]

    tampered = token[:-4] + "XXXX"
    assert client.get("/api/v1/auth/me", headers=_auth_header(tampered)).status_code == 401

    expired_token, _ = create_access_token(
        subject=user_id,
        role="analyst",
        settings=Settings(JWT_SECRET_KEY="test-jwt-secret-key"),
        expires_minutes=-1,
    )
    assert client.get("/api/v1/auth/me", headers=_auth_header(expired_token)).status_code == 401

    # Deactivating user immediately revokes access even with a previously valid token
    admin_login = client.post(
        "/api/v1/auth/login",
        json={"email": "admin@qrynt.local", "password": "AdminPass123!"},
    ).json()
    admin_h = _auth_header(admin_login["access_token"])

    deact = client.patch(
        f"/api/v1/auth/users/{user_id}",
        headers=admin_h,
        json={"is_active": False},
    )
    assert deact.status_code == 200
    assert client.get("/api/v1/auth/me", headers=_auth_header(token)).status_code == 401
