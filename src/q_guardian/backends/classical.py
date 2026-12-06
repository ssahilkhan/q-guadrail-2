"""Classical backend for Q-Guardian framework.

Runs sklearn and xgboost models for classical ML inference.
Provides a uniform interface for the pipeline to execute classical
detectors regardless of the specific model library installed.

When scikit-learn and/or xgboost are not installed, the backend
degrades gracefully and reports unavailable status.
"""

from __future__ import annotations

import logging
from typing import Any, Optional, Tuple

import numpy as np

from q_guardian.core.interfaces import DetectorBackend
from q_guardian.ml.models.anomaly import IsolationForestDetector
from q_guardian.ml.models.classifier import RandomForestThreatClassifier, XGBoostThreatClassifier

logger = logging.getLogger("q_guardian.backends.classical")


class ClassicalBackend(DetectorBackend):
    """Classical ML backend for Q-Guardian.

    Runs trained sklearn (Isolation Forest, Random Forest) and/or
    xgboost models for prompt threat detection.

    The backend can be configured with specific models and thresholds.
    When the required dependencies are not available, the backend
    provides a no-op fallback that reports unavailable status.
    """

    def __init__(
        self,
        anomaly_model: Any = None,
        classifier_model: Any = None,
        anomaly_threshold: float = 0.5,
        classification_threshold: float = 0.5,
    ) -> None:
        self._anomaly_threshold = anomaly_threshold
        self._classification_threshold = classification_threshold
        self._name = "classical-backend"

        # Initialize models; if deps not available, use fallbacks
        self._anomaly_detector: Any = anomaly_model or self._create_default_anomaly()
        self._classifier: Any = classifier_model or self._create_default_classifier()

        self._type = "classical_ml"

    @property
    def name(self) -> str:
        """Return the backend name."""
        return self._name

    @property
    def type(self) -> str:
        """Return the backend type identifier."""
        return "classical_ml"

    async def detect(self, prompt: str, **kwargs: Any) -> dict[str, Any]:
        """Run classical ML detection on a prompt.

        Args:
            prompt: The prompt text to analyze.
            **kwargs: Additional arguments (e.g., features, threshold).

        Returns:
            Dictionary with ``risk_score``, ``confidence``, and ``ml_status``.
        """
        try:
            risk_score, confidence = await self._score_prompt(prompt, kwargs.get("features"))
            return {
                "risk_score": risk_score,
                "confidence": confidence,
                "ml_status": "available" if self._deps_available() else "unavailable",
                "detection_mode": "rules_and_ml",
                "backend": self.name,
                "backend_type": self.type,
            }
        except Exception as exc:
            logger.error("classical_backend_error", exc_info=True)
            return {
                "risk_score": 0.0,
                "confidence": 0.0,
                "ml_status": "unavailable",
                "detection_mode": "rules_only",
                "backend": self.name,
                "backend_type": self.type,
                "error": str(exc),
            }

    def _deps_available(self) -> bool:
        """Check if classical ML dependencies are available."""
        try:
            import sklearn  # noqa: F811
            return True
        except ImportError:
            return False

    async def _score_prompt(self, prompt: str, features: Any = None) -> Tuple[float, float]:
        """Score a prompt using classical ML models.

        Returns:
            Tuple of (risk_score, confidence) in [0, 1].
        """
        # Get anomaly score from Isolation Forest
        anomaly_score = 0.5  # default midline
        try:
            if hasattr(self._anomaly_detector, 'score') and not isinstance(
                self._anomaly_detector, type(_fallthrough())
            ):
                anomaly_score = float(self._anomaly_detector.score(prompt))
                # Isolation Forest score can be negative; map to [0,1]
                if anomaly_score < 0:
                    anomaly_score = 0.0
                elif anomaly_score > 1:
                    anomaly_score = 1.0
        except Exception:
            anomaly_score = 0.5

        # Get classification score from Random Forest / XGBoost
        classification_score = 0.5  # default midline
        try:
            if hasattr(self._classifier, 'predict_proba') and not isinstance(
                self._classifier, type(_fallthrough())
            ):
                proba = self._classifier.predict_proba([prompt])[0]
                # Assuming binary classification
                if len(proba) > 1:
                    classification_score = float(proba[1])
                else:
                    classification_score = float(proba[0])
                # Clamp to [0, 1]
                classification_score = max(0.0, min(1.0, classification_score))
        except Exception:
            classification_score = 0.5

        # Combine scores: weighted average
        risk_score = round(
            max(0.0, min(1.0, (anomaly_score * 0.4 + classification_score * 0.6))), 4
        )

        # Confidence based on score agreement
        agreement = abs(anomaly_score - classification_score)
        confidence = round(max(0.0, min(1.0, 1.0 - agreement)), 4)

        return risk_score, confidence

    def _create_default_anomaly(self) -> Any:
        """Create a default Isolation Forest detector.

        Returns a fallback that always returns 0.5 midline score.
        """
        try:
            detector = IsolationForestDetector(n_estimators=50, contamination=0.1)
            return detector
        except Exception:
            class _Fallthrough:
                def score(self, prompt: str) -> float:
                    return 0.5
            return _Fallthrough()

    def _create_default_classifier(self) -> Any:
        """Create a default classifier.

        Returns a fallback that always returns 0.5 classification score.
        """
        try:
            classifier = XGBoostThreatClassifier(n_estimators=50)
            return classifier
        except Exception:
            class _Fallthrough:
                def predict_proba(self, X):
                    from numpy import array
                    return array([[0.5, 0.5]])
                def decision_function(self, X):
                    from numpy import array
                    return array([0.0])
            return _Fallthrough()

    def health(self) -> dict[str, Any]:
        """Return backend health status."""
        deps_available = self._deps_available()
        model_available = self._anomaly_detector is not None and self._classifier is not None

        return {
            "status": "healthy" if (deps_available and model_available) else "degraded",
            "backend": self.name,
            "type": self.type,
            "anomaly_threshold": self._anomaly_threshold,
            "classification_threshold": self._classification_threshold,
            "deps_available": deps_available,
            "model_available": model_available,
        }


def _fallthrough():
    """Helper to create a fallthrough class for dep-checking."""
    class _FT:
        def score(self, prompt):
            return 0.5
        def predict_proba(self, X):
            from numpy import array
            return array([[0.5, 0.5]])
        def decision_function(self, X):
            from numpy import array
            return array([0.0])
    return _FT()
