from unittest.mock import MagicMock

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.config import Settings
from app.db.base import Base
from app.db import models as _models  # noqa: F401
from app.services.agent_tools import (
    discover_relationships_tool,
    execute_sql_tool,
    retrieve_relevant_schema_tool,
    validate_sql_tool,
)
from app.services.ingestion_service import import_uploaded_file
from app.services.schema_intelligence import analyze_schemas


@pytest.fixture()
def tools_db():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(bind=engine)
    SessionLocal = sessionmaker(
        bind=engine, autocommit=False, autoflush=False, expire_on_commit=False
    )
    db = SessionLocal()
    settings = Settings(MAX_UPLOAD_SIZE_MB=5, APP_ENV="test")

    import_uploaded_file(
        db=db,
        filename="customers.csv",
        content=b"id,name\n1,Alice\n2,Bob\n",
        settings=settings,
        dataset_name="customers",
    )
    import_uploaded_file(
        db=db,
        filename="orders.csv",
        content=b"id,customer_id,amount\n10,1,100.0\n11,2,250.0\n",
        settings=settings,
        dataset_name="orders",
    )
    import_uploaded_file(
        db=db,
        filename="employees.csv",
        content=b"id,department,salary\n1,Engineering,90000\n",
        settings=settings,
        dataset_name="employees",
    )
    analyze_schemas(db)

    try:
        yield db, settings
    finally:
        db.close()
        engine.dispose()


def test_retrieve_relevant_schema_filters_tables(tools_db) -> None:
    db, _ = tools_db
    res = retrieve_relevant_schema_tool(
        db=db,
        question="Show top customers by order amount",
        max_tables=2,
    )
    names = {t["display_name"] for t in res["tables"]}
    assert "customers" in names
    assert "orders" in names
    assert "employees" not in names


def test_discover_relationships_tool_finds_join(tools_db) -> None:
    db, _ = tools_db
    schema_res = retrieve_relevant_schema_tool(
        db=db, question="customers orders", max_tables=2
    )
    rel_res = discover_relationships_tool(db=db, table_ids=schema_res["table_ids"])
    assert len(rel_res["relationships"]) == 1
    rel = rel_res["relationships"][0]
    assert rel["source_column"] == "customer_id"
    assert rel["target_column"] == "id"


def test_validate_and_execute_sql_tools(tools_db) -> None:
    db, settings = tools_db
    schema_res = retrieve_relevant_schema_tool(
        db=db, question="customers", max_tables=1
    )
    cust_table = schema_res["tables"][0]["table_name"]

    # Valid query passes
    ok = validate_sql_tool(
        sql=f'SELECT id, name FROM "{cust_table}"',
        allowed_table_names=schema_res["allowed_table_names"],
    )
    assert ok["is_valid"] is True

    # Unknown table is blocked
    bad_tbl = validate_sql_tool(
        sql='SELECT * FROM "secret_table"',
        allowed_table_names=schema_res["allowed_table_names"],
    )
    assert bad_tbl["is_valid"] is False

    # DML is blocked by execute_sql_tool directly
    blocked = execute_sql_tool(
        db=db,
        sql=f'DELETE FROM "{cust_table}"',
        settings=settings,
        allowed_table_names=schema_res["allowed_table_names"],
    )
    assert blocked["success"] is False

    # Valid query executes and returns rows
    executed = execute_sql_tool(
        db=db,
        sql=f'SELECT name FROM "{cust_table}" ORDER BY id',
        settings=settings,
        question="List customers",
        allowed_table_names=schema_res["allowed_table_names"],
    )
    assert executed["success"] is True
    assert executed["row_count"] == 2
    assert executed["rows"][0]["name"] == "Alice"


def test_sql_validator_aliases_comma_joins_columns_and_select_into(tools_db) -> None:
    db, _ = tools_db
    schema_res = retrieve_relevant_schema_tool(
        db=db, question="customers orders", max_tables=2
    )
    by_name = {t["display_name"]: t["table_name"] for t in schema_res["tables"]}
    cust_tbl = by_name["customers"]
    ord_tbl = by_name["orders"]
    allowed_tables = schema_res["allowed_table_names"]
    allowed_cols = schema_res["allowed_columns_by_table"]

    # 1. Valid table aliases in JOIN
    ok_alias = validate_sql_tool(
        sql=(
            f'SELECT c.name, o.amount FROM "{ord_tbl}" AS o '
            f'JOIN "{cust_tbl}" c ON o.customer_id = c.id'
        ),
        allowed_table_names=allowed_tables,
        allowed_columns_by_table=allowed_cols,
    )
    assert ok_alias["is_valid"] is True

    # 2. Valid comma-separated join
    ok_comma = validate_sql_tool(
        sql=(
            f'SELECT c.name, o.amount FROM "{ord_tbl}" o, "{cust_tbl}" c '
            f'WHERE o.customer_id = c.id'
        ),
        allowed_table_names=allowed_tables,
        allowed_columns_by_table=allowed_cols,
    )
    assert ok_comma["is_valid"] is True

    # 3. Invalid qualified column on alias
    bad_col = validate_sql_tool(
        sql=f'SELECT o.nonexistent_col FROM "{ord_tbl}" o',
        allowed_table_names=allowed_tables,
        allowed_columns_by_table=allowed_cols,
    )
    assert bad_col["is_valid"] is False
    assert "does not exist" in bad_col["errors"][0]

    # 4. Comma-join referencing unauthorized table
    bad_comma_tbl = validate_sql_tool(
        sql=f'SELECT o.id FROM "{ord_tbl}" o, data_sources ds',
        allowed_table_names=allowed_tables,
        allowed_columns_by_table=allowed_cols,
    )
    assert bad_comma_tbl["is_valid"] is False
    assert "data_sources" in bad_comma_tbl["errors"][0]

    # 5. PostgreSQL SELECT ... INTO rejected
    bad_select_into = validate_sql_tool(
        sql=f'SELECT * INTO evil_copy FROM "{cust_tbl}"',
        allowed_table_names=allowed_tables,
        allowed_columns_by_table=allowed_cols,
    )
    assert bad_select_into["is_valid"] is False
    assert "SELECT INTO" in bad_select_into["errors"][0]
