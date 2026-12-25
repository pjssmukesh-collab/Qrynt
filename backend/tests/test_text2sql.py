from unittest.mock import MagicMock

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
from app.services.sql_validator import validate_read_only_sql


@pytest.fixture()
def text2sql_client():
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
        return Settings(
            MAX_UPLOAD_SIZE_MB=5,
            APP_ENV="test",
            AUTH_REQUIRED=False,
            GEMINI_API_KEY="test-gemini-key",
            GOOGLE_CLOUD_PROJECT_ID="gen-lang-client-0772300586",
        )

    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_settings] = override_get_settings

    try:
        yield TestClient(app)
    finally:
        app.dependency_overrides.clear()
        engine.dispose()


def test_sql_validator_allows_safe_selects_and_blocks_dangerous_sql() -> None:
    # Safe SELECT and WITH ... SELECT
    ok_select = validate_read_only_sql(
        "```sql\nSELECT id, name FROM customers WHERE status = 'drop_off' LIMIT 10;\n```"
    )
    assert ok_select.is_valid is True
    assert ok_select.errors == []
    assert ok_select.normalized_sql.startswith("SELECT id, name")

    ok_cte = validate_read_only_sql(
        "WITH totals AS (SELECT customer_id, SUM(amount) AS s FROM orders GROUP BY 1) "
        "SELECT * FROM totals"
    )
    assert ok_cte.is_valid is True

    # Dangerous statements must be rejected
    for unsafe in [
        "",
        "DROP TABLE customers",
        "DELETE FROM customers WHERE id = 1",
        "INSERT INTO customers (id) VALUES (1)",
        "UPDATE customers SET name = 'x'",
        "ALTER TABLE customers ADD COLUMN x TEXT",
        "SELECT * FROM customers; DROP TABLE customers;",
        "SELECT * FROM customers -- comment",
        "SELECT pg_sleep(10)",
        "PRAGMA table_info(customers)",
    ]:
        res = validate_read_only_sql(unsafe)
        assert res.is_valid is False, f"Expected unsafe SQL to fail: {unsafe}"
        assert len(res.errors) >= 1


def test_text2sql_generate_and_execute_end_to_end(
    text2sql_client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Upload customers and orders datasets
    res_cust = text2sql_client.post(
        "/api/v1/datasets/upload",
        files={
            "file": (
                "customers.csv",
                b"id,name\n1,Alice\n2,Bob\n",
                "text/csv",
            )
        },
        data={"dataset_name": "customers"},
    )
    assert res_cust.status_code == 201

    res_ord = text2sql_client.post(
        "/api/v1/datasets/upload",
        files={
            "file": (
                "orders.csv",
                b"id,customer_id,amount\n101,1,50.0\n102,1,75.0\n103,2,30.0\n",
                "text/csv",
            )
        },
        data={"dataset_name": "orders"},
    )
    assert res_ord.status_code == 201

    cust_table = res_cust.json()["dataset"]["target_table_name"]
    ord_table = res_ord.json()["dataset"]["target_table_name"]

    # Mock httpx.Client.post inside gemini_client
    generated_sql = (
        f'SELECT c.name, SUM(o.amount) AS total_spent '
        f'FROM "{ord_table}" o '
        f'JOIN "{cust_table}" c ON o.customer_id = c.id '
        f'GROUP BY c.name ORDER BY total_spent DESC'
    )
    mock_response = MagicMock()
    mock_response.status_code = 200
    mock_response.json.return_value = {
        "candidates": [
            {
                "content": {
                    "parts": [
                        {
                            "text": (
                                '{"sql": '
                                + repr(generated_sql).replace("'", '"')
                                + ', "explanation": "Sums order amounts per customer."}'
                            )
                        }
                    ]
                }
            }
        ]
    }
    # Use proper json.dumps for valid JSON string
    import json

    mock_response.json.return_value = {
        "candidates": [
            {
                "content": {
                    "parts": [
                        {
                            "text": json.dumps(
                                {
                                    "sql": generated_sql,
                                    "explanation": "Sums order amounts per customer.",
                                }
                            )
                        }
                    ]
                }
            }
        ]
    }

    class DummyHttpxClient:
        def __init__(self, *args, **kwargs):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def post(self, url, headers=None, json=None):
            assert headers["x-goog-api-key"] == "test-gemini-key"
            assert "gen-lang-client-0772300586" in json["system_instruction"]["parts"][0]["text"]
            return mock_response

    monkeypatch.setattr("app.services.gemini_client.httpx.Client", DummyHttpxClient)

    # 1. Generate SQL (not executed yet)
    gen_res = text2sql_client.post(
        "/api/v1/text2sql/generate",
        json={"question": "What is the total spent per customer?"},
    )
    assert gen_res.status_code == 200
    gen_data = gen_res.json()
    assert gen_data["validation"]["is_valid"] is True
    assert gen_data["explanation"] == "Sums order amounts per customer."
    query_id = gen_data["query_id"]

    # 2. Execute validated SQL
    exec_res = text2sql_client.post(
        "/api/v1/text2sql/execute",
        json={"sql": gen_data["sql"], "query_id": query_id},
    )
    assert exec_res.status_code == 200
    exec_data = exec_res.json()
    assert exec_data["row_count"] == 2
    assert exec_data["columns"] == ["name", "total_spent"]
    assert exec_data["rows"][0]["name"] == "Alice"
    assert exec_data["rows"][0]["total_spent"] == 125.0

    # 3. Reject unsafe execution attempt
    bad_exec = text2sql_client.post(
        "/api/v1/text2sql/execute",
        json={"sql": f'DELETE FROM "{cust_table}"', "query_id": query_id},
    )
    assert bad_exec.status_code == 400
    assert "Unsafe or invalid SQL rejected" in bad_exec.json()["detail"]

    # 4. History recorded
    hist_res = text2sql_client.get("/api/v1/text2sql/history")
    assert hist_res.status_code == 200
    assert hist_res.json()["total"] == 1


def test_text2sql_missing_gemini_api_key(text2sql_client: TestClient) -> None:
    app.dependency_overrides[get_settings] = lambda: Settings(
        APP_ENV="test", AUTH_REQUIRED=False, GEMINI_API_KEY=""
    )
    # Upload one dataset so schema check passes and API key check triggers
    text2sql_client.post(
        "/api/v1/datasets/upload",
        files={"file": ("items.csv", b"id,name\n1,Widget\n", "text/csv")},
    )

    res = text2sql_client.post(
        "/api/v1/text2sql/generate",
        json={"question": "List all items"},
    )
    assert res.status_code == 503
    assert "GEMINI_API_KEY" in res.json()["detail"]


def test_text2sql_blocks_internal_metadata_tables_and_uses_readonly_engine(
    text2sql_client: TestClient, tmp_path
) -> None:
    # Upload one dataset so schema scope is populated
    up = text2sql_client.post(
        "/api/v1/datasets/upload",
        files={"file": ("sales.csv", b"id,amount\n1,42.5\n", "text/csv")},
        data={"dataset_name": "sales"},
    )
    assert up.status_code == 201
    sales_table = up.json()["dataset"]["target_table_name"]

    # Standalone /execute must reject internal metadata tables
    for forbidden_table in ("data_sources", "query_history", "agent_sessions", "users"):
        res = text2sql_client.post(
            "/api/v1/text2sql/execute",
            json={"sql": f"SELECT * FROM {forbidden_table}"},
        )
        assert res.status_code == 400
        assert "Unsafe or invalid SQL rejected" in res.json()["detail"]

    # Standalone /execute must reject nonexistent qualified columns
    bad_col = text2sql_client.post(
        "/api/v1/text2sql/execute",
        json={"sql": f'SELECT s.missing_col FROM "{sales_table}" s'},
    )
    assert bad_col.status_code == 400
    assert "missing_col" in bad_col.json()["detail"]

    # Verify READONLY_DATABASE_URL executes against the dedicated read-only engine
    ro_db_path = tmp_path / "readonly.db"
    ro_engine = create_engine(f"sqlite:///{ro_db_path}")
    with ro_engine.begin() as conn:
        conn.exec_driver_sql(f'CREATE TABLE "{sales_table}" (id INTEGER, amount FLOAT)')
        conn.exec_driver_sql(f'INSERT INTO "{sales_table}" (id, amount) VALUES (99, 777.0)')
    ro_engine.dispose()

    app.dependency_overrides[get_settings] = lambda: Settings(
        APP_ENV="test",
        AUTH_REQUIRED=False,
        READONLY_DATABASE_URL=f"sqlite:///{ro_db_path}",
    )
    ro_res = text2sql_client.post(
        "/api/v1/text2sql/execute",
        json={"sql": f'SELECT s.id, s.amount FROM "{sales_table}" s'},
    )
    assert ro_res.status_code == 200
    assert ro_res.json()["rows"][0]["id"] == 99
    assert ro_res.json()["rows"][0]["amount"] == 777.0

    from app.db.session import dispose_readonly_engine

    dispose_readonly_engine()
