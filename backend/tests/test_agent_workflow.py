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
def agent_client():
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


def _seed_sales_datasets(client: TestClient) -> tuple[str, str]:
    res_cust = client.post(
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

    res_ord = client.post(
        "/api/v1/datasets/upload",
        files={
            "file": (
                "orders.csv",
                b"id,customer_id,amount,year\n101,1,150.0,2025\n102,1,200.0,2026\n103,2,90.0,2026\n",
                "text/csv",
            )
        },
        data={"dataset_name": "orders"},
    )
    assert res_ord.status_code == 201

    client.post("/api/v1/schema/analyze", json={})
    return (
        res_cust.json()["dataset"]["target_table_name"],
        res_ord.json()["dataset"]["target_table_name"],
    )


def test_agent_full_tool_calling_workflow_and_followup(
    agent_client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    cust_table, ord_table = _seed_sales_datasets(agent_client)

    join_sql = (
        f'SELECT c.name, SUM(o.amount) AS total_sales '
        f'FROM "{ord_table}" o '
        f'JOIN "{cust_table}" c ON o.customer_id = c.id '
        f'GROUP BY c.name ORDER BY total_sales DESC LIMIT 10'
    )
    followup_sql = (
        f'SELECT c.name, SUM(o.amount) AS total_sales '
        f'FROM "{ord_table}" o '
        f'JOIN "{cust_table}" c ON o.customer_id = c.id '
        f'WHERE o.year = 2026 '
        f'GROUP BY c.name ORDER BY total_sales DESC LIMIT 10'
    )

    state = {"turn": 0, "step": 0, "table_ids": []}

    def fake_gemini_with_tools(contents, system_instruction, tool_declarations, settings):
        # Capture table_ids from functionResponse if present
        for msg in contents:
            for part in msg.get("parts", []):
                if "functionResponse" in part:
                    fr = part["functionResponse"]
                    if fr["name"] == "retrieve_relevant_schema":
                        state["table_ids"] = fr["response"]["result"].get("table_ids", [])

        step = state["step"]
        state["step"] += 1
        sql_to_use = join_sql if state["turn"] == 0 else followup_sql

        if step == 0:
            return {
                "role": "model",
                "parts": [
                    {
                        "functionCall": {
                            "name": "retrieve_relevant_schema",
                            "args": {"question": "top customers total sales"},
                        }
                    }
                ],
            }
        if step == 1:
            return {
                "role": "model",
                "parts": [
                    {
                        "functionCall": {
                            "name": "discover_relationships",
                            "args": {"table_ids": state["table_ids"]},
                        }
                    }
                ],
            }
        if step == 2:
            return {
                "role": "model",
                "parts": [
                    {
                        "functionCall": {
                            "name": "validate_sql",
                            "args": {"sql": sql_to_use},
                        }
                    }
                ],
            }
        if step == 3:
            return {
                "role": "model",
                "parts": [
                    {
                        "functionCall": {
                            "name": "execute_sql",
                            "args": {"sql": sql_to_use},
                        }
                    }
                ],
            }
        explanation = (
            "Alice leads with $350.00 in total sales, followed by Bob with $90.00."
            if state["turn"] == 0
            else "In 2026, Alice leads with $200.00 in total sales, followed by Bob with $90.00."
        )
        return {"role": "model", "parts": [{"text": explanation}]}

    monkeypatch.setattr(
        "app.services.agent_service.call_gemini_with_tools", fake_gemini_with_tools
    )

    # Turn 1: initial question
    res1 = agent_client.post(
        "/api/v1/agent/ask",
        json={"question": "Show me the top 10 customers based on total sales"},
    )
    assert res1.status_code == 200
    data1 = res1.json()
    session_id = data1["session_id"]
    asst1 = data1["assistant_message"]

    assert asst1["execution_status"] == "executed"
    assert asst1["row_count"] == 2
    assert asst1["result_preview"]["rows"][0]["name"] == "Alice"
    assert asst1["result_preview"]["rows"][0]["total_sales"] == 350.0
    assert [tc["tool_name"] for tc in asst1["tool_calls"]] == [
        "retrieve_relevant_schema",
        "discover_relationships",
        "validate_sql",
        "execute_sql",
    ]

    # Turn 2: follow-up question in the same session
    state["turn"] = 1
    state["step"] = 0
    res2 = agent_client.post(
        "/api/v1/agent/ask",
        json={"question": "Now show only 2026", "session_id": session_id},
    )
    assert res2.status_code == 200
    asst2 = res2.json()["assistant_message"]
    assert asst2["execution_status"] == "executed"
    assert asst2["result_preview"]["rows"][0]["total_sales"] == 200.0
    assert "2026" in asst2["content"]

    # Session detail & QueryHistory persisted
    sess_res = agent_client.get(f"/api/v1/agent/sessions/{session_id}")
    assert sess_res.status_code == 200
    assert len(sess_res.json()["messages"]) == 4

    hist_res = agent_client.get("/api/v1/text2sql/history")
    assert hist_res.status_code == 200
    assert hist_res.json()["total"] == 2


def test_agent_self_correction_and_review_mode(
    agent_client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    cust_table, _ = _seed_sales_datasets(agent_client)
    valid_sql = f'SELECT id, name FROM "{cust_table}" ORDER BY id'

    step_counter = {"n": 0}

    def fake_gemini_retry(contents, system_instruction, tool_declarations, settings):
        n = step_counter["n"]
        step_counter["n"] += 1
        if n == 0:
            return {
                "role": "model",
                "parts": [
                    {
                        "functionCall": {
                            "name": "retrieve_relevant_schema",
                            "args": {"question": "customers"},
                        }
                    }
                ],
            }
        if n == 1:
            # First attempt uses an invalid/unauthorized table -> blocked by validate_sql
            return {
                "role": "model",
                "parts": [
                    {
                        "functionCall": {
                            "name": "validate_sql",
                            "args": {"sql": 'SELECT * FROM "wrong_table"'},
                        }
                    }
                ],
            }
        if n == 2:
            # Corrected second attempt passes validate_sql
            return {
                "role": "model",
                "parts": [
                    {
                        "functionCall": {
                            "name": "validate_sql",
                            "args": {"sql": valid_sql},
                        }
                    }
                ],
            }
        return {
            "role": "model",
            "parts": [{"text": "Please review the corrected SQL before executing."}],
        }

    monkeypatch.setattr(
        "app.services.agent_service.call_gemini_with_tools", fake_gemini_retry
    )
    monkeypatch.setattr(
        "app.services.agent_service.explain_query_results_with_gemini",
        lambda **kwargs: f"Found {kwargs['row_count']} customers: Alice and Bob.",
    )

    # Ask with auto_execute=False (review mode)
    ask_res = agent_client.post(
        "/api/v1/agent/ask",
        json={"question": "List customers", "auto_execute": False},
    )
    assert ask_res.status_code == 200
    data = ask_res.json()
    session_id = data["session_id"]
    msg = data["assistant_message"]
    assert msg["execution_status"] == "pending_review"
    assert msg["generated_sql"] == valid_sql
    assert msg["tool_calls"][1]["status"] == "blocked"
    assert msg["tool_calls"][2]["status"] == "success"

    # Unsafe SQL execution must still be rejected with 400
    bad_exec = agent_client.post(
        f"/api/v1/agent/sessions/{session_id}/execute",
        json={"message_id": msg["id"], "sql": f'DROP TABLE "{cust_table}"'},
    )
    assert bad_exec.status_code == 400

    # Review-mode attempt to access internal metadata tables must be rejected with 400
    meta_exec = agent_client.post(
        f"/api/v1/agent/sessions/{session_id}/execute",
        json={"message_id": msg["id"], "sql": "SELECT * FROM data_sources"},
    )
    assert meta_exec.status_code == 400
    assert "data_sources" in meta_exec.json()["detail"]

    # Review-mode attempt to reference nonexistent qualified column must be rejected with 400
    bad_col_exec = agent_client.post(
        f"/api/v1/agent/sessions/{session_id}/execute",
        json={"message_id": msg["id"], "sql": f'SELECT c.bogus_col FROM "{cust_table}" c'},
    )
    assert bad_col_exec.status_code == 400
    assert "bogus_col" in bad_col_exec.json()["detail"]

    # Execute reviewed valid SQL
    exec_res = agent_client.post(
        f"/api/v1/agent/sessions/{session_id}/execute",
        json={"message_id": msg["id"], "sql": valid_sql},
    )
    assert exec_res.status_code == 200
    updated = exec_res.json()
    assert updated["execution_status"] == "executed"
    assert updated["row_count"] == 2
    assert "Alice and Bob" in updated["content"]

    # Delete session
    assert agent_client.delete(f"/api/v1/agent/sessions/{session_id}").status_code == 204
    assert agent_client.get(f"/api/v1/agent/sessions/{session_id}").status_code == 404
