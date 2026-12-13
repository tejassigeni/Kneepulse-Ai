"""Read-only schemas for stored processed metrics, anomaly events, and predictions."""

import uuid
from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field

from app.schemas.common import (
    AnomalySeverity,
    LimbSide,
    ORMModel,
    ReviewStatus,
    ValidationStatus,
)
from app.schemas.plan import ExercisePlanRead
from app.schemas.session import SessionRead


class ProcessedMetricRead(ORMModel):
    id: uuid.UUID
    session_id: uuid.UUID
    metric_name: str
    metric_value: float
    unit: str
    measurement_window: str
    algorithm_version: str
    calculated_at: datetime
    metadata: dict[str, Any] | None = Field(default=None, validation_alias="metadata_json")


class AnomalyEventRead(ORMModel):
    id: uuid.UUID
    patient_id: uuid.UUID
    session_id: uuid.UUID
    anomaly_type: str
    severity: AnomalySeverity
    detection_score: float
    event_timestamp: datetime
    baseline_version: str
    model_version: str
    supporting_evidence: dict[str, Any]
    review_status: ReviewStatus
    created_at: datetime


class PredictionResultRead(ORMModel):
    id: uuid.UUID
    patient_id: uuid.UUID
    session_id: uuid.UUID | None
    predicted_metric: str
    prediction_horizon: str
    predicted_value: float
    unit: str
    confidence_interval_low: float | None
    confidence_interval_high: float | None
    model_version: str
    generated_at: datetime
    input_summary: dict[str, Any]
    validation_status: ValidationStatus


class SessionProcessRequest(BaseModel):
    limb_side: LimbSide | None = None
    lowpass_cutoff_hz: float | None = Field(default=None, gt=0.5, le=50.0)
    reference_knee_angle_deg: float | None = Field(default=None, ge=-10.0, le=150.0)


class SessionProcessResponse(BaseModel):
    session_id: uuid.UUID
    limb_side: LimbSide
    algorithm_version: str
    validation: dict[str, Any]
    thigh_calibration: dict[str, Any]
    shank_calibration: dict[str, Any]
    repetitions: list[dict[str, Any]]
    summary_metrics: dict[str, float]
    performance_score: dict[str, Any] | None = None
    metrics: list[ProcessedMetricRead]


class PatientBaselineResponse(BaseModel):
    patient_id: uuid.UUID
    baseline_version: str
    session_count: int
    is_established: bool
    min_sessions_required: int
    features: dict[str, Any]


class SessionAnomalyAnalysisResponse(BaseModel):
    session_id: uuid.UUID
    patient_id: uuid.UUID
    baseline_version: str
    baseline_established: bool
    anomalies_detected: int
    anomalies: list[AnomalyEventRead]


class AnomalyReviewUpdate(BaseModel):
    review_status: ReviewStatus


class SessionComparisonResponse(BaseModel):
    session_a_id: uuid.UUID
    session_b_id: uuid.UUID
    patient_id: uuid.UUID
    deltas: list[dict[str, Any]]
    summary: dict[str, Any]


class PredictionGenerationResponse(BaseModel):
    patient_id: uuid.UUID
    latest_session_id: uuid.UUID
    validation_status: ValidationStatus
    disclaimer: str
    predictions: list[PredictionResultRead]


class SessionSummaryResponse(BaseModel):
    session: SessionRead
    plan: ExercisePlanRead | None = None
    is_simulated: bool
    duration_s: float
    total_repetitions: int
    average_rom_deg: float | None
    max_measured_rom_deg: float | None
    movement_consistency_score: float | None
    performance_score: dict[str, Any] | None
    anomalies: list[AnomalyEventRead]
    previous_session_comparison: SessionComparisonResponse | None = None
    baseline_comparison: PatientBaselineResponse | None = None
