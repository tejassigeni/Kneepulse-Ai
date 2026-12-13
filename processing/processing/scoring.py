"""Explainable, configurable 0-100 exercise-performance scoring from processed kinematics and targets."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import asdict, dataclass, field
from typing import Any

import numpy as np

SCORE_NON_CLINICAL_DISCLAIMER = (
    "Explainable movement-execution score comparing measured kinematics against configured "
    "exercise targets. It is NOT a medical recovery score, muscle-strength score, or injury-severity "
    "assessment."
)

SCORE_CONFIG_VERSION = "score-cfg-1.0.0"

SCORE_WEIGHTS: dict[str, float] = {
    "rom_adherence": 0.35,
    "movement_consistency": 0.25,
    "tempo_consistency": 0.20,
    "exercise_completion": 0.20,
}


@dataclass(frozen=True)
class ScoreCategoryRule:
    """Configurable neutral performance interpretation band (non-clinical)."""

    code: str
    label: str
    min_score: float
    description: str

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


DEFAULT_CATEGORY_RULES: tuple[ScoreCategoryRule, ...] = (
    ScoreCategoryRule(
        code="on_target",
        label="On Target",
        min_score=85.0,
        description="Session measurements closely aligned with configured exercise targets.",
    ),
    ScoreCategoryRule(
        code="near_target",
        label="Approaching Target",
        min_score=70.0,
        description="Most session metrics were near prescribed targets with minor differences.",
    ),
    ScoreCategoryRule(
        code="below_target",
        label="Below Prescribed Target",
        min_score=50.0,
        description="Measured movement metrics fell below configured targets in this session.",
    ),
    ScoreCategoryRule(
        code="needs_review",
        label="Needs Physiotherapist Review",
        min_score=0.0,
        description="Substantial differences from configured exercise targets; review with your clinician.",
    ),
)


@dataclass(frozen=True)
class ScoringConfig:
    """Versioned, configurable scoring rules and weights."""

    config_version: str = SCORE_CONFIG_VERSION
    weights: dict[str, float] = field(default_factory=lambda: dict(SCORE_WEIGHTS))
    min_reps_required: int = 2
    min_components_required: int = 2
    max_dropped_pct_for_score: float = 20.0
    categories: tuple[ScoreCategoryRule, ...] = DEFAULT_CATEGORY_RULES

    def to_dict(self) -> dict[str, Any]:
        return {
            "config_version": self.config_version,
            "weights": dict(self.weights),
            "min_reps_required": self.min_reps_required,
            "min_components_required": self.min_components_required,
            "max_dropped_pct_for_score": self.max_dropped_pct_for_score,
            "categories": [c.to_dict() for c in self.categories],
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
    available: bool
    score_0_100: float | None
    weight: float
    weighted_points: float | None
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
    category_code: str
    category_label: str
    category_description: str
    config_version: str
    formula_summary: str
    components: list[ScoreComponent]
    effective_weights: dict[str, float]
    missing_components: list[str]
    disclaimer: str
    targets_used: dict[str, Any]

    def to_dict(self) -> dict[str, Any]:
        return {
            "status": self.status,
            "overall_score": self.overall_score,
            "category_code": self.category_code,
            "category_label": self.category_label,
            "category_description": self.category_description,
            "config_version": self.config_version,
            "formula_summary": self.formula_summary,
            "components": [c.to_dict() for c in self.components],
            "effective_weights": dict(self.effective_weights),
            "missing_components": list(self.missing_components),
            "disclaimer": self.disclaimer,
            "targets_used": dict(self.targets_used),
        }


def _is_partial_rep(rep: Any) -> bool:
    if isinstance(rep, dict):
        return bool(rep.get("is_partial_rep", False))
    return bool(getattr(rep, "is_partial_rep", False))


def _resolve_category(score: float, rules: tuple[ScoreCategoryRule, ...]) -> ScoreCategoryRule:
    ordered = sorted(rules, key=lambda r: r.min_score, reverse=True)
    for rule in ordered:
        if score >= rule.min_score:
            return rule
    return ordered[-1]


def compute_exercise_performance_score(
    summary_metrics: dict[str, float],
    repetitions: Sequence[Any] | None = None,
    *,
    targets: ExerciseTargets | None = None,
    scoring_config: ScoringConfig | None = None,
    dropped_sample_pct: float | None = None,
) -> ExercisePerformanceScore:
    """Compute an explainable 0-100 exercise score without inventing missing measurements."""
    tgt = targets or ExerciseTargets()
    cfg = scoring_config or ScoringConfig()

    dropped = (
        dropped_sample_pct
        if dropped_sample_pct is not None
        else summary_metrics.get("data_quality_dropped_pct")
    )
    rep_count = (
        len(repetitions)
        if repetitions is not None
        else (
            round(summary_metrics["repetition_count"])
            if "repetition_count" in summary_metrics
            else 0
        )
    )

    if dropped is not None and dropped > cfg.max_dropped_pct_for_score:
        return ExercisePerformanceScore(
            status="insufficient_data",
            overall_score=None,
            category_code="insufficient_data",
            category_label="Insufficient Data",
            category_description=(
                f"Sensor data drop rate ({dropped:.1f}%) exceeded the quality limit "
                f"({cfg.max_dropped_pct_for_score:.1f}%)."
            ),
            config_version=cfg.config_version,
            formula_summary="Score withheld due to excessive dropped sensor samples.",
            components=[],
            effective_weights={},
            missing_components=["sensor_data_quality"],
            disclaimer=SCORE_NON_CLINICAL_DISCLAIMER,
            targets_used=tgt.to_dict(),
        )

    if rep_count < cfg.min_reps_required or (
        "overall_rom_deg" not in summary_metrics and "mean_rep_rom_deg" not in summary_metrics
    ):
        return ExercisePerformanceScore(
            status="insufficient_data",
            overall_score=None,
            category_code="insufficient_data",
            category_label="Insufficient Data",
            category_description=(
                f"At least {cfg.min_reps_required} detected repetitions and valid ROM metrics are "
                "required before computing an exercise-performance score."
            ),
            config_version=cfg.config_version,
            formula_summary="Insufficient repetition or ROM data to score session.",
            components=[],
            effective_weights={},
            missing_components=["repetition_count", "overall_rom_deg"],
            disclaimer=SCORE_NON_CLINICAL_DISCLAIMER,
            targets_used=tgt.to_dict(),
        )

    raw_components: list[dict[str, Any]] = []

    # 1. Range-of-motion adherence
    measured_rom = summary_metrics.get("mean_rep_rom_deg", summary_metrics.get("overall_rom_deg"))
    target_rom = max(float(tgt.target_rom_deg), 1.0)
    if measured_rom is not None and cfg.weights.get("rom_adherence", 0.0) > 0:
        rom_ratio = float(measured_rom) / target_rom
        if rom_ratio <= 1.0:
            rom_score = float(np.clip(rom_ratio * 100.0, 0.0, 100.0))
        else:
            overshoot = max(0.0, rom_ratio - 1.15)
            rom_score = float(np.clip(100.0 - 25.0 * overshoot, 75.0, 100.0))
        raw_components.append(
            {
                "name": "rom_adherence",
                "label": "ROM Target Adherence",
                "available": True,
                "score": round(rom_score, 1),
                "base_weight": float(cfg.weights.get("rom_adherence", 0.35)),
                "measured": f"{float(measured_rom):.1f}° mean rep ROM",
                "target": f"{target_rom:.1f}° target ROM",
                "explanation": (
                    f"Mean repetition ROM ({float(measured_rom):.1f}°) compared against configured "
                    f"target ({target_rom:.1f}°)."
                ),
            }
        )
    else:
        raw_components.append(
            {
                "name": "rom_adherence",
                "label": "ROM Target Adherence",
                "available": False,
                "score": None,
                "base_weight": 0.0,
                "measured": "Unavailable",
                "target": f"{target_rom:.1f}° target ROM",
                "explanation": "ROM measurement unavailable; excluded without imputation.",
            }
        )

    # 2. Movement consistency
    if "consistency_score" in summary_metrics and cfg.weights.get("movement_consistency", 0.0) > 0:
        consistency_val = float(np.clip(summary_metrics["consistency_score"], 0.0, 100.0))
        raw_components.append(
            {
                "name": "movement_consistency",
                "label": "Movement Consistency",
                "available": True,
                "score": round(consistency_val, 1),
                "base_weight": float(cfg.weights.get("movement_consistency", 0.25)),
                "measured": f"{consistency_val:.1f}/100 consistency index",
                "target": "Stable rep-to-rep amplitude & timing",
                "explanation": (
                    "Derived from signal-processing consistency index combining ROM dispersion, "
                    "duration variability, pauses, and partial repetitions."
                ),
            }
        )
    else:
        raw_components.append(
            {
                "name": "movement_consistency",
                "label": "Movement Consistency",
                "available": False,
                "score": None,
                "base_weight": 0.0,
                "measured": "Unavailable",
                "target": "Stable rep-to-rep amplitude & timing",
                "explanation": "Consistency measurement unavailable; excluded without imputation.",
            }
        )

    # 3. Tempo consistency
    target_dur = max(float(tgt.target_rep_duration_s), 0.5)
    if "mean_rep_duration_s" in summary_metrics and cfg.weights.get("tempo_consistency", 0.0) > 0:
        mean_dur = float(summary_metrics["mean_rep_duration_s"])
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
        raw_components.append(
            {
                "name": "tempo_consistency",
                "label": "Tempo & Cadence Control",
                "available": True,
                "score": round(tempo_score, 1),
                "base_weight": float(cfg.weights.get("tempo_consistency", 0.20)),
                "measured": f"{mean_dur:.2f}s ± {dur_std:.2f}s/rep",
                "target": f"{target_dur:.2f}s target rep duration",
                "explanation": (
                    f"Evaluates pacing alignment ({mean_dur:.2f}s vs {target_dur:.2f}s target), "
                    f"timing steadiness, and mid-stroke pauses ({int(pause_cnt)})."
                ),
            }
        )
    else:
        raw_components.append(
            {
                "name": "tempo_consistency",
                "label": "Tempo & Cadence Control",
                "available": False,
                "score": None,
                "base_weight": 0.0,
                "measured": "Unavailable",
                "target": f"{target_dur:.2f}s target rep duration",
                "explanation": "Repetition duration unavailable; excluded without imputation.",
            }
        )

    # 4. Exercise completion
    target_reps = max(int(tgt.target_repetitions), 1)
    if (repetitions is not None or "repetition_count" in summary_metrics) and cfg.weights.get(
        "exercise_completion", 0.0
    ) > 0:
        partial_cnt = float(summary_metrics.get("partial_rep_count", 0.0))
        if repetitions is not None:
            full_reps = sum(1 for r in repetitions if not _is_partial_rep(r))
        else:
            full_reps = max(0, rep_count - round(partial_cnt))
        completion_score = float(np.clip((full_reps / target_reps) * 100.0, 0.0, 100.0))
        raw_components.append(
            {
                "name": "exercise_completion",
                "label": "Exercise Completion",
                "available": True,
                "score": round(completion_score, 1),
                "base_weight": float(cfg.weights.get("exercise_completion", 0.20)),
                "measured": f"{full_reps} full reps",
                "target": f"{target_reps} planned reps",
                "explanation": (
                    f"Completed {full_reps} full repetition(s) toward configured target of "
                    f"{target_reps} repetitions."
                ),
            }
        )
    else:
        raw_components.append(
            {
                "name": "exercise_completion",
                "label": "Exercise Completion",
                "available": False,
                "score": None,
                "base_weight": 0.0,
                "measured": "Unavailable",
                "target": f"{target_reps} planned reps",
                "explanation": "Repetition completion count unavailable; excluded without imputation.",
            }
        )

    available_items = [c for c in raw_components if c["available"]]
    missing_names = [c["name"] for c in raw_components if not c["available"]]
    if len(available_items) < cfg.min_components_required:
        return ExercisePerformanceScore(
            status="insufficient_data",
            overall_score=None,
            category_code="insufficient_data",
            category_label="Insufficient Data",
            category_description="Too few measured components available to compute a reliable score.",
            config_version=cfg.config_version,
            formula_summary="At least two measured components are required.",
            components=[],
            effective_weights={},
            missing_components=missing_names,
            disclaimer=SCORE_NON_CLINICAL_DISCLAIMER,
            targets_used=tgt.to_dict(),
        )

    weight_total = sum(float(c["base_weight"]) for c in available_items)
    if weight_total <= 0:
        weight_total = float(len(available_items))

    effective_weights: dict[str, float] = {}
    components: list[ScoreComponent] = []
    for c in raw_components:
        if c["available"]:
            norm_w = round(float(c["base_weight"]) / weight_total, 4)
            effective_weights[c["name"]] = norm_w
            w_pts = round(float(c["score"]) * norm_w, 2)
        else:
            norm_w = 0.0
            w_pts = None
        components.append(
            ScoreComponent(
                name=c["name"],
                label=c["label"],
                available=c["available"],
                score_0_100=c["score"],
                weight=norm_w,
                weighted_points=w_pts,
                measured_summary=c["measured"],
                target_summary=c["target"],
                explanation=c["explanation"],
            )
        )

    overall = round(
        float(
            np.clip(
                sum(c.weighted_points for c in components if c.weighted_points is not None),
                0.0,
                100.0,
            )
        ),
        1,
    )
    cat = _resolve_category(overall, cfg.categories)
    formula_terms = [f"{c.weight:.2f} × {c.label}" for c in components if c.available]
    formula = "Overall = " + " + ".join(formula_terms)

    return ExercisePerformanceScore(
        status="computed",
        overall_score=overall,
        category_code=cat.code,
        category_label=cat.label,
        category_description=cat.description,
        config_version=cfg.config_version,
        formula_summary=formula,
        components=components,
        effective_weights=effective_weights,
        missing_components=missing_names,
        disclaimer=SCORE_NON_CLINICAL_DISCLAIMER,
        targets_used=tgt.to_dict(),
    )
