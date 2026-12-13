"""KneePulse AI independent AI/ML engine (baselines, anomalies, classification, experimental prediction)."""

MODEL_VERSION = "0.1.0"

from ml.anomaly import (
    DetectedAnomaly,
    MovementAnomalyDetector,
    SessionComparison,
    SessionMetricDelta,
    compare_sessions,
)
from ml.baseline import (
    ComparableBaselineResult,
    ExcludedBaselineSession,
    FeatureBaseline,
    PatientBaseline,
    PersonalisedBaselineEngine,
)
from ml.classification import (
    ClassificationEvaluation,
    MovementClassifier,
)
from ml.features import (
    CORE_MOVEMENT_FEATURES,
    InsufficientFeatureDataError,
    SessionFeatureVector,
    SymptomFeatures,
    extract_session_features,
)
from ml.prediction import (
    EXPERIMENTAL_DISCLAIMER,
    ExperimentalPerformancePredictor,
    PredictionOutput,
    TemporalEvalMetrics,
    build_temporal_dataset,
)

__all__ = [
    "CORE_MOVEMENT_FEATURES",
    "EXPERIMENTAL_DISCLAIMER",
    "MODEL_VERSION",
    "ClassificationEvaluation",
    "ComparableBaselineResult",
    "DetectedAnomaly",
    "ExcludedBaselineSession",
    "ExperimentalPerformancePredictor",
    "FeatureBaseline",
    "InsufficientFeatureDataError",
    "MovementAnomalyDetector",
    "MovementClassifier",
    "PatientBaseline",
    "PersonalisedBaselineEngine",
    "PredictionOutput",
    "SessionComparison",
    "SessionFeatureVector",
    "SessionMetricDelta",
    "SymptomFeatures",
    "TemporalEvalMetrics",
    "build_temporal_dataset",
    "compare_sessions",
    "extract_session_features",
]
