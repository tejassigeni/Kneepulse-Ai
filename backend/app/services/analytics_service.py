"""Analytics retrieval and comprehensive session summary aggregation service."""

import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.exceptions import NotFoundError, ValidationDomainError
from app.db.models import (
    AnomalyEvent,
    PredictionResult,
    ProcessedSessionMetric,
    RehabilitationSession,
)
from app.repositories.analytics_repo import AnalyticsRepository
from app.repositories.patient_repo import PatientRepository
from app.repositories.plan_repo import ExercisePlanRepository
from app.repositories.session_repo import SessionRepository
from app.schemas.analytics import SessionSummaryResponse
from processing import ExerciseTargets, compute_exercise_performance_score


class AnalyticsService:
    def __init__(self, db: Session) -> None:
        self.db = db
        self.repo = AnalyticsRepository(db)
        self.patient_repo = PatientRepository(db)
        self.session_repo = SessionRepository(db)
        self.plan_repo = ExercisePlanRepository(db)

    def list_session_metrics(self, session_id: uuid.UUID) -> list[ProcessedSessionMetric]:
        if self.session_repo.get_by_id(session_id) is None:
            raise NotFoundError(f"Rehabilitation session '{session_id}' not found.")
        return self.repo.list_session_metrics(session_id)

    def list_patient_anomalies(
        self,
        *,
        patient_id: uuid.UUID,
        limit: int,
        offset: int,
        session_id: uuid.UUID | None = None,
        severity: str | None = None,
        review_status: str | None = None,
    ) -> tuple[list[AnomalyEvent], int]:
        if self.patient_repo.get_by_id(patient_id) is None:
            raise NotFoundError(f"Patient '{patient_id}' not found.")
        return self.repo.list_patient_anomalies(
            patient_id=patient_id,
            limit=limit,
            offset=offset,
            session_id=session_id,
            severity=severity,
            review_status=review_status,
        )

    def list_patient_predictions(
        self,
        *,
        patient_id: uuid.UUID,
        limit: int,
        offset: int,
        session_id: uuid.UUID | None = None,
    ) -> tuple[list[PredictionResult], int]:
        if self.patient_repo.get_by_id(patient_id) is None:
            raise NotFoundError(f"Patient '{patient_id}' not found.")
        return self.repo.list_patient_predictions(
            patient_id=patient_id,
            limit=limit,
            offset=offset,
            session_id=session_id,
        )

    def build_session_summary(self, session_id: uuid.UUID) -> SessionSummaryResponse:
        from app.services.ml_service import MLService

        ses = self.session_repo.get_by_id(session_id)
        if ses is None:
            raise NotFoundError(f"Rehabilitation session '{session_id}' not found.")

        plan = (
            self.plan_repo.get_by_id(ses.exercise_plan_id)
            if ses.exercise_plan_id is not None
            else self.plan_repo.get_active_for_patient(ses.patient_id)
        )

        metrics = self.repo.list_session_metrics(session_id)
        full_map: dict[str, float] = {}
        rep_meta: list[dict] = []
        rep_durations: list[float] = []
        stored_score_meta: dict | None = None

        for m in metrics:
            if m.measurement_window == "full_session":
                full_map[m.metric_name] = float(m.metric_value)
                if m.metric_name == "exercise_performance_score" and m.metadata_json:
                    stored_score_meta = m.metadata_json
            elif m.metric_name == "rep_rom_deg" and m.metadata_json:
                rep_meta.append(m.metadata_json)
            elif m.metric_name == "rep_duration_s":
                rep_durations.append(float(m.metric_value))

        if stored_score_meta is None and full_map:
            targets = (
                ExerciseTargets(
                    target_repetitions=plan.target_repetitions,
                    target_rom_deg=plan.target_rom_deg,
                    target_max_flexion_deg=plan.target_max_flexion_deg,
                    target_min_extension_deg=plan.target_min_extension_deg,
                    target_rep_duration_s=plan.target_rep_duration_s,
                )
                if plan is not None
                else None
            )
            stored_score_meta = compute_exercise_performance_score(
                full_map, rep_meta or None, targets=targets
            ).to_dict()

        if ses.ended_at is not None and ses.ended_at >= ses.started_at:
            duration_s = round((ses.ended_at - ses.started_at).total_seconds(), 2)
        elif rep_durations:
            duration_s = round(sum(rep_durations), 2)
        else:
            duration_s = 0.0

        anomalies, _ = self.repo.list_patient_anomalies(
            patient_id=ses.patient_id,
            session_id=ses.id,
            limit=50,
            offset=0,
        )

        ml_svc = MLService(self.db)
        baseline_comp = ml_svc.get_patient_baseline(ses.patient_id)

        # Find immediately preceding processed session for comparison
        prior_stmt = (
            select(RehabilitationSession)
            .where(
                RehabilitationSession.patient_id == ses.patient_id,
                RehabilitationSession.id != ses.id,
                RehabilitationSession.started_at <= ses.started_at,
            )
            .order_by(RehabilitationSession.started_at.desc(), RehabilitationSession.id.desc())
        )
        prev_comparison = None
        for prev_ses in self.db.scalars(prior_stmt).all():
            try:
                prev_comparison = ml_svc.compare_two_sessions(prev_ses.id, ses.id)
                break
            except ValidationDomainError:
                continue

        total_reps = round(full_map.get("repetition_count", len(rep_meta)))
        avg_rom = full_map.get("mean_rep_rom_deg", full_map.get("overall_rom_deg"))
        max_rom = full_map.get("overall_rom_deg")
        consistency = full_map.get("consistency_score")

        return SessionSummaryResponse(
            session=ses,
            plan=plan,
            is_simulated=ses.data_source == "simulator",
            duration_s=duration_s,
            total_repetitions=total_reps,
            average_rom_deg=round(avg_rom, 2) if avg_rom is not None else None,
            max_measured_rom_deg=round(max_rom, 2) if max_rom is not None else None,
            movement_consistency_score=round(consistency, 1) if consistency is not None else None,
            performance_score=stored_score_meta,
            anomalies=anomalies,
            previous_session_comparison=prev_comparison,
            baseline_comparison=baseline_comp,
        )
