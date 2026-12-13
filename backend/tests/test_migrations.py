import os
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.engine import make_url

BACKEND_DIR = Path(__file__).resolve().parents[1]

EXPECTED_TABLES = {
    "patients",
    "physiotherapists",
    "patient_physiotherapist_assignments",
    "sensor_devices",
    "rehabilitation_sessions",
    "raw_sensor_samples",
    "processed_session_metrics",
    "anomaly_events",
    "prediction_results",
    "symptom_reports",
    "user_accounts",
    "revoked_tokens",
    "exercise_plans",
    "performance_reports",
    "alembic_version",
}


def _make_alembic_cfg(db_url: str) -> Config:
    cfg = Config(str(BACKEND_DIR / "alembic.ini"))
    cfg.set_main_option("script_location", str(BACKEND_DIR / "alembic"))
    cfg.set_main_option("sqlalchemy.url", db_url)
    return cfg


def test_alembic_upgrade_and_downgrade_fresh_sqlite(tmp_path, monkeypatch):
    db_path = tmp_path / "fresh_mig.sqlite3"
    db_url = f"sqlite:///{db_path}"
    monkeypatch.setenv("DATABASE_URL", db_url)

    from app.core.config import get_settings

    cfg = _make_alembic_cfg(db_url)
    try:
        command.upgrade(cfg, "head")

        engine = create_engine(db_url)
        tables = set(inspect(engine).get_table_names())
        assert EXPECTED_TABLES.issubset(tables)

        command.downgrade(cfg, "base")
        tables_after = set(inspect(engine).get_table_names())
        assert "patients" not in tables_after
        assert "raw_sensor_samples" not in tables_after
        engine.dispose()
    finally:
        get_settings.cache_clear()


def test_alembic_upgrade_and_downgrade_fresh_postgresql(monkeypatch):
    test_url = os.environ.get("TEST_DATABASE_URL", "")
    if not test_url.startswith("postgresql"):
        pytest.skip("TEST_DATABASE_URL is not PostgreSQL")

    parsed = make_url(test_url)
    admin_url = parsed.set(database="postgres")
    mig_db = "kneepulse_mig_test"
    mig_url = parsed.set(database=mig_db)

    admin_engine = create_engine(admin_url, isolation_level="AUTOCOMMIT")
    with admin_engine.connect() as conn:
        conn.execute(text(f'DROP DATABASE IF EXISTS "{mig_db}"'))
        conn.execute(text(f'CREATE DATABASE "{mig_db}"'))

    try:
        mig_url_str = mig_url.render_as_string(hide_password=False)
        monkeypatch.setenv("DATABASE_URL", mig_url_str)
        cfg = _make_alembic_cfg(mig_url_str)
        command.upgrade(cfg, "head")

        mig_engine = create_engine(mig_url_str)
        inspector = inspect(mig_engine)
        assert EXPECTED_TABLES.issubset(set(inspector.get_table_names()))

        # Confirm PostgreSQL uses native JSONB for flexible metadata columns
        dev_cols = {c["name"]: str(c["type"]).upper() for c in inspector.get_columns("sensor_devices")}
        assert "JSONB" in dev_cols["configuration_metadata"]

        command.downgrade(cfg, "base")
        assert "patients" not in set(inspect(mig_engine).get_table_names())
        mig_engine.dispose()
    finally:
        from app.core.config import get_settings

        get_settings.cache_clear()
        with admin_engine.connect() as conn:
            conn.execute(text(f'DROP DATABASE IF EXISTS "{mig_db}"'))
        admin_engine.dispose()

