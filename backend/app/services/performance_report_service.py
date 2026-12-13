"""Service orchestrating Personalised Knee Performance Report generation and persistence."""

from __future__ import annotations

import uuid
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.exceptions import NotFoundError
from app.core.security import AuthPrincipal
from app.db.models import (
    ExercisePlan,
    PerformanceReport,
    RehabilitationSession,
    utc_now,
)
from app.repositories.analytics_repo import AnalyticsRepository
from app.repositories.patient_repo import PatientRepository
from app.repositories.plan_repo import ExercisePlanRepository
from app.repositories.report_repo import PerformanceReportRepository
from app.repositories.session_repo import SessionRepository
from app.repositories.symptom_repo import SymptomRepository
from app.schemas.report import (
    PerformanceReportGenerateRequest,
    PerformanceReportReviewUpdate,
)
from app.services.interpretation_engine import (
    REPORT_VERSION,
    build_performance_report_snapshot,
    classify_session_execution,
)
from ml import (
    InsufficientFeatureDataError,
    PersonalisedBaselineEngine,
    SessionFeatureVector,
    extract_session_features,
)
from processing import (
    ExerciseTargets,
    ScoringConfig,
    compute_exercise_performance_score,
)


def _plan_to_targets(plan: ExercisePlan | None) -> ExerciseTargets | None:
    if plan is None:
        return None
    return ExerciseTargets(
        target_repetitions=plan.target_repetitions,
        target_rom_deg=plan.target_rom_deg,
        target_max_flexion_deg=plan.target_max_flexion_deg,
        target_min_extension_deg=plan.target_min_extension_deg,
        target_rep_duration_s=plan.target_rep_duration_s,
    )


def _plan_to_dict(plan: ExercisePlan | None) -> dict[str, Any] | None:
    if plan is None:
        return None
    return {
        "id": str(plan.id),
        "title": plan.title,
        "exercise_type": plan.exercise_type,
        "affected_limb": plan.affected_limb,
        "instructions": plan.instructions,
        "target_repetitions": plan.target_repetitions,
        "target_rom_deg": plan.target_rom_deg,
        "target_max_flexion_deg": plan.target_max_flexion_deg,
        "target_min_extension_deg": plan.target_min_extension_deg,
        "target_rep_duration_s": plan.target_rep_duration_s,
        "target_sessions_per_week": plan.target_sessions_per_week,
        "clinician_notes": plan.clinician_notes,
        "status": plan.status,
        "target_config_version": f"plan-{str(plan.id)[:8]}-{plan.updated_at.strftime('%Y%m%d%H%M%S')}",
    }


def _extract_full_and_reps(
    metric_rows: list[Any],
) -> tuple[dict[str, float], list[dict[str, Any]], list[float], dict[str, Any] | None]:
    full_map: dict[str, float] = {}
    reps: list[dict[str, Any]] = []
    rep_durations: list[float] = []
    validation_meta: dict[str, Any] | None = None

    for m in metric_rows:
        if m.measurement_window == "full_session":
            full_map[m.metric_name] = float(m.metric_value)
            if m.metric_name == "data_quality_dropped_pct" and isinstance(m.metadata_json, dict):
                validation_meta = m.metadata_json
        elif m.metric_name == "rep_rom_deg" and isinstance(m.metadata_json, dict):
            reps.append(m.metadata_json)
        elif m.metric_name == "rep_duration_s":
            rep_durations.append(float(m.metric_value))

    reps.sort(key=lambda r: int(r.get("rep_index", 0)))
    return full_map, reps, rep_durations, validation_meta


class PerformanceReportService:
    def __init__(self, db: Session) -> None:
        self.db = db
        self.report_repo = PerformanceReportRepository(db)
        self.session_repo = SessionRepository(db)
        self.patient_repo = PatientRepository(db)
        self.analytics_repo = AnalyticsRepository(db)
        self.plan_repo = ExercisePlanRepository(db)
        self.symptom_repo = SymptomRepository(db)

    def get_report(self, report_id: uuid.UUID) -> PerformanceReport:
        report = self.report_repo.get_by_id(report_id)
        if report is None:
            raise NotFoundError(f"Performance report '{report_id}' not found.")
        return report

    def list_for_patient(
        self,
        *,
        patient_id: uuid.UUID,
        limit: int = 50,
        offset: int = 0,
        session_id: uuid.UUID | None = None,
    ) -> tuple[list[PerformanceReport], int]:
        if self.patient_repo.get_by_id(patient_id) is None:
            raise NotFoundError(f"Patient '{patient_id}' not found.")
        return self.report_repo.list_for_patient(
            patient_id=patient_id, limit=limit, offset=offset, session_id=session_id
        )

    def review_report(
        self,
        report_id: uuid.UUID,
        payload: PerformanceReportReviewUpdate,
        *,
        principal: AuthPrincipal | None = None,
    ) -> PerformanceReport:
        report = self.get_report(report_id)
        report.review_status = payload.review_status
        if payload.clinician_notes is not None:
            report.clinician_notes = payload.clinician_notes.strip() or None
        if principal and principal.role == "physiotherapist" and principal.actor_id is not None:
            report.reviewed_by_physiotherapist_id = principal.actor_id
        report.reviewed_at = utc_now()
        self.db.commit()
        self.db.refresh(report)
        return report

    def get_or_generate_for_session(
        self,
        session_id: uuid.UUID,
        *,
        regenerate: bool = False,
        config_request: PerformanceReportGenerateRequest | None = None,
    ) -> PerformanceReport:
        ses = self.session_repo.get_by_id(session_id)
        if ses is None:
            raise NotFoundError(f"Rehabilitation session '{session_id}' not found.")

        if not regenerate:
            existing = self.report_repo.get_latest_for_session(session_id)
            if existing is not None:
                return existing

        return self.generate_for_session(ses, config_request=config_request)

    def generate_for_session(
        self,
        ses: RehabilitationSession,
        *,
        config_request: PerformanceReportGenerateRequest | None = None,
    ) -> PerformanceReport:
        plan = (
            self.plan_repo.get_by_id(ses.exercise_plan_id)
            if ses.exercise_plan_id is not None
            else self.plan_repo.get_active_for_patient(ses.patient_id)
        )
        targets = _plan_to_targets(plan)
        plan_dict = _plan_to_dict(plan)

        metric_rows = self.analytics_repo.list_session_metrics(ses.id)
        full_map, reps, rep_durations, val_meta = _extract_full_and_reps(metric_rows)

        if ses.ended_at is not None and ses.ended_at >= ses.started_at:
            duration_s = round((ses.ended_at - ses.started_at).total_seconds(), 2)
        elif rep_durations:
            duration_s = round(sum(rep_durations), 2)
        else:
            duration_s = 0.0

        dropped_pct = full_map.get("data_quality_dropped_pct")
        gap_count = int((val_meta or {}).get("gap_count", 0))
        est_fs_hz = float((val_meta or {}).get("estimated_fs_hz", 0.0))

        if not full_map or dropped_pct is not None and dropped_pct > 20.0:
            dq_status = "insufficient"
        elif (dropped_pct is not None and dropped_pct > 8.0) or gap_count >= 3:
            dq_status = "degraded"
        elif (dropped_pct is not None and dropped_pct > 2.0) or gap_count >= 1:
            dq_status = "fair"
        else:
            dq_status = "good"

        data_quality = {
            "status": dq_status,
            "dropped_pct": round(float(dropped_pct), 2) if dropped_pct is not None else 0.0,
            "gap_count": gap_count,
            "estimated_fs_hz": round(est_fs_hz, 1),
        }

        scoring_cfg = ScoringConfig()
        if config_request is not None:
            scoring_cfg = ScoringConfig(
                config_version=config_request.scoring_config_version or scoring_cfg.config_version,
                weights=config_request.weights or scoring_cfg.weights,
            )

        perf_score = compute_exercise_performance_score(
            full_map,
            reps if reps else None,
            targets=targets,
            scoring_config=scoring_cfg,
            dropped_sample_pct=dropped_pct,
        )

        # Build comparable-session baseline using prior sessions (excluding current session)
        all_sessions = list(
            self.db.scalars(
                select(RehabilitationSession)
                .where(RehabilitationSession.patient_id == ses.patient_id)
                .order_by(RehabilitationSession.started_at.asc(), RehabilitationSession.id.asc())
            ).all()
        )
        all_sids = [s.id for s in all_sessions]
        metrics_by_sid = self.analytics_repo.list_metrics_for_sessions(all_sids)
        symptoms_by_sid = self.symptom_repo.list_for_sessions(all_sids)

        vectors: list[SessionFeatureVector] = []
        current_vector: SessionFeatureVector | None = None
        for s in all_sessions:
            m_list = metrics_by_sid.get(s.id, [])
            if not m_list:
                continue
            try:
                vec = extract_session_features(
                    session_id=str(s.id),
                    patient_id=str(s.patient_id),
                    started_at=s.started_at,
                    metric_rows=m_list,
                    symptom_rows=symptoms_by_sid.get(s.id, []),
                    exercise_type=s.exercise_type,
                    affected_limb=s.affected_limb,
                    session_status=s.status,
                )
            except InsufficientFeatureDataError:
                continue
            if s.id == ses.id:
                current_vector = vec
            vectors.append(vec)

        baseline_res = PersonalisedBaselineEngine(min_sessions=3).fit_comparable(
            str(ses.patient_id),
            vectors,
            exercise_type=ses.exercise_type,
            affected_limb=ses.affected_limb,
            exclude_session_id=str(ses.id),
            as_of=ses.started_at,
        )

        anomaly_rows, _ = self.analytics_repo.list_patient_anomalies(
            patient_id=ses.patient_id,
            session_id=ses.id,
            limit=50,
            offset=0,
        )
        anomalies = [
            {
                "id": str(a.id),
                "anomaly_type": a.anomaly_type,
                "severity": a.severity,
                "detection_score": float(a.detection_score),
                "event_timestamp": a.event_timestamp.isoformat(),
                "baseline_version": a.baseline_version,
                "model_version": a.model_version,
                "supporting_evidence": dict(a.supporting_evidence or {}),
                "review_status": a.review_status,
            }
            for a in anomaly_rows
        ]

        pred_rows, _ = self.analytics_repo.list_patient_predictions(
            patient_id=ses.patient_id,
            limit=10,
            offset=0,
        )
        predictions = [
            {
                "id": str(p.id),
                "predicted_metric": p.predicted_metric,
                "prediction_horizon": p.prediction_horizon,
                "predicted_value": float(p.predicted_value),
                "unit": p.unit,
                "confidence_interval_low": p.confidence_interval_low,
                "confidence_interval_high": p.confidence_interval_high,
                "model_version": p.model_version,
                "generated_at": p.generated_at.isoformat(),
                "validation_status": p.validation_status,
            }
            for p in pred_rows
        ]

        classification = classify_session_execution(current_vector)

        session_info = {
            "id": str(ses.id),
            "patient_id": str(ses.patient_id),
            "exercise_type": ses.exercise_type,
            "affected_limb": ses.affected_limb,
            "started_at": ses.started_at.isoformat(),
            "ended_at": ses.ended_at.isoformat() if ses.ended_at else None,
            "duration_s": duration_s,
            "data_source": ses.data_source,
            "status": ses.status,
            "notes": ses.notes,
        }

        snapshot = build_performance_report_snapshot(
            session_info=session_info,
            full_metrics=full_map,
            repetitions=reps,
            data_quality=data_quality,
            plan=plan_dict,
            targets=targets,
            baseline_result=baseline_res,
            performance_score=perf_score,
            anomalies=anomalies,
            classification=classification,
            predictions=predictions,
        )

        target_cfg_ver = (
            plan_dict["target_config_version"] if plan_dict is not None else "no-plan-configured"
        )
        now = utc_now()
        report_row = PerformanceReport(
            session_id=ses.id,
            patient_id=ses.patient_id,
            report_version=REPORT_VERSION,
            scoring_config_version=perf_score.config_version,
            baseline_version=baseline_res.baseline.baseline_version,
            target_config_version=target_cfg_ver,
            overall_score=perf_score.overall_score,
            score_category=perf_score.category_code,
            data_quality_status=dq_status,
            report_snapshot=snapshot,
            review_status="unreviewed",
            generated_at=now,
        )
        self.report_repo.add(report_row)
        self.db.commit()
        self.db.refresh(report_row)
        return report_row
