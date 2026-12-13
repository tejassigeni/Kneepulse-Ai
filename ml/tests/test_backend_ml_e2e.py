import os
import sys
import uuid
from datetime import UTC, datetime, timedelta
from pathlib import Path

import httpx
import pytest
from sensor_simulator.clients import BackendClient
from sensor_simulator.generators import simulate
from sensor_simulator.scenarios import build_config
from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import sessionmaker

BACKEND_DIR = Path(__file__).resolve().parents[2] / "backend"


def _stream_and_process(api_client, sim_client, *, patient_id, device_id, scenario, started_at, seed):
    ses = api_client.post(
        "/api/v1/sessions",
        json={
            "patient_id": patient_id,
            "device_id": device_id,
            "affected_limb": "right",
            "data_source": "simulator",
            "started_at": started_at.isoformat(),
        },
    ).json()
    sim_res = simulate(
        build_config(
            scenario,
            repetitions=3,
            sampling_rate_hz=25.0,
            seed=seed,
            start_time=started_at,
        )
    )
    prev_base = api_client.base_url
    api_client.base_url = httpx.URL("http://testserver/api/v1")
    report = sim_client.stream_simulation(
        ses["id"], sim_res, batch_size=200, device_id=device_id, verify=False
    )
    api_client.base_url = prev_base
    assert report.batches_failed == 0

    proc = api_client.post(f"/api/v1/sessions/{ses['id']}/process")
    assert proc.status_code == 200
    return ses["id"]


def test_ml_pipeline_postgresql_e2e(monkeypatch):
    test_db_url = os.environ.get("TEST_DATABASE_URL", "")
    if not test_db_url.startswith("postgresql"):
        pytest.skip("Set TEST_DATABASE_URL to a PostgreSQL instance for E2E DB verification.")

    sys.path.insert(0, str(BACKEND_DIR))
    monkeypatch.setenv("DATABASE_URL", test_db_url)
    monkeypatch.setenv("AUTH_ENFORCE", "false")

    from alembic import command
    from alembic.config import Config
    from app.core.config import get_settings
    from app.db.models import AnomalyEvent, PredictionResult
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
            sim_client = BackendClient(base_url="http://testserver/api/v1", client=api_client)
            p1 = api_client.post(
                "/api/v1/patients",
                json={"patient_code": "PAT-ML-E2E", "display_name": "ML E2E Patient"},
            ).json()
            p2 = api_client.post(
                "/api/v1/patients",
                json={"patient_code": "PAT-ML-OTHER", "display_name": "Other Patient"},
            ).json()
            dev = api_client.post(
                "/api/v1/devices",
                json={"device_code": "SIM-ML-DEV", "device_type": "virtual_simulator"},
            ).json()

            t0 = datetime(2026, 12, 1, 9, 0, 0, tzinfo=UTC)
            s_ids = []
            for idx, (sc, seed) in enumerate(
                [("normal", 11), ("normal", 12), ("normal", 13), ("reduced_rom", 14)]
            ):
                sid = _stream_and_process(
                    api_client,
                    sim_client,
                    patient_id=p1["id"],
                    device_id=dev["id"],
                    scenario=sc,
                    started_at=t0 + timedelta(days=idx * 2),
                    seed=seed,
                )
                s_ids.append(sid)

            # Log symptom report on latest session
            assert (
                api_client.post(
                    f"/api/v1/sessions/{s_ids[-1]}/symptoms",
                    json={"pain_score": 6, "stiffness_score": 5, "swelling_reported": False},
                ).status_code
                == 201
            )

            # 1. Baseline
            base_resp = api_client.get(f"/api/v1/patients/{p1['id']}/baseline")
            assert base_resp.status_code == 200
            base_body = base_resp.json()
            assert base_body["is_established"] is True
            assert base_body["session_count"] == 4

            # 2. Anomaly detection on session 4 (reduced_rom vs 3 normal prior sessions)
            anom_resp = api_client.post(f"/api/v1/sessions/{s_ids[-1]}/anomalies/detect")
            assert anom_resp.status_code == 200
            anom_body = anom_resp.json()
            assert anom_body["baseline_established"] is True
            assert anom_body["anomalies_detected"] >= 1
            anom_types = {a["anomaly_type"] for a in anom_body["anomalies"]}
            assert "rom_drop" in anom_types

            # Review anomaly status
            aid = anom_body["anomalies"][0]["id"]
            rev_resp = api_client.patch(
                f"/api/v1/anomalies/{aid}/review",
                json={"review_status": "acknowledged"},
            )
            assert rev_resp.status_code == 200
            assert rev_resp.json()["review_status"] == "acknowledged"

            # Stored anomaly list endpoint
            stored_anom = api_client.get(f"/api/v1/patients/{p1['id']}/anomalies").json()
            assert stored_anom["total"] == anom_body["anomalies_detected"]

            # 3. Session comparison + cross-patient guard
            comp_resp = api_client.get(f"/api/v1/sessions/{s_ids[0]}/compare/{s_ids[-1]}")
            assert comp_resp.status_code == 200
            assert comp_resp.json()["summary"]["overall_rom_delta_deg"] < -20.0

            other_ses = api_client.post(
                "/api/v1/sessions",
                json={
                    "patient_id": p2["id"],
                    "affected_limb": "left",
                    "data_source": "simulator",
                },
            ).json()
            assert (
                api_client.get(f"/api/v1/sessions/{s_ids[0]}/compare/{other_ses['id']}").status_code
                == 409
            )

            # 4. Experimental predictions
            pred_resp = api_client.post(f"/api/v1/patients/{p1['id']}/predictions/generate")
            assert pred_resp.status_code == 200
            pred_body = pred_resp.json()
            assert pred_body["validation_status"] == "experimental"
            assert len(pred_body["predictions"]) == 2

            stored_preds = api_client.get(f"/api/v1/patients/{p1['id']}/predictions").json()
            assert stored_preds["total"] == 2
            assert all(p["validation_status"] == "experimental" for p in stored_preds["items"])

        # Direct PostgreSQL verification
        with SessionLocal() as db:
            anom_cnt = db.scalar(
                select(func.count())
                .select_from(AnomalyEvent)
                .where(AnomalyEvent.patient_id == uuid.UUID(p1["id"]))
            )
            pred_cnt = db.scalar(
                select(func.count())
                .select_from(PredictionResult)
                .where(PredictionResult.patient_id == uuid.UUID(p1["id"]))
            )
            assert anom_cnt >= 1
            assert pred_cnt == 2
            for table in reversed(Base.metadata.sorted_tables):
                db.execute(table.delete())
            db.commit()
    finally:
        engine.dispose()
        for fn in (get_settings, get_engine, _session_factory):
            fn.cache_clear()
