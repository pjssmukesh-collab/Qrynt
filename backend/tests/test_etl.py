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
def etl_client():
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


def _upload_dirty_csv(client: TestClient) -> str:
    csv_bytes = (
        b"Order ID, Customer Name ,Amount,Is Paid\n"
        b"1, Alice ,100.50,true\n"
        b"1, Alice ,100.50,true\n"
        b"2,Bob,bad_number,false\n"
        b"3,  Charlie  ,,yes\n"
        b"4,Diana,250.00,\n"
    )
    res = client.post(
        "/api/v1/datasets/upload",
        files={"file": ("dirty_orders.csv", csv_bytes, "text/csv")},
        data={"dataset_name": "Dirty Orders"},
    )
    assert res.status_code == 201
    return res.json()["dataset"]["id"]


def test_etl_profile_preview_and_process_preserves_original(
    etl_client: TestClient,
) -> None:
    raw_id = _upload_dirty_csv(etl_client)

    # 1. Profile quality
    prof_res = etl_client.get(f"/api/v1/etl/datasets/{raw_id}/profile")
    assert prof_res.status_code == 200
    profile = prof_res.json()
    assert profile["row_count"] == 5
    assert profile["duplicate_row_count"] == 1
    assert profile["total_missing_cells"] == 2
    assert profile["total_type_mismatches"] >= 1

    amount_col = next(c for c in profile["columns"] if c["name"] == "amount")
    assert amount_col["inferred_type"] == "float"
    assert amount_col["type_mismatch_count"] == 1

    # 2. Preview before & after (non-destructive)
    config = {
        "output_dataset_name": "Cleaned Orders",
        "standardize_column_names": True,
        "trim_whitespace": True,
        "missing_values": {"strategy": "drop_rows"},
        "duplicates": {"remove_duplicates": True, "keep": "first"},
        "type_conversions": [
            {
                "column": "amount",
                "target_type": "float",
                "invalid_strategy": "coerce_to_null",
            },
            {
                "column": "is_paid",
                "target_type": "boolean",
                "invalid_strategy": "coerce_to_null",
            },
        ],
        "preview_limit": 25,
    }
    prev_res = etl_client.post(
        f"/api/v1/etl/datasets/{raw_id}/preview", json=config
    )
    assert prev_res.status_code == 200
    preview = prev_res.json()
    assert preview["quality_before"]["row_count"] == 5
    # Row 2 (bad_number -> null), Row 3 (missing amount), Row 4 (missing is_paid) dropped; duplicate row 1 removed -> 1 row left
    assert preview["quality_after"]["row_count"] == 1
    assert preview["quality_after"]["duplicate_row_count"] == 0
    assert preview["quality_after"]["total_missing_cells"] == 0

    # Original dataset must remain untouched
    orig_res = etl_client.get(f"/api/v1/datasets/{raw_id}")
    assert orig_res.status_code == 200
    assert orig_res.json()["row_count"] == 5
    assert orig_res.json()["dataset_kind"] == "raw"

    # 3. Execute ETL and store processed dataset separately
    proc_res = etl_client.post(
        f"/api/v1/etl/datasets/{raw_id}/process", json=config
    )
    assert proc_res.status_code == 201
    proc_payload = proc_res.json()
    proc_ds = proc_payload["dataset"]
    job = proc_payload["job"]

    assert proc_ds["id"] != raw_id
    assert proc_ds["parent_dataset_id"] == raw_id
    assert proc_ds["dataset_kind"] == "processed"
    assert proc_ds["version"] == 1
    assert proc_ds["row_count"] == 1
    assert job["status"] == "completed"
    assert job["rows_before"] == 5
    assert job["rows_after"] == 1

    # 4. Lineage links raw and processed versions
    lin_res = etl_client.get(f"/api/v1/etl/datasets/{raw_id}/lineage")
    assert lin_res.status_code == 200
    lineage = lin_res.json()
    assert len(lineage["processed_versions"]) == 1
    assert lineage["processed_versions"][0]["id"] == proc_ds["id"]
    assert len(lineage["etl_jobs"]) == 1

    # 5. Processed dataset is previewable independently
    ds_preview = etl_client.get(f"/api/v1/datasets/{proc_ds['id']}/preview")
    assert ds_preview.status_code == 200
    assert ds_preview.json()["rows"][0]["customer_name"] == "Alice"

    # 6. Original dataset still has 5 rows
    orig_preview = etl_client.get(f"/api/v1/datasets/{raw_id}/preview")
    assert orig_preview.status_code == 200
    assert orig_preview.json()["total_rows"] == 5


def test_etl_fill_strategies_and_validation_errors(
    etl_client: TestClient,
) -> None:
    raw_id = _upload_dirty_csv(etl_client)

    # Fill missing values with median after coercing invalid amount
    fill_res = etl_client.post(
        f"/api/v1/etl/datasets/{raw_id}/process",
        json={
            "trim_whitespace": True,
            "missing_values": {"strategy": "fill_median"},
            "duplicates": {"remove_duplicates": True, "keep": "first"},
            "type_conversions": [
                {
                    "column": "amount",
                    "target_type": "float",
                    "invalid_strategy": "coerce_to_null",
                }
            ],
        },
    )
    assert fill_res.status_code == 201
    assert fill_res.json()["dataset"]["row_count"] == 4

    # fail_on_invalid should return 400 when invalid values exist
    fail_res = etl_client.post(
        f"/api/v1/etl/datasets/{raw_id}/preview",
        json={
            "type_conversions": [
                {
                    "column": "amount",
                    "target_type": "float",
                    "invalid_strategy": "fail_on_invalid",
                }
            ]
        },
    )
    assert fail_res.status_code == 400
    assert "cannot be converted" in fail_res.json()["detail"]

    # Unknown column should return 400
    bad_col_res = etl_client.post(
        f"/api/v1/etl/datasets/{raw_id}/preview",
        json={"missing_values": {"strategy": "drop_rows", "columns": ["nope"]}},
    )
    assert bad_col_res.status_code == 400

    # Missing fill_value for fill_constant should return 422
    bad_fill_res = etl_client.post(
        f"/api/v1/etl/datasets/{raw_id}/preview",
        json={"missing_values": {"strategy": "fill_constant"}},
    )
    assert bad_fill_res.status_code == 422

    # Nonexistent dataset should return 404
    assert (
        etl_client.get("/api/v1/etl/datasets/missing-id/profile").status_code
        == 404
    )
