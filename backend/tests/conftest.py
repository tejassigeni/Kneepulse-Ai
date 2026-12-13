import os
import sys
from pathlib import Path

import pytest

# Tests run against an isolated SQLite DB unless TEST_DATABASE_URL is provided
# (e.g. a real PostgreSQL instance for integration runs).
_TEST_DB = Path(__file__).parent / ".test.sqlite3"
os.environ["DATABASE_URL"] = os.environ.get("TEST_DATABASE_URL", f"sqlite:///{_TEST_DB}")
os.environ["AUTH_ENFORCE"] = "false"
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


def _reset_caches() -> None:
    from app.core.config import get_settings
    from app.db.session import _session_factory, get_engine

    if get_engine.cache_info().currsize > 0:
        get_engine().dispose()
    get_settings.cache_clear()
    get_engine.cache_clear()
    _session_factory.cache_clear()


@pytest.fixture(scope="session", autouse=True)
def _setup_schema():
    from app.db import models  # noqa: F401
    from app.db.session import Base, get_engine

    _reset_caches()
    engine = get_engine()
    if engine.dialect.name == "sqlite" and _TEST_DB.exists():
        _TEST_DB.unlink()
    if engine.dialect.name == "postgresql":
        from alembic import command
        from alembic.config import Config

        cfg = Config(str(Path(__file__).resolve().parents[1] / "alembic.ini"))
        cfg.set_main_option("script_location", str(Path(__file__).resolve().parents[1] / "alembic"))
        cfg.set_main_option("sqlalchemy.url", os.environ["DATABASE_URL"])
        command.upgrade(cfg, "head")
    else:
        Base.metadata.create_all(bind=engine)
    yield
    current_engine = get_engine()
    if current_engine.dialect.name == "sqlite":
        current_engine.dispose()
        if _TEST_DB.exists():
            _TEST_DB.unlink()


@pytest.fixture()
def db_session():
    from app.db.session import Base, _session_factory

    _reset_caches()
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
def client(db_session):
    from app.main import create_app
    from fastapi.testclient import TestClient

    with TestClient(create_app()) as c:
        yield c
