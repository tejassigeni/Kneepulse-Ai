"""Normal vs. modified movement execution classification (Part C).

Uses scikit-learn Pipelines inside StratifiedGroupKFold (grouped by patient_id) so
imputation, scaling, and classification never leak across subjects or folds.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Literal

import joblib
import numpy as np
import pandas as pd
from sklearn.ensemble import RandomForestClassifier
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (
    accuracy_score,
    confusion_matrix,
    f1_score,
    precision_score,
    recall_score,
    roc_auc_score,
)
from sklearn.model_selection import StratifiedGroupKFold
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler

from ml.features import CORE_MOVEMENT_FEATURES, SessionFeatureVector

CLASSIFIER_VERSION = "0.1.0"


@dataclass
class ClassificationEvaluation:
    task: str
    model_type: str
    accuracy: float
    precision_macro: float
    recall_macro: float
    f1_macro: float
    roc_auc: float | None
    labels: list[str]
    confusion_matrix: list[list[int]]
    feature_importances: dict[str, float]
    n_samples: int
    n_patients: int
    validation_status: str = "experimental_synthetic_only"

    def to_dict(self) -> dict:
        return asdict(self)


def _map_label(raw_label: str, task: Literal["binary", "multiclass"]) -> str:
    if task == "binary":
        return "normal" if raw_label == "normal" else "modified"
    return raw_label


class MovementClassifier:
    """Classifies normal vs. modified rehabilitation exercise execution."""

    def __init__(
        self,
        task: Literal["binary", "multiclass"] = "binary",
        model_type: Literal["random_forest", "logistic_regression"] = "random_forest",
        feature_names: tuple[str, ...] = CORE_MOVEMENT_FEATURES,
        random_state: int = 42,
    ) -> None:
        self.task = task
        self.model_type = model_type
        self.feature_names = tuple(feature_names)
        self.random_state = random_state
        self.pipeline: Pipeline = self._build_pipeline()
        self.classes_: list[str] = []

    def _build_pipeline(self) -> Pipeline:
        if self.model_type == "random_forest":
            clf = RandomForestClassifier(
                n_estimators=120,
                max_depth=8,
                min_samples_leaf=2,
                class_weight="balanced",
                random_state=self.random_state,
            )
        elif self.model_type == "logistic_regression":
            clf = LogisticRegression(
                max_iter=1000,
                class_weight="balanced",
                random_state=self.random_state,
            )
        else:
            raise ValueError(f"Unsupported model_type '{self.model_type}'.")
        return Pipeline(
            [
                ("imputer", SimpleImputer(strategy="median")),
                ("scaler", StandardScaler()),
                ("clf", clf),
            ]
        )

    def _to_frame(self, sessions: list[SessionFeatureVector]) -> pd.DataFrame:
        rows = [{f: s.metrics.get(f, np.nan) for f in self.feature_names} for s in sessions]
        return pd.DataFrame(rows, columns=list(self.feature_names))

    def _extract_xy_groups(
        self, sessions: list[SessionFeatureVector]
    ) -> tuple[pd.DataFrame, np.ndarray, np.ndarray]:
        labeled = [s for s in sessions if s.label is not None]
        if len(labeled) < 4:
            raise ValueError("At least 4 labeled sessions are required for classification.")
        x_df = self._to_frame(labeled)
        y = np.array([_map_label(str(s.label), self.task) for s in labeled])
        groups = np.array([s.patient_id for s in labeled])
        return x_df, y, groups

    def fit(self, sessions: list[SessionFeatureVector]) -> MovementClassifier:
        x_df, y, _ = self._extract_xy_groups(sessions)
        self.pipeline = self._build_pipeline()
        self.pipeline.fit(x_df, y)
        self.classes_ = [str(c) for c in self.pipeline.named_steps["clf"].classes_]
        return self

    def predict(self, session: SessionFeatureVector) -> str:
        x_df = self._to_frame([session])
        return str(self.pipeline.predict(x_df)[0])

    def predict_proba(self, session: SessionFeatureVector) -> dict[str, float]:
        x_df = self._to_frame([session])
        probs = self.pipeline.predict_proba(x_df)[0]
        return {cls: round(float(p), 4) for cls, p in zip(self.classes_, probs, strict=True)}

    def evaluate_grouped_cv(
        self,
        sessions: list[SessionFeatureVector],
        *,
        n_splits: int = 5,
    ) -> ClassificationEvaluation:
        """Evaluate with StratifiedGroupKFold grouped by patient_id (prevents subject leakage)."""
        x_df, y, groups = self._extract_xy_groups(sessions)
        unique_groups = np.unique(groups)
        k = min(n_splits, len(unique_groups))
        if k < 2:
            raise ValueError("At least 2 distinct patients are required for grouped CV.")

        labels = sorted(set(y.tolist()))
        sgkf = StratifiedGroupKFold(n_splits=k)

        oof_pred = np.empty_like(y, dtype=object)
        oof_prob = np.zeros((len(y), len(labels)), dtype=np.float64)

        for train_idx, test_idx in sgkf.split(x_df, y, groups):
            # Assert zero subject overlap between train and test folds
            assert set(groups[train_idx]).isdisjoint(set(groups[test_idx]))
            fold_pipe = self._build_pipeline()
            fold_pipe.fit(x_df.iloc[train_idx], y[train_idx])
            oof_pred[test_idx] = fold_pipe.predict(x_df.iloc[test_idx])

            fold_classes = [str(c) for c in fold_pipe.named_steps["clf"].classes_]
            probs = fold_pipe.predict_proba(x_df.iloc[test_idx])
            for c_idx, cls_name in enumerate(fold_classes):
                oof_prob[test_idx, labels.index(cls_name)] = probs[:, c_idx]

        roc_auc: float | None = None
        if self.task == "binary" and len(labels) == 2:
            pos_label = "modified" if "modified" in labels else labels[1]
            y_bin = (y == pos_label).astype(int)
            roc_auc = round(float(roc_auc_score(y_bin, oof_prob[:, labels.index(pos_label)])), 4)

        # Fit final model on all sessions for feature importances inspection
        self.fit(sessions)
        clf = self.pipeline.named_steps["clf"]
        if hasattr(clf, "feature_importances_"):
            raw_imp = clf.feature_importances_
        elif hasattr(clf, "coef_"):
            raw_imp = np.mean(np.abs(clf.coef_), axis=0)
        else:
            raw_imp = np.zeros(len(self.feature_names))
        total_imp = float(np.sum(raw_imp)) or 1.0
        importances = {
            name: round(float(val / total_imp), 4)
            for name, val in sorted(
                zip(self.feature_names, raw_imp, strict=True),
                key=lambda item: item[1],
                reverse=True,
            )
        }

        cm = confusion_matrix(y, oof_pred, labels=labels)
        return ClassificationEvaluation(
            task=self.task,
            model_type=self.model_type,
            accuracy=round(float(accuracy_score(y, oof_pred)), 4),
            precision_macro=round(float(precision_score(y, oof_pred, average="macro", zero_division=0)), 4),
            recall_macro=round(float(recall_score(y, oof_pred, average="macro", zero_division=0)), 4),
            f1_macro=round(float(f1_score(y, oof_pred, average="macro", zero_division=0)), 4),
            roc_auc=roc_auc,
            labels=labels,
            confusion_matrix=cm.tolist(),
            feature_importances=importances,
            n_samples=len(y),
            n_patients=len(unique_groups),
        )

    def save(self, path: str | Path) -> Path:
        out = Path(path)
        out.parent.mkdir(parents=True, exist_ok=True)
        joblib.dump(
            {
                "version": CLASSIFIER_VERSION,
                "task": self.task,
                "model_type": self.model_type,
                "feature_names": self.feature_names,
                "classes": self.classes_,
                "pipeline": self.pipeline,
            },
            out,
        )
        return out

    @classmethod
    def load(cls, path: str | Path) -> MovementClassifier:
        payload = joblib.load(path)
        inst = cls(
            task=payload["task"],
            model_type=payload["model_type"],
            feature_names=tuple(payload["feature_names"]),
        )
        inst.pipeline = payload["pipeline"]
        inst.classes_ = list(payload["classes"])
        return inst
