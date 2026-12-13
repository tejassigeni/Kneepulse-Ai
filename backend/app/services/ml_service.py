"""Service layer orchestrating personalised ML baselines, anomalies, comparisons, and experimental forecasts."""

import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.exceptions import ConflictError, NotFoundError, ValidationDomainError
from app.db.models import AnomalyEvent, PredictionResult, RehabilitationSession, utc_now
from app.repositories.analytics_repo import AnalyticsRepository
from app.repositories.patient_repo import PatientRepository
from app.repositories.session_repo import SessionRepository
from app.repositories.symptom_repo import SymptomRepository
from app.schemas.analytics import (
    PatientBaselineResponse,
    PredictionGenerationResponse,
    SessionAnomalyAnalysisResponse,
    SessionComparisonResponse,
)
from ml import (
    EXPERIMENTAL_DISCLAIMER,
    ExperimentalPerformancePredictor,
    InsufficientFeatureDataError,
    MovementAnomalyDetector,
    PersonalisedBaselineEngine,
    SessionFeatureVector,
    compare_sessions,
    extract_session_features,
)


class MLService:
    def __init__(self, db: Session) -> None:
        self.db = db
        self.patient_repo = PatientRepository(db)
        self.session_repo = SessionRepository(db)
        self.analytics_repo = AnalyticsRepository(db)
        self.symptom_repo = SymptomRepository(db)

    def _load_patient_feature_history(self, patient_id: uuid.UUID) -> list[SessionFeatureVector]:
        if self.patient_repo.get_by_id(patient_id) is None:
            raise NotFoundError(f"Patient '{patient_id}' not found.")

        stmt = (
            select(RehabilitationSession)
            .where(RehabilitationSession.patient_id == patient_id)
            .order_by(RehabilitationSession.started_at.asc(), RehabilitationSession.id.asc())
        )
        sessions = list(self.db.scalars(stmt).all())
        if not sessions:
            return []

        session_ids = [s.id for s in sessions]
        metrics_by_sid = self.analytics_repo.list_metrics_for_sessions(session_ids)
        symptoms_by_sid = self.symptom_repo.list_for_sessions(session_ids)

        vectors: list[SessionFeatureVector] = []
        for s in sessions:
            m_rows = metrics_by_sid.get(s.id, [])
            if not m_rows:
                continue
            try:
                vec = extract_session_features(
                    session_id=str(s.id),
                    patient_id=str(s.patient_id),
                    started_at=s.started_at,
                    metric_rows=m_rows,
                    symptom_rows=symptoms_by_sid.get(s.id, []),
                )
            except InsufficientFeatureDataError:
                continue
            vectors.append(vec)
        return vectors

    def _load_single_session_vector(self, session_obj: RehabilitationSession) -> SessionFeatureVector:
        m_rows = self.analytics_repo.list_session_metrics(session_obj.id)
        s_rows = self.symptom_repo.list_for_session(session_obj.id)
        try:
            return extract_session_features(
                session_id=str(session_obj.id),
                patient_id=str(session_obj.patient_id),
                started_at=session_obj.started_at,
                metric_rows=m_rows,
                symptom_rows=s_rows,
            )
        except InsufficientFeatureDataError as exc:
            raise ValidationDomainError(str(exc)) from exc

    def get_patient_baseline(self, patient_id: uuid.UUID) -> PatientBaselineResponse:
        history = self._load_patient_feature_history(patient_id)
        baseline = PersonalisedBaselineEngine().fit(str(patient_id), history)
        return PatientBaselineResponse(
            patient_id=patient_id,
            baseline_version=baseline.baseline_version,
            session_count=baseline.session_count,
            is_established=baseline.is_established,
            min_sessions_required=baseline.min_sessions_required,
            features={k: v.to_dict() for k, v in baseline.features.items()},
        )

    def compare_two_sessions(
        self, session_a_id: uuid.UUID, session_b_id: uuid.UUID
    ) -> SessionComparisonResponse:
        ses_a = self.session_repo.get_by_id(session_a_id)
        if ses_a is None:
            raise NotFoundError(f"Rehabilitation session '{session_a_id}' not found.")
        ses_b = self.session_repo.get_by_id(session_b_id)
        if ses_b is None:
            raise NotFoundError(f"Rehabilitation session '{session_b_id}' not found.")
        if ses_a.patient_id != ses_b.patient_id:
            raise ConflictError("Cannot compare sessions belonging to different patients.")

        vec_a = self._load_single_session_vector(ses_a)
        vec_b = self._load_single_session_vector(ses_b)
        comp = compare_sessions(vec_a, vec_b)
        return SessionComparisonResponse(
            session_a_id=session_a_id,
            session_b_id=session_b_id,
            patient_id=ses_a.patient_id,
            deltas=[d.to_dict() for d in comp.deltas],
            summary=comp.summary,
        )

    def detect_session_anomalies(self, session_id: uuid.UUID) -> SessionAnomalyAnalysisResponse:
        ses = self.session_repo.get_by_id(session_id)
        if ses is None:
            raise NotFoundError(f"Rehabilitation session '{session_id}' not found.")

        target_vec = self._load_single_session_vector(ses)
        history = self._load_patient_feature_history(ses.patient_id)

        detector = MovementAnomalyDetector()
        baseline, detected = detector.detect(target_vec, history)

        now = utc_now()
        rows = [
            AnomalyEvent(
                patient_id=ses.patient_id,
                session_id=ses.id,
                anomaly_type=a.anomaly_type,
                severity=a.severity,
                detection_score=a.detection_score,
                event_timestamp=now,
                baseline_version=a.baseline_version,
                model_version=a.model_version,
                supporting_evidence=a.supporting_evidence,
                review_status="unreviewed",
            )
            for a in detected
        ]
        self.analytics_repo.replace_session_anomalies(ses.id, rows)
        self.db.commit()
        for r in rows:
            self.db.refresh(r)

        return SessionAnomalyAnalysisResponse(
            session_id=ses.id,
            patient_id=ses.patient_id,
            baseline_version=baseline.baseline_version,
            baseline_established=baseline.is_established,
            anomalies_detected=len(rows),
            anomalies=rows,
        )

    def get_anomaly(self, anomaly_id: uuid.UUID) -> AnomalyEvent:
        row = self.db.get(AnomalyEvent, anomaly_id)
        if row is None:
            raise NotFoundError(f"Anomaly event '{anomaly_id}' not found.")
        return row

    def update_anomaly_review(self, anomaly_id: uuid.UUID, review_status: str) -> AnomalyEvent:
        row = self.analytics_repo.update_anomaly_review_status(anomaly_id, review_status)
        if row is None:
            raise NotFoundError(f"Anomaly event '{anomaly_id}' not found.")
        self.db.commit()
        self.db.refresh(row)
        return row

    def generate_patient_predictions(self, patient_id: uuid.UUID) -> PredictionGenerationResponse:
        history = self._load_patient_feature_history(patient_id)
        predictor = ExperimentalPerformancePredictor()
        try:
            forecasts = predictor.predict_next_for_patient(history)
        except InsufficientFeatureDataError as exc:
            raise ValidationDomainError(str(exc)) from exc

        latest_session_id = uuid.UUID(history[-1].session_id)
        now = utc_now()
        rows = [
            PredictionResult(
                patient_id=patient_id,
                session_id=latest_session_id,
                predicted_metric=f.predicted_metric,
                prediction_horizon=f.prediction_horizon,
                predicted_value=f.predicted_value,
                unit=f.unit,
                confidence_interval_low=f.confidence_interval_low,
                confidence_interval_high=f.confidence_interval_high,
                model_version=f.model_version,
                generated_at=now,
                input_summary=f.input_summary,
                validation_status="experimental",
            )
            for f in forecasts
        ]
        self.analytics_repo.add_predictions(rows)
        self.db.commit()
        for r in rows:
            self.db.refresh(r)

        return PredictionGenerationResponse(
            patient_id=patient_id,
            latest_session_id=latest_session_id,
            validation_status="experimental",
            disclaimer=EXPERIMENTAL_DISCLAIMER,
            predictions=rows,
        )
