"""Explainable 0-100 exercise-performance scoring from processed kinematics and configured targets."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import asdict, dataclass
from typing import Any

import numpy as np

SCORE_NON_CLINICAL_DISCLAIMER = (
    "Explainable movement-execution score comparing measured kinematics against configured "
    "exercise targets. Not a measure of medical recovery, injury severity, or clinical diagnosis."
)

SCORE_WEIGHTS: dict[str, float] = {
    "rom_adherence": 0.35,
    "movement_consistency": 0.25,
    "tempo_consistency": 0.20,
    "exercise_completion": 0.20,
}


@dataclass(frozen=True)
class ExerciseTargets:
    """Physiotherapist-configured target parameters for seated knee flexion/extension."""

    target_repetitions: int = 10
    target_rom_deg: float = 80.0
    target_max_flexion_deg: float = 90.0
    target_min_extension_deg: float = 10.0
    target_rep_duration_s: float = 3.5

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class ScoreComponent:
    """Single documented component contributing to the 0-100 performance score."""

    name: str
    label: str
    score_0_100: float
    weight: float
    weighted_points: float
    measured_summary: str
    target_summary: str
    explanation: str

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class ExercisePerformanceScore:
    """Full explainable performance score breakdown or explicit insufficient-data result."""

    status: str  # "computed" | "insufficient_data"
    overall_score: float | None
    formula_summary: str
    components: list[ScoreComponent]
    disclaimer: str
    targets_used: dict[str, Any]

    def to_dict(self) -> dict[str, Any]:
        return {
            "status": self.status,
            "overall_score": self.overall_score,
            "formula_summary": self.formula_summary,
            "components": [c.to_dict() for c in self.components],
            "disclaimer": self.disclaimer,
            "targets_used": dict(self.targets_used),
        }


def _is_partial_rep(rep: Any) -> bool:
    if isinstance(rep, dict):
        return bool(rep.get("is_partial_rep", False))
    return bool(getattr(rep, "is_partial_rep", False))


def compute_exercise_performance_score(
    summary_metrics: dict[str, float],
    repetitions: Sequence[Any] | None = None,
    *,
    targets: ExerciseTargets | None = None,
    min_reps_required: int = 2,
) -> ExercisePerformanceScore:
    """Compute an explainable 0-100 movement execution score when sufficient data exists."""
    tgt = targets or ExerciseTargets()
    rep_count = (
        len(repetitions)
        if repetitions is not None
        else round(summary_metrics.get("repetition_count", 0.0))
    )

    if rep_count < min_reps_required or "overall_rom_deg" not in summary_metrics:
        return ExercisePerformanceScore(
            status="insufficient_data",
            overall_score=None,
            formula_summary=(
                f"At least {min_reps_required} detected repetitions and valid ROM metrics are "
                "required before computing an exercise-performance score."
            ),
            components=[],
            disclaimer=SCORE_NON_CLINICAL_DISCLAIMER,
            targets_used=tgt.to_dict(),
        )

    # 1. Range-of-motion adherence (35%)
    measured_rom = float(
        summary_metrics.get("mean_rep_rom_deg") or summary_metrics["overall_rom_deg"]
    )
    target_rom = max(float(tgt.target_rom_deg), 1.0)
    rom_ratio = measured_rom / target_rom
    if rom_ratio <= 1.0:
        rom_score = float(np.clip(rom_ratio * 100.0, 0.0, 100.0))
    else:
        # Full credit near/slightly above target; gentle reduction only if overshooting >15%.
        overshoot = max(0.0, rom_ratio - 1.15)
        rom_score = float(np.clip(100.0 - 25.0 * overshoot, 75.0, 100.0))

    # 2. Movement consistency (25%)
    consistency_val = float(np.clip(summary_metrics.get("consistency_score", 0.0), 0.0, 100.0))

    # 3. Tempo consistency (20%)
    target_dur = max(float(tgt.target_rep_duration_s), 0.5)
    mean_dur = float(summary_metrics.get("mean_rep_duration_s", target_dur))
    dur_std = float(summary_metrics.get("rep_duration_std_s", 0.0))
    pause_cnt = float(summary_metrics.get("pause_count", 0.0))
    partial_cnt = float(summary_metrics.get("partial_rep_count", 0.0))

    rel_tempo_err = abs(mean_dur - target_dur) / target_dur
    tempo_target_score = max(0.0, 100.0 * (1.0 - min(rel_tempo_err, 1.0)))
    dur_cv = dur_std / max(mean_dur, 0.5)
    tempo_stability_score = max(0.0, 100.0 * (1.0 - min(dur_cv, 1.0)))
    disruption_penalty = min(30.0, pause_cnt * 8.0 + partial_cnt * 6.0)
    tempo_score = float(
        np.clip(0.6 * tempo_target_score + 0.4 * tempo_stability_score - disruption_penalty, 0.0, 100.0)
    )

    # 4. Exercise completion (20%)
    if repetitions is not None:
        full_reps = sum(1 for r in repetitions if not _is_partial_rep(r))
    else:
        full_reps = max(0, rep_count - round(partial_cnt))
    target_reps = max(int(tgt.target_repetitions), 1)
    completion_score = float(np.clip((full_reps / target_reps) * 100.0, 0.0, 100.0))

    components = [
        ScoreComponent(
            name="rom_adherence",
            label="ROM Target Adherence",
            score_0_100=round(rom_score, 1),
            weight=SCORE_WEIGHTS["rom_adherence"],
            weighted_points=round(rom_score * SCORE_WEIGHTS["rom_adherence"], 2),
            measured_summary=f"{measured_rom:.1f}° mean rep ROM",
            target_summary=f"{target_rom:.1f}° target ROM",
            explanation=(
                f"Mean repetition ROM ({measured_rom:.1f}°) compared against configured target "
                f"({target_rom:.1f}°)."
            ),
        ),
        ScoreComponent(
            name="movement_consistency",
            label="Movement Consistency",
            score_0_100=round(consistency_val, 1),
            weight=SCORE_WEIGHTS["movement_consistency"],
            weighted_points=round(consistency_val * SCORE_WEIGHTS["movement_consistency"], 2),
            measured_summary=f"{consistency_val:.1f}/100 consistency index",
            target_summary="Stable rep-to-rep amplitude & timing",
            explanation=(
                "Derived from signal-processing consistency index combining ROM dispersion, "
                "duration variability, pauses, and partial repetitions."
            ),
        ),
        ScoreComponent(
            name="tempo_consistency",
            label="Tempo & Cadence Control",
            score_0_100=round(tempo_score, 1),
            weight=SCORE_WEIGHTS["tempo_consistency"],
            weighted_points=round(tempo_score * SCORE_WEIGHTS["tempo_consistency"], 2),
            measured_summary=f"{mean_dur:.2f}s ± {dur_std:.2f}s/rep",
            target_summary=f"{target_dur:.2f}s target rep duration",
            explanation=(
                f"Evaluates pacing alignment ({mean_dur:.2f}s vs {target_dur:.2f}s target), "
                f"timing steadiness, and mid-stroke pauses ({int(pause_cnt)})."
            ),
        ),
        ScoreComponent(
            name="exercise_completion",
            label="Exercise Completion",
            score_0_100=round(completion_score, 1),
            weight=SCORE_WEIGHTS["exercise_completion"],
            weighted_points=round(completion_score * SCORE_WEIGHTS["exercise_completion"], 2),
            measured_summary=f"{full_reps} full reps",
            target_summary=f"{target_reps} planned reps",
            explanation=(
                f"Completed {full_reps} full repetition(s) toward configured target of "
                f"{target_reps} repetitions."
            ),
        ),
    ]

    overall = round(float(np.clip(sum(c.weighted_points for c in components), 0.0, 100.0)), 1)
    formula = (
        "Overall = 0.35 × ROM Adherence + 0.25 × Movement Consistency + "
        "0.20 × Tempo Control + 0.20 × Exercise Completion"
    )

    return ExercisePerformanceScore(
        status="computed",
        overall_score=overall,
        formula_summary=formula,
        components=components,
        disclaimer=SCORE_NON_CLINICAL_DISCLAIMER,
        targets_used=tgt.to_dict(),
    )
