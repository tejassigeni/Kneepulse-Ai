"""Experimental next-session ROM & movement-performance prediction (Part D).

All outputs are explicitly marked ``validation_status = "experimental"`` and carry a
non-clinical disclaimer. Evaluation enforces strict chronological per-patient splitting so
future sessions never leak into training or imputation/scaling.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass

import numpy as np
import pandas as pd
from sklearn.impute import SimpleImputer
from sklearn.linear_model import Ridge
from sklearn.metrics import mean_absolute_error, r2_score, root_mean_squared_error
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler

from ml.features import InsufficientFeatureDataError, SessionFeatureVector, normalize_utc

PREDICTION_MODEL_VERSION = "exp-0.1.0"

EXPERIMENTAL_DISCLAIMER = (
    "Experimental statistical/ML forecast generated from limited historical movement metrics "
    "and self-reported symptoms. Not clinically validated and must not be used for medical decisions."
)

TEMPORAL_FEATURE_COLS: tuple[str, ...] = (
    "curr_rom",
    "curr_mean_rep_rom",
    "curr_consistency",
    "curr_ext_speed",
    "curr_rom_cv",
    "curr_pause_count",
    "rom_delta_prev",
    "rolling_3_rom_mean",
    "rolling_3_consistency_mean",
    "session_index",
    "pain_score",
    "stiffness_score",
    "swelling_reported",
)


@dataclass
class PredictionOutput:
    predicted_metric: str
    prediction_horizon: str
    predicted_value: float
    unit: str
    confidence_interval_low: float | None
    confidence_interval_high: float | None
    model_version: str
    input_summary: dict
    validation_status: str = "experimental"

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass
class TemporalEvalMetrics:
    target_metric: str
    model_mae: float
    model_rmse: float
    model_r2: float
    persistence_mae: float
    persistence_rmse: float
    n_train_pairs: int
    n_test_pairs: int
    validation_status: str = "experimental"

    def to_dict(self) -> dict:
        return asdict(self)


def _latest_row_features(
    ordered: list[SessionFeatureVector], idx: int
) -> dict[str, float]:
    cur = ordered[idx]
    prev = ordered[idx - 1] if idx > 0 else None
    win = ordered[max(0, idx - 2) : idx + 1]

    cur_rom = cur.metrics.get("overall_rom_deg", np.nan)
    prev_rom = prev.metrics.get("overall_rom_deg", cur_rom) if prev else cur_rom
    rom_vals = [s.metrics["overall_rom_deg"] for s in win if "overall_rom_deg" in s.metrics]
    cons_vals = [s.metrics["consistency_score"] for s in win if "consistency_score" in s.metrics]

    sym = cur.symptoms
    return {
        "curr_rom": float(cur_rom),
        "curr_mean_rep_rom": float(cur.metrics.get("mean_rep_rom_deg", cur_rom)),
        "curr_consistency": float(cur.metrics.get("consistency_score", np.nan)),
        "curr_ext_speed": float(cur.metrics.get("mean_extension_speed_dps", np.nan)),
        "curr_rom_cv": float(cur.metrics.get("rom_cv_pct", np.nan)),
        "curr_pause_count": float(cur.metrics.get("pause_count", 0.0)),
        "rom_delta_prev": float(cur_rom - prev_rom) if np.isfinite(cur_rom) else 0.0,
        "rolling_3_rom_mean": float(np.mean(rom_vals)) if rom_vals else np.nan,
        "rolling_3_consistency_mean": float(np.mean(cons_vals)) if cons_vals else np.nan,
        "session_index": float(idx + 1),
        "pain_score": float(sym.pain_score) if sym and sym.pain_score is not None else np.nan,
        "stiffness_score": (
            float(sym.stiffness_score) if sym and sym.stiffness_score is not None else np.nan
        ),
        "swelling_reported": (
            float(bool(sym.swelling_reported))
            if sym and sym.swelling_reported is not None
            else np.nan
        ),
    }


def build_temporal_dataset(
    patient_histories: dict[str, list[SessionFeatureVector]],
    target_metric: str = "overall_rom_deg",
) -> pd.DataFrame:
    """Build strictly causal (session t -> target at session t+1) rows per patient."""
    rows: list[dict] = []
    for pid, sessions in patient_histories.items():
        ordered = sorted(sessions, key=lambda s: (normalize_utc(s.started_at), s.session_id))
        for i in range(len(ordered) - 1):
            cur, nxt = ordered[i], ordered[i + 1]
            if target_metric not in nxt.metrics or target_metric not in cur.metrics:
                continue
            feat = _latest_row_features(ordered, i)
            feat["patient_id"] = str(pid)
            feat["session_t_id"] = cur.session_id
            feat["session_t_started_at"] = normalize_utc(cur.started_at)
            feat["session_next_started_at"] = normalize_utc(nxt.started_at)
            feat["pair_index"] = i
            feat["persistence_pred"] = float(cur.metrics[target_metric])
            feat["target_value"] = float(nxt.metrics[target_metric])
            rows.append(feat)
    return pd.DataFrame(rows)


class ExperimentalPerformancePredictor:
    """Experimental next-session movement forecaster with temporal leakage safeguards."""

    def __init__(self, model_version: str = PREDICTION_MODEL_VERSION, alpha: float = 5.0) -> None:
        self.model_version = model_version
        self.alpha = alpha
        self.pipeline: Pipeline | None = None
        self.target_metric: str = "overall_rom_deg"

    def _make_pipeline(self) -> Pipeline:
        return Pipeline(
            [
                ("imputer", SimpleImputer(strategy="median")),
                ("scaler", StandardScaler()),
                ("reg", Ridge(alpha=self.alpha)),
            ]
        )

    def evaluate_temporal(
        self,
        patient_histories: dict[str, list[SessionFeatureVector]],
        *,
        target_metric: str = "overall_rom_deg",
        train_fraction: float = 0.7,
    ) -> TemporalEvalMetrics:
        """Evaluate using a strictly chronological per-patient train/test split."""
        df = build_temporal_dataset(patient_histories, target_metric=target_metric)
        if df.empty or len(df) < 6:
            raise InsufficientFeatureDataError(
                "Insufficient temporal session pairs for evaluation (need >= 6)."
            )

        train_parts: list[pd.DataFrame] = []
        test_parts: list[pd.DataFrame] = []
        for _, grp in df.groupby("patient_id", sort=False):
            grp = grp.sort_values("session_t_started_at")
            split = max(1, int(np.floor(len(grp) * train_fraction)))
            if split >= len(grp):
                split = len(grp) - 1
            if split <= 0:
                continue
            train_parts.append(grp.iloc[:split])
            test_parts.append(grp.iloc[split:])

        train_df = pd.concat(train_parts, ignore_index=True)
        test_df = pd.concat(test_parts, ignore_index=True)
        if train_df.empty or test_df.empty:
            raise InsufficientFeatureDataError("Temporal split yielded empty train or test set.")

        # Verify causal monotonicity per patient across train/test boundary
        for pid in set(train_df["patient_id"]).intersection(set(test_df["patient_id"])):
            max_tr = train_df.loc[train_df["patient_id"] == pid, "session_next_started_at"].max()
            min_te = test_df.loc[test_df["patient_id"] == pid, "session_t_started_at"].min()
            assert min_te >= max_tr

        x_train = train_df[list(TEMPORAL_FEATURE_COLS)]
        y_train = train_df["target_value"].to_numpy(dtype=np.float64)
        x_test = test_df[list(TEMPORAL_FEATURE_COLS)]
        y_test = test_df["target_value"].to_numpy(dtype=np.float64)

        pipe = self._make_pipeline()
        pipe.fit(x_train, y_train)
        preds = pipe.predict(x_test)
        persist = test_df["persistence_pred"].to_numpy(dtype=np.float64)

        return TemporalEvalMetrics(
            target_metric=target_metric,
            model_mae=round(float(mean_absolute_error(y_test, preds)), 4),
            model_rmse=round(float(root_mean_squared_error(y_test, preds)), 4),
            model_r2=round(float(r2_score(y_test, preds)), 4),
            persistence_mae=round(float(mean_absolute_error(y_test, persist)), 4),
            persistence_rmse=round(float(root_mean_squared_error(y_test, persist)), 4),
            n_train_pairs=len(train_df),
            n_test_pairs=len(test_df),
        )

    def fit(
        self,
        patient_histories: dict[str, list[SessionFeatureVector]],
        *,
        target_metric: str = "overall_rom_deg",
    ) -> ExperimentalPerformancePredictor:
        df = build_temporal_dataset(patient_histories, target_metric=target_metric)
        if df.empty:
            raise InsufficientFeatureDataError("No temporal pairs available to fit predictor.")
        self.target_metric = target_metric
        self.pipeline = self._make_pipeline()
        self.pipeline.fit(df[list(TEMPORAL_FEATURE_COLS)], df["target_value"].to_numpy(float))
        return self

    def predict_next_for_patient(
        self,
        history: list[SessionFeatureVector],
        *,
        min_sessions: int = 3,
    ) -> list[PredictionOutput]:
        """Generate experimental next-session forecasts from a single patient's causal history."""
        ordered = sorted(history, key=lambda s: (normalize_utc(s.started_at), s.session_id))
        if len(ordered) < min_sessions:
            raise InsufficientFeatureDataError(
                f"At least {min_sessions} processed sessions are required for experimental prediction."
            )

        latest = ordered[-1]
        sym = latest.symptoms
        symptoms_used = sym is not None and (
            sym.pain_score is not None
            or sym.stiffness_score is not None
            or sym.swelling_reported is not None
        )

        # Symptom modifier: elevated pain/stiffness/swelling modestly tempers expected ROM/consistency
        pain_penalty = max(0.0, (sym.pain_score - 5.0) * 0.8) if sym and sym.pain_score else 0.0
        stiff_penalty = (
            max(0.0, (sym.stiffness_score - 5.0) * 0.5) if sym and sym.stiffness_score else 0.0
        )
        swell_penalty = 1.5 if sym and sym.swelling_reported else 0.0
        rom_adj = -(pain_penalty + stiff_penalty + swell_penalty)
        cons_adj = -0.75 * (pain_penalty + swell_penalty)

        specs = [
            (
                "overall_rom_deg",
                "next_session_overall_rom_deg",
                "deg",
                0.0,
                150.0,
                3.0,
                rom_adj,
            ),
            (
                "consistency_score",
                "next_session_consistency_score",
                "score_0_100",
                0.0,
                100.0,
                4.0,
                cons_adj,
            ),
        ]

        outputs: list[PredictionOutput] = []
        for src_metric, pred_name, unit, lo_bound, hi_bound, min_half_ci, adj in specs:
            vals = [s.metrics[src_metric] for s in ordered if src_metric in s.metrics]
            if len(vals) < min_sessions:
                continue

            arr = np.asarray(vals, dtype=np.float64)
            n = arr.size
            x = np.arange(n, dtype=np.float64).reshape(-1, 1)
            # Exponential recency weights emphasise recent rehabilitation sessions
            weights = np.exp(0.3 * (np.arange(n, dtype=np.float64) - (n - 1)))

            reg = Ridge(alpha=3.0)
            reg.fit(x, arr, sample_weight=weights)
            # Damped 1-step trend extrapolation + symptom adjustment
            raw_next = float(reg.predict(np.array([[float(n)]]))[0])
            damped_next = 0.7 * raw_next + 0.3 * float(arr[-1]) + adj
            pred_val = float(np.clip(damped_next, lo_bound, hi_bound))

            # Empirical 1-step-ahead causal residual std for 90% CI
            residuals: list[float] = []
            for k in range(2, n):
                sub_reg = Ridge(alpha=3.0)
                sub_reg.fit(x[:k], arr[:k])
                sub_pred = 0.7 * float(sub_reg.predict(np.array([[float(k)]]))[0]) + 0.3 * float(
                    arr[k - 1]
                )
                residuals.append(float(arr[k] - sub_pred))
            res_std = float(np.std(residuals)) if residuals else 0.0
            half_ci = max(min_half_ci, 1.645 * res_std)
            ci_low = float(np.clip(pred_val - half_ci, lo_bound, hi_bound))
            ci_high = float(np.clip(pred_val + half_ci, lo_bound, hi_bound))

            outputs.append(
                PredictionOutput(
                    predicted_metric=pred_name,
                    prediction_horizon="next_session",
                    predicted_value=round(pred_val, 3),
                    unit=unit,
                    confidence_interval_low=round(ci_low, 3),
                    confidence_interval_high=round(ci_high, 3),
                    model_version=self.model_version,
                    input_summary={
                        "sessions_used": n,
                        "latest_session_id": latest.session_id,
                        "latest_observed_value": round(float(arr[-1]), 3),
                        "symptoms_included": symptoms_used,
                        "symptom_adjustment": round(adj, 3),
                        "experimental_disclaimer": EXPERIMENTAL_DISCLAIMER,
                    },
                    validation_status="experimental",
                )
            )

        return outputs
