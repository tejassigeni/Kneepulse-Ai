"""PostgreSQL tests for ExercisePlan CRUD, live WebSocket streaming, scoring, and session summaries."""

from __future__ import annotations

import uuid

from app.core.config import get_settings
from app.db.models import (
    Patient,
    PatientPhysiotherapistAssignment,
    Physiotherapist,
    ProcessedSessionMetric,
    RawSensorSample,
)
from app.services.auth_service import AuthService


def _hdrs(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def test_exercise_plans_live_websocket_streaming_and_summary(client, db_session, monkeypatch):
    monkeypatch.setenv("AUTH_ENFORCE", "true")
    get_settings.cache_clear()
    try:
        # 1. Provision assigned patient + physiotherapist + unassigned patient
        p1 = Patient(patient_code="PAT-WS-1", display_name="Live Session Patient")
        p_other = Patient(patient_code="PAT-WS-2", display_name="Other Patient")
        pt = Physiotherapist(display_name="Dr. Maya Lin", reference_code="PT-WS-1")
        db_session.add_all([p1, p_other, pt])
        db_session.flush()
        db_session.add(
            PatientPhysiotherapistAssignment(
                patient_id=p1.id, physiotherapist_id=pt.id, status="active"
            )
        )
        db_session.commit()

        auth_svc = AuthService(db_session)
        auth_svc.provision_account_for_existing_actor(
            email="ws-patient@example.com",
            password="PatientPass123!",
            role="patient",
            actor_id=p1.id,
        )
        auth_svc.provision_account_for_existing_actor(
            email="ws-physio@example.com",
            password="PhysioPass123!",
            role="physiotherapist",
            actor_id=pt.id,
        )

        tok_p1 = client.post(
            "/api/v1/auth/login",
            json={"email": "ws-patient@example.com", "password": "PatientPass123!"},
        ).json()["access_token"]
        tok_pt = client.post(
            "/api/v1/auth/login",
            json={"email": "ws-physio@example.com", "password": "PhysioPass123!"},
        ).json()["access_token"]

        # 2. Physiotherapist creates ExercisePlan; patient cannot create/modify plans (403)
        plan_payload = {
            "patient_id": str(p1.id),
            "title": "Seated Mobility Set A",
            "affected_limb": "right",
            "instructions": "Extend slowly and return cleanly without locking knee.",
            "target_repetitions": 4,
            "target_rom_deg": 75.0,
            "target_max_flexion_deg": 90.0,
            "target_min_extension_deg": 15.0,
            "target_rep_duration_s": 3.5,
            "target_sessions_per_week": 5,
            "clinician_notes": "Week 2 progression",
        }
        assert (
            client.post("/api/v1/plans", headers=_hdrs(tok_p1), json=plan_payload).status_code == 403
        )
        plan_resp = client.post("/api/v1/plans", headers=_hdrs(tok_pt), json=plan_payload)
        assert plan_resp.status_code == 201
        plan = plan_resp.json()

        # Patient can view their assigned plan
        plans_list = client.get(f"/api/v1/patients/{p1.id}/plans", headers=_hdrs(tok_p1))
        assert plans_list.status_code == 200
        assert len(plans_list.json()) == 1
        assert plans_list.json()[0]["id"] == plan["id"]

        # 3. Patient starts a live session referencing the assigned plan
        ses_resp = client.post(
            "/api/v1/sessions",
            headers=_hdrs(tok_p1),
            json={
                "patient_id": str(p1.id),
                "exercise_plan_id": plan["id"],
                "affected_limb": "right",
                "data_source": "simulator",
                "notes": "Live Phase 8.1 WebSocket session",
            },
        )
        assert ses_resp.status_code == 201
        session_id = ses_resp.json()["id"]

        # 4. Stream simulated dual-IMU data over WebSocket (testing pause, resume, real telemetry & completion)
        telemetry_frames: list[dict] = []
        complete_msg: dict | None = None
        paused_seen = False

        with client.websocket_connect(
            f"/api/v1/ws/sessions/{session_id}/live?token={tok_p1}"
        ) as ws:
            ws.send_json(
                {
                    "action": "start",
                    "source": "simulator",
                    "scenario": "normal",
                    "sampling_rate_hz": 25.0,
                    "repetitions": 4,
                    "speed_multiplier": 120.0,
                }
            )
            sent_pause = False
            while True:
                msg = ws.receive_json()
                if msg["type"] == "telemetry":
                    telemetry_frames.append(msg)
                    if not sent_pause and len(telemetry_frames) == 3:
                        ws.send_json({"action": "pause"})
                        sent_pause = True
                elif msg["type"] == "status" and msg.get("state") == "paused":
                    paused_seen = True
                    ws.send_json({"action": "resume"})
                elif msg["type"] == "session_complete":
                    complete_msg = msg
                    break

        assert len(telemetry_frames) >= 10
        assert any(f["data"]["calibration"]["is_calibrated"] for f in telemetry_frames)
        assert any(f["data"]["phase"] in ("flexion", "extension") for f in telemetry_frames)
        assert any(ev["code"] == "rep_completed" for f in telemetry_frames for ev in f["data"]["feedback"])
        assert paused_seen is True

        assert complete_msg is not None
        assert complete_msg["completed_cleanly"] is True
        summary = complete_msg["summary"]
        assert summary["is_simulated"] is True
        assert summary["total_repetitions"] == 4
        assert summary["max_measured_rom_deg"] > 65.0
        assert summary["performance_score"]["status"] == "computed"
        assert summary["performance_score"]["overall_score"] > 75.0
        assert len(summary["performance_score"]["components"]) == 4

        # 5. Verify raw samples, processed metrics, and REST summary endpoint persisted cleanly in DB
        raw_cnt = db_session.query(RawSensorSample).filter_by(session_id=uuid.UUID(session_id)).count()
        metric_cnt = (
            db_session.query(ProcessedSessionMetric)
            .filter_by(session_id=uuid.UUID(session_id))
            .count()
        )
        assert raw_cnt > 200
        assert metric_cnt >= 14

        # Both patient AND assigned physiotherapist can fetch GET /sessions/{id}/summary
        sum_p1 = client.get(f"/api/v1/sessions/{session_id}/summary", headers=_hdrs(tok_p1))
        sum_pt = client.get(f"/api/v1/sessions/{session_id}/summary", headers=_hdrs(tok_pt))
        assert sum_p1.status_code == 200 and sum_pt.status_code == 200
        assert sum_pt.json()["performance_score"]["overall_score"] == summary["performance_score"]["overall_score"]
    finally:
        get_settings.cache_clear()
