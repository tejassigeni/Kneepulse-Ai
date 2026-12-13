"""Personalised per-patient movement baseline engine (Part A)."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from datetime import UTC, datetime

import numpy as np

from ml.features import CORE_MOVEMENT_FEATURES, SessionFeatureVector, normalize_utc

MODEL_BASELINE_TAG = "0.1.0"

# Scale floors prevent infinite z-scores when synthetic/stable baselines have ~0 variance.
FEATURE_MIN_SCALE: dict[str, float] = {
    "overall_rom_deg": 2.0,
    "mean_rep_rom_deg": 2.0,
    "max_flexion_deg": 2.0,
    "min_extension_deg": 2.0,
    "consistency_score": 3.0,
    "rom_cv_pct": 1.5,
    "mean_extension_speed_dps": 5.0,
    "mean_flexion_speed_dps": 5.0,
    "mean_rep_duration_s": 0.25,
    "rep_duration_std_s": 0.15,
    "pause_count": 0.5,
    "partial_rep_count": 0.5,
    "movement_smoothness_rms_jerk": 40.0,
}


@dataclass
class FeatureBaseline:
    mean: float
    std: float
    median: float
    mad_scale: float
    min_val: float
    max_val: float
    count: int

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict) -> FeatureBaseline:
        return cls(**data)


@dataclass
class PatientBaseline:
    patient_id: str
    baseline_version: str
    session_count: int
    session_ids: list[str]
    updated_at: datetime
    features: dict[str, FeatureBaseline]
    is_established: bool
    min_sessions_required: int

    def to_dict(self) -> dict:
        return {
            "patient_id": self.patient_id,
            "baseline_version": self.baseline_version,
            "session_count": self.session_count,
            "session_ids": list(self.session_ids),
            "updated_at": self.updated_at.isoformat(),
            "is_established": self.is_established,
            "min_sessions_required": self.min_sessions_required,
            "features": {k: v.to_dict() for k, v in self.features.items()},
        }

    @classmethod
    def from_dict(cls, data: dict) -> PatientBaseline:
        return cls(
            patient_id=data["patient_id"],
            baseline_version=data["baseline_version"],
            session_count=int(data["session_count"]),
            session_ids=list(data["session_ids"]),
            updated_at=normalize_utc(datetime.fromisoformat(data["updated_at"])),
            is_established=bool(data["is_established"]),
            min_sessions_required=int(data["min_sessions_required"]),
            features={
                k: FeatureBaseline.from_dict(v) for k, v in data["features"].items()
            },
        )


@dataclass(frozen=True)
class ExcludedBaselineSession:
    """Record explaining why a session was excluded from baseline calculation."""

    session_id: str
    started_at: str
    reason: str

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass
class ComparableBaselineResult:
    """Comparable-session baseline output with inclusion/exclusion audit trail."""

    baseline: PatientBaseline
    exercise_type: str
    affected_limb: str
    status: str  # "established" | "building" | "insufficient_data"
    comparable_candidates: int
    included_session_ids: list[str]
    excluded_sessions: list[ExcludedBaselineSession]
    baseline_note: str

    def to_dict(self) -> dict:
        return {
            "baseline": self.baseline.to_dict(),
            "exercise_type": self.exercise_type,
            "affected_limb": self.affected_limb,
            "status": self.status,
            "comparable_candidates": self.comparable_candidates,
            "included_session_ids": list(self.included_session_ids),
            "excluded_sessions": [e.to_dict() for e in self.excluded_sessions],
            "baseline_note": self.baseline_note,
        }


class PersonalisedBaselineEngine:
    """Learns and incrementally updates individual patient movement baselines."""

    def __init__(self, min_sessions: int = 3, max_window_sessions: int | None = 20) -> None:
        if min_sessions < 1:
            raise ValueError("min_sessions must be >= 1")
        if max_window_sessions is not None and max_window_sessions < min_sessions:
            raise ValueError("max_window_sessions must be >= min_sessions")
        self.min_sessions = min_sessions
        self.max_window_sessions = max_window_sessions

    def fit(
        self,
        patient_id: str,
        sessions: list[SessionFeatureVector],
    ) -> PatientBaseline:
        own = [s for s in sessions if s.patient_id == str(patient_id)]
        own.sort(key=lambda s: (normalize_utc(s.started_at), s.session_id))
        if self.max_window_sessions is not None and len(own) > self.max_window_sessions:
            own = own[-self.max_window_sessions :]

        features: dict[str, FeatureBaseline] = {}
        if own:
            for feat in CORE_MOVEMENT_FEATURES:
                vals = [s.metrics[feat] for s in own if feat in s.metrics]
                if not vals:
                    continue
                arr = np.asarray(vals, dtype=np.float64)
                med = float(np.median(arr))
                mad = float(np.median(np.abs(arr - med))) * 1.4826
                floor = FEATURE_MIN_SCALE.get(feat, 1.0)
                features[feat] = FeatureBaseline(
                    mean=round(float(np.mean(arr)), 4),
                    std=round(float(np.std(arr)), 4),
                    median=round(med, 4),
                    mad_scale=round(max(mad, floor), 4),
                    min_val=round(float(np.min(arr)), 4),
                    max_val=round(float(np.max(arr)), 4),
                    count=int(arr.size),
                )

        updated_at = normalize_utc(own[-1].started_at) if own else datetime.now(UTC)
        return PatientBaseline(
            patient_id=str(patient_id),
            baseline_version=f"b-{MODEL_BASELINE_TAG}-n{len(own)}",
            session_count=len(own),
            session_ids=[s.session_id for s in own],
            updated_at=updated_at,
            features=features,
            is_established=len(own) >= self.min_sessions,
            min_sessions_required=self.min_sessions,
        )

    def fit_comparable(
        self,
        patient_id: str,
        sessions: list[SessionFeatureVector],
        *,
        exercise_type: str = "seated_knee_flexion_extension",
        affected_limb: str = "right",
        exclude_session_id: str | None = None,
        as_of: datetime | None = None,
        max_dropped_pct: float = 15.0,
        min_reps: int = 2,
        outlier_z_threshold: float = 3.5,
    ) -> ComparableBaselineResult:
        """Fit a like-for-like personal baseline excluding incomplete, low-quality, and outlier runs."""
        own = [s for s in sessions if s.patient_id == str(patient_id)]
        own.sort(key=lambda s: (normalize_utc(s.started_at), s.session_id))

        candidates: list[SessionFeatureVector] = []
        excluded: list[ExcludedBaselineSession] = []

        for ses in own:
            if exclude_session_id is not None and ses.session_id == str(exclude_session_id):
                continue
            if as_of is not None and normalize_utc(ses.started_at) > normalize_utc(as_of):
                continue
            if ses.exercise_type != exercise_type or ses.affected_limb != affected_limb:
                excluded.append(
                    ExcludedBaselineSession(
                        session_id=ses.session_id,
                        started_at=normalize_utc(ses.started_at).isoformat(),
                        reason=f"non_comparable ({ses.exercise_type}, {ses.affected_limb})",
                    )
                )
                continue
            if ses.session_status != "completed":
                excluded.append(
                    ExcludedBaselineSession(
                        session_id=ses.session_id,
                        started_at=normalize_utc(ses.started_at).isoformat(),
                        reason=f"incomplete_status ({ses.session_status})",
                    )
                )
                continue
            if ses.repetition_count is not None and ses.repetition_count < min_reps:
                excluded.append(
                    ExcludedBaselineSession(
                        session_id=ses.session_id,
                        started_at=normalize_utc(ses.started_at).isoformat(),
                        reason=f"insufficient_repetitions ({ses.repetition_count} < {min_reps})",
                    )
                )
                continue
            if (
                ses.data_quality_dropped_pct is not None
                and ses.data_quality_dropped_pct > max_dropped_pct
            ):
                excluded.append(
                    ExcludedBaselineSession(
                        session_id=ses.session_id,
                        started_at=normalize_utc(ses.started_at).isoformat(),
                        reason=(
                            f"poor_data_quality (dropped {ses.data_quality_dropped_pct:.1f}% "
                            f"> {max_dropped_pct:.1f}%)"
                        ),
                    )
                )
                continue
            candidates.append(ses)

        comparable_count = len(candidates) + sum(
            1 for e in excluded if not e.reason.startswith("non_comparable")
        )

        # Protect established baselines against single-session distortion when >= 4 clean candidates exist.
        kept = list(candidates)
        if len(candidates) >= max(4, self.min_sessions + 1):
            for feat in ("overall_rom_deg", "consistency_score"):
                vals = np.asarray(
                    [s.metrics[feat] for s in kept if feat in s.metrics], dtype=np.float64
                )
                if vals.size < 4:
                    continue
                med = float(np.median(vals))
                mad = max(
                    float(np.median(np.abs(vals - med))) * 1.4826,
                    FEATURE_MIN_SCALE.get(feat, 1.0),
                )
                filtered: list[SessionFeatureVector] = []
                for ses in kept:
                    v = ses.metrics.get(feat)
                    if (
                        v is not None
                        and abs(v - med) / mad > outlier_z_threshold
                        and len(kept) - 1 >= self.min_sessions
                    ):
                        excluded.append(
                            ExcludedBaselineSession(
                                session_id=ses.session_id,
                                started_at=normalize_utc(ses.started_at).isoformat(),
                                reason=f"extreme_outlier_{feat} (z={abs(v - med) / mad:.2f})",
                            )
                        )
                    else:
                        filtered.append(ses)
                if len(filtered) >= self.min_sessions:
                    kept = filtered

        baseline = self.fit(patient_id, kept)
        baseline.baseline_version = f"b-{MODEL_BASELINE_TAG}-n{len(kept)}-{exercise_type}-{affected_limb}"

        if len(kept) >= self.min_sessions:
            status = "established"
        elif len(kept) > 0:
            status = "building"
        else:
            status = "insufficient_data"

        return ComparableBaselineResult(
            baseline=baseline,
            exercise_type=exercise_type,
            affected_limb=affected_limb,
            status=status,
            comparable_candidates=comparable_count,
            included_session_ids=[s.session_id for s in kept],
            excluded_sessions=excluded,
            baseline_note=(
                "Personalised baseline summarises your own comparable historical sessions and is "
                "never automatically treated as a clinical or healthy target."
            ),
        )

    def update(
        self,
        history: list[SessionFeatureVector],
        new_session: SessionFeatureVector,
    ) -> PatientBaseline:
        """Incrementally update a patient's baseline with a newly completed session."""
        dedup = {s.session_id: s for s in history if s.patient_id == new_session.patient_id}
        dedup[new_session.session_id] = new_session
        return self.fit(new_session.patient_id, list(dedup.values()))
