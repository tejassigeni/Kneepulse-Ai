"""Incremental stream processor running the real signal pipeline on live IMU chunks."""

from __future__ import annotations

from dataclasses import asdict, dataclass

import numpy as np

from processing.feedback import MovementFeedbackEngine
from processing.models import ProcessingConfig, SessionProcessingResult
from processing.pipeline import process_raw_samples
from processing.scoring import ExerciseTargets
from processing.validation import SignalValidationError


@dataclass
class LiveTelemetrySnapshot:
    """Real-time telemetry state derived from buffered raw IMU samples."""

    timestamp_s: float
    elapsed_s: float
    knee_angle_deg: float
    knee_velocity_dps: float
    phase: str  # "calibrating" | "rest" | "flexion" | "extension" | "paused"
    repetition_count: int
    current_rep_duration_s: float
    measured_rom_deg: float
    max_flexion_deg: float
    min_extension_deg: float
    movement_speed_dps: float
    consistency_score: float
    data_quality: dict
    calibration: dict
    feedback: list[dict]

    def to_dict(self) -> dict:
        return asdict(self)


class LiveMovementProcessor:
    """Consumes incremental raw IMU contract-v1.0 chunks and produces live kinematics."""

    def __init__(
        self,
        *,
        limb_side: str = "right",
        targets: ExerciseTargets | None = None,
        config: ProcessingConfig | None = None,
    ) -> None:
        self.limb_side = limb_side
        self.targets = targets or ExerciseTargets()
        self.config = config or ProcessingConfig()
        self.feedback_engine = MovementFeedbackEngine(self.targets)
        self._buffer: list[dict] = []
        self._last_result: SessionProcessingResult | None = None
        self._paused = False
        self._latest_snapshot: LiveTelemetrySnapshot | None = None

    @property
    def buffered_sample_count(self) -> int:
        return len(self._buffer)

    @property
    def last_result(self) -> SessionProcessingResult | None:
        return self._last_result

    @property
    def feedback_history(self) -> list[dict]:
        return [e.to_dict() for e in self.feedback_engine.history]

    def set_paused(self, paused: bool) -> LiveTelemetrySnapshot | None:
        self._paused = paused
        if self._latest_snapshot is not None:
            self._latest_snapshot.phase = "paused" if paused else self._latest_snapshot.phase
        return self._latest_snapshot

    def ingest_chunk(self, chunk: list[dict]) -> LiveTelemetrySnapshot:
        """Append raw IMU samples (thigh + shank) and run the signal-processing pipeline."""
        self._buffer.extend(chunk)

        thigh_n = sum(
            1
            for s in self._buffer
            if s.get("sensor_segment") == "thigh" and s.get("limb_side") == self.limb_side
        )
        shank_n = sum(
            1
            for s in self._buffer
            if s.get("sensor_segment") == "shank" and s.get("limb_side") == self.limb_side
        )

        # Estimate elapsed time from device_timestamp_ms for pre-calibration ticks
        timestamps = [
            int(s["device_timestamp_ms"])
            for s in self._buffer
            if s.get("limb_side") == self.limb_side and "device_timestamp_ms" in s
        ]
        elapsed_s = ((max(timestamps) - min(timestamps)) / 1000.0) if len(timestamps) >= 2 else 0.0

        min_req = self.config.min_samples_per_segment
        if thigh_n < min_req or shank_n < min_req:
            snap = LiveTelemetrySnapshot(
                timestamp_s=round(elapsed_s, 3),
                elapsed_s=round(elapsed_s, 3),
                knee_angle_deg=float(self.config.reference_knee_angle_deg or 90.0),
                knee_velocity_dps=0.0,
                phase="paused" if self._paused else "calibrating",
                repetition_count=0,
                current_rep_duration_s=0.0,
                measured_rom_deg=0.0,
                max_flexion_deg=90.0,
                min_extension_deg=90.0,
                movement_speed_dps=0.0,
                consistency_score=100.0,
                data_quality={
                    "status": "calibrating",
                    "dropped_pct": 0.0,
                    "sampling_rate_hz": 0.0,
                    "sample_count": thigh_n + shank_n,
                },
                calibration={
                    "is_calibrated": False,
                    "thigh_status": f"buffering ({thigh_n}/{min_req})",
                    "shank_status": f"buffering ({shank_n}/{min_req})",
                },
                feedback=[],
            )
            self._latest_snapshot = snap
            return snap

        try:
            res = process_raw_samples(
                self._buffer,
                limb_side=self.limb_side,
                config=self.config,
                targets=self.targets,
            )
        except SignalValidationError as exc:
            ev = self.feedback_engine._emit(
                "sensor_unstable",
                "warning",
                "Sensor readings unstable",
                elapsed_s,
                str(exc),
            )
            snap = LiveTelemetrySnapshot(
                timestamp_s=round(elapsed_s, 3),
                elapsed_s=round(elapsed_s, 3),
                knee_angle_deg=90.0,
                knee_velocity_dps=0.0,
                phase="calibrating",
                repetition_count=0,
                current_rep_duration_s=0.0,
                measured_rom_deg=0.0,
                max_flexion_deg=90.0,
                min_extension_deg=90.0,
                movement_speed_dps=0.0,
                consistency_score=0.0,
                data_quality={
                    "status": "unstable",
                    "dropped_pct": 0.0,
                    "sampling_rate_hz": 0.0,
                    "sample_count": thigh_n + shank_n,
                },
                calibration={
                    "is_calibrated": False,
                    "thigh_status": "error",
                    "shank_status": "error",
                },
                feedback=[ev.to_dict()],
            )
            self._latest_snapshot = snap
            return snap

        self._last_result = res
        orient = res.orientation
        cur_t = float(orient.time_s[-1])
        cur_angle = float(orient.knee_flexion_deg[-1])
        cur_vel = float(orient.knee_velocity_dps[-1])

        if self._paused:
            phase = "paused"
        elif cur_vel <= -self.config.active_speed_threshold_dps:
            phase = "extension"
        elif cur_vel >= self.config.active_speed_threshold_dps:
            phase = "flexion"
        else:
            phase = "rest"

        rep_count = len(res.repetitions)
        last_rep_end = res.repetitions[-1].t_end_s if res.repetitions else self.config.lead_in_window_s
        if phase in ("flexion", "extension"):
            current_rep_dur = max(0.0, cur_t - last_rep_end)
        else:
            current_rep_dur = (
                res.repetitions[-1].total_duration_s if res.repetitions else 0.0
            )

        measured_rom = float(res.summary_metrics.get("overall_rom_deg", 0.0))
        max_flex = float(res.summary_metrics.get("max_flexion_deg", cur_angle))
        min_ext = float(res.summary_metrics.get("min_extension_deg", cur_angle))
        consistency = float(res.summary_metrics.get("consistency_score", 100.0))
        pause_count = round(res.summary_metrics.get("pause_count", 0.0))

        dropped = res.validation.dropped_sample_pct
        quality_status = "good" if dropped <= 2.0 and res.validation.gap_count == 0 else (
            "fair" if dropped <= 8.0 else "degraded"
        )
        cal_ok = (
            res.thigh_calibration.static_sample_count > 0
            and res.shank_calibration.static_sample_count > 0
        )

        new_feedback = self.feedback_engine.evaluate_step(
            timestamp_s=cur_t,
            phase=phase,
            knee_angle_deg=cur_angle,
            knee_velocity_dps=cur_vel,
            measured_rom_deg=measured_rom,
            repetitions=res.repetitions,
            validation=res.validation,
            pause_count=pause_count,
        )

        # Average magnitude of recent active velocity for clean speed display
        recent_speed = float(np.mean(np.abs(orient.knee_velocity_dps[-min(15, orient.knee_velocity_dps.size) :])))

        snap = LiveTelemetrySnapshot(
            timestamp_s=round(cur_t, 3),
            elapsed_s=round(cur_t, 3),
            knee_angle_deg=round(cur_angle, 2),
            knee_velocity_dps=round(cur_vel, 2),
            phase=phase,
            repetition_count=rep_count,
            current_rep_duration_s=round(current_rep_dur, 2),
            measured_rom_deg=round(measured_rom, 2),
            max_flexion_deg=round(max_flex, 2),
            min_extension_deg=round(min_ext, 2),
            movement_speed_dps=round(recent_speed, 2),
            consistency_score=round(consistency, 1),
            data_quality={
                "status": quality_status,
                "dropped_pct": round(dropped, 2),
                "sampling_rate_hz": round(res.validation.estimated_fs_hz, 1),
                "sample_count": thigh_n + shank_n,
            },
            calibration={
                "is_calibrated": cal_ok,
                "thigh_static_samples": res.thigh_calibration.static_sample_count,
                "shank_static_samples": res.shank_calibration.static_sample_count,
                "thigh_status": "calibrated" if res.thigh_calibration.static_sample_count > 0 else "fallback",
                "shank_status": "calibrated" if res.shank_calibration.static_sample_count > 0 else "fallback",
            },
            feedback=[ev.to_dict() for ev in new_feedback],
        )
        self._latest_snapshot = snap
        return snap

    def finalize(self) -> tuple[SessionProcessingResult | None, dict]:
        """Emit terminal completion feedback event and return final processing result."""
        t_final = self._latest_snapshot.elapsed_s if self._latest_snapshot else 0.0
        reps = len(self._last_result.repetitions) if self._last_result else 0
        done_ev = self.feedback_engine.mark_completed(timestamp_s=t_final, rep_count=reps)
        return self._last_result, done_ev.to_dict()
