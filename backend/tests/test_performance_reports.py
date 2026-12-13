"""PostgreSQL integration tests for Personalised Knee Performance Reports, baselines, and RBAC."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta

from app.core.config import get_settings
from app.db.models import (
    AnomalyEvent,
    ExercisePlan,
    Patient,
    PatientPhysiotherapistAssignment,
    Physiotherapist,
    PredictionResult,
    ProcessedSessionMetric,
    RehabilitationSession,
)
from app.services.auth_service import AuthService


def _hdrs(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def _add_session_metrics(
    db_session,
    *,
    patient_id: uuid.UUID,
    started_at: datetime,
    exercise_type: str = "seated_knee_flexion_extension",
    affected_limb: str = "right",
    status: str = "completed",
    exercise_plan_id: uuid.UUID | None = None,
    overall_rom: float = 82.0,
    mean_rom: float = 80.5,
    max_flexion: float = 92.0,
    min_extension: float = 10.0,
    consistency: float = 94.0,
    ext_speed: float = 58.0,
    flex_speed: float = 56.0,
    rep_duration: float | None = 3.5,
    rep_std: float = 0.15,
    reps: int = 8,
    pauses: float = 0.0,
    dropped_pct: float = 0.0,
) -> RehabilitationSession:
    ses = RehabilitationSession(
        patient_id=patient_id,
        exercise_plan_id=exercise_plan_id,
        exercise_type=exercise_type,
        affected_limb=affected_limb,
        started_at=started_at,
        ended_at=started_at + timedelta(minutes=2),
        data_source="simulator",
        status=status,
        notes="Test rehab session",
    )
    db_session.add(ses)
    db_session.flush()

    metrics_map: dict[str, tuple[float, str]] = {
        "overall_rom_deg": (overall_rom, "deg"),
        "mean_rep_rom_deg": (mean_rom, "deg"),
        "max_flexion_deg": (max_flexion, "deg"),
        "min_extension_deg": (min_extension, "deg"),
        "consistency_score": (consistency, "score_0_100"),
        "mean_extension_speed_dps": (ext_speed, "deg/s"),
        "mean_flexion_speed_dps": (flex_speed, "deg/s"),
        "rep_duration_std_s": (rep_std, "s"),
        "repetition_count": (float(reps), "count"),
        "partial_rep_count": (0.0, "count"),
        "pause_count": (pauses, "count"),
        "rom_cv_pct": (2.5, "pct"),
        "cadence_rpm": (14.0, "reps/min"),
        "movement_smoothness_rms_jerk": (510.0, "deg/s3"),
        "data_quality_dropped_pct": (dropped_pct, "pct"),
    }
    if rep_duration is not None:
        metrics_map["mean_rep_duration_s"] = (rep_duration, "s")

    for name, (val, unit) in metrics_map.items():
        meta = (
            {"gap_count": 0, "estimated_fs_hz": 50.0, "dropped_sample_pct": dropped_pct}
            if name == "data_quality_dropped_pct"
            else None
        )
        db_session.add(
            ProcessedSessionMetric(
                session_id=ses.id,
                metric_name=name,
                metric_value=val,
                unit=unit,
                measurement_window="full_session",
                algorithm_version="0.1.0",
                metadata_json=meta,
            )
        )
    db_session.flush()
    return ses


def test_performance_report_lifecycle_immutability_quality_and_rbac(
    client, db_session, monkeypatch
):
    monkeypatch.setenv("AUTH_ENFORCE", "true")
    get_settings.cache_clear()
    try:
        # 1. Seed patients, physiotherapists (assigned + unassigned), and auth accounts
        p1 = Patient(patient_code="PAT-REP-1", display_name="Maya Report")
        p2 = Patient(patient_code="PAT-REP-2", display_name="Other Patient")
        pt_assigned = Physiotherapist(display_name="Dr. Assigned", reference_code="PT-REP-1")
        pt_other = Physiotherapist(display_name="Dr. Unassigned", reference_code="PT-REP-2")
        db_session.add_all([p1, p2, pt_assigned, pt_other])
        db_session.flush()
        db_session.add(
            PatientPhysiotherapistAssignment(
                patient_id=p1.id, physiotherapist_id=pt_assigned.id, status="active"
            )
        )

        plan = ExercisePlan(
            patient_id=p1.id,
            physiotherapist_id=pt_assigned.id,
            title="Seated Knee Extension Plan A",
            exercise_type="seated_knee_flexion_extension",
            affected_limb="right",
            instructions="Slow controlled knee extension and smooth return.",
            target_repetitions=8,
            target_rom_deg=80.0,
            target_max_flexion_deg=90.0,
            target_min_extension_deg=10.0,
            target_rep_duration_s=3.5,
            target_sessions_per_week=5,
            status="active",
        )
        db_session.add(plan)
        db_session.flush()

        t0 = datetime(2026, 12, 1, 9, 0, tzinfo=UTC)

        # Session 0: early session (insufficient baseline < 3 prior sessions)
        ses_early = _add_session_metrics(
            db_session,
            patient_id=p1.id,
            started_at=t0,
            exercise_plan_id=plan.id,
            overall_rom=81.0,
            mean_rom=80.0,
        )
        # Sessions 1 & 2 to reach 3 comparable prior right-limb sessions; plus non-comparable left limb & poor-quality session
        _add_session_metrics(
            db_session, patient_id=p1.id, started_at=t0 + timedelta(days=2), exercise_plan_id=plan.id, overall_rom=82.0, mean_rom=81.0
        )
        _add_session_metrics(
            db_session, patient_id=p1.id, started_at=t0 + timedelta(days=4), exercise_plan_id=plan.id, overall_rom=83.0, mean_rom=82.0
        )
        _add_session_metrics(
            db_session, patient_id=p1.id, started_at=t0 + timedelta(days=5), affected_limb="left", overall_rom=50.0, mean_rom=50.0
        )
        _add_session_metrics(
            db_session, patient_id=p1.id, started_at=t0 + timedelta(days=6), exercise_plan_id=plan.id, overall_rom=45.0, mean_rom=45.0, dropped_pct=35.0
        )

        # Target session (day 8): reduced ROM (~68 deg), 1 pause, anomaly + prediction attached
        ses_target = _add_session_metrics(
            db_session,
            patient_id=p1.id,
            started_at=t0 + timedelta(days=8),
            exercise_plan_id=plan.id,
            overall_rom=70.0,
            mean_rom=68.0,
            consistency=88.0,
            rep_duration=4.2,
            rep_std=0.75,
            reps=8,
            pauses=1.0,
        )
        # Session with poor data quality & missing tempo measurement
        ses_poor = _add_session_metrics(
            db_session,
            patient_id=p1.id,
            started_at=t0 + timedelta(days=9),
            exercise_plan_id=plan.id,
            overall_rom=74.0,
            mean_rom=72.0,
            rep_duration=None,
            reps=4,
            dropped_pct=25.0,
        )

        db_session.add(
            AnomalyEvent(
                patient_id=p1.id,
                session_id=ses_target.id,
                anomaly_type="rom_drop",
                severity="medium",
                detection_score=0.78,
                event_timestamp=t0 + timedelta(days=8, minutes=3),
                baseline_version="b-0.1.0-n3",
                model_version="0.1.0",
                supporting_evidence={"baseline_mean_deg": 81.0, "observed_deg": 68.0},
                review_status="unreviewed",
            )
        )
        db_session.add(
            PredictionResult(
                patient_id=p1.id,
                session_id=ses_target.id,
                predicted_metric="next_session_overall_rom_deg",
                prediction_horizon="next_session",
                predicted_value=74.5,
                unit="deg",
                confidence_interval_low=68.0,
                confidence_interval_high=81.0,
                model_version="exp-0.1.0",
                generated_at=t0 + timedelta(days=8, minutes=4),
                input_summary={"sessions_used": 4},
                validation_status="experimental",
            )
        )
        db_session.commit()

        auth_svc = AuthService(db_session)
        auth_svc.provision_account_for_existing_actor(
            email="rep-p1@example.com", password="StrongPass123!", role="patient", actor_id=p1.id
        )
        auth_svc.provision_account_for_existing_actor(
            email="rep-p2@example.com", password="StrongPass123!", role="patient", actor_id=p2.id
        )
        auth_svc.provision_account_for_existing_actor(
            email="rep-pt1@example.com",
            password="StrongPass123!",
            role="physiotherapist",
            actor_id=pt_assigned.id,
        )
        auth_svc.provision_account_for_existing_actor(
            email="rep-pt2@example.com",
            password="StrongPass123!",
            role="physiotherapist",
            actor_id=pt_other.id,
        )

        tok_p1 = client.post(
            "/api/v1/auth/login", json={"email": "rep-p1@example.com", "password": "StrongPass123!"}
        ).json()["access_token"]
        tok_p2 = client.post(
            "/api/v1/auth/login", json={"email": "rep-p2@example.com", "password": "StrongPass123!"}
        ).json()["access_token"]
        tok_pt1 = client.post(
            "/api/v1/auth/login", json={"email": "rep-pt1@example.com", "password": "StrongPass123!"}
        ).json()["access_token"]
        tok_pt2 = client.post(
            "/api/v1/auth/login", json={"email": "rep-pt2@example.com", "password": "StrongPass123!"}
        ).json()["access_token"]

        # 2. Early session (< 3 prior comparable sessions) shows insufficient baseline, valid score
        early_resp = client.get(
            f"/api/v1/sessions/{ses_early.id}/performance-report", headers=_hdrs(tok_p1)
        )
        assert early_resp.status_code == 200
        early_snap = early_resp.json()["report_snapshot"]
        assert early_snap["baseline_comparison"]["status"] == "insufficient_data"
        assert early_snap["performance_score"]["status"] == "computed"

        # 3. Target session has established comparable baseline (excluding left limb & poor quality)
        tgt_resp = client.get(
            f"/api/v1/sessions/{ses_target.id}/performance-report", headers=_hdrs(tok_p1)
        )
        assert tgt_resp.status_code == 200
        tgt_rep = tgt_resp.json()
        snap = tgt_rep["report_snapshot"]

        assert snap["baseline_comparison"]["status"] == "established"
        assert snap["baseline_comparison"]["included_session_count"] == 3
        assert len(snap["baseline_comparison"]["excluded_sessions"]) >= 2

        # Exact numeric fidelity with DB metrics (81.0 avg baseline ROM vs 68.0 current => -13.0 deg below)
        mean_rom_row = next(
            r for r in snap["baseline_comparison"]["rows"] if r["metric_name"] == "mean_rep_rom_deg"
        )
        assert mean_rom_row["current_value"] == 68.0
        assert mean_rom_row["baseline_mean"] == 81.0
        assert mean_rom_row["abs_diff_baseline"] == -13.0
        assert mean_rom_row["status"] == "below_target"
        assert "13.0 degrees below your personal baseline" in mean_rom_row["plain_english"]

        # Check all 7 required sections + AI insights + clinical safety
        assert snap["overall_summary"]["total_repetitions"] == 8
        assert len(snap["what_went_well"]) >= 1
        assert len(snap["areas_requiring_attention"]) >= 1
        assert snap["ai_insights"]["anomaly_detection"]["anomalies_count"] == 1
        assert snap["ai_insights"]["movement_classification"]["predicted_class"] in ("normal", "modified")
        assert snap["ai_insights"]["experimental_prediction"]["available"] is True
        assert "not medical diagnoses" in snap["clinical_safety_disclaimer"].lower()
        assert all(
            bad_word not in str(snap).lower()
            for bad_word in ("acl tear", "meniscus tear", "tissue is healed")
        )

        # 4. Poor data quality session withholds score cleanly without crashing or inventing missing metrics
        poor_resp = client.get(
            f"/api/v1/sessions/{ses_poor.id}/performance-report", headers=_hdrs(tok_p1)
        )
        assert poor_resp.status_code == 200
        assert poor_resp.json()["data_quality_status"] == "insufficient"
        assert poor_resp.json()["overall_score"] is None
        assert poor_resp.json()["report_snapshot"]["performance_score"]["status"] == "insufficient_data"

        # 5. Historical snapshot immutability: update plan target to 100 deg; old snapshot stays at 80 deg!
        assert (
            client.patch(
                f"/api/v1/plans/{plan.id}",
                headers=_hdrs(tok_pt1),
                json={"target_rom_deg": 100.0},
            ).status_code
            == 200
        )
        old_snapshot = client.get(
            f"/api/v1/performance-reports/{tgt_rep['id']}", headers=_hdrs(tok_p1)
        ).json()
        assert old_snapshot["target_config_version"] == tgt_rep["target_config_version"]
        assert old_snapshot["overall_score"] == tgt_rep["overall_score"]

        # Physiotherapist regenerates with custom weights -> creates a distinct 2nd snapshot
        custom_gen = client.post(
            f"/api/v1/sessions/{ses_target.id}/performance-report/generate",
            headers=_hdrs(tok_pt1),
            json={
                "scoring_config_version": "score-cfg-custom-test",
                "weights": {"rom_adherence": 0.6, "movement_consistency": 0.4},
            },
        )
        assert custom_gen.status_code == 201
        assert custom_gen.json()["scoring_config_version"] == "score-cfg-custom-test"
        assert custom_gen.json()["id"] != tgt_rep["id"]

        # 6. Clinician review & RBAC checks
        assert (
            client.patch(
                f"/api/v1/performance-reports/{tgt_rep['id']}/review",
                headers=_hdrs(tok_p1),
                json={"review_status": "reviewed", "clinician_notes": "Patient blocked"},
            ).status_code
            == 403
        )
        assert (
            client.get(
                f"/api/v1/performance-reports/{tgt_rep['id']}", headers=_hdrs(tok_p2)
            ).status_code
            == 403
        )
        assert (
            client.get(
                f"/api/v1/performance-reports/{tgt_rep['id']}", headers=_hdrs(tok_pt2)
            ).status_code
            == 403
        )

        reviewed = client.patch(
            f"/api/v1/performance-reports/{tgt_rep['id']}/review",
            headers=_hdrs(tok_pt1),
            json={
                "review_status": "reviewed",
                "clinician_notes": "Keep focusing on steady extension velocity.",
            },
        )
        assert reviewed.status_code == 200
        assert reviewed.json()["review_status"] == "reviewed"
        assert (
            reviewed.json()["clinician_notes"] == "Keep focusing on steady extension velocity."
        )

        # Patient lists historical snapshots cleanly
        hist = client.get(
            f"/api/v1/patients/{p1.id}/performance-reports", headers=_hdrs(tok_p1)
        )
        assert hist.status_code == 200
        assert hist.json()["total"] >= 4
    finally:
        get_settings.cache_clear()
