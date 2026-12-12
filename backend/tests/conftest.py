import os
import sys
from pathlib import Path

import pytest

# Tests run against an isolated SQLite DB unless TEST_DATABASE_URL is provided
# (e.g. a real PostgreSQL instance for integration runs).
_TEST_DB = Path(__file__).parent / ".test.sqlite3"
os.environ["DATABASE_URL"] = os.environ.get("TEST_DATABASE_URL", f"sqlite:///{_TEST_DB}")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


@pytest.fixture()
def client():
    from app.core.config import get_settings
    from app.db.session import _session_factory, get_engine
    from fastapi.testclient import TestClient

    get_settings.cache_clear()
    get_engine.cache_clear()
    _session_factory.cache_clear()
    from app.main import create_app

    with TestClient(create_app()) as c:
        yield c
