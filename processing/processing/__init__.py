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
    DEFAULT_CATEGORY_RULES,
    SCORE_CONFIG_VERSION,
    ExercisePerformanceScore,
    ExerciseTargets,
    ScoreCategoryRule,
    ScoreComponent,
    ScoringConfig,
    compute_exercise_performance_score,
)
from processing.streaming import LiveMovementProcessor, LiveTelemetrySnapshot
from processing.validation import SignalValidationError

__all__ = [
    "ALGORITHM_VERSION",
    "DEFAULT_CATEGORY_RULES",
    "SCORE_CONFIG_VERSION",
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
    "ScoreCategoryRule",
    "ScoreComponent",
    "ScoringConfig",
    "SessionProcessingResult",
    "SignalValidationError",
    "ValidationReport",
    "compute_exercise_performance_score",
    "process_raw_samples",
]
