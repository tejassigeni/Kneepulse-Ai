import os
import sys
from pathlib import Path

import httpx
import pytest
from sensor_simulator.clients import BackendClient, BackendClientError
from sensor_simulator.generators import simulate
from sensor_simulator.scenarios import build_config
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker

BACKEND_DIR = Path(__file__).resolve().parents[2] / "backend"


def test_backend_client_handles_rejection_and_network_errors():
    def _handler(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("/samples/batch"):
            return httpx.Response(409, json={"error": "session_closed", "detail": "Closed"})
        return httpx.Response(200, json={"total": 0, "items": []})

    res = simulate(build_config("normal", repetitions=1, sampling_rate_hz=10.0, seed=1))
    with httpx.Client(base_url="http://mock.test/api/v1", transport=httpx.MockTransport(_handler)) as hc:
        client = BackendClient(client=hc)
        report = client.stream_simulation("ses-1", res, batch_size=50, verify=False)
        assert report.batches_failed >= 1
        assert report.failures[0].status_code == 409

    def _net_fail(_request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("connection refused")

    with httpx.Client(base_url="http://mock.test/api/v1", transport=httpx.MockTransport(_net_fail)) as hc:
        client = BackendClient(client=hc)
        with pytest.raises(BackendClientError, match="Network error"):
            client.check_readiness()


def test_end_to_end_simulation_to_postgresql(monkeypatch):
    test_db_url = os.environ.get("TEST_DATABASE_URL", "")
    if not test_db_url.startswith("postgresql"):
        pytest.skip("Set TEST_DATABASE_URL to a PostgreSQL instance for E2E DB verification.")

    sys.path.insert(0, str(BACKEND_DIR))
    monkeypatch.setenv("DATABASE_URL", test_db_url)
    monkeypatch.setenv("AUTH_ENFORCE", "false")

    from alembic import command
    from alembic.config import Config
    from app.core.config import get_settings
    from app.db.models import RawSensorSample
    from app.db.session import Base, _session_factory, get_engine
    from app.main import create_app
    from fastapi.testclient import TestClient

    for fn in (get_settings, get_engine, _session_factory):
        fn.cache_clear()

    cfg = Config(str(BACKEND_DIR / "alembic.ini"))
    cfg.set_main_option("script_location", str(BACKEND_DIR / "alembic"))
    cfg.set_main_option("sqlalchemy.url", test_db_url)
    command.upgrade(cfg, "head")

    engine = create_engine(test_db_url)
    SessionLocal = sessionmaker(bind=engine)
    with SessionLocal() as db:
        for table in reversed(Base.metadata.sorted_tables):
            db.execute(table.delete())
        db.commit()

    app = create_app()
    with TestClient(app) as api_client:
        sim_result = simulate(
            build_config("normal", repetitions=2, sampling_rate_hz=25.0, seed=123)
        )
        # TestClient is an httpx.Client subclass with base_url="http://testserver"
        client = BackendClient(base_url="http://testserver/api/v1", client=api_client)
        # Prefix routes with /api/v1 since TestClient base_url is root
        patient = api_client.post(
            "/api/v1/patients",
            json={"patient_code": "PAT-E2E-SIM", "display_name": "E2E Sim Patient"},
        ).json()
        device = api_client.post(
            "/api/v1/devices",
            json={"device_code": "SIM-E2E-DEV", "device_type": "virtual_simulator"},
        ).json()
        session = api_client.post(
            "/api/v1/sessions",
            json={
                "patient_id": patient["id"],
                "device_id": device["id"],
                "affected_limb": "right",
                "data_source": "simulator",
            },
        ).json()

        # Stream via BackendClient using /api/v1 base_url
        api_client.base_url = httpx.URL("http://testserver/api/v1")
        report = client.stream_simulation(
            session["id"],
            sim_result,
            batch_size=100,
            device_id=device["id"],
            verify=True,
        )
        assert report.batches_failed == 0
        assert report.samples_inserted == sim_result.total_samples
        assert report.verified_total == sim_result.total_samples

        # Verify retrieved API samples match generated readings
        fetched = client.fetch_samples(session["id"], limit=1000, offset=0)
        assert fetched["total"] == sim_result.total_samples
        thigh_rows = [r for r in fetched["items"] if r["sensor_segment"] == "thigh"]
        shank_rows = [r for r in fetched["items"] if r["sensor_segment"] == "shank"]
        assert len(thigh_rows) == sim_result.stream("thigh", "right").n_delivered
        assert len(shank_rows) == sim_result.stream("shank", "right").n_delivered
        assert abs(thigh_rows[0]["accel_z"] - float(sim_result.stream("thigh", "right").accel[0, 2])) < 1e-6

    # Verify directly in PostgreSQL
    with SessionLocal() as db:
        pg_rows = db.scalars(
            select(RawSensorSample).where(RawSensorSample.session_id == session["id"])
        ).all()
        assert len(pg_rows) == sim_result.total_samples
        assert {r.sensor_segment for r in pg_rows} == {"thigh", "shank"}
        for table in reversed(Base.metadata.sorted_tables):
            db.execute(table.delete())
        db.commit()
    engine.dispose()
