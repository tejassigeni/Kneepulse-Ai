import os
import sys
import uuid
from pathlib import Path

import httpx
import pytest
from sensor_simulator.clients import BackendClient
from sensor_simulator.generators import simulate
from sensor_simulator.scenarios import build_config
from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import sessionmaker

BACKEND_DIR = Path(__file__).resolve().parents[2] / "backend"


def test_process_session_postgresql_e2e(monkeypatch):
    test_db_url = os.environ.get("TEST_DATABASE_URL", "")
    if not test_db_url.startswith("postgresql"):
        pytest.skip("Set TEST_DATABASE_URL to a PostgreSQL instance for E2E DB verification.")

    sys.path.insert(0, str(BACKEND_DIR))
    monkeypatch.setenv("DATABASE_URL", test_db_url)
    monkeypatch.setenv("AUTH_ENFORCE", "false")

    from alembic import command
    from alembic.config import Config
    from app.core.config import get_settings
    from app.db.models import ProcessedSessionMetric, RawSensorSample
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
    try:
        with TestClient(app) as api_client:
            # Unknown session -> 404
            assert api_client.post(f"/api/v1/sessions/{uuid.uuid4()}/process").status_code == 404

            patient = api_client.post(
                "/api/v1/patients",
                json={"patient_code": "PAT-PROC-E2E", "display_name": "Proc E2E Patient"},
            ).json()
            device = api_client.post(
                "/api/v1/devices",
                json={"device_code": "SIM-PROC-DEV", "device_type": "virtual_simulator"},
            ).json()
            empty_ses = api_client.post(
                "/api/v1/sessions",
                json={
                    "patient_id": patient["id"],
                    "device_id": device["id"],
                    "affected_limb": "right",
                    "data_source": "simulator",
                },
            ).json()
            # Session with 0 samples -> 422
            assert api_client.post(f"/api/v1/sessions/{empty_ses['id']}/process").status_code == 422

            # Stream a 3-rep simulated session and process it
            sim_res = simulate(
                build_config("normal", repetitions=3, sampling_rate_hz=50.0, seed=42)
            )
            api_client.base_url = httpx.URL("http://testserver/api/v1")
            sim_client = BackendClient(base_url="http://testserver/api/v1", client=api_client)
            report = sim_client.stream_simulation(
                empty_ses["id"], sim_res, batch_size=200, device_id=device["id"], verify=True
            )
            assert report.batches_failed == 0
            assert report.samples_inserted == sim_res.total_samples

            proc_resp = api_client.post(f"/sessions/{empty_ses['id']}/process")
            assert proc_resp.status_code == 200
            body = proc_resp.json()
            assert body["summary_metrics"]["repetition_count"] == 3.0
            assert abs(body["summary_metrics"]["mean_rep_rom_deg"] - 85.0) < 3.0
            assert len(body["repetitions"]) == 3

            # Stored metrics endpoint returns persisted records
            metrics_resp = api_client.get(f"/sessions/{empty_ses['id']}/metrics")
            assert metrics_resp.status_code == 200
            stored_metrics = metrics_resp.json()
            assert len(stored_metrics) == len(body["metrics"])

            # Re-processing replaces cleanly without duplicating
            reproc = api_client.post(
                f"/sessions/{empty_ses['id']}/process",
                json={"reference_knee_angle_deg": 90.0},
            )
            assert reproc.status_code == 200
            stored_after = api_client.get(f"/sessions/{empty_ses['id']}/metrics").json()
            assert len(stored_after) == len(stored_metrics)

        with SessionLocal() as db:
            raw_count = db.scalar(
                select(func.count())
                .select_from(RawSensorSample)
                .where(RawSensorSample.session_id == uuid.UUID(empty_ses["id"]))
            )
            metric_count = db.scalar(
                select(func.count())
                .select_from(ProcessedSessionMetric)
                .where(ProcessedSessionMetric.session_id == uuid.UUID(empty_ses["id"]))
            )
            assert raw_count == sim_res.total_samples
            assert metric_count == len(stored_after)
            for table in reversed(Base.metadata.sorted_tables):
                db.execute(table.delete())
            db.commit()
    finally:
        engine.dispose()
        for fn in (get_settings, get_engine, _session_factory):
            fn.cache_clear()
