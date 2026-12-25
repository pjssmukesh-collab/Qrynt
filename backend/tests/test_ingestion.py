from io import BytesIO
from pathlib import Path

import pandas as pd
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
def test_client():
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
        return Settings(MAX_UPLOAD_SIZE_MB=1, APP_ENV="test", AUTH_REQUIRED=False)

    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_settings] = override_get_settings

    try:
        yield TestClient(app)
    finally:
        app.dependency_overrides.clear()
        engine.dispose()


def _make_xlsx_bytes(sheets: dict[str, pd.DataFrame]) -> bytes:
    buf = BytesIO()
    with pd.ExcelWriter(buf, engine="openpyxl") as writer:
        for name, df in sheets.items():
            df.to_excel(writer, sheet_name=name, index=False)
    return buf.getvalue()


def test_upload_csv_and_preview_and_delete(test_client: TestClient) -> None:
    csv_content = b"Order ID,Customer Name,Amount,Paid\n1,Alice,120.5,true\n2,Bob,85.0,false\n"

    response = test_client.post(
        "/api/v1/datasets/upload",
        files={"file": ("orders.csv", csv_content, "text/csv")},
        data={"dataset_name": "Orders Sample"},
    )
    assert response.status_code == 201
    payload = response.json()

    dataset = payload["dataset"]
    job = payload["job"]
    assert dataset["name"] == "Orders Sample"
    assert dataset["source_type"] == "csv"
    assert dataset["row_count"] == 2
    assert dataset["column_count"] == 4
    assert dataset["status"] == "completed"
    assert job["status"] == "completed"
    assert job["rows_imported"] == 2

    # List datasets
    list_res = test_client.get("/api/v1/datasets")
    assert list_res.status_code == 200
    assert list_res.json()["total"] == 1

    # Preview rows
    preview_res = test_client.get(f"/api/v1/datasets/{dataset['id']}/preview?limit=10&offset=0")
    assert preview_res.status_code == 200
    preview = preview_res.json()
    assert preview["total_rows"] == 2
    assert preview["columns"] == ["order_id", "customer_name", "amount", "paid"]
    assert preview["rows"][0]["customer_name"] == "Alice"

    # Import jobs list & detail
    jobs_res = test_client.get("/api/v1/import-jobs")
    assert jobs_res.status_code == 200
    assert jobs_res.json()["total"] == 1

    job_res = test_client.get(f"/api/v1/import-jobs/{job['id']}")
    assert job_res.status_code == 200
    assert job_res.json()["status"] == "completed"

    # Delete dataset
    del_res = test_client.delete(f"/api/v1/datasets/{dataset['id']}")
    assert del_res.status_code == 204

    assert test_client.get(f"/api/v1/datasets/{dataset['id']}").status_code == 404


def test_upload_excel_with_sheet_inspection(test_client: TestClient) -> None:
    xlsx_bytes = _make_xlsx_bytes(
        {
            "Summary": pd.DataFrame({"metric": ["revenue"], "value": [1000]}),
            "Sales": pd.DataFrame(
                {
                    "Product": ["Widget A", "Widget B", "Widget C"],
                    "Units": [10, 20, 15],
                }
            ),
        }
    )

    sheets_res = test_client.post(
        "/api/v1/datasets/excel-sheets",
        files={
            "file": (
                "report.xlsx",
                xlsx_bytes,
                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            )
        },
    )
    assert sheets_res.status_code == 200
    assert sheets_res.json()["sheets"] == ["Summary", "Sales"]

    upload_res = test_client.post(
        "/api/v1/datasets/upload",
        files={
            "file": (
                "report.xlsx",
                xlsx_bytes,
                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            )
        },
        data={"dataset_name": "Sales Sheet", "sheet_name": "Sales"},
    )
    assert upload_res.status_code == 201
    dataset = upload_res.json()["dataset"]
    assert dataset["source_type"] == "excel"
    assert dataset["sheet_name"] == "Sales"
    assert dataset["row_count"] == 3
    assert dataset["column_count"] == 2


def test_upload_invalid_file_cases(test_client: TestClient) -> None:
    # Unsupported extension
    res_ext = test_client.post(
        "/api/v1/datasets/upload",
        files={"file": ("notes.txt", b"hello", "text/plain")},
    )
    assert res_ext.status_code == 400
    assert "Unsupported file format" in res_ext.json()["detail"]

    # Empty file
    res_empty = test_client.post(
        "/api/v1/datasets/upload",
        files={"file": ("empty.csv", b"", "text/csv")},
    )
    assert res_empty.status_code == 400
    assert "empty" in res_empty.json()["detail"].lower()

    # Headers only (no rows)
    res_no_rows = test_client.post(
        "/api/v1/datasets/upload",
        files={"file": ("headers.csv", b"col1,col2\n", "text/csv")},
    )
    assert res_no_rows.status_code == 400
    assert "no data rows" in res_no_rows.json()["detail"].lower()

    # Corrupted Excel file
    res_corrupt = test_client.post(
        "/api/v1/datasets/upload",
        files={"file": ("broken.xlsx", b"not-an-excel-file", "application/octet-stream")},
    )
    assert res_corrupt.status_code == 400

    # Oversized file (>1 MB in test settings)
    oversized = b"a,b\n" + (b"1,2\n" * 300_000)
    res_large = test_client.post(
        "/api/v1/datasets/upload",
        files={"file": ("big.csv", oversized, "text/csv")},
    )
    assert res_large.status_code == 413


def test_data_source_sqlite_connect_browse_and_import(
    test_client: TestClient, tmp_path: Path
) -> None:
    source_db_path = tmp_path / "external_source.db"
    source_engine = create_engine(f"sqlite:///{source_db_path}")
    pd.DataFrame(
        {
            "customer_id": [101, 102, 103],
            "region": ["North", "South", "West"],
            "spend": [250.0, 410.5, 99.9],
        }
    ).to_sql("customers", con=source_engine, index=False)
    source_engine.dispose()

    # Test raw connection
    test_res = test_client.post(
        "/api/v1/data-sources/test",
        json={"db_type": "sqlite", "database_name": str(source_db_path)},
    )
    assert test_res.status_code == 200
    assert test_res.json()["success"] is True

    # Save connection
    create_res = test_client.post(
        "/api/v1/data-sources",
        json={
            "name": "Local SQLite Source",
            "db_type": "sqlite",
            "database_name": str(source_db_path),
            "verify_connection": True,
        },
    )
    assert create_res.status_code == 201
    source_id = create_res.json()["id"]
    assert "password" not in create_res.json()
    assert "encrypted_password" not in create_res.json()

    # Browse tables
    tables_res = test_client.get(f"/api/v1/data-sources/{source_id}/tables")
    assert tables_res.status_code == 200
    tables = tables_res.json()["tables"]
    assert len(tables) == 1
    assert tables[0]["table_name"] == "customers"

    # Import table
    import_res = test_client.post(
        f"/api/v1/data-sources/{source_id}/import",
        json={
            "table_name": "customers",
            "dataset_name": "Imported Customers",
            "row_limit": 2,
        },
    )
    assert import_res.status_code == 201
    dataset = import_res.json()["dataset"]
    assert dataset["source_type"] == "database"
    assert dataset["row_count"] == 2
    assert dataset["column_count"] == 3

    # Verify missing table handled cleanly
    bad_import_res = test_client.post(
        f"/api/v1/data-sources/{source_id}/import",
        json={"table_name": "does_not_exist"},
    )
    assert bad_import_res.status_code == 502

    # Delete source
    del_src = test_client.delete(f"/api/v1/data-sources/{source_id}")
    assert del_src.status_code == 204


def test_data_source_validation_errors(test_client: TestClient) -> None:
    # Missing host & username for PostgreSQL
    res = test_client.post(
        "/api/v1/data-sources",
        json={
            "name": "Bad PG",
            "db_type": "postgresql",
            "database_name": "analytics",
        },
    )
    assert res.status_code == 422

    # Not found source
    assert test_client.get("/api/v1/data-sources/nonexistent-id").status_code == 404
    assert test_client.get("/api/v1/datasets/nonexistent-id").status_code == 404
    assert test_client.get("/api/v1/import-jobs/nonexistent-id").status_code == 404


def test_upload_csv_with_metadata_preamble(test_client: TestClient) -> None:
    nasa_power_like_csv = (
        b"-BEGIN HEADER-\n"
        b"NASA/POWER CERES/MERRA2 Native Resolution Daily Data\n"
        b"Dates (month/day/year): 01/01/2015 through 12/31/2015\n"
        b"-END HEADER-\n"
        b"LAT,LON,YEAR,DOY,T2M\n"
        b"12.5,77.5,2015,1,24.1\n"
        b"12.5,77.5,2015,2,24.8\n"
    )
    res = test_client.post(
        "/api/v1/datasets/upload",
        files={"file": ("POWER_Regional_Daily.csv", nasa_power_like_csv, "text/csv")},
    )
    assert res.status_code == 201
    ds = res.json()["dataset"]
    assert ds["row_count"] == 2
    assert ds["column_count"] == 5
