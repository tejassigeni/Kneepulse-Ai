"""Tests for comparable-session PersonalisedBaselineEngine.fit_comparable."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from ml import PersonalisedBaselineEngine, SessionFeatureVector


def _vec(
    sid: str,
    day: int,
    *,
    patient_id: str = "pat-1",
    exercise_type: str = "seated_knee_flexion_extension",
    affected_limb: str = "right",
    session_status: str = "completed",
    rom: float = 82.0,
    consistency: float = 92.0,
    dropped_pct: float = 0.0,
    reps: int = 6,
) -> SessionFeatureVector:
    return SessionFeatureVector(
        session_id=sid,
        patient_id=patient_id,
        started_at=datetime(2026, 12, 1, 9, 0, tzinfo=UTC) + timedelta(days=day),
        metrics={
            "overall_rom_deg": rom,
            "mean_rep_rom_deg": rom - 1.0,
            "max_flexion_deg": 90.0,
            "min_extension_deg": 90.0 - rom,
            "consistency_score": consistency,
        },
        exercise_type=exercise_type,
        affected_limb=affected_limb,
        session_status=session_status,
        data_quality_dropped_pct=dropped_pct,
        repetition_count=reps,
    )


def test_comparable_baseline_establishment_and_filtering():
    engine = PersonalisedBaselineEngine(min_sessions=3)
    sessions = [
        _vec("s-ok-1", 0, rom=80.0),
        _vec("s-ok-2", 2, rom=82.0),
        _vec("s-ok-3", 4, rom=84.0),
        _vec("s-wrong-limb", 5, affected_limb="left", rom=60.0),
        _vec("s-incomplete", 6, session_status="cancelled", rom=40.0),
        _vec("s-poor-qual", 7, dropped_pct=28.0, rom=55.0),
        _vec("s-short-reps", 8, reps=1, rom=50.0),
        _vec("s-target", 9, rom=76.0),
    ]

    res = engine.fit_comparable(
        "pat-1",
        sessions,
        exercise_type="seated_knee_flexion_extension",
        affected_limb="right",
        exclude_session_id="s-target",
    )
    assert res.status == "established"
    assert res.baseline.is_established is True
    assert res.included_session_ids == ["s-ok-1", "s-ok-2", "s-ok-3"]
    assert res.baseline.features["overall_rom_deg"].mean == 82.0
    assert len(res.excluded_sessions) == 4
    assert "never automatically treated as a clinical or healthy target" in res.baseline_note.lower()


def test_comparable_baseline_insufficient_and_outlier_protection():
    engine = PersonalisedBaselineEngine(min_sessions=3)

    # Fewer than 3 valid comparable sessions -> building / not established
    short_res = engine.fit_comparable(
        "pat-1",
        [_vec("s1", 0), _vec("s2", 1)],
        exercise_type="seated_knee_flexion_extension",
        affected_limb="right",
    )
    assert short_res.status == "building"
    assert short_res.baseline.is_established is False

    # Extreme single-session outlier excluded from >=4 valid sessions so baseline isn't distorted
    with_outlier = [
        _vec("s1", 0, rom=80.0, consistency=92.0),
        _vec("s2", 1, rom=81.0, consistency=93.0),
        _vec("s3", 2, rom=82.0, consistency=91.0),
        _vec("s-outlier", 3, rom=25.0, consistency=40.0),
    ]
    res = engine.fit_comparable("pat-1", with_outlier)
    assert res.status == "established"
    assert "s-outlier" not in res.included_session_ids
    assert any("extreme_outlier" in e.reason for e in res.excluded_sessions)
    assert res.baseline.features["overall_rom_deg"].mean == 81.0
