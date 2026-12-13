"""Deterministic rule-based plain-English session interpretation engine.

Every generated statement traces directly to stored session metrics, comparable baseline
statistics, physiotherapist-configured targets, or stored AI model outputs via explicit
rule identifiers. Never diagnoses injury, tissue healing, or muscle strength.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from functools import lru_cache
from typing import Any

import numpy as np

from ml import (
    MODEL_VERSION,
    ComparableBaselineResult,
    MovementClassifier,
    SessionFeatureVector,
)
from processing import ExercisePerformanceScore, ExerciseTargets

REPORT_VERSION = "1.0.0"

CLINICAL_SAFETY_DISCLAIMER = (
    "These personalised performance insights are automated rehabilitation monitoring summaries "
    "based on dual-IMU movement measurements, personal historical comparisons, and clinician-configured "
    "exercise targets. They are NOT medical diagnoses, do not prove tissue healing or diagnose injury "
    "(such as ACL or meniscus pathology), and must not replace guidance from your physiotherapist."
)

# Metric metadata for comparison table generation
_METRIC_SPECS: tuple[dict[str, Any], ...] = (
    {
        "metric": "mean_rep_rom_deg",
        "label": "Average Repetition ROM",
        "unit": "deg",
        "higher_is_better": True,
        "abs_diff_threshold": 5.0,
        "pct_threshold": 8.0,
    },
    {
        "metric": "overall_rom_deg",
        "label": "Maximum / Overall Session ROM",
        "unit": "deg",
        "higher_is_better": True,
        "abs_diff_threshold": 5.0,
        "pct_threshold": 8.0,
    },
    {
        "metric": "max_flexion_deg",
        "label": "Peak Knee Flexion Angle",
        "unit": "deg",
        "higher_is_better": True,
        "abs_diff_threshold": 5.0,
        "pct_threshold": 8.0,
    },
    {
        "metric": "min_extension_deg",
        "label": "Minimum Knee Extension Angle",
        "unit": "deg",
        "higher_is_better": False,  # Lower knee angle means closer to straight leg
        "abs_diff_threshold": 5.0,
        "pct_threshold": 15.0,
    },
    {
        "metric": "consistency_score",
        "label": "Repetition Consistency",
        "unit": "score_0_100",
        "higher_is_better": True,
        "abs_diff_threshold": 6.0,
        "pct_threshold": 8.0,
    },
    {
        "metric": "mean_extension_speed_dps",
        "label": "Average Extension Speed",
        "unit": "deg/s",
        "higher_is_better": None,
        "abs_diff_threshold": 10.0,
        "pct_threshold": 15.0,
    },
    {
        "metric": "mean_flexion_speed_dps",
        "label": "Average Flexion Speed",
        "unit": "deg/s",
        "higher_is_better": None,
        "abs_diff_threshold": 10.0,
        "pct_threshold": 15.0,
    },
    {
        "metric": "mean_rep_duration_s",
        "label": "Average Repetition Duration (Tempo)",
        "unit": "s",
        "higher_is_better": None,
        "abs_diff_threshold": 0.6,
        "pct_threshold": 20.0,
    },
    {
        "metric": "repetition_count",
        "label": "Completed Repetitions",
        "unit": "count",
        "higher_is_better": True,
        "abs_diff_threshold": 1.0,
        "pct_threshold": 15.0,
    },
    {
        "metric": "pause_count",
        "label": "Mid-Repetition Pauses",
        "unit": "count",
        "higher_is_better": False,
        "abs_diff_threshold": 1.0,
        "pct_threshold": 50.0,
    },
)


@lru_cache(maxsize=1)
def _cached_reference_classifier() -> MovementClassifier:
    """Deterministic binary reference classifier (normal vs modified) fit once on synthetic profiles."""
    rng = np.random.default_rng(42)
    t0 = datetime(2026, 11, 1, 9, 0, tzinfo=UTC)
    samples: list[SessionFeatureVector] = []
    for p in range(12):
        pid = f"ref-pat-{p}"
        # Normal execution reference
        samples.append(
            SessionFeatureVector(
                session_id=f"{pid}-n",
                patient_id=pid,
                started_at=t0,
                label="normal",
                metrics={
                    "overall_rom_deg": float(82.0 + rng.normal(0, 3.0)),
                    "mean_rep_rom_deg": float(80.0 + rng.normal(0, 3.0)),
                    "max_flexion_deg": float(90.0 + rng.normal(0, 2.5)),
                    "min_extension_deg": float(10.0 + rng.normal(0, 2.0)),
                    "rom_cv_pct": float(max(0.5, 2.0 + rng.normal(0, 0.8))),
                    "mean_extension_speed_dps": float(58.0 + rng.normal(0, 6.0)),
                    "mean_flexion_speed_dps": float(56.0 + rng.normal(0, 6.0)),
                    "mean_rep_duration_s": float(3.4 + rng.normal(0, 0.3)),
                    "rep_duration_std_s": float(max(0.05, 0.15 + rng.normal(0, 0.05))),
                    "consistency_score": float(min(99.0, 94.0 + rng.normal(0, 2.0))),
                    "pause_count": 0.0,
                    "partial_rep_count": 0.0,
                    "movement_smoothness_rms_jerk": float(520.0 + rng.normal(0, 40.0)),
                },
            )
        )
        # Modified execution reference (reduced ROM, inconsistent, or paused)
        mode = p % 3
        samples.append(
            SessionFeatureVector(
                session_id=f"{pid}-m",
                patient_id=pid,
                started_at=t0 + timedelta(days=1),
                label="modified",
                metrics={
                    "overall_rom_deg": float((45.0 if mode == 0 else 72.0) + rng.normal(0, 4.0)),
                    "mean_rep_rom_deg": float((43.0 if mode == 0 else 68.0) + rng.normal(0, 4.0)),
                    "max_flexion_deg": float((62.0 if mode == 0 else 84.0) + rng.normal(0, 3.0)),
                    "min_extension_deg": float((18.0 if mode == 0 else 14.0) + rng.normal(0, 2.0)),
                    "rom_cv_pct": float(12.0 if mode == 1 else 6.0),
                    "mean_extension_speed_dps": float(38.0 + rng.normal(0, 8.0)),
                    "mean_flexion_speed_dps": float(36.0 + rng.normal(0, 8.0)),
                    "mean_rep_duration_s": float(5.2 if mode == 2 else 3.8),
                    "rep_duration_std_s": float(0.75 if mode == 1 else 0.45),
                    "consistency_score": float(max(35.0, 68.0 + rng.normal(0, 6.0))),
                    "pause_count": float(2.0 if mode == 2 else 0.0),
                    "partial_rep_count": float(1.0 if mode == 1 else 0.0),
                    "movement_smoothness_rms_jerk": float(760.0 + rng.normal(0, 60.0)),
                },
            )
        )
    return MovementClassifier(task="binary", model_type="random_forest", random_state=42).fit(
        samples
    )


def classify_session_execution(session_vector: SessionFeatureVector | None) -> dict[str, Any] | None:
    """Evaluate normal vs modified execution pattern using the cached ML classifier."""
    if session_vector is None:
        return None
    clf = _cached_reference_classifier()
    pred = clf.predict(session_vector)
    probs = clf.predict_proba(session_vector)
    confidence = round(float(max(probs.values())) * 100.0, 1) if probs else None
    return {
        "predicted_class": pred,
        "confidence_pct": confidence,
        "class_probabilities": probs,
        "model_version": MODEL_VERSION,
        "validation_status": "experimental_synthetic_only",
        "explanation": (
            f"Classifier assigned pattern '{pred}' ({confidence}% confidence) based on ROM, "
            "consistency, speed, and pause profile trained on synthetic reference scenarios."
        ),
    }


def _target_for_metric(
    metric: str, targets: ExerciseTargets | None
) -> tuple[float | None, str | None]:
    if targets is None:
        return None, None
    mapping: dict[str, tuple[float, str]] = {
        "mean_rep_rom_deg": (targets.target_rom_deg, f"{targets.target_rom_deg:.0f}°"),
        "overall_rom_deg": (targets.target_rom_deg, f"≥ {targets.target_rom_deg:.0f}°"),
        "max_flexion_deg": (targets.target_max_flexion_deg, f"≥ {targets.target_max_flexion_deg:.0f}°"),
        "min_extension_deg": (
            targets.target_min_extension_deg,
            f"≤ {targets.target_min_extension_deg:.0f}°",
        ),
        "consistency_score": (80.0, "≥ 80 / 100"),
        "mean_rep_duration_s": (
            targets.target_rep_duration_s,
            f"{targets.target_rep_duration_s:.1f}s ± 25%",
        ),
        "repetition_count": (float(targets.target_repetitions), f"{targets.target_repetitions} reps"),
        "pause_count": (0.0, "0 pauses"),
    }
    return mapping.get(metric, (None, None))


def _format_val(val: float | None, unit: str) -> str:
    if val is None:
        return "Unavailable"
    if unit == "deg":
        return f"{val:.1f}°"
    if unit == "deg/s":
        return f"{val:.1f}°/s"
    if unit == "s":
        return f"{val:.2f}s"
    if unit == "count":
        return f"{round(val)}"
    if unit == "score_0_100":
        return f"{val:.1f}/100"
    return f"{val:.2f}"


def _assess_metric_row(
    *,
    spec: dict[str, Any],
    cur: float | None,
    base_stats: Any | None,
    target_val: float | None,
    target_label: str | None,
) -> dict[str, Any]:
    metric = spec["metric"]
    label = spec["label"]
    unit = spec["unit"]

    if cur is None:
        return {
            "metric_name": metric,
            "label": label,
            "unit": unit,
            "current_value": None,
            "baseline_mean": round(base_stats.mean, 2) if base_stats else None,
            "baseline_std": round(base_stats.std, 2) if base_stats else None,
            "baseline_mad": round(base_stats.mad_scale, 2) if base_stats else None,
            "prescribed_target": target_val,
            "target_range_label": target_label,
            "abs_diff_baseline": None,
            "pct_diff_baseline": None,
            "abs_diff_target": None,
            "pct_diff_target": None,
            "status": "insufficient_data",
            "rule_id": f"RULE_{metric.upper()}_UNAVAILABLE",
            "plain_english": f"{label} was not available in this session's recorded measurements.",
        }

    abs_base = round(cur - base_stats.mean, 2) if base_stats else None
    pct_base = (
        round(((cur - base_stats.mean) / abs(base_stats.mean)) * 100.0, 1)
        if base_stats and abs(base_stats.mean) > 1e-6
        else None
    )
    abs_tgt = round(cur - target_val, 2) if target_val is not None else None
    pct_tgt = (
        round(((cur - target_val) / abs(target_val)) * 100.0, 1)
        if target_val is not None and abs(target_val) > 1e-6
        else None
    )

    # Determine neutral target/baseline status + deterministic rule sentence
    status = "on_target"
    rule_id = f"RULE_{metric.upper()}_ON_TARGET"
    sentence_parts: list[str] = []

    thresh_abs = float(spec["abs_diff_threshold"])
    if target_val is not None:
        if metric == "mean_rep_duration_s":
            tol = max(0.5, 0.25 * target_val)
            if abs(cur - target_val) <= tol:
                status = "on_target"
                rule_id = "RULE_TEMPO_ON_TARGET"
                sentence_parts.append(
                    f"Your average pace ({_format_val(cur, unit)}) matched your configured target "
                    f"({target_label})."
                )
            elif cur > target_val + tol:
                status = "above_target"
                rule_id = "RULE_TEMPO_SLOWER_THAN_TARGET"
                sentence_parts.append(
                    f"Your repetitions took {_format_val(cur - target_val, unit)} longer on average "
                    f"than your target ({_format_val(target_val, unit)})."
                )
            else:
                status = "below_target"
                rule_id = "RULE_TEMPO_FASTER_THAN_TARGET"
                sentence_parts.append(
                    f"Your repetitions were {_format_val(target_val - cur, unit)} faster on average "
                    f"than your target ({_format_val(target_val, unit)})."
                )
        elif metric == "min_extension_deg":
            # Lower angle is straighter extension; <= target + 3 deg tolerance is on target
            if cur <= target_val + 3.0:
                status = "on_target"
                rule_id = "RULE_EXTENSION_ON_TARGET"
                sentence_parts.append(
                    f"Knee extension reached {_format_val(cur, unit)}, within your configured target "
                    f"({target_label})."
                )
            else:
                status = "above_target"
                rule_id = "RULE_EXTENSION_LIMITED"
                sentence_parts.append(
                    f"Minimum knee extension angle was {cur - target_val:.1f}° higher than your "
                    f"target ({_format_val(target_val, unit)}), showing less straightening."
                )
        elif metric == "pause_count":
            if cur <= 0.5:
                status = "on_target"
                rule_id = "RULE_PAUSES_NONE"
                sentence_parts.append("No mid-repetition pauses were detected during active cycles.")
            else:
                status = "above_target"
                rule_id = "RULE_PAUSES_DETECTED"
                sentence_parts.append(
                    f"{round(cur)} mid-repetition pause(s) were detected during exercise cycles."
                )
        else:
            # Higher-is-better targets (ROM, flexion, consistency, repetitions)
            tol = 3.0 if unit == "deg" else (5.0 if unit == "score_0_100" else 0.0)
            if cur >= target_val - tol:
                status = "on_target"
                rule_id = f"RULE_{metric.upper()}_MET_TARGET"
                sentence_parts.append(
                    f"{label} ({_format_val(cur, unit)}) met your physiotherapist's target "
                    f"({target_label})."
                )
            else:
                status = "below_target"
                rule_id = f"RULE_{metric.upper()}_BELOW_TARGET"
                sentence_parts.append(
                    f"Your recorded {label.lower()} ({_format_val(cur, unit)}) was "
                    f"{_format_val(target_val - cur, unit)} below your physiotherapist's configured target "
                    f"({_format_val(target_val, unit)})."
                )

    if base_stats is not None and abs_base is not None:
        base_scale = max(thresh_abs, 1.5 * base_stats.mad_scale)
        if abs(abs_base) >= base_scale:
            direction = "below" if abs_base < 0 else "above"
            if target_val is None or status == "on_target":
                status = "different_from_baseline"
                rule_id = f"RULE_{metric.upper()}_SHIFTED_FROM_BASELINE"
            if metric in ("mean_rep_rom_deg", "overall_rom_deg"):
                sentence_parts.append(
                    f"Your average knee movement was {abs(abs_base):.1f} degrees {direction} "
                    f"your personal baseline ({base_stats.mean:.1f}°)."
                )
            else:
                sentence_parts.append(
                    f"{label} was {_format_val(abs(abs_base), unit)} {direction} your personal "
                    f"baseline mean ({_format_val(base_stats.mean, unit)})."
                )
        elif not sentence_parts:
            status = "on_target"
            rule_id = f"RULE_{metric.upper()}_ALIGNED_BASELINE"
            sentence_parts.append(
                f"{label} ({_format_val(cur, unit)}) aligned closely with your personal baseline "
                f"({_format_val(base_stats.mean, unit)})."
            )
    elif not sentence_parts:
        status = "on_target"
        rule_id = f"RULE_{metric.upper()}_RECORDED"
        sentence_parts.append(
            f"{label} was measured at {_format_val(cur, unit)}; personal baseline is still building."
        )

    return {
        "metric_name": metric,
        "label": label,
        "unit": unit,
        "current_value": round(cur, 2),
        "baseline_mean": round(base_stats.mean, 2) if base_stats else None,
        "baseline_std": round(base_stats.std, 2) if base_stats else None,
        "baseline_mad": round(base_stats.mad_scale, 2) if base_stats else None,
        "prescribed_target": round(target_val, 2) if target_val is not None else None,
        "target_range_label": target_label,
        "abs_diff_baseline": abs_base,
        "pct_diff_baseline": pct_base,
        "abs_diff_target": abs_tgt,
        "pct_diff_target": pct_tgt,
        "status": status,
        "rule_id": rule_id,
        "plain_english": " ".join(sentence_parts),
    }


def build_performance_report_snapshot(
    *,
    session_info: dict[str, Any],
    full_metrics: dict[str, float],
    repetitions: list[dict[str, Any]],
    data_quality: dict[str, Any],
    plan: dict[str, Any] | None,
    targets: ExerciseTargets | None,
    baseline_result: ComparableBaselineResult,
    performance_score: ExercisePerformanceScore,
    anomalies: list[dict[str, Any]],
    classification: dict[str, Any] | None,
    predictions: list[dict[str, Any]],
) -> dict[str, Any]:
    """Generate the complete 7-section deterministic Performance Report snapshot."""
    baseline = baseline_result.baseline
    triggered_rules: list[dict[str, Any]] = []
    what_went_well: list[dict[str, Any]] = []
    needs_attention: list[dict[str, Any]] = []

    def _record_well(rule_id: str, metric: str, title: str, statement: str, evidence: dict) -> None:
        item = {
            "rule_id": rule_id,
            "metric_name": metric,
            "title": title,
            "statement": statement,
            "evidence": evidence,
        }
        what_went_well.append(item)
        triggered_rules.append({"section": "what_went_well", **item})

    def _record_attention(
        rule_id: str, metric: str, title: str, status: str, statement: str, evidence: dict
    ) -> None:
        item = {
            "rule_id": rule_id,
            "metric_name": metric,
            "title": title,
            "status": status,
            "statement": statement,
            "evidence": evidence,
        }
        needs_attention.append(item)
        triggered_rules.append({"section": "areas_requiring_attention", **item})

    # B. Baseline & Target Comparison rows
    comparison_rows: list[dict[str, Any]] = []
    for spec in _METRIC_SPECS:
        m_name = spec["metric"]
        cur = full_metrics.get(m_name)
        base_stats = (
            baseline.features.get(m_name)
            if baseline_result.status in ("established", "building")
            else None
        )
        tgt_val, tgt_label = _target_for_metric(m_name, targets)
        row = _assess_metric_row(
            spec=spec,
            cur=cur,
            base_stats=base_stats,
            target_val=tgt_val,
            target_label=tgt_label,
        )
        comparison_rows.append(row)
        triggered_rules.append(
            {
                "section": "baseline_comparison",
                "rule_id": row["rule_id"],
                "metric_name": m_name,
                "statement": row["plain_english"],
                "evidence": {
                    "current_value": row["current_value"],
                    "baseline_mean": row["baseline_mean"],
                    "prescribed_target": row["prescribed_target"],
                },
            }
        )

    # D. What went well & E. Areas requiring attention
    dq_status = str(data_quality.get("status", "good"))
    dropped_pct = float(data_quality.get("dropped_pct", 0.0) or 0.0)
    if dq_status in ("degraded", "insufficient"):
        _record_attention(
            "RULE_DATA_QUALITY_DEGRADED",
            "data_quality_dropped_pct",
            "Sensor Data Quality Limited",
            "insufficient_data" if dq_status == "insufficient" else "needs_physiotherapist_review",
            (
                f"Sensor stream quality was '{dq_status}' (dropped samples: {dropped_pct:.1f}%), "
                "which can reduce confidence in calculated movement metrics."
            ),
            {"data_quality_status": dq_status, "dropped_pct": dropped_pct},
        )
    else:
        _record_well(
            "RULE_DATA_QUALITY_GOOD",
            "data_quality_dropped_pct",
            "Reliable Sensor Signal Quality",
            f"Dual-IMU recordings had clean signal quality ({dropped_pct:.1f}% dropped samples).",
            {"data_quality_status": dq_status, "dropped_pct": dropped_pct},
        )

    avg_rom = full_metrics.get("mean_rep_rom_deg", full_metrics.get("overall_rom_deg"))
    max_rom = full_metrics.get("overall_rom_deg")
    rep_cnt = round(full_metrics["repetition_count"]) if "repetition_count" in full_metrics else len(repetitions)
    partial_cnt = round(full_metrics.get("partial_rep_count", 0.0))
    consistency = full_metrics.get("consistency_score")
    dur_std = full_metrics.get("rep_duration_std_s")
    mean_dur = full_metrics.get("mean_rep_duration_s")
    pause_cnt = round(full_metrics.get("pause_count", 0.0))

    # Repetition completion rules
    if targets is not None and rep_cnt > 0:
        if rep_cnt >= targets.target_repetitions and partial_cnt == 0:
            _record_well(
                "RULE_REPS_ALL_PLANNED",
                "repetition_count",
                "Planned Repetitions Completed",
                f"You completed all {rep_cnt} of your planned {targets.target_repetitions} repetitions cleanly.",
                {"completed": rep_cnt, "target": targets.target_repetitions},
            )
        elif rep_cnt < targets.target_repetitions:
            _record_attention(
                "RULE_REPS_BELOW_TARGET",
                "repetition_count",
                "Fewer Repetitions Than Prescribed",
                "below_target",
                (
                    f"You completed {rep_cnt} full repetition(s), below your prescribed target of "
                    f"{targets.target_repetitions}."
                ),
                {"completed": rep_cnt, "target": targets.target_repetitions},
            )
    elif rep_cnt == 0:
        _record_attention(
            "RULE_REPS_NONE",
            "repetition_count",
            "No Complete Repetitions Detected",
            "insufficient_data",
            "Fewer than one complete repetition cycle was detected in this recording.",
            {"completed": rep_cnt},
        )

    # ROM adherence & baseline comparison rules
    if avg_rom is not None:
        if targets is not None:
            if avg_rom >= targets.target_rom_deg - 3.0:
                _record_well(
                    "RULE_ROM_MET_TARGET",
                    "mean_rep_rom_deg",
                    "Range-of-Motion Target Achieved",
                    (
                        f"Your average knee movement ({avg_rom:.1f}°) met your physiotherapist's "
                        f"configured target ({targets.target_rom_deg:.0f}°)."
                    ),
                    {"mean_rep_rom_deg": round(avg_rom, 2), "target_rom_deg": targets.target_rom_deg},
                )
            else:
                diff = targets.target_rom_deg - avg_rom
                _record_attention(
                    "RULE_ROM_BELOW_TARGET",
                    "mean_rep_rom_deg",
                    "Range of Motion Below Prescribed Target",
                    "below_target",
                    (
                        f"Your recorded average range of motion ({avg_rom:.1f}°) was {diff:.1f}° "
                        f"below your physiotherapist's configured target ({targets.target_rom_deg:.0f}°)."
                    ),
                    {"mean_rep_rom_deg": round(avg_rom, 2), "target_rom_deg": targets.target_rom_deg},
                )

        base_rom = baseline.features.get("mean_rep_rom_deg") or baseline.features.get("overall_rom_deg")
        if baseline.is_established and base_rom is not None:
            delta_rom = avg_rom - base_rom.mean
            if delta_rom <= -max(5.0, 1.5 * base_rom.mad_scale):
                _record_attention(
                    "RULE_ROM_BELOW_BASELINE",
                    "mean_rep_rom_deg",
                    "ROM Lower Than Personal Baseline",
                    "different_from_baseline",
                    (
                        f"Your average knee movement was {abs(delta_rom):.1f} degrees below your "
                        f"personal baseline ({base_rom.mean:.1f}°)."
                    ),
                    {"current": round(avg_rom, 2), "baseline_mean": round(base_rom.mean, 2)},
                )
            elif delta_rom >= max(5.0, 1.5 * base_rom.mad_scale):
                _record_well(
                    "RULE_ROM_IMPROVED_VS_BASELINE",
                    "mean_rep_rom_deg",
                    "ROM Higher Than Personal Baseline",
                    (
                        f"Your average knee movement was {delta_rom:.1f} degrees higher than your "
                        f"personal baseline ({base_rom.mean:.1f}°)."
                    ),
                    {"current": round(avg_rom, 2), "baseline_mean": round(base_rom.mean, 2)},
                )

    # Consistency & speed/tempo rules
    if consistency is not None:
        if consistency >= 85.0:
            _record_well(
                "RULE_CONSISTENCY_HIGH",
                "consistency_score",
                "Steady Repetition Control",
                f"Your repetition consistency score was {consistency:.1f}/100, showing steady range and pacing across cycles.",
                {"consistency_score": round(consistency, 1)},
            )
        elif consistency < 75.0:
            _record_attention(
                "RULE_CONSISTENCY_LOW",
                "consistency_score",
                "Repetition Variability Observed",
                "needs_physiotherapist_review",
                (
                    f"Movement consistency was {consistency:.1f}/100, reflecting variation in motion range "
                    "or pacing across repetitions."
                ),
                {"consistency_score": round(consistency, 1)},
            )

    if dur_std is not None and mean_dur is not None and (dur_std >= 0.6 or pause_cnt > 0):
        _record_attention(
            "RULE_SPEED_VARIATION",
            "rep_duration_std_s",
            "Movement Speed Variation",
            "different_from_baseline",
            (
                "Your movement speed varied between repetitions"
                + (f" ({pause_cnt} mid-repetition pause(s) recorded)." if pause_cnt > 0 else f" (±{dur_std:.2f}s/rep).")
            ),
            {"rep_duration_std_s": round(dur_std, 2), "pause_count": pause_cnt},
        )

    # Anomaly alerts into attention section
    if anomalies:
        for anom in anomalies[:3]:
            _record_attention(
                "RULE_ML_ANOMALY_FLAG",
                "anomaly_events",
                f"Pattern Deviation Flagged ({anom['anomaly_type'].replace('_', ' ')})",
                "needs_physiotherapist_review",
                (
                    f"Automated baseline comparison flagged '{anom['anomaly_type'].replace('_', ' ')}' "
                    f"(severity: {anom['severity']}, detection score: {anom['detection_score']:.2f})."
                ),
                {
                    "anomaly_type": anom["anomaly_type"],
                    "severity": anom["severity"],
                    "detection_score": anom["detection_score"],
                },
            )

    # C. Detailed Movement Analysis
    ext_spd = full_metrics.get("mean_extension_speed_dps")
    flex_spd = full_metrics.get("mean_flexion_speed_dps")
    spd_ratio = (
        round(ext_spd / flex_spd, 2)
        if ext_spd is not None and flex_spd is not None and flex_spd > 1e-6
        else None
    )
    movement_analysis = {
        "rom": {
            "average_rom_deg": round(avg_rom, 2) if avg_rom is not None else None,
            "max_rom_deg": round(max_rom, 2) if max_rom is not None else None,
            "max_flexion_deg": (
                round(full_metrics["max_flexion_deg"], 2)
                if "max_flexion_deg" in full_metrics
                else None
            ),
            "min_extension_deg": (
                round(full_metrics["min_extension_deg"], 2)
                if "min_extension_deg" in full_metrics
                else None
            ),
        },
        "repetition_consistency": {
            "consistency_score": round(consistency, 1) if consistency is not None else None,
            "rom_cv_pct": (
                round(full_metrics["rom_cv_pct"], 2) if "rom_cv_pct" in full_metrics else None
            ),
        },
        "movement_speed": {
            "mean_extension_speed_dps": round(ext_spd, 2) if ext_spd is not None else None,
            "mean_flexion_speed_dps": round(flex_spd, 2) if flex_spd is not None else None,
            "extension_to_flexion_ratio": spd_ratio,
        },
        "tempo_consistency": {
            "mean_rep_duration_s": round(mean_dur, 2) if mean_dur is not None else None,
            "rep_duration_std_s": round(dur_std, 2) if dur_std is not None else None,
            "cadence_rpm": (
                round(full_metrics["cadence_rpm"], 2) if "cadence_rpm" in full_metrics else None
            ),
        },
        "repetition_completion": {
            "completed_repetitions": rep_cnt,
            "partial_repetitions": partial_cnt,
            "planned_repetitions": targets.target_repetitions if targets else None,
        },
        "phase_analysis": {
            "pause_count": pause_cnt,
            "smoothness_rms_jerk": (
                round(full_metrics["movement_smoothness_rms_jerk"], 1)
                if "movement_smoothness_rms_jerk" in full_metrics
                else None
            ),
            "summary": (
                f"Detected {rep_cnt} flexion/extension cycle(s) with {pause_cnt} mid-stroke pause(s)"
                + (
                    f" and extension/flexion speed ratio {spd_ratio:.2f}."
                    if spd_ratio is not None
                    else "."
                )
            ),
        },
        "data_quality": data_quality,
    }

    # A. Overall Plain-English Summary Assessment
    score_val = performance_score.overall_score
    if performance_score.status == "computed" and score_val is not None:
        score_phrase = (
            f"Your exercise-performance score was {score_val:.1f}/100 ({performance_score.category_label})."
        )
    else:
        score_phrase = (
            f"An exercise-performance score was not calculated ({performance_score.category_description})."
        )

    rom_phrase = (
        f"You completed {rep_cnt} repetition(s) with an average range of motion of {avg_rom:.1f}° "
        f"(maximum {max_rom:.1f}°)."
        if avg_rom is not None and max_rom is not None
        else f"Recorded {rep_cnt} repetition(s); range-of-motion metrics were unavailable."
    )
    if baseline.is_established:
        base_phrase = (
            f"Compared against your established personal baseline ({baseline.session_count} comparable "
            "prior sessions), "
            + (
                f"{len(needs_attention)} item(s) showed differences or need attention."
                if needs_attention
                else "measurements stayed closely aligned."
            )
        )
    else:
        base_phrase = (
            f"Your personal baseline is still building ({baseline.session_count} of "
            f"{baseline.min_sessions_required} comparable sessions recorded so far)."
        )

    overall_summary = {
        "overall_score": score_val,
        "score_status": performance_score.status,
        "category_code": performance_score.category_code,
        "category_label": performance_score.category_label,
        "category_description": performance_score.category_description,
        "session_date": session_info["started_at"],
        "affected_limb": session_info["affected_limb"],
        "exercise_type": session_info["exercise_type"],
        "data_source": session_info["data_source"],
        "is_simulated": session_info["data_source"] == "simulator",
        "duration_s": session_info["duration_s"],
        "total_repetitions": rep_cnt,
        "average_rom_deg": round(avg_rom, 2) if avg_rom is not None else None,
        "max_measured_rom_deg": round(max_rom, 2) if max_rom is not None else None,
        "plain_english_assessment": f"{score_phrase} {rom_phrase} {base_phrase}",
    }

    # F. AI-Generated Insights
    ai_insights = {
        "baseline_analysis": {
            "status": baseline_result.status,
            "baseline_version": baseline.baseline_version,
            "is_established": baseline.is_established,
            "included_session_count": baseline.session_count,
            "min_sessions_required": baseline.min_sessions_required,
            "comparable_candidates": baseline_result.comparable_candidates,
            "excluded_sessions": [e.to_dict() for e in baseline_result.excluded_sessions],
            "note": baseline_result.baseline_note,
        },
        "anomaly_detection": {
            "anomalies_count": len(anomalies),
            "events": anomalies,
            "explanation": (
                f"{len(anomalies)} pattern deviation(s) detected relative to your personal baseline."
                if anomalies
                else "No statistical movement anomalies detected relative to available history."
            ),
        },
        "movement_classification": classification,
        "experimental_prediction": {
            "available": len(predictions) > 0,
            "predictions": predictions,
            "validation_status": "experimental",
            "note": (
                "Experimental non-clinical trend forecasts based on prior session trajectory."
                if predictions
                else "Predictions appear once at least 3 processed sessions are available."
            ),
        },
    }

    # G. Recommended Next Steps (plan-grounded & safe)
    discussion_topics: list[str] = []
    for item in needs_attention[:4]:
        discussion_topics.append(
            f"Discuss '{item['title']}' ({item['statement']})"
        )
    if not discussion_topics:
        discussion_topics.append(
            "Share how your knee felt during and after this session with your physiotherapist."
        )
    if anomalies:
        discussion_topics.append(
            "Ask your physiotherapist to review the flagged session deviation(s) alongside your comfort level."
        )

    plan_guidance = (
        f"Continue following your physiotherapist-approved plan \"{plan['title']}\": {plan['instructions']}"
        if plan is not None
        else "Continue following only the exercises previously approved by your physiotherapist."
    )

    recommended_next_steps = {
        "plan_guidance": plan_guidance,
        "discussion_topics": discussion_topics,
        "safety_note": (
            "Do not add new exercises or increase targets on your own; consult your physiotherapist "
            "for any plan adjustments."
        ),
    }

    return {
        "report_version": REPORT_VERSION,
        "session": session_info,
        "plan": plan,
        "overall_summary": overall_summary,
        "performance_score": performance_score.to_dict(),
        "baseline_comparison": {
            "status": baseline_result.status,
            "baseline_version": baseline.baseline_version,
            "min_sessions_required": baseline.min_sessions_required,
            "included_session_count": baseline.session_count,
            "comparable_candidates": baseline_result.comparable_candidates,
            "excluded_sessions": [e.to_dict() for e in baseline_result.excluded_sessions],
            "baseline_note": baseline_result.baseline_note,
            "features": {k: v.to_dict() for k, v in baseline.features.items()},
            "rows": comparison_rows,
        },
        "movement_analysis": movement_analysis,
        "what_went_well": what_went_well,
        "areas_requiring_attention": needs_attention,
        "ai_insights": ai_insights,
        "recommended_next_steps": recommended_next_steps,
        "interpretation_rules_triggered": triggered_rules,
        "clinical_safety_disclaimer": CLINICAL_SAFETY_DISCLAIMER,
    }
