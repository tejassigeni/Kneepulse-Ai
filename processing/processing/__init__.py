"""KneePulse AI independent two-IMU signal-processing package."""

ALGORITHM_VERSION = "0.1.0"

from processing.feedback import FeedbackEvent, MovementFeedbackEngine
from processing.models import (
    CalibrationResult,
    MetricRecord,
    OrientationSeries,
    ProcessingConfig,
    RepetitionMetrics,
    SessionProcessingResult,
    ValidationReport,
)
from processing.pipeline import process_raw_samples
from processing.scoring import (
    ExercisePerformanceScore,
    ExerciseTargets,
    ScoreComponent,
    compute_exercise_performance_score,
)
from processing.streaming import LiveMovementProcessor, LiveTelemetrySnapshot
from processing.validation import SignalValidationError

__all__ = [
    "ALGORITHM_VERSION",
    "CalibrationResult",
    "ExercisePerformanceScore",
    "ExerciseTargets",
    "FeedbackEvent",
    "LiveMovementProcessor",
    "LiveTelemetrySnapshot",
    "MetricRecord",
    "MovementFeedbackEngine",
    "OrientationSeries",
    "ProcessingConfig",
    "RepetitionMetrics",
    "ScoreComponent",
    "SessionProcessingResult",
    "SignalValidationError",
    "ValidationReport",
    "compute_exercise_performance_score",
    "process_raw_samples",
]
