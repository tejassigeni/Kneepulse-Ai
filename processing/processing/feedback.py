"""Real-time non-clinical movement guidance and feedback engine."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Literal

from processing.models import RepetitionMetrics, ValidationReport
from processing.scoring import ExerciseTargets

FeedbackSeverity = Literal["info", "positive", "attention", "warning"]


@dataclass(frozen=True)
class FeedbackEvent:
    """User-readable guidance message derived strictly from processed kinematics."""

    code: str
    severity: FeedbackSeverity
    message: str
    timestamp_s: float
    detail: str | None = None

    def to_dict(self) -> dict:
        return asdict(self)


class MovementFeedbackEngine:
    """Stateful evaluator emitting plain-language movement & sensor quality feedback.

    Does not diagnose, treat, or prescribe exercises.
    """

    def __init__(self, targets: ExerciseTargets | None = None) -> None:
        self.targets = targets or ExerciseTargets()
        self._movement_started = False
        self._last_phase: str | None = None
        self._last_rep_count = 0
        self._last_pause_count = 0
        self._target_rom_announced = False
        self._last_speed_var_t: float = -10.0
        self._last_unstable_t: float = -10.0
        self._history: list[FeedbackEvent] = []

    @property
    def history(self) -> list[FeedbackEvent]:
        return list(self._history)

    def _emit(
        self,
        code: str,
        severity: FeedbackSeverity,
        message: str,
        timestamp_s: float,
        detail: str | None = None,
    ) -> FeedbackEvent:
        ev = FeedbackEvent(
            code=code,
            severity=severity,
            message=message,
            timestamp_s=round(float(timestamp_s), 2),
            detail=detail,
        )
        self._history.append(ev)
        if len(self._history) > 100:
            self._history = self._history[-100:]
        return ev

    def evaluate_step(
        self,
        *,
        timestamp_s: float,
        phase: str,
        knee_angle_deg: float,
        knee_velocity_dps: float,
        measured_rom_deg: float,
        repetitions: list[RepetitionMetrics],
        validation: ValidationReport,
        pause_count: int,
    ) -> list[FeedbackEvent]:
        """Inspect latest kinematic state and emit newly triggered guidance events."""
        emitted: list[FeedbackEvent] = []

        # 1. Sensor stability / data quality checks
        if (
            validation.dropped_sample_pct > 5.0 or validation.gap_count >= 2
        ) and timestamp_s - self._last_unstable_t >= 5.0:
            self._last_unstable_t = timestamp_s
            emitted.append(
                self._emit(
                    "sensor_unstable",
                    "warning",
                    "Sensor readings unstable",
                    timestamp_s,
                    f"Dropped {validation.dropped_sample_pct:.1f}% / gaps={validation.gap_count}.",
                )
            )

        # 2. Initial movement detection
        if not self._movement_started and abs(knee_velocity_dps) >= 6.0:
            self._movement_started = True
            emitted.append(
                self._emit(
                    "movement_detected",
                    "info",
                    "Movement detected",
                    timestamp_s,
                    f"Initial angular motion observed ({knee_angle_deg:.1f}°).",
                )
            )

        # 3. Phase transitions (flexion / extension)
        if phase in ("flexion", "extension") and phase != self._last_phase:
            self._last_phase = phase
            if phase == "flexion":
                emitted.append(
                    self._emit(
                        "flexion_phase",
                        "info",
                        "Flexion phase detected",
                        timestamp_s,
                        f"Bending toward {self.targets.target_max_flexion_deg:.0f}° target.",
                    )
                )
            else:
                emitted.append(
                    self._emit(
                        "extension_phase",
                        "info",
                        "Extension phase detected",
                        timestamp_s,
                        f"Straightening toward {self.targets.target_min_extension_deg:.0f}° target.",
                    )
                )

        # 4. Repetition completions
        rep_total = len(repetitions)
        if rep_total > self._last_rep_count:
            for r_idx in range(self._last_rep_count, rep_total):
                rep = repetitions[r_idx]
                emitted.append(
                    self._emit(
                        "rep_completed",
                        "positive",
                        "Exercise repetition completed",
                        timestamp_s,
                        (
                            f"Repetition {r_idx + 1} of {self.targets.target_repetitions} "
                            f"(ROM {rep.rom_deg:.1f}°, {rep.total_duration_s:.1f}s)."
                        ),
                    )
                )
            self._last_rep_count = rep_total

            # Speed variation check against target tempo once >= 2 reps exist
            if rep_total >= 2 and timestamp_s - self._last_speed_var_t >= 4.0:
                latest_dur = repetitions[-1].total_duration_s
                target_dur = max(self.targets.target_rep_duration_s, 0.5)
                if abs(latest_dur - target_dur) / target_dur > 0.4:
                    self._last_speed_var_t = timestamp_s
                    emitted.append(
                        self._emit(
                            "speed_variation",
                            "attention",
                            "Movement speed variation detected",
                            timestamp_s,
                            f"Latest rep duration {latest_dur:.1f}s vs target {target_dur:.1f}s.",
                        )
                    )

        # 5. Pause detection
        if pause_count > self._last_pause_count and timestamp_s - self._last_speed_var_t >= 4.0:
            self._last_pause_count = pause_count
            self._last_speed_var_t = timestamp_s
            emitted.append(
                self._emit(
                    "speed_variation",
                    "attention",
                    "Movement speed variation detected",
                    timestamp_s,
                    "Mid-repetition pause detected during motion cycle.",
                )
            )

        # 6. Configured ROM target notification
        if (
            not self._target_rom_announced
            and measured_rom_deg >= self.targets.target_rom_deg
            and rep_total >= 1
        ):
            self._target_rom_announced = True
            emitted.append(
                self._emit(
                    "target_rom_reached",
                    "positive",
                    "Configured range-of-motion target reached",
                    timestamp_s,
                    f"Measured ROM {measured_rom_deg:.1f}° (target {self.targets.target_rom_deg:.0f}°).",
                )
            )

        return emitted

    def mark_completed(self, *, timestamp_s: float, rep_count: int) -> FeedbackEvent:
        """Emit terminal session-completed guidance event."""
        return self._emit(
            "session_completed",
            "positive",
            "Session completed",
            timestamp_s,
            f"Completed {rep_count} repetition(s). Session results ready.",
        )
