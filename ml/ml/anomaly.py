"""Personalised movement anomaly detection and session comparison (Part B)."""

from __future__ import annotations

from dataclasses import asdict, dataclass

import numpy as np
from sklearn.ensemble import IsolationForest
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler

from ml.baseline import PatientBaseline, PersonalisedBaselineEngine
from ml.features import CORE_MOVEMENT_FEATURES, SessionFeatureVector, normalize_utc

ANOMALY_MODEL_VERSION = "0.1.0"

ISOLATION_FEATURES: tuple[str, ...] = (
    "overall_rom_deg",
    "mean_rep_rom_deg",
    "rom_cv_pct",
    "mean_extension_speed_dps",
    "mean_flexion_speed_dps",
    "mean_rep_duration_s",
    "consistency_score",
    "pause_count",
    "partial_rep_count",
)


@dataclass
class DetectedAnomaly:
    anomaly_type: str
    severity: str  # "low" | "medium" | "high" | "critical"
    detection_score: float
    baseline_version: str
    model_version: str
    supporting_evidence: dict

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass
class SessionMetricDelta:
    metric_name: str
    session_a_value: float
    session_b_value: float
    delta: float
    pct_change: float | None

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass
class SessionComparison:
    session_a_id: str
    session_b_id: str
    patient_id: str
    deltas: list[SessionMetricDelta]
    summary: dict

    def to_dict(self) -> dict:
        return {
            "session_a_id": self.session_a_id,
            "session_b_id": self.session_b_id,
            "patient_id": self.patient_id,
            "deltas": [d.to_dict() for d in self.deltas],
            "summary": dict(self.summary),
        }


def compare_sessions(
    session_a: SessionFeatureVector,
    session_b: SessionFeatureVector,
) -> SessionComparison:
    """Compare movement metrics between two sessions belonging to the same patient."""
    if session_a.patient_id != session_b.patient_id:
        raise ValueError("Cannot compare sessions from different patients.")

    deltas: list[SessionMetricDelta] = []
    for metric in CORE_MOVEMENT_FEATURES:
        if metric not in session_a.metrics or metric not in session_b.metrics:
            continue
        va = float(session_a.metrics[metric])
        vb = float(session_b.metrics[metric])
        diff = round(vb - va, 4)
        pct = round((diff / abs(va)) * 100.0, 2) if abs(va) > 1e-6 else None
        deltas.append(
            SessionMetricDelta(
                metric_name=metric,
                session_a_value=round(va, 4),
                session_b_value=round(vb, 4),
                delta=diff,
                pct_change=pct,
            )
        )

    delta_map = {d.metric_name: d.delta for d in deltas}
    summary = {
        "overall_rom_delta_deg": delta_map.get("overall_rom_deg"),
        "consistency_delta": delta_map.get("consistency_score"),
        "mean_extension_speed_delta_dps": delta_map.get("mean_extension_speed_dps"),
        "pause_count_delta": delta_map.get("pause_count"),
        "metrics_compared": len(deltas),
    }
    return SessionComparison(
        session_a_id=session_a.session_id,
        session_b_id=session_b.session_id,
        patient_id=session_a.patient_id,
        deltas=deltas,
        summary=summary,
    )


def _severity_from_drop(drop: float, medium_t: float, high_t: float, crit_t: float) -> str:
    if drop >= crit_t:
        return "critical"
    if drop >= high_t:
        return "high"
    if drop >= medium_t:
        return "medium"
    return "low"


class MovementAnomalyDetector:
    """Detects deviations in a session relative to the patient's prior baseline."""

    def __init__(
        self,
        min_baseline_sessions: int = 3,
        isolation_min_sessions: int = 6,
        random_state: int = 42,
    ) -> None:
        self.min_baseline_sessions = min_baseline_sessions
        self.isolation_min_sessions = isolation_min_sessions
        self.random_state = random_state
        self.baseline_engine = PersonalisedBaselineEngine(min_sessions=min_baseline_sessions)

    def detect(
        self,
        target: SessionFeatureVector,
        prior_sessions: list[SessionFeatureVector],
    ) -> tuple[PatientBaseline, list[DetectedAnomaly]]:
        target_ts = normalize_utc(target.started_at)
        causal_prior = [
            s
            for s in prior_sessions
            if s.patient_id == target.patient_id
            and s.session_id != target.session_id
            and normalize_utc(s.started_at) <= target_ts
        ]

        baseline = self.baseline_engine.fit(target.patient_id, causal_prior)
        if not baseline.is_established:
            return baseline, []

        anomalies: list[DetectedAnomaly] = []
        bver = baseline.baseline_version

        # 1. Unusual ROM pattern / drop
        rom_base = baseline.features.get("overall_rom_deg")
        rep_rom_base = baseline.features.get("mean_rep_rom_deg")
        if rom_base and "overall_rom_deg" in target.metrics:
            cur_rom = target.metrics["overall_rom_deg"]
            drop = rom_base.median - cur_rom
            z_drop = drop / rom_base.mad_scale
            thresh = max(8.0, 2.5 * rom_base.mad_scale)
            if drop >= thresh:
                sev = _severity_from_drop(drop, 8.0, 15.0, 25.0)
                score = round(min(1.0, max(0.3, z_drop / 8.0)), 4)
                anomalies.append(
                    DetectedAnomaly(
                        anomaly_type="rom_drop",
                        severity=sev,
                        detection_score=score,
                        baseline_version=bver,
                        model_version=ANOMALY_MODEL_VERSION,
                        supporting_evidence={
                            "baseline_median_deg": rom_base.median,
                            "observed_deg": round(cur_rom, 3),
                            "drop_deg": round(drop, 3),
                            "z_score": round(-z_drop, 3),
                            "rep_rom_baseline_deg": rep_rom_base.median if rep_rom_base else None,
                            "rep_rom_observed_deg": target.metrics.get("mean_rep_rom_deg"),
                        },
                    )
                )

        # 2. Movement consistency degradation
        cons_base = baseline.features.get("consistency_score")
        cv_base = baseline.features.get("rom_cv_pct")
        cons_drop = (
            cons_base.median - target.metrics["consistency_score"]
            if cons_base and "consistency_score" in target.metrics
            else 0.0
        )
        cv_inc = (
            target.metrics["rom_cv_pct"] - cv_base.median
            if cv_base and "rom_cv_pct" in target.metrics
            else 0.0
        )
        cons_trig = cons_base is not None and cons_drop >= max(10.0, 2.5 * cons_base.mad_scale)
        cv_trig = cv_base is not None and cv_inc >= max(5.0, 2.5 * cv_base.mad_scale)
        if cons_trig or cv_trig:
            mag = max(
                cons_drop / (cons_base.mad_scale if cons_base else 3.0),
                cv_inc / (cv_base.mad_scale if cv_base else 1.5),
            )
            sev = "high" if cons_drop >= 20.0 or cv_inc >= 12.0 else "medium"
            anomalies.append(
                DetectedAnomaly(
                    anomaly_type="consistency_degradation",
                    severity=sev,
                    detection_score=round(min(1.0, max(0.3, mag / 8.0)), 4),
                    baseline_version=bver,
                    model_version=ANOMALY_MODEL_VERSION,
                    supporting_evidence={
                        "baseline_consistency": cons_base.median if cons_base else None,
                        "observed_consistency": target.metrics.get("consistency_score"),
                        "consistency_drop": round(cons_drop, 3),
                        "baseline_rom_cv_pct": cv_base.median if cv_base else None,
                        "observed_rom_cv_pct": target.metrics.get("rom_cv_pct"),
                    },
                )
            )

        # 3. Speed & repetition timing deviation
        speed_evidence: dict[str, dict] = {}
        max_z = 0.0
        for feat in ("mean_extension_speed_dps", "mean_flexion_speed_dps", "mean_rep_duration_s"):
            fb = baseline.features.get(feat)
            if fb is None or feat not in target.metrics:
                continue
            z = abs(target.metrics[feat] - fb.median) / fb.mad_scale
            if z >= 3.0:
                max_z = max(max_z, z)
                speed_evidence[feat] = {
                    "baseline_median": fb.median,
                    "observed": round(target.metrics[feat], 3),
                    "z_score": round((target.metrics[feat] - fb.median) / fb.mad_scale, 3),
                }
        if speed_evidence:
            anomalies.append(
                DetectedAnomaly(
                    anomaly_type="speed_timing_deviation",
                    severity="high" if max_z >= 5.0 else "medium",
                    detection_score=round(min(1.0, max(0.3, max_z / 8.0)), 4),
                    baseline_version=bver,
                    model_version=ANOMALY_MODEL_VERSION,
                    supporting_evidence=speed_evidence,
                )
            )

        # 4. Pauses & partial repetitions spike
        pause_obs = target.metrics.get("pause_count", 0.0)
        partial_obs = target.metrics.get("partial_rep_count", 0.0)
        pause_base = baseline.features.get("pause_count")
        partial_base = baseline.features.get("partial_rep_count")
        pause_med = pause_base.median if pause_base else 0.0
        partial_med = partial_base.median if partial_base else 0.0
        if (pause_obs >= max(1.0, pause_med + 1.0)) or (partial_obs >= max(1.0, partial_med + 1.0)):
            excess = max(pause_obs - pause_med, partial_obs - partial_med)
            anomalies.append(
                DetectedAnomaly(
                    anomaly_type="pause_interruption_spike",
                    severity="high" if excess >= 3.0 else "medium",
                    detection_score=round(min(1.0, 0.4 + 0.15 * excess), 4),
                    baseline_version=bver,
                    model_version=ANOMALY_MODEL_VERSION,
                    supporting_evidence={
                        "baseline_pause_median": pause_med,
                        "observed_pause_count": pause_obs,
                        "baseline_partial_median": partial_med,
                        "observed_partial_rep_count": partial_obs,
                    },
                )
            )

        # 5. Multivariate IsolationForest check when enough prior sessions exist
        if len(causal_prior) >= self.isolation_min_sessions:
            cols = [
                f
                for f in ISOLATION_FEATURES
                if f in target.metrics and all(f in s.metrics for s in causal_prior)
            ]
            if len(cols) >= 4:
                x_train = np.array([[s.metrics[c] for c in cols] for s in causal_prior], dtype=float)
                x_test = np.array([[target.metrics[c] for c in cols]], dtype=float)
                iso_pipe = Pipeline(
                    [
                        ("scaler", StandardScaler()),
                        (
                            "iso",
                            IsolationForest(
                                contamination=0.1,
                                n_estimators=100,
                                random_state=self.random_state,
                            ),
                        ),
                    ]
                )
                iso_pipe.fit(x_train)
                decision = float(iso_pipe.decision_function(x_test)[0])
                if decision < -0.02 and not anomalies:
                    anomalies.append(
                        DetectedAnomaly(
                            anomaly_type="multivariate_pattern_shift",
                            severity="medium" if decision < -0.10 else "low",
                            detection_score=round(min(1.0, max(0.3, 0.5 - decision * 2.0)), 4),
                            baseline_version=bver,
                            model_version=ANOMALY_MODEL_VERSION,
                            supporting_evidence={
                                "isolation_forest_decision_score": round(decision, 4),
                                "features_evaluated": cols,
                                "prior_sessions_count": len(causal_prior),
                            },
                        )
                    )

        return baseline, anomalies
