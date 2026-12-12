def test_health_ok(client):
    r = client.get("/api/v1/health")
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "ok"
    assert body["version"] == "0.1.0"


def test_readiness_reports_database(client):
    r = client.get("/api/v1/health/ready")
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "ready"
    assert body["database"]["ok"] is True


def test_readiness_503_when_db_unreachable(monkeypatch):
    from app.core.config import get_settings
    from app.db.session import _session_factory, get_engine
    from app.main import create_app
    from fastapi.testclient import TestClient

    monkeypatch.setenv("DATABASE_URL", "postgresql+psycopg://x:y@127.0.0.1:1/none")
    for f in (get_settings, get_engine, _session_factory):
        f.cache_clear()
    try:
        with TestClient(create_app()) as c:
            r = c.get("/api/v1/health/ready")
        assert r.status_code == 503
        assert r.json()["database"]["ok"] is False
    finally:
        for f in (get_settings, get_engine, _session_factory):
            f.cache_clear()


def test_cors_allows_frontend_origin(client):
    r = client.options(
        "/api/v1/health",
        headers={"Origin": "http://localhost:5173", "Access-Control-Request-Method": "GET"},
    )
    assert r.headers.get("access-control-allow-origin") == "http://localhost:5173"
