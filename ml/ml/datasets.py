"""Synthetic cohort generators for ML model evaluation (non-clinical test data only)."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import numpy as np

from ml.features import SessionFeatureVector, SymptomFeatures


def generate_synthetic_cohort(
    *,
    n_patients: int = 12,
    sessions_per_patient: int = 10,
    seed: int = 42,
) -> dict[str, list[SessionFeatureVector]]:
    """Generate longitudinal recovery trajectories with symptoms and occasional flare-ups."""
    rng = np.random.default_rng(seed)
    t0 = datetime(2026, 11, 1, 9, 0, 0, tzinfo=UTC)
    cohort: dict[str, list[SessionFeatureVector]] = {}

    for p_idx in range(n_patients):
        pid = f"syn-pat-{p_idx:03d}"
        base_rom = float(rng.uniform(45.0, 65.0))
        target_gain = float(rng.uniform(25.0, 42.0))
        base_speed = float(rng.uniform(48.0, 68.0))
        sessions: list[SessionFeatureVector] = []

        for s_idx in range(sessions_per_patient):
            progress = 1.0 - np.exp(-0.28 * s_idx)
            flare = rng.random() < 0.15 and s_idx >= 3
            pain = float(np.clip(7.0 - 0.55 * s_idx + (2.5 if flare else 0.0) + rng.normal(0, 0.5), 0, 10))
            stiffness = float(np.clip(7.5 - 0.5 * s_idx + (2.0 if flare else 0.0) + rng.normal(0, 0.5), 0, 10))
            swelling = bool(flare or (s_idx < 2 and rng.random() < 0.5))

            rom_drop = 8.0 if flare else 0.0
            rom = float(
                np.clip(base_rom + target_gain * progress - rom_drop + rng.normal(0, 1.8), 20.0, 125.0)
            )
            consistency = float(
                np.clip(78.0 + 18.0 * progress - (14.0 if flare else 0.0) + rng.normal(0, 2.0), 30.0, 99.5)
            )
            ext_speed = float(np.clip(base_speed + 12.0 * progress + rng.normal(0, 3.0), 20.0, 120.0))

            sessions.append(
                SessionFeatureVector(
                    session_id=f"{pid}-s{s_idx:02d}",
                    patient_id=pid,
                    started_at=t0 + timedelta(days=s_idx * 2),
                    metrics={
                        "overall_rom_deg": round(rom, 3),
                        "mean_rep_rom_deg": round(rom - 0.5, 3),
                        "max_flexion_deg": round(min(130.0, rom + 6.0), 3),
                        "min_extension_deg": round(max(0.0, 6.0 + (4.0 if flare else 0.0)), 3),
                        "rom_cv_pct": round(max(0.5, 10.0 - 7.0 * progress + (6.0 if flare else 0.0)), 3),
                        "mean_extension_speed_dps": round(ext_speed, 3),
                        "mean_flexion_speed_dps": round(ext_speed * 0.96, 3),
                        "mean_rep_duration_s": round(2.0 * rom / max(ext_speed, 20.0), 3),
                        "rep_duration_std_s": round(0.15 if not flare else 0.55, 3),
                        "consistency_score": round(consistency, 3),
                        "pause_count": float(1 if flare else 0),
                        "partial_rep_count": 0.0,
                        "movement_smoothness_rms_jerk": round(520.0 + (200.0 if flare else 0.0), 3),
                    },
                    symptoms=SymptomFeatures(
                        pain_score=round(pain, 1),
                        stiffness_score=round(stiffness, 1),
                        swelling_reported=swelling,
                    ),
                )
            )
        cohort[pid] = sessions

    return cohort
