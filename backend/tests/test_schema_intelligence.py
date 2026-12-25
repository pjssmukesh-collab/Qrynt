import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.config import Settings, get_settings
from app.db.base import Base
from app.db import models as _models  # noqa: F401
from app.db.session import get_db
from app.main import app


@pytest.fixture()
def schema_client():
    """Provide a FastAPI TestClient backed by an isolated in-memory SQLite DB."""
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(bind=engine)
    testing_session_local = sessionmaker(
        bind=engine, autocommit=False, autoflush=False, expire_on_commit=False
    )

    def override_get_db():
        db = testing_session_local()
        try:
            yield db
        finally:
            db.close()

    def override_get_settings() -> Settings:
        return Settings(MAX_UPLOAD_SIZE_MB=5, APP_ENV="test", AUTH_REQUIRED=False)

    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_settings] = override_get_settings

    try:
        yield TestClient(app)
    finally:
        app.dependency_overrides.clear()
        engine.dispose()


def test_schema_discovery_relationship_detection_and_review(
    schema_client: TestClient,
) -> None:
    # Upload customers and orders CSVs with a natural foreign key relationship
    customers_csv = (
        b"id,name,email\n"
        b"1,Alice,alice@example.com\n"
        b"2,Bob,bob@example.com\n"
        b"3,Charlie,\n"
    )
    orders_csv = (
        b"id,customer_id,total_amount\n"
        b"101,1,50.0\n"
        b"102,1,75.5\n"
        b"103,2,120.0\n"
    )

    res_cust = schema_client.post(
        "/api/v1/datasets/upload",
        files={"file": ("customers.csv", customers_csv, "text/csv")},
        data={"dataset_name": "customers"},
    )
    assert res_cust.status_code == 201

    res_ord = schema_client.post(
        "/api/v1/datasets/upload",
        files={"file": ("orders.csv", orders_csv, "text/csv")},
        data={"dataset_name": "orders"},
    )
    assert res_ord.status_code == 201

    # Run schema analysis
    analyze_res = schema_client.post("/api/v1/schema/analyze", json={})
    assert analyze_res.status_code == 200
    overview = analyze_res.json()

    assert overview["total_tables"] == 2
    assert overview["total_columns"] == 6
    assert overview["total_relationships"] == 1

    tables_by_name = {t["display_name"]: t for t in overview["tables"]}
    cust_table = tables_by_name["customers"]
    ord_table = tables_by_name["orders"]

    assert cust_table["primary_key_columns"] == ["id"]
    assert ord_table["primary_key_columns"] == ["id"]
    assert cust_table["row_count"] == 3
    assert len(cust_table["sample_records"]) == 3

    email_col = next(c for c in cust_table["columns"] if c["column_name"] == "email")
    assert email_col["null_count"] == 1
    assert email_col["unique_count"] == 2

    fk_col = next(c for c in ord_table["columns"] if c["column_name"] == "customer_id")
    assert fk_col["is_foreign_key"] is True

    rel = overview["relationships"][0]
    assert rel["source_display_name"] == "orders"
    assert rel["source_column"] == "customer_id"
    assert rel["target_display_name"] == "customers"
    assert rel["target_column"] == "id"
    assert rel["relationship_type"] == "many_to_one"
    assert rel["status"] == "detected"
    assert rel["confidence"] >= 0.9

    # Confirm the detected relationship
    confirm_res = schema_client.patch(
        f"/api/v1/schema/relationships/{rel['id']}",
        json={"status": "confirmed", "notes": "Verified customer FK"},
    )
    assert confirm_res.status_code == 200
    assert confirm_res.json()["status"] == "confirmed"
    assert confirm_res.json()["notes"] == "Verified customer FK"

    # Re-analyzing should preserve the confirmed status
    re_analyze = schema_client.post("/api/v1/schema/analyze", json={})
    assert re_analyze.status_code == 200
    assert re_analyze.json()["relationships"][0]["status"] == "confirmed"

    # Update table and column descriptions
    patch_tbl = schema_client.patch(
        f"/api/v1/schema/tables/{cust_table['id']}",
        json={
            "description": "Core customer directory",
            "columns": [
                {"column_name": "email", "description": "Primary contact email"}
            ],
        },
    )
    assert patch_tbl.status_code == 200
    assert patch_tbl.json()["description"] == "Core customer directory"
    updated_email = next(
        c for c in patch_tbl.json()["columns"] if c["column_name"] == "email"
    )
    assert updated_email["description"] == "Primary contact email"


def test_schema_validation_and_not_found(schema_client: TestClient) -> None:
    assert schema_client.get("/api/v1/schema/tables/missing").status_code == 404
    assert (
        schema_client.patch(
            "/api/v1/schema/relationships/missing",
            json={"status": "confirmed"},
        ).status_code
        == 404
    )
    assert (
        schema_client.post(
            "/api/v1/schema/relationships",
            json={
                "source_table_id": "same",
                "source_column": "a",
                "target_table_id": "same",
                "target_column": "b",
            },
        ).status_code
        == 400
    )
