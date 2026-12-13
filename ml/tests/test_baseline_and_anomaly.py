from datetime import UTC, datetime, timedelta

import pytest
from ml.anomaly import MovementAnomalyDetector, compare_sessions
from ml.baseline import PatientBaseline, PersonalisedBaselineEngine
from ml.features import SessionFeatureVector


def _vec(
    sid: str,
    pid: str = "p1",
    day: int = 0,
    *,
    rom: float = 85.0,
    consistency: float = 96.0,
    rom_cv: float = 1.5,
    ext_speed: float = 60.0,
    flex_speed: float = 60.0,
    dur: float = 3.2,
    pauses: float = 0.0,
    partial: float = 0.0,
) -> SessionFeatureVector:
    return SessionFeatureVector(
        session_id=sid,
        patient_id=pid,
        started_at=datetime(2026, 12, 1, 10, 0, tzinfo=UTC) + timedelta(days=day),
        metrics={
            "overall_rom_deg": rom,
            "mean_rep_rom_deg": rom - 0.4,
            "max_flexion_deg": rom + 5.0,
            "min_extension_deg": 5.0,
            "rom_cv_pct": rom_cv,
            "mean_extension_speed_dps": ext_speed,
            "mean_flexion_speed_dps": flex_speed,
            "mean_rep_duration_s": dur,
            "rep_duration_std_s": 0.1,
            "consistency_score": consistency,
            "pause_count": pauses,
            "partial_rep_count": partial,
            "movement_smoothness_rms_jerk": 520.0,
        },
    )


def test_baseline_establishment_update_and_serialization():
    engine = PersonalisedBaselineEngine(min_sessions=3, max_window_sessions=5)
    s1, s2, s3 = _vec("s1", day=0, rom=84.0), _vec("s2", day=1, rom=86.0), _vec("s3", day=2, rom=85.0)

    b2 = engine.fit("p1", [s1, s2])
    assert b2.is_established is False
    assert b2.session_count == 2

    b3 = engine.update([s1, s2], s3)
    assert b3.is_established is True
    assert b3.session_count == 3
    assert b3.features["overall_rom_deg"].median == 85.0

    # Serialization round-trip
    restored = PatientBaseline.from_dict(b3.to_dict())
    assert restored.baseline_version == b3.baseline_version
    assert restored.features["overall_rom_deg"].median == 85.0

    # Rolling window caps at max_window_sessions=5
    history = [_vec(f"w{i}", day=i, rom=80.0 + i) for i in range(8)]
    bw = engine.fit("p1", history)
    assert bw.session_count == 5
    assert bw.session_ids[0] == "w3"


def test_anomaly_detection_and_causal_isolation():
    detector = MovementAnomalyDetector(min_baseline_sessions=3, isolation_min_sessions=6)
    prior = [_vec(f"b{i}", day=i, rom=85.0 + (i % 2 - 0.5)) for i in range(6)]

    # Normal follow-up session -> 0 anomalies
    _, none_found = detector.detect(_vec("n1", day=7, rom=85.5), prior)
    assert none_found == []

    # Future session with huge drop must NOT pollute baseline for day=6
    future_bad = _vec("fut", day=20, rom=30.0, consistency=40.0)
    _, still_clean = detector.detect(_vec("n2", day=7, rom=85.0), prior + [future_bad])
    assert still_clean == []

    # Reduced ROM + degraded consistency + pauses -> detected cleanly
    bad = _vec("bad", day=8, rom=52.0, consistency=62.0, rom_cv=14.0, pauses=2.0)
    _, detected = detector.detect(bad, prior)
    types = {a.anomaly_type for a in detected}
    assert "rom_drop" in types
    assert "consistency_degradation" in types
    assert "pause_interruption_spike" in types


def test_session_comparison_and_cross_patient_guard():
    a = _vec("s1", pid="p1", day=0, rom=70.0, consistency=82.0)
    b = _vec("s2", pid="p1", day=4, rom=88.0, consistency=95.0)
    comp = compare_sessions(a, b)
    assert comp.summary["overall_rom_delta_deg"] == 18.0
    assert comp.summary["consistency_delta"] == 13.0

    other = _vec("s3", pid="p2", day=4, rom=88.0)
    with pytest.raises(ValueError, match="different patients"):
        compare_sessions(a, other)
