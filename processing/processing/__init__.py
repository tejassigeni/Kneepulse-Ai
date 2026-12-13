"""KneePulse AI independent two-IMU signal-processing package."""

ALGORITHM_VERSION = "0.1.0"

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
from processing.validation import SignalValidationError

__all__ = [
    "ALGORITHM_VERSION",
    "CalibrationResult",
    "MetricRecord",
    "OrientationSeries",
    "ProcessingConfig",
    "RepetitionMetrics",
    "SessionProcessingResult",
    "SignalValidationError",
    "ValidationReport",
    "process_raw_samples",
]
