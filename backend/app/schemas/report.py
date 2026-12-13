"""Pydantic schemas for Personalised Knee Performance Report snapshots and reviews."""

import uuid
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field, model_validator

from app.schemas.common import ORMModel

ReportReviewStatus = Literal["unreviewed", "reviewed", "needs_follow_up"]
DataQualityStatus = Literal["good", "fair", "degraded", "insufficient"]


class PerformanceReportGenerateRequest(BaseModel):
    weights: dict[str, float] | None = None
    scoring_config_version: str | None = Field(default=None, max_length=64)

    @model_validator(mode="after")
    def _validate_weights(self) -> "PerformanceReportGenerateRequest":
        if self.weights is not None:
            if not self.weights or any(v < 0 for v in self.weights.values()):
                raise ValueError("Custom scoring weights must be non-negative and non-empty.")
            if sum(self.weights.values()) <= 0:
                raise ValueError("Custom scoring weights must sum to > 0.")
        return self


class PerformanceReportReviewUpdate(BaseModel):
    review_status: ReportReviewStatus
    clinician_notes: str | None = Field(default=None, max_length=3000)


class PerformanceReportRead(ORMModel):
    id: uuid.UUID
    session_id: uuid.UUID
    patient_id: uuid.UUID
    report_version: str
    scoring_config_version: str
    baseline_version: str
    target_config_version: str
    overall_score: float | None
    score_category: str
    data_quality_status: DataQualityStatus
    report_snapshot: dict[str, Any]
    clinician_notes: str | None
    review_status: ReportReviewStatus
    reviewed_by_physiotherapist_id: uuid.UUID | None
    reviewed_at: datetime | None
    generated_at: datetime
    created_at: datetime
    updated_at: datetime


class PerformanceReportListItem(ORMModel):
    id: uuid.UUID
    session_id: uuid.UUID
    patient_id: uuid.UUID
    report_version: str
    scoring_config_version: str
    baseline_version: str
    target_config_version: str
    overall_score: float | None
    score_category: str
    data_quality_status: DataQualityStatus
    review_status: ReportReviewStatus
    clinician_notes: str | None
    generated_at: datetime
