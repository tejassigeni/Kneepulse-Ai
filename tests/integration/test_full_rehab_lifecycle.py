"""Full multi-patient, multi-physiotherapist end-to-end PostgreSQL lifecycle tests."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta

from fastapi.testclient import TestClient
from sensor_simulator.clients import BackendClient
from sensor_simulator.generators import simulate
from sensor_simulator.scenarios import build_config
from sqlalchemy import text


def _run_simulated_session(
    sim_client: BackendClient,
    *,
    patient_id: str,
    device_id: str,
    scenario: str,
    started_at: datetime,
    affected_limb: str = "right",
    limbs: tuple[str, ...] | None = None,
    seed: int = 100,
    repetitions: int = 3,
) -> tuple[str, int]:
    """Create a session, stream dual-IMU batches via BackendClient, close session."""
    session = sim_client.create_session(
        patient_id=patient_id,
        device_id=device_id,
        affected_limb=affected_limb,
        started_at=started_at.isoformat(),
        notes=f"Phase 8 lifecycle ({scenario})",
    )
    session_id = session["id"]

    cfg_kwargs: dict = {
        "scenario": scenario,
        "repetitions": repetitions,
        "sampling_rate_hz": 25.0,
        "affected_limb": affected_limb,
        "seed": seed,
        "start_time": started_at,
    }
    if limbs is not None:
        cfg_kwargs["limbs"] = limbs

    sim_result = simulate(build_config(**cfg_kwargs))
    report = sim_client.stream_simulation(
        session_id=session_id,
        result=sim_result,
        batch_size=200,
        device_id=device_id,
        verify=True,
    )
    assert report.batches_failed == 0
    assert report.samples_inserted == sim_result.total_samples
    assert report.verified_total == sim_result.total_samples

    sim_client.close_session(session_id)
    return session_id, sim_result.total_samples


def test_full_multi_patient_lifecycle_postgresql_and_rbac(
    pg_client, pg_engine, monkeypatch, token_factory, reset_caches
):
    """Test Simulator -> Backend API -> Processing -> ML -> PostgreSQL under AUTH_ENFORCE=true."""
    monkeypatch.setenv("AUTH_ENFORCE", "true")
    reset_caches()

    try:
        admin_hdrs = token_factory("admin", None)

        # 1. Readiness check (unauthenticated allowed) & register actors via admin token.
        ready = pg_client.get("/api/v1/health/ready")
        assert ready.status_code == 200
        assert ready.json()["database"]["ok"] is True
        assert ready.json()["database"]["dialect"] == "postgresql"

        pt1 = pg_client.post(
            "/api/v1/physiotherapists",
            headers=admin_hdrs,
            json={"display_name": "Dr. Maya Lin", "reference_code": "PT-P8-01"},
        ).json()
        pt2 = pg_client.post(
            "/api/v1/physiotherapists",
            headers=admin_hdrs,
            json={"display_name": "Dr. Liam Patel", "reference_code": "PT-P8-02"},
        ).json()

        pat_a = pg_client.post(
            "/api/v1/patients",
            headers=admin_hdrs,
            json={"patient_code": "PAT-P8-A", "display_name": "Alice Walker"},
        ).json()
        pat_b = pg_client.post(
            "/api/v1/patients",
            headers=admin_hdrs,
            json={"patient_code": "PAT-P8-B", "display_name": "Bob Chen"},
        ).json()
        pat_c = pg_client.post(
            "/api/v1/patients",
            headers=admin_hdrs,
            json={"patient_code": "PAT-P8-C", "display_name": "Clara Diaz"},
        ).json()

        # Assign A & B to PT1; assign C to PT2.
        for pat_id, pt_id in (
            (pat_a["id"], pt1["id"]),
            (pat_b["id"], pt1["id"]),
            (pat_c["id"], pt2["id"]),
        ):
            r = pg_client.post(
                "/api/v1/assignments",
                headers=admin_hdrs,
                json={"patient_id": pat_id, "physiotherapist_id": pt_id},
            )
            assert r.status_code == 201

        dev = pg_client.post(
            "/api/v1/devices",
            headers=admin_hdrs,
            json={
                "device_code": "SIM-P8-DUAL-01",
                "device_type": "virtual_simulator",
                "status": "active",
                "firmware_version": "sim-1.0.0",
            },
        ).json()

        # Token clients scoped for Simulator ingestion and Patient/Physio actions.
        t0 = datetime(2026, 12, 1, 9, 0, tzinfo=UTC)
        pat_a_hdrs = token_factory("patient", pat_a["id"])
        pat_b_hdrs = token_factory("patient", pat_b["id"])
        pat_c_hdrs = token_factory("patient", pat_c["id"])
        pt1_hdrs = token_factory("physiotherapist", pt1["id"])
        pt2_hdrs = token_factory("physiotherapist", pt2["id"])

        # 2. Patient A: 3 normal baseline sessions + 1 reduced_rom anomalous session.
        pat_a_sessions: list[str] = []
        total_inserted_samples = 0
        with TestClient(
            pg_client.app, base_url="http://testserver/api/v1", headers=pat_a_hdrs
        ) as pat_a_http:
            sim_a = BackendClient(base_url="http://testserver/api/v1", client=pat_a_http)
            for idx in range(3):
                sid, cnt = _run_simulated_session(
                    sim_a,
                    patient_id=pat_a["id"],
                    device_id=dev["id"],
                    scenario="normal",
                    started_at=t0 + timedelta(days=idx * 2),
                    seed=10 + idx,
                )
                pat_a_sessions.append(sid)
                total_inserted_samples += cnt

                proc = pg_client.post(f"/api/v1/sessions/{sid}/process", headers=pat_a_hdrs)
                assert proc.status_code == 200
                sym = pg_client.post(
                    f"/api/v1/sessions/{sid}/symptoms",
                    headers=pat_a_hdrs,
                    json={
                        "pain_score": 3 - idx,
                        "stiffness_score": 4 - idx,
                        "swelling_reported": False,
                    },
                )
                assert sym.status_code == 201

            # Reduced ROM session (day 6)
            sid_anom_a, cnt_anom = _run_simulated_session(
                sim_a,
                patient_id=pat_a["id"],
                device_id=dev["id"],
                scenario="reduced_rom",
                started_at=t0 + timedelta(days=6),
                seed=99,
            )
            pat_a_sessions.append(sid_anom_a)
            total_inserted_samples += cnt_anom

            proc_anom = pg_client.post(
                f"/api/v1/sessions/{sid_anom_a}/process", headers=pat_a_hdrs
            )
            assert proc_anom.status_code == 200
            assert proc_anom.json()["summary_metrics"]["overall_rom_deg"] < 60.0

            sym_anom = pg_client.post(
                f"/api/v1/sessions/{sid_anom_a}/symptoms",
                headers=pat_a_hdrs,
                json={"pain_score": 7, "stiffness_score": 6, "swelling_reported": True},
            )
            assert sym_anom.status_code == 201

        # Baseline should now be established (>= 3 prior sessions) and detect ROM drop.
        baseline_a = pg_client.get(
            f"/api/v1/patients/{pat_a['id']}/baseline", headers=pat_a_hdrs
        )
        assert baseline_a.status_code == 200
        assert baseline_a.json()["is_established"] is True
        assert baseline_a.json()["session_count"] == 4

        det_a = pg_client.post(
            f"/api/v1/sessions/{sid_anom_a}/anomalies/detect", headers=pat_a_hdrs
        )
        assert det_a.status_code == 200
        assert det_a.json()["anomalies_detected"] >= 1
        anomaly_ids_a = [a["id"] for a in det_a.json()["anomalies"]]
        assert any(a["anomaly_type"] == "rom_drop" for a in det_a.json()["anomalies"])

        # Compare Patient A baseline session vs reduced_rom session
        cmp_a = pg_client.get(
            f"/api/v1/sessions/{pat_a_sessions[0]}/compare/{sid_anom_a}",
            headers=pt1_hdrs,
        )
        assert cmp_a.status_code == 200
        rom_delta = next(d for d in cmp_a.json()["deltas"] if d["metric_name"] == "overall_rom_deg")
        assert rom_delta["delta"] < -15.0

        # Experimental prediction persisted for Patient A (>= 3 sessions)
        pred_a = pg_client.post(
            f"/api/v1/patients/{pat_a['id']}/predictions/generate", headers=pt1_hdrs
        )
        assert pred_a.status_code == 200
        pred_resp = pred_a.json()
        assert pred_resp["validation_status"] == "experimental"
        assert "not clinically validated" in pred_resp["disclaimer"].lower()
        assert len(pred_resp["predictions"]) >= 1
        assert pred_resp["predictions"][0]["validation_status"] == "experimental"

        # PT1 reviews Patient A anomaly -> confirmed
        rev_a = pg_client.patch(
            f"/api/v1/anomalies/{anomaly_ids_a[0]}/review",
            headers=pt1_hdrs,
            json={"review_status": "confirmed"},
        )
        assert rev_a.status_code == 200
        assert rev_a.json()["review_status"] == "confirmed"

        # 3. Patient B: bilateral session (4 streams: left/right thigh/shank) processed per limb.
        with TestClient(
            pg_client.app, base_url="http://testserver/api/v1", headers=pat_b_hdrs
        ) as pat_b_http:
            sim_b = BackendClient(base_url="http://testserver/api/v1", client=pat_b_http)
            sid_b, cnt_b = _run_simulated_session(
                sim_b,
                patient_id=pat_b["id"],
                device_id=dev["id"],
                scenario="normal",
                started_at=t0 + timedelta(days=1),
                affected_limb="left",
                limbs=("left", "right"),
                seed=201,
            )
            total_inserted_samples += cnt_b

        proc_b_left = pg_client.post(
            f"/api/v1/sessions/{sid_b}/process",
            headers=pat_b_hdrs,
            json={"limb_side": "left"},
        )
        assert proc_b_left.status_code == 200
        assert proc_b_left.json()["limb_side"] == "left"
        assert proc_b_left.json()["summary_metrics"]["overall_rom_deg"] > 65.0

        proc_b_right = pg_client.post(
            f"/api/v1/sessions/{sid_b}/process",
            headers=pat_b_hdrs,
            json={"limb_side": "right"},
        )
        assert proc_b_right.status_code == 200
        assert proc_b_right.json()["limb_side"] == "right"
        assert proc_b_right.json()["summary_metrics"]["overall_rom_deg"] > 65.0

        # 4. Patient C (assigned to PT2): 3 normal + 1 pauses session -> pause anomaly detected.
        pat_c_sessions: list[str] = []
        with TestClient(
            pg_client.app, base_url="http://testserver/api/v1", headers=pat_c_hdrs
        ) as pat_c_http:
            sim_c = BackendClient(base_url="http://testserver/api/v1", client=pat_c_http)
            for idx in range(3):
                sid, cnt = _run_simulated_session(
                    sim_c,
                    patient_id=pat_c["id"],
                    device_id=dev["id"],
                    scenario="normal",
                    started_at=t0 + timedelta(days=idx * 2),
                    seed=300 + idx,
                )
                pat_c_sessions.append(sid)
                total_inserted_samples += cnt
                assert (
                    pg_client.post(f"/api/v1/sessions/{sid}/process", headers=pat_c_hdrs).status_code
                    == 200
                )

            sid_c_pause, cnt_cp = _run_simulated_session(
                sim_c,
                patient_id=pat_c["id"],
                device_id=dev["id"],
                scenario="pauses",
                started_at=t0 + timedelta(days=6),
                seed=399,
            )
            pat_c_sessions.append(sid_c_pause)
            total_inserted_samples += cnt_cp
            proc_cp = pg_client.post(
                f"/api/v1/sessions/{sid_c_pause}/process", headers=pat_c_hdrs
            )
            assert proc_cp.status_code == 200

        det_c = pg_client.post(
            f"/api/v1/sessions/{sid_c_pause}/anomalies/detect", headers=pat_c_hdrs
        )
        assert det_c.status_code == 200
        assert det_c.json()["anomalies_detected"] >= 1

        # 5. RBAC enforcement across patients & physiotherapists
        assert (
            pg_client.get(f"/api/v1/patients/{pat_b['id']}", headers=pat_a_hdrs).status_code == 403
        )
        assert (
            pg_client.get(f"/api/v1/patients/{pat_c['id']}", headers=pt1_hdrs).status_code == 403
        )
        assert (
            pg_client.patch(
                f"/api/v1/anomalies/{anomaly_ids_a[0]}/review",
                headers=pt2_hdrs,
                json={"review_status": "dismissed"},
            ).status_code
            == 403
        )
        assert (
            pg_client.patch(
                f"/api/v1/anomalies/{anomaly_ids_a[0]}/review",
                headers=pat_a_hdrs,
                json={"review_status": "confirmed"},
            ).status_code
            == 403
        )

        # Caseload lists strictly scoped
        pt1_caseload = pg_client.get(
            f"/api/v1/physiotherapists/{pt1['id']}/patients", headers=pt1_hdrs
        ).json()
        assert {item["patient"]["id"] for item in pt1_caseload} == {pat_a["id"], pat_b["id"]}

        pt2_caseload = pg_client.get(
            f"/api/v1/physiotherapists/{pt2['id']}/patients", headers=pt2_hdrs
        ).json()
        assert {item["patient"]["id"] for item in pt2_caseload} == {pat_c["id"]}

        # 6. Direct PostgreSQL verification via independent engine connection
        with pg_engine.connect() as conn:
            sample_count = conn.execute(text("SELECT COUNT(*) FROM raw_sensor_samples")).scalar_one()
            metric_count = conn.execute(
                text("SELECT COUNT(*) FROM processed_session_metrics")
            ).scalar_one()
            anomaly_row = conn.execute(
                text("SELECT review_status FROM anomaly_events WHERE id = :aid"),
                {"aid": uuid.UUID(anomaly_ids_a[0])},
            ).scalar_one()
            pred_statuses = conn.execute(
                text(
                    "SELECT validation_status FROM prediction_results WHERE patient_id = :pid"
                ),
                {"pid": uuid.UUID(pat_a["id"])},
            ).scalars().all()

        assert sample_count == total_inserted_samples
        assert metric_count >= 9 * 13  # 9 sessions processed * ~13 summary metrics
        assert anomaly_row == "confirmed"
        assert len(pred_statuses) >= 1
        assert set(pred_statuses) == {"experimental"}
    finally:
        reset_caches()
