from datetime import UTC, datetime

import pytest
from app.db.models import (
    AnomalyEvent,
    Patient,
    PredictionResult,
    ProcessedSessionMetric,
    RawSensorSample,
    RehabilitationSession,
)
from sqlalchemy.exc import IntegrityError


def test_stored_analytics_endpoints_return_persisted_records(client, db_session):
    p = Patient(patient_code="PAT-ANL-01", display_name="Analytics Patient")
    db_session.add(p)
    db_session.flush()

    ses = RehabilitationSession(
        patient_id=p.id,
        affected_limb="right",
        data_source="simulator",
        status="completed",
    )
    db_session.add(ses)
    db_session.flush()

    now = datetime(2026, 12, 12, 13, 0, 0, tzinfo=UTC)
    db_session.add(
        ProcessedSessionMetric(
            session_id=ses.id,
            metric_name="peak_knee_flexion_deg",
            metric_value=112.5,
            unit="deg",
            measurement_window="full_session",
            algorithm_version="0.1.0",
            calculated_at=now,
            metadata_json={"rep_count": 10},
        )
    )
    db_session.add(
        AnomalyEvent(
            patient_id=p.id,
            session_id=ses.id,
            anomaly_type="rom_drop",
            severity="medium",
            detection_score=0.82,
            event_timestamp=now,
            baseline_version="b1",
            model_version="m1",
            supporting_evidence={"delta_deg": -12.0},
            review_status="unreviewed",
        )
    )
    db_session.add(
        PredictionResult(
            patient_id=p.id,
            session_id=ses.id,
            predicted_metric="next_session_max_rom",
            prediction_horizon="next_session",
            predicted_value=115.0,
            unit="deg",
            confidence_interval_low=109.0,
            confidence_interval_high=121.0,
            model_version="exp-0.1",
            generated_at=now,
            input_summary={"sessions_used": 3},
            validation_status="experimental",
        )
    )
    db_session.commit()

    m_resp = client.get(f"/api/v1/sessions/{ses.id}/metrics")
    assert m_resp.status_code == 200
    assert m_resp.json()[0]["metric_name"] == "peak_knee_flexion_deg"
    assert m_resp.json()[0]["metadata"] == {"rep_count": 10}

    a_resp = client.get(f"/api/v1/patients/{p.id}/anomalies?severity=medium")
    assert a_resp.status_code == 200
    assert a_resp.json()["total"] == 1
    assert a_resp.json()["items"][0]["anomaly_type"] == "rom_drop"

    pr_resp = client.get(f"/api/v1/patients/{p.id}/predictions")
    assert pr_resp.status_code == 200
    assert pr_resp.json()["total"] == 1
    assert pr_resp.json()["items"][0]["validation_status"] == "experimental"


def test_cross_patient_anomaly_and_restrict_delete_integrity(db_session):
    p1 = Patient(patient_code="PAT-FK-01", display_name="Patient 1")
    p2 = Patient(patient_code="PAT-FK-02", display_name="Patient 2")
    db_session.add_all([p1, p2])
    db_session.flush()

    ses1 = RehabilitationSession(
        patient_id=p1.id,
        affected_limb="left",
        data_source="simulator",
        status="active",
    )
    db_session.add(ses1)
    db_session.commit()

    # Cross-patient anomaly (patient_id=p2 with ses1 owned by p1) must be blocked by DB constraint
    now = datetime(2026, 12, 12, 13, 0, 0, tzinfo=UTC)
    db_session.add(
        AnomalyEvent(
            patient_id=p2.id,
            session_id=ses1.id,
            anomaly_type="cross_patient_test",
            severity="low",
            detection_score=0.5,
            event_timestamp=now,
            baseline_version="b1",
            model_version="m1",
        )
    )
    with pytest.raises(IntegrityError):
        db_session.commit()
    db_session.rollback()

    # Cross-patient prediction must also be blocked
    db_session.add(
        PredictionResult(
            patient_id=p2.id,
            session_id=ses1.id,
            predicted_metric="rom",
            prediction_horizon="next_session",
            predicted_value=100.0,
            unit="deg",
            model_version="m1",
            generated_at=now,
        )
    )
    with pytest.raises(IntegrityError):
        db_session.commit()
    db_session.rollback()

    # Raw sample restricts deleting its session
    db_session.add(
        RawSensorSample(
            session_id=ses1.id,
            sensor_segment="thigh",
            limb_side="left",
            sequence_number=0,
            captured_at=now,
            device_timestamp_ms=0,
            accel_x=0.0,
            accel_y=0.0,
            accel_z=9.81,
            gyro_x=0.0,
            gyro_y=0.0,
            gyro_z=0.0,
            data_source="simulator",
            schema_version="1.0",
        )
    )
    db_session.commit()

    db_session.delete(ses1)
    with pytest.raises(IntegrityError):
        db_session.commit()
    db_session.rollback()
