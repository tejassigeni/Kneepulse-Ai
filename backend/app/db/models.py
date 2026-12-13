"""SQLAlchemy 2.x ORM models for KneePulse AI."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime

from sqlalchemy import (
    JSON,
    BigInteger,
    Boolean,
    CheckConstraint,
    DateTime,
    Double,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    Uuid,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.session import Base

# Use native JSONB on PostgreSQL and JSON on SQLite for fallback unit tests.
JSONB_TYPE = JSON().with_variant(JSONB(), "postgresql")


def utc_now() -> datetime:
    return datetime.now(UTC)


class Patient(Base):
    __tablename__ = "patients"

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    patient_code: Mapped[str] = mapped_column(String(64), unique=True, index=True, nullable=False)
    display_name: Mapped[str] = mapped_column(String(120), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False
    )

    assignments: Mapped[list[PatientPhysiotherapistAssignment]] = relationship(
        back_populates="patient", cascade="all, delete-orphan"
    )
    sessions: Mapped[list[RehabilitationSession]] = relationship(back_populates="patient")
    anomaly_events: Mapped[list[AnomalyEvent]] = relationship(
        back_populates="patient",
        foreign_keys="[AnomalyEvent.patient_id]",
    )
    prediction_results: Mapped[list[PredictionResult]] = relationship(
        back_populates="patient",
        foreign_keys="[PredictionResult.patient_id]",
    )
    exercise_plans: Mapped[list[ExercisePlan]] = relationship(
        back_populates="patient", cascade="all, delete-orphan"
    )
    performance_reports: Mapped[list[PerformanceReport]] = relationship(
        back_populates="patient",
        foreign_keys="[PerformanceReport.patient_id]",
    )
    user_account: Mapped[UserAccount | None] = relationship(
        back_populates="patient", cascade="all, delete-orphan", uselist=False
    )


class Physiotherapist(Base):
    __tablename__ = "physiotherapists"

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    display_name: Mapped[str] = mapped_column(String(120), nullable=False)
    reference_code: Mapped[str | None] = mapped_column(
        String(64), unique=True, index=True, nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False
    )

    assignments: Mapped[list[PatientPhysiotherapistAssignment]] = relationship(
        back_populates="physiotherapist", cascade="all, delete-orphan"
    )
    exercise_plans: Mapped[list[ExercisePlan]] = relationship(back_populates="physiotherapist")
    user_account: Mapped[UserAccount | None] = relationship(
        back_populates="physiotherapist", cascade="all, delete-orphan", uselist=False
    )


class PatientPhysiotherapistAssignment(Base):
    __tablename__ = "patient_physiotherapist_assignments"
    __table_args__ = (
        UniqueConstraint("patient_id", "physiotherapist_id", name="uq_assignment_patient_physio"),
        CheckConstraint(
            "status IN ('active', 'inactive', 'completed')", name="assignment_status_valid"
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    patient_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("patients.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    physiotherapist_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("physiotherapists.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    assigned_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )
    status: Mapped[str] = mapped_column(String(32), default="active", index=True, nullable=False)

    patient: Mapped[Patient] = relationship(back_populates="assignments")
    physiotherapist: Mapped[Physiotherapist] = relationship(back_populates="assignments")


class SensorDevice(Base):
    __tablename__ = "sensor_devices"
    __table_args__ = (
        CheckConstraint(
            "status IN ('active', 'inactive', 'maintenance', 'retired')",
            name="device_status_valid",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    device_code: Mapped[str] = mapped_column(String(64), unique=True, index=True, nullable=False)
    device_type: Mapped[str] = mapped_column(String(64), nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="active", index=True, nullable=False)
    firmware_version: Mapped[str | None] = mapped_column(String(64), nullable=True)
    configuration_metadata: Mapped[dict] = mapped_column(JSONB_TYPE, default=dict, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )

    sessions: Mapped[list[RehabilitationSession]] = relationship(back_populates="device")
    raw_samples: Mapped[list[RawSensorSample]] = relationship(back_populates="device")


class RehabilitationSession(Base):
    __tablename__ = "rehabilitation_sessions"
    __table_args__ = (
        CheckConstraint("affected_limb IN ('left', 'right')", name="session_limb_valid"),
        CheckConstraint(
            "data_source IN ('simulator', 'recorded_dataset', 'esp32')",
            name="session_data_source_valid",
        ),
        CheckConstraint(
            "status IN ('active', 'completed', 'cancelled')", name="session_status_valid"
        ),
        CheckConstraint("ended_at IS NULL OR ended_at >= started_at", name="session_time_order"),
        UniqueConstraint("id", "patient_id", name="uq_rehab_session_id_patient"),
        Index("ix_rehab_sessions_patient_started", "patient_id", "started_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    patient_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("patients.id", ondelete="RESTRICT"),
        index=True,
        nullable=False,
    )
    device_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("sensor_devices.id", ondelete="SET NULL"),
        index=True,
        nullable=True,
    )
    exercise_plan_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("exercise_plans.id", ondelete="SET NULL"),
        index=True,
        nullable=True,
    )
    exercise_type: Mapped[str] = mapped_column(
        String(64), default="seated_knee_flexion_extension", nullable=False
    )
    affected_limb: Mapped[str] = mapped_column(String(16), nullable=False)
    started_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, index=True, nullable=False
    )
    ended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    data_source: Mapped[str] = mapped_column(String(32), nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="active", index=True, nullable=False)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False
    )

    patient: Mapped[Patient] = relationship(back_populates="sessions")
    device: Mapped[SensorDevice | None] = relationship(back_populates="sessions")
    exercise_plan: Mapped[ExercisePlan | None] = relationship(back_populates="sessions")
    raw_samples: Mapped[list[RawSensorSample]] = relationship(back_populates="session")
    processed_metrics: Mapped[list[ProcessedSessionMetric]] = relationship(
        back_populates="session", cascade="all, delete-orphan"
    )
    anomaly_events: Mapped[list[AnomalyEvent]] = relationship(
        back_populates="session",
        foreign_keys="[AnomalyEvent.session_id]",
    )
    prediction_results: Mapped[list[PredictionResult]] = relationship(
        back_populates="session",
        foreign_keys="[PredictionResult.session_id]",
    )
    symptom_reports: Mapped[list[SymptomReport]] = relationship(
        back_populates="session", cascade="all, delete-orphan"
    )
    performance_reports: Mapped[list[PerformanceReport]] = relationship(
        back_populates="session",
        foreign_keys="[PerformanceReport.session_id]",
        cascade="all, delete-orphan",
    )


class RawSensorSample(Base):
    __tablename__ = "raw_sensor_samples"
    __table_args__ = (
        UniqueConstraint(
            "session_id",
            "sensor_segment",
            "limb_side",
            "sequence_number",
            name="uq_raw_sample_idempotency",
        ),
        CheckConstraint("sensor_segment IN ('thigh', 'shank')", name="sample_segment_valid"),
        CheckConstraint("limb_side IN ('left', 'right')", name="sample_limb_valid"),
        CheckConstraint(
            "data_source IN ('simulator', 'recorded_dataset', 'esp32')",
            name="sample_data_source_valid",
        ),
        CheckConstraint("sequence_number >= 0", name="sample_seq_nonneg"),
        CheckConstraint("device_timestamp_ms >= 0", name="sample_ts_ms_nonneg"),
        Index("ix_raw_samples_session_captured", "session_id", "captured_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    session_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("rehabilitation_sessions.id", ondelete="RESTRICT"),
        index=True,
        nullable=False,
    )
    device_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("sensor_devices.id", ondelete="SET NULL"),
        index=True,
        nullable=True,
    )
    sensor_segment: Mapped[str] = mapped_column(String(16), nullable=False)
    limb_side: Mapped[str] = mapped_column(String(16), nullable=False)
    sequence_number: Mapped[int] = mapped_column(BigInteger, nullable=False)
    captured_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), index=True, nullable=False
    )
    device_timestamp_ms: Mapped[int] = mapped_column(BigInteger, nullable=False)
    accel_x: Mapped[float] = mapped_column(Double, nullable=False)
    accel_y: Mapped[float] = mapped_column(Double, nullable=False)
    accel_z: Mapped[float] = mapped_column(Double, nullable=False)
    gyro_x: Mapped[float] = mapped_column(Double, nullable=False)
    gyro_y: Mapped[float] = mapped_column(Double, nullable=False)
    gyro_z: Mapped[float] = mapped_column(Double, nullable=False)
    data_source: Mapped[str] = mapped_column(String(32), nullable=False)
    schema_version: Mapped[str] = mapped_column(String(16), nullable=False)
    ingested_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )

    session: Mapped[RehabilitationSession] = relationship(back_populates="raw_samples")
    device: Mapped[SensorDevice | None] = relationship(back_populates="raw_samples")


class ProcessedSessionMetric(Base):
    __tablename__ = "processed_session_metrics"

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    session_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("rehabilitation_sessions.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    metric_name: Mapped[str] = mapped_column(String(64), index=True, nullable=False)
    metric_value: Mapped[float] = mapped_column(Double, nullable=False)
    unit: Mapped[str] = mapped_column(String(32), nullable=False)
    measurement_window: Mapped[str] = mapped_column(String(64), nullable=False)
    algorithm_version: Mapped[str] = mapped_column(String(32), nullable=False)
    calculated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, index=True, nullable=False
    )
    metadata_json: Mapped[dict | None] = mapped_column(JSONB_TYPE, nullable=True)

    session: Mapped[RehabilitationSession] = relationship(back_populates="processed_metrics")


class AnomalyEvent(Base):
    __tablename__ = "anomaly_events"
    __table_args__ = (
        CheckConstraint(
            "severity IN ('low', 'medium', 'high', 'critical')", name="anomaly_severity_valid"
        ),
        CheckConstraint(
            "review_status IN ('unreviewed', 'acknowledged', 'confirmed', 'dismissed')",
            name="anomaly_review_status_valid",
        ),
        ForeignKeyConstraint(
            ["session_id", "patient_id"],
            ["rehabilitation_sessions.id", "rehabilitation_sessions.patient_id"],
            name="fk_anomaly_session_patient_match",
            ondelete="RESTRICT",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    patient_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("patients.id", ondelete="RESTRICT"),
        index=True,
        nullable=False,
    )
    session_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("rehabilitation_sessions.id", ondelete="RESTRICT"),
        index=True,
        nullable=False,
    )
    anomaly_type: Mapped[str] = mapped_column(String(64), index=True, nullable=False)
    severity: Mapped[str] = mapped_column(String(16), index=True, nullable=False)
    detection_score: Mapped[float] = mapped_column(Double, nullable=False)
    event_timestamp: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), index=True, nullable=False
    )
    baseline_version: Mapped[str] = mapped_column(String(32), nullable=False)
    model_version: Mapped[str] = mapped_column(String(32), nullable=False)
    supporting_evidence: Mapped[dict] = mapped_column(JSONB_TYPE, default=dict, nullable=False)
    review_status: Mapped[str] = mapped_column(
        String(32), default="unreviewed", index=True, nullable=False
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )

    patient: Mapped[Patient] = relationship(
        back_populates="anomaly_events",
        foreign_keys=[patient_id],
    )
    session: Mapped[RehabilitationSession] = relationship(
        back_populates="anomaly_events",
        foreign_keys=[session_id],
    )


class PredictionResult(Base):
    __tablename__ = "prediction_results"
    __table_args__ = (
        CheckConstraint(
            "validation_status IN ('experimental', 'retrospective_eval', 'validated')",
            name="prediction_validation_status_valid",
        ),
        ForeignKeyConstraint(
            ["session_id", "patient_id"],
            ["rehabilitation_sessions.id", "rehabilitation_sessions.patient_id"],
            name="fk_prediction_session_patient_match",
            ondelete="RESTRICT",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    patient_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("patients.id", ondelete="RESTRICT"),
        index=True,
        nullable=False,
    )
    session_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("rehabilitation_sessions.id", ondelete="RESTRICT"),
        index=True,
        nullable=True,
    )
    predicted_metric: Mapped[str] = mapped_column(String(64), nullable=False)
    prediction_horizon: Mapped[str] = mapped_column(String(64), nullable=False)
    predicted_value: Mapped[float] = mapped_column(Double, nullable=False)
    unit: Mapped[str] = mapped_column(String(32), nullable=False)
    confidence_interval_low: Mapped[float | None] = mapped_column(Double, nullable=True)
    confidence_interval_high: Mapped[float | None] = mapped_column(Double, nullable=True)
    model_version: Mapped[str] = mapped_column(String(32), nullable=False)
    generated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, index=True, nullable=False
    )
    input_summary: Mapped[dict] = mapped_column(JSONB_TYPE, default=dict, nullable=False)
    validation_status: Mapped[str] = mapped_column(
        String(32), default="experimental", index=True, nullable=False
    )

    patient: Mapped[Patient] = relationship(
        back_populates="prediction_results",
        foreign_keys=[patient_id],
    )
    session: Mapped[RehabilitationSession | None] = relationship(
        back_populates="prediction_results",
        foreign_keys=[session_id],
    )


class SymptomReport(Base):
    __tablename__ = "symptom_reports"
    __table_args__ = (
        CheckConstraint("pain_score >= 0 AND pain_score <= 10", name="symptom_pain_range"),
        CheckConstraint(
            "stiffness_score >= 0 AND stiffness_score <= 10", name="symptom_stiffness_range"
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    session_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("rehabilitation_sessions.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    pain_score: Mapped[int] = mapped_column(Integer, nullable=False)
    stiffness_score: Mapped[int] = mapped_column(Integer, nullable=False)
    swelling_reported: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    submitted_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, index=True, nullable=False
    )

    session: Mapped[RehabilitationSession] = relationship(back_populates="symptom_reports")


class UserAccount(Base):
    """Authentication identity separate from Patient/Physiotherapist clinical profile records."""

    __tablename__ = "user_accounts"
    __table_args__ = (
        CheckConstraint(
            "role IN ('patient', 'physiotherapist', 'admin')",
            name="user_account_role_valid",
        ),
        CheckConstraint(
            "(role = 'patient' AND patient_id IS NOT NULL AND physiotherapist_id IS NULL) OR "
            "(role = 'physiotherapist' AND physiotherapist_id IS NOT NULL AND patient_id IS NULL) OR "
            "(role = 'admin' AND patient_id IS NULL AND physiotherapist_id IS NULL)",
            name="user_account_role_profile_exclusive",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True, nullable=False)
    password_hash: Mapped[str] = mapped_column(Text, nullable=False)
    role: Mapped[str] = mapped_column(String(32), index=True, nullable=False)
    patient_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("patients.id", ondelete="CASCADE"),
        unique=True,
        index=True,
        nullable=True,
    )
    physiotherapist_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("physiotherapists.id", ondelete="CASCADE"),
        unique=True,
        index=True,
        nullable=True,
    )
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    last_login_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False
    )

    patient: Mapped[Patient | None] = relationship(back_populates="user_account")
    physiotherapist: Mapped[Physiotherapist | None] = relationship(back_populates="user_account")


class RevokedToken(Base):
    """Explicitly logged-out Bearer token identifiers rejected until expiry."""

    __tablename__ = "revoked_tokens"

    jti: Mapped[str] = mapped_column(String(64), primary_key=True)
    revoked_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )
    expires_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), index=True, nullable=False
    )


class ExercisePlan(Base):
    """Clinician-configured exercise plan and movement targets assigned to a patient."""

    __tablename__ = "exercise_plans"
    __table_args__ = (
        CheckConstraint("affected_limb IN ('left', 'right')", name="plan_limb_valid"),
        CheckConstraint(
            "status IN ('active', 'paused', 'completed', 'archived')",
            name="plan_status_valid",
        ),
        CheckConstraint(
            "target_repetitions > 0 AND target_repetitions <= 200",
            name="plan_target_reps_valid",
        ),
        CheckConstraint(
            "target_rom_deg > 0 AND target_rom_deg <= 160",
            name="plan_target_rom_valid",
        ),
        CheckConstraint(
            "target_max_flexion_deg > 0 AND target_max_flexion_deg <= 160",
            name="plan_target_flexion_valid",
        ),
        CheckConstraint(
            "target_min_extension_deg >= 0 AND target_min_extension_deg <= 120",
            name="plan_target_extension_valid",
        ),
        CheckConstraint(
            "target_rep_duration_s >= 0.5 AND target_rep_duration_s <= 30",
            name="plan_target_duration_valid",
        ),
        CheckConstraint(
            "target_sessions_per_week >= 1 AND target_sessions_per_week <= 21",
            name="plan_target_weekly_valid",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    patient_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("patients.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    physiotherapist_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("physiotherapists.id", ondelete="SET NULL"),
        index=True,
        nullable=True,
    )
    title: Mapped[str] = mapped_column(String(160), nullable=False)
    exercise_type: Mapped[str] = mapped_column(
        String(64), default="seated_knee_flexion_extension", nullable=False
    )
    affected_limb: Mapped[str] = mapped_column(String(16), nullable=False)
    instructions: Mapped[str] = mapped_column(Text, nullable=False)
    target_repetitions: Mapped[int] = mapped_column(Integer, default=10, nullable=False)
    target_rom_deg: Mapped[float] = mapped_column(Double, default=80.0, nullable=False)
    target_max_flexion_deg: Mapped[float] = mapped_column(Double, default=90.0, nullable=False)
    target_min_extension_deg: Mapped[float] = mapped_column(Double, default=10.0, nullable=False)
    target_rep_duration_s: Mapped[float] = mapped_column(Double, default=3.5, nullable=False)
    target_sessions_per_week: Mapped[int] = mapped_column(Integer, default=4, nullable=False)
    clinician_notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(String(32), default="active", index=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False
    )

    patient: Mapped[Patient] = relationship(back_populates="exercise_plans")
    physiotherapist: Mapped[Physiotherapist | None] = relationship(back_populates="exercise_plans")
    sessions: Mapped[list[RehabilitationSession]] = relationship(back_populates="exercise_plan")


class PerformanceReport(Base):
    """Immutable stored snapshot of a personalised knee performance report."""

    __tablename__ = "performance_reports"
    __table_args__ = (
        CheckConstraint(
            "data_quality_status IN ('good', 'fair', 'degraded', 'insufficient')",
            name="perf_report_quality_valid",
        ),
        CheckConstraint(
            "review_status IN ('unreviewed', 'reviewed', 'needs_follow_up')",
            name="perf_report_review_status_valid",
        ),
        ForeignKeyConstraint(
            ["session_id", "patient_id"],
            ["rehabilitation_sessions.id", "rehabilitation_sessions.patient_id"],
            name="fk_perf_report_session_patient_match",
            ondelete="CASCADE",
        ),
        Index("ix_performance_reports_patient_generated", "patient_id", "generated_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    session_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("rehabilitation_sessions.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    patient_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("patients.id", ondelete="RESTRICT"),
        index=True,
        nullable=False,
    )
    report_version: Mapped[str] = mapped_column(String(32), default="1.0.0", nullable=False)
    scoring_config_version: Mapped[str] = mapped_column(String(64), nullable=False)
    baseline_version: Mapped[str] = mapped_column(String(128), nullable=False)
    target_config_version: Mapped[str] = mapped_column(String(128), nullable=False)
    overall_score: Mapped[float | None] = mapped_column(Double, nullable=True)
    score_category: Mapped[str] = mapped_column(String(64), nullable=False)
    data_quality_status: Mapped[str] = mapped_column(String(32), nullable=False)
    report_snapshot: Mapped[dict] = mapped_column(JSONB_TYPE, nullable=False)
    clinician_notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    review_status: Mapped[str] = mapped_column(
        String(32), default="unreviewed", index=True, nullable=False
    )
    reviewed_by_physiotherapist_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("physiotherapists.id", ondelete="SET NULL"),
        nullable=True,
    )
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    generated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, index=True, nullable=False
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False
    )

    patient: Mapped[Patient] = relationship(
        back_populates="performance_reports",
        foreign_keys=[patient_id],
    )
    session: Mapped[RehabilitationSession] = relationship(
        back_populates="performance_reports",
        foreign_keys=[session_id],
    )
