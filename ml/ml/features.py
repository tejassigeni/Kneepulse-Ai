"""Structured feature extraction from processed session metrics and optional symptom reports."""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import asdict, dataclass
from datetime import UTC, datetime

CORE_MOVEMENT_FEATURES: tuple[str, ...] = (
    "overall_rom_deg",
    "mean_rep_rom_deg",
    "max_flexion_deg",
    "min_extension_deg",
    "rom_cv_pct",
    "mean_extension_speed_dps",
    "mean_flexion_speed_dps",
    "mean_rep_duration_s",
    "rep_duration_std_s",
    "consistency_score",
    "pause_count",
    "partial_rep_count",
    "movement_smoothness_rms_jerk",
)

REQUIRED_FEATURES: tuple[str, ...] = ("overall_rom_deg", "consistency_score")


class InsufficientFeatureDataError(ValueError):
    """Raised when required processed movement metrics or history are missing."""


@dataclass(frozen=True)
class SymptomFeatures:
    pain_score: float | None = None
    stiffness_score: float | None = None
    swelling_reported: bool | None = None

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass
class SessionFeatureVector:
    """Self-contained session feature vector decoupled from database ORM models."""

    session_id: str
    patient_id: str
    started_at: datetime
    metrics: dict[str, float]
    symptoms: SymptomFeatures | None = None
    label: str | None = None
    exercise_type: str = "seated_knee_flexion_extension"
    affected_limb: str = "right"
    session_status: str = "completed"
    data_quality_dropped_pct: float | None = None
    repetition_count: int | None = None

    def to_dict(self) -> dict:
        return {
            "session_id": self.session_id,
            "patient_id": self.patient_id,
            "started_at": self.started_at.isoformat(),
            "metrics": dict(self.metrics),
            "symptoms": self.symptoms.to_dict() if self.symptoms else None,
            "label": self.label,
            "exercise_type": self.exercise_type,
            "affected_limb": self.affected_limb,
            "session_status": self.session_status,
            "data_quality_dropped_pct": self.data_quality_dropped_pct,
            "repetition_count": self.repetition_count,
        }


def _attr(obj: object, key: str, default: object = None) -> object:
    if isinstance(obj, Mapping):
        return obj.get(key, default)
    return getattr(obj, key, default)


def normalize_utc(dt: datetime) -> datetime:
    return dt.replace(tzinfo=UTC) if dt.tzinfo is None else dt.astimezone(UTC)


def extract_session_features(
    *,
    session_id: str,
    patient_id: str,
    started_at: datetime,
    metric_rows: Iterable[object],
    symptom_rows: Iterable[object] | None = None,
    label: str | None = None,
    exercise_type: str = "seated_knee_flexion_extension",
    affected_limb: str = "right",
    session_status: str = "completed",
) -> SessionFeatureVector:
    """Convert stored full-session metrics and optional symptom reports into a feature vector."""
    metrics: dict[str, float] = {}
    for row in metric_rows:
        if str(_attr(row, "measurement_window", "")) != "full_session":
            continue
        name = str(_attr(row, "metric_name", ""))
        val = _attr(row, "metric_value")
        if name and val is not None:
            metrics[name] = float(val)

    missing = [req for req in REQUIRED_FEATURES if req not in metrics]
    if missing:
        raise InsufficientFeatureDataError(
            f"Session '{session_id}' is missing required processed metrics: {', '.join(missing)}."
        )

    symptom_feat: SymptomFeatures | None = None
    if symptom_rows is not None:
        reports = list(symptom_rows)
        if reports:
            latest = max(
                reports,
                key=lambda r: normalize_utc(_attr(r, "submitted_at")),  # type: ignore[arg-type]
            )
            symptom_feat = SymptomFeatures(
                pain_score=float(_attr(latest, "pain_score")),  # type: ignore[arg-type]
                stiffness_score=float(_attr(latest, "stiffness_score")),  # type: ignore[arg-type]
                swelling_reported=bool(_attr(latest, "swelling_reported")),
            )

    return SessionFeatureVector(
        session_id=str(session_id),
        patient_id=str(patient_id),
        started_at=normalize_utc(started_at),
        metrics=metrics,
        symptoms=symptom_feat,
        label=label,
        exercise_type=exercise_type,
        affected_limb=affected_limb,
        session_status=session_status,
        data_quality_dropped_pct=metrics.get("data_quality_dropped_pct"),
        repetition_count=(
            round(metrics["repetition_count"]) if "repetition_count" in metrics else None
        ),
    )
