"""Live WebSocket session streaming backed by sensor simulator / recorded dataset + processing."""

from __future__ import annotations

import asyncio
import uuid
from datetime import UTC, datetime
from typing import Any

from processing.benchmarks import generate_analytical_sinusoidal_reference
from sensor_simulator.exporters import stream_to_records
from sensor_simulator.generators import simulate
from sensor_simulator.scenarios import SCENARIOS, build_config
from sqlalchemy.orm import Session

from app.core.exceptions import ValidationDomainError
from app.repositories.plan_repo import ExercisePlanRepository
from app.repositories.session_repo import SessionRepository
from app.schemas.sensor import SensorSampleBatchIn, SensorSampleIn
from app.schemas.session import SessionUpdate
from app.services.analytics_service import AnalyticsService
from app.services.ml_service import MLService
from app.services.performance_report_service import PerformanceReportService
from app.services.processing_service import ProcessingService
from app.services.sensor_ingestion_service import SensorIngestionService
from app.services.session_service import SessionService
from processing import ExerciseTargets, LiveMovementProcessor


def _build_records(
    *,
    session_id: uuid.UUID,
    affected_limb: str,
    started_at: datetime,
    source: str,
    scenario: str,
    sampling_rate_hz: float,
    repetitions: int | None,
    targets: ExerciseTargets,
) -> list[dict[str, Any]]:
    if source == "recorded_dataset":
        cycles = repetitions or targets.target_repetitions
        samples, _, _ = generate_analytical_sinusoidal_reference(
            fs_hz=sampling_rate_hz,
            cycles=max(1, cycles),
            cycle_period_s=targets.target_rep_duration_s,
            min_angle_deg=targets.target_min_extension_deg,
            max_angle_deg=targets.target_max_flexion_deg,
        )
        # Ensure timestamps and limb_side match the active session cleanly.
        t0 = started_at.astimezone(UTC)
        dt_ms = round(1000.0 / sampling_rate_hz)
        out: list[dict[str, Any]] = []
        for s in samples:
            seq = int(s["sequence_number"])
            ts_ms = int(s["device_timestamp_ms"])
            rec = dict(s)
            rec["limb_side"] = affected_limb
            rec["data_source"] = "recorded_dataset"
            rec["captured_at"] = (
                datetime.fromtimestamp(t0.timestamp() + (seq * dt_ms) / 1000.0, tz=UTC)
            ).isoformat()
            rec["device_timestamp_ms"] = ts_ms
            out.append(rec)
        out.sort(key=lambda r: (r["device_timestamp_ms"], r["sensor_segment"]))
        return out

    sc = scenario if scenario in SCENARIOS else "normal"
    cfg_kwargs: dict[str, Any] = {
        "scenario": sc,
        "sampling_rate_hz": sampling_rate_hz,
        "affected_limb": affected_limb,
        "start_time": started_at,
        "seed": int(session_id.int % 100_000),
    }
    if sc == "normal":
        cfg_kwargs["repetitions"] = repetitions or targets.target_repetitions
        cfg_kwargs["max_flexion_deg"] = targets.target_max_flexion_deg
        cfg_kwargs["extension_angle_deg"] = targets.target_min_extension_deg
    elif repetitions is not None:
        cfg_kwargs["repetitions"] = repetitions

    sim_res = simulate(build_config(**cfg_kwargs))
    records: list[dict[str, Any]] = []
    for st in sim_res.streams:
        if st.limb_side == affected_limb:
            records.extend(stream_to_records(st, session_id=str(session_id)))
    records.sort(key=lambda r: (r["device_timestamp_ms"], r["sensor_segment"]))
    return records


def _chunk_by_time_step(records: list[dict[str, Any]], samples_per_segment: int = 8) -> list[list[dict[str, Any]]]:
    chunk_size = max(2, samples_per_segment * 2)
    return [records[i : i + chunk_size] for i in range(0, len(records), chunk_size)]


class LiveSessionCoordinator:
    """Paces simulated/recorded IMU batches into PostgreSQL & streams live processed kinematics."""

    def __init__(self, db: Session, session_id: uuid.UUID) -> None:
        self.db = db
        self.session_id = session_id
        self.session_obj = SessionRepository(db).get_by_id(session_id)
        if self.session_obj is None:
            raise ValueError(f"Session {session_id} not found")

        plan = (
            ExercisePlanRepository(db).get_by_id(self.session_obj.exercise_plan_id)
            if self.session_obj.exercise_plan_id is not None
            else ExercisePlanRepository(db).get_active_for_patient(self.session_obj.patient_id)
        )
        self.targets = (
            ExerciseTargets(
                target_repetitions=plan.target_repetitions,
                target_rom_deg=plan.target_rom_deg,
                target_max_flexion_deg=plan.target_max_flexion_deg,
                target_min_extension_deg=plan.target_min_extension_deg,
                target_rep_duration_s=plan.target_rep_duration_s,
            )
            if plan is not None
            else ExerciseTargets()
        )
        self.processor = LiveMovementProcessor(
            limb_side=self.session_obj.affected_limb,
            targets=self.targets,
        )

    async def prepare_chunks(
        self,
        *,
        source: str = "simulator",
        scenario: str = "normal",
        sampling_rate_hz: float = 25.0,
        repetitions: int | None = None,
    ) -> list[list[dict[str, Any]]]:
        records = await asyncio.to_thread(
            _build_records,
            session_id=self.session_id,
            affected_limb=self.session_obj.affected_limb,
            started_at=self.session_obj.started_at,
            source=source,
            scenario=scenario,
            sampling_rate_hz=sampling_rate_hz,
            repetitions=repetitions,
            targets=self.targets,
        )
        return _chunk_by_time_step(records, samples_per_segment=8)

    def process_chunk(self, chunk: list[dict[str, Any]]) -> dict[str, Any]:
        # 1. Persist raw IMU readings through the standard Phase 2 ingestion service.
        batch_models = [SensorSampleIn.model_validate(item) for item in chunk]
        SensorIngestionService(self.db).ingest_batch(
            self.session_id,
            SensorSampleBatchIn(samples=batch_models),
        )
        # 2. Compute live processed kinematics & movement guidance from buffered samples.
        snap = self.processor.ingest_chunk(chunk)
        return snap.to_dict()

    def finalize_and_summarize(self, *, interrupted: bool = False) -> dict[str, Any]:
        _, completed_ev = self.processor.finalize()
        ses_svc = SessionService(self.db)
        current = ses_svc.get_session(self.session_id)

        if self.processor.last_result is None and interrupted:
            if current.status == "active":
                ses_svc.update_session(self.session_id, SessionUpdate(status="cancelled"))
            return {
                "type": "session_complete",
                "completed_cleanly": False,
                "final_feedback": completed_ev,
                "warning": "Session stopped before minimum calibration samples were collected.",
                "summary": None,
            }

        if current.status == "active":
            ses_svc.update_session(self.session_id, SessionUpdate(status="completed"))

        # Run full Phase 4 processing + Phase 5 ML baseline/anomalies/experimental prediction.
        ProcessingService(self.db).process_session(self.session_id)
        ml_svc = MLService(self.db)
        ml_svc.detect_session_anomalies(self.session_id)
        try:
            ml_svc.generate_patient_predictions(current.patient_id)
        except ValidationDomainError:
            pass

        summary = AnalyticsService(self.db).build_session_summary(self.session_id)
        report = PerformanceReportService(self.db).get_or_generate_for_session(
            self.session_id, regenerate=True
        )
        return {
            "type": "session_complete",
            "completed_cleanly": True,
            "final_feedback": completed_ev,
            "performance_report_id": str(report.id),
            "summary": summary.model_dump(mode="json"),
        }
