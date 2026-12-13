"""Shared PostgreSQL integration fixtures for cross-module Phase 8 tests."""

from __future__ import annotations

import os
import sys
from collections.abc import Callable
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text

REPO_ROOT = Path(__file__).resolve().parents[2]
BACKEND_DIR = REPO_ROOT / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

TEST_DB_URL = os.environ.get("TEST_DATABASE_URL", "")


def _require_postgresql_url() -> str:
    if not TEST_DB_URL.startswith("postgresql"):
        pytest.fail(
            "Phase 8 integration tests require TEST_DATABASE_URL pointing to PostgreSQL "
            '(e.g. "postgresql+psycopg://postgres:@127.0.0.1:58699/kneepulse_test").'
        )
    return TEST_DB_URL


def reset_backend_caches() -> None:
    from app.core.config import get_settings
    from app.db.session import _session_factory, get_engine

    if get_engine.cache_info().currsize > 0:
        get_engine().dispose()
    get_settings.cache_clear()
    get_engine.cache_clear()
    _session_factory.cache_clear()


@pytest.fixture(scope="session", autouse=True)
def _apply_alembic_migrations() -> None:
    db_url = _require_postgresql_url()
    os.environ["DATABASE_URL"] = db_url
    os.environ["AUTH_ENFORCE"] = "false"
    reset_backend_caches()

    # Verify connectivity cleanly before running migrations.
    probe_engine = create_engine(db_url)
    try:
        with probe_engine.connect() as conn:
            conn.execute(text("SELECT 1"))
    finally:
        probe_engine.dispose()

    cfg = Config(str(BACKEND_DIR / "alembic.ini"))
    cfg.set_main_option("script_location", str(BACKEND_DIR / "alembic"))
    cfg.set_main_option("sqlalchemy.url", db_url)
    command.upgrade(cfg, "head")
    reset_backend_caches()
    yield
    reset_backend_caches()


@pytest.fixture()
def pg_engine():
    db_url = _require_postgresql_url()
    engine = create_engine(db_url)
    try:
        yield engine
    finally:
        engine.dispose()


@pytest.fixture()
def pg_db():
    from app.db.session import Base, _session_factory

    os.environ["DATABASE_URL"] = _require_postgresql_url()
    reset_backend_caches()
    db = _session_factory()()
    try:
        for table in reversed(Base.metadata.sorted_tables):
            db.execute(table.delete())
        db.commit()
        yield db
    finally:
        db.rollback()
        for table in reversed(Base.metadata.sorted_tables):
            db.execute(table.delete())
        db.commit()
        db.close()


@pytest.fixture()
def pg_client(pg_db):
    from app.main import create_app

    with TestClient(create_app()) as client:
        yield client


@pytest.fixture()
def token_factory() -> Callable[[str, str | None], dict[str, str]]:
    from app.core.security import create_access_token

    def _headers(role: str, actor_id: str | None = None) -> dict[str, str]:
        token, _ = create_access_token(role=role, actor_id=actor_id)  # type: ignore[arg-type]
        return {"Authorization": f"Bearer {token}"}

    return _headers


@pytest.fixture()
def reset_caches() -> Callable[[], None]:
    return reset_backend_caches
