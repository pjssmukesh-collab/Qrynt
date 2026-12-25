from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.auth import hash_password
from app.core.config import Settings, get_settings
from app.db.base import Base
from app.db import models as _models  # noqa: F401
from app.db.models.user import User
from app.db.session import get_db
from app.main import app
from app.services.evaluation import run_benchmark_evaluation


def test_benchmark_evaluation_suite_offline_and_saves_reports(tmp_path: Path) -> None:
    report = run_benchmark_evaluation(
        use_live_gemini=False,
        save_report=True,
        output_dir=tmp_path,
    )

    assert report.mode == "deterministic_offline"
    assert report.total_cases == 9
    assert report.passed_cases == 9
    assert report.failed_cases == 0
    assert report.pass_rate_pct == 100.0
    assert report.sql_generation_success_rate_pct == 100.0
    assert report.sql_execution_success_rate_pct == 100.0
    assert report.result_correctness_rate_pct == 100.0
    assert report.schema_selection_accuracy_pct == 100.0
    assert report.unsafe_sql_rejection_rate_pct == 100.0
    assert report.ai_response_quality_rate_pct == 100.0
    assert report.by_difficulty["easy"].passed == 2
    assert report.by_difficulty["medium"].passed == 2
    assert report.by_difficulty["hard"].passed == 2
    assert report.by_difficulty["security"].passed == 3
    assert report.sql_execution_failures == []
    assert report.incorrect_results == []
    assert report.security_failures == []

    json_file = tmp_path / "latest_report.json"
    txt_file = tmp_path / "latest_summary.txt"
    assert json_file.exists()
    assert txt_file.exists()
    assert "Qrynt AI & Security Evaluation Report" in txt_file.read_text(encoding="utf-8")


def test_evaluation_endpoint_requires_admin() -> None:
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
            APP_ENV="test",
            AUTH_REQUIRED=True,
            JWT_SECRET_KEY="eval-endpoint-secret",
        )

    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_settings] = override_get_settings

    db = TestingSessionLocal()
    db.add(
        User(
            email="evaladmin@qrynt.local",
            hashed_password=hash_password("AdminPass123!"),
            role="admin",
            is_active=True,
        )
    )
    db.commit()
    db.close()

    try:
        client = TestClient(app)

        # Unauthenticated rejected (401)
        assert (
            client.post(
                "/api/v1/evaluation/run",
                json={"use_live_gemini": False, "save_report": False},
            ).status_code
            == 401
        )

        # Analyst rejected (403)
        analyst = client.post(
            "/api/v1/auth/register",
            json={"email": "evalanalyst@qrynt.io", "password": "Password123", "role": "analyst"},
        ).json()
        assert (
            client.post(
                "/api/v1/evaluation/run",
                headers={"Authorization": f"Bearer {analyst['access_token']}"},
                json={"use_live_gemini": False, "save_report": False},
            ).status_code
            == 403
        )

        # Admin succeeds (200)
        admin = client.post(
            "/api/v1/auth/login",
            json={"email": "evaladmin@qrynt.local", "password": "AdminPass123!"},
        ).json()
        res = client.post(
            "/api/v1/evaluation/run",
            headers={"Authorization": f"Bearer {admin['access_token']}"},
            json={"use_live_gemini": False, "save_report": False},
        )
        assert res.status_code == 200
        assert res.json()["pass_rate_pct"] == 100.0
    finally:
        app.dependency_overrides.clear()
        engine.dispose()
