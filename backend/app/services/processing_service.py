"""Service orchestrating signal processing on stored raw session samples."""

import uuid

from sqlalchemy.orm import Session

from app.core.exceptions import NotFoundError, ValidationDomainError
from app.db.models import ProcessedSessionMetric, utc_now
from app.repositories.analytics_repo import AnalyticsRepository
from app.repositories.sensor_repo import SensorSampleRepository
from app.repositories.session_repo import SessionRepository
from app.schemas.analytics import SessionProcessRequest, SessionProcessResponse
from processing import ProcessingConfig, SignalValidationError, process_raw_samples


class ProcessingService:
    def __init__(self, db: Session) -> None:
        self.db = db
        self.session_repo = SessionRepository(db)
        self.sensor_repo = SensorSampleRepository(db)
        self.analytics_repo = AnalyticsRepository(db)

    def process_session(
        self,
        session_id: uuid.UUID,
        request: SessionProcessRequest | None = None,
    ) -> SessionProcessResponse:
        session_obj = self.session_repo.get_by_id(session_id)
        if session_obj is None:
            raise NotFoundError(f"Rehabilitation session '{session_id}' not found.")

        limb_side = request.limb_side if request and request.limb_side else session_obj.affected_limb
        raw_samples = self.sensor_repo.list_all_for_session(session_id, limb_side=limb_side)

        cfg = ProcessingConfig()
        if request is not None:
            if request.lowpass_cutoff_hz is not None:
                cfg.lowpass_cutoff_hz = request.lowpass_cutoff_hz
            if request.reference_knee_angle_deg is not None:
                cfg.reference_knee_angle_deg = request.reference_knee_angle_deg

        try:
            result = process_raw_samples(raw_samples, limb_side=limb_side, config=cfg)
        except SignalValidationError as exc:
            raise ValidationDomainError(str(exc)) from exc

        now = utc_now()
        metric_rows = [
            ProcessedSessionMetric(
                session_id=session_id,
                metric_name=rec.metric_name,
                metric_value=rec.metric_value,
                unit=rec.unit,
                measurement_window=rec.measurement_window,
                algorithm_version=rec.algorithm_version,
                calculated_at=now,
                metadata_json=rec.metadata,
            )
            for rec in result.metric_records
        ]

        self.analytics_repo.replace_session_metrics(session_id, metric_rows)
        self.db.commit()
        for row in metric_rows:
            self.db.refresh(row)

        return SessionProcessResponse(
            session_id=session_id,
            limb_side=result.limb_side,  # type: ignore[arg-type]
            algorithm_version=result.algorithm_version,
            validation=result.validation.to_dict(),
            thigh_calibration=result.thigh_calibration.to_dict(),
            shank_calibration=result.shank_calibration.to_dict(),
            repetitions=[rep.to_dict() for rep in result.repetitions],
            summary_metrics=result.summary_metrics,
            metrics=metric_rows,
        )
