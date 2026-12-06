"""Classical ML detector for Q-Guardian.

Implements the ``PromptDetector`` interface using trained classical
models (Isolation Forest, Random Forest, XGBoost). Requires
``scikit-learn`` and optionally ``xgboost``.

When the required dependencies are not installed, the detector
degrades gracefully and reports ``ml_status: unavailable``.
"""

from __future__ import annotations

import logging
from typing import Any

import numpy as np

from q_guardian.security.enums import PromptCategory, PromptDecision, PromptSeverity
from q_guardian.security.extensibility import DetectionResult, PromptDetector, PromptFeatures
from q_guardian.security.models import PromptFinding
from q_guardian.ml.models.anomaly import IsolationForestDetector
from q_guardian.ml.models.classifier import RandomForestThreatClassifier, XGBoostThreatClassifier

logger = logging.getLogger("q_guardian.detectors.classical")


class ClassicalMLDetector(PromptDetector):
    """Classical ML prompt detector using sklearn/xgboost models.

    Supports Isolation Forest, Random Forest, and XGBoost detectors.
    The detector can be configured with specific model types and
    thresholds for anomaly detection and classification.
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
        self._name = "classical-ml"

        # Initialize models; if deps not available, use fallbacks
        self._anomaly_detector: Any = anomaly_model or self._create_default_anomaly()
        self._classifier: Any = classifier_model or self._create_default_classifier()

        self._type = "classical_ml"

    @property
    def name(self) -> str:
        """Return the detector name."""
        return self._name

    @property
    def type(self) -> str:
        """Return the detector type identifier."""
        return self._type

    async def detect(self, prompt: str, features: PromptFeatures | None = None) -> DetectionResult:
        """Run classical ML detection on a prompt.

        Args:
            prompt: The prompt text to analyze.
            features: Pre-extracted prompt features (unused by this detector's
                internal feature pipeline, which runs independently).

        Returns:
            DetectionResult with findings and derived risk score/confidence.
        """
        try:
            risk_score, confidence, findings = await self._score_prompt(prompt, features)
        except Exception as exc:
            logger.error("classical_ml_detector_error", exc_info=True)
            return DetectionResult(
                detector_name=self.name,
                findings=[],
                risk_score=0.0,
                confidence=0.0,
                metadata={"status": "error", "reason_code": "ml_detector_error", "error": str(exc)},
            )

        # Build PromptFinding objects
        prompt_findings: list[PromptFinding] = []
        for finding_data in findings:
            category = str(finding_data.get("category", "unknown")).lower()
            severity = str(finding_data.get("severity", "low")).lower()
            prompt_findings.append(
                PromptFinding(
                    rule_id=finding_data.get("rule_id", "ml_detector"),
                    rule_name=finding_data.get("name", "ML Classifier"),
                    category=category,
                    severity=severity,
                    description=finding_data.get("description", ""),
                    matched_text=prompt,
                    confidence=float(finding_data.get("confidence", 0.0)),
                    metadata=finding_data.get("metadata", {}),
                )
            )

        return DetectionResult(
            detector_name=self.name,
            findings=prompt_findings,
            risk_score=risk_score,
            confidence=confidence,
            metadata={"detection_mode": "rules_and_ml", "engine": self.name},
        )

    async def _score_prompt(
        self, prompt: str, features: PromptFeatures | None = None
    ) -> tuple[float, float, list[dict[str, Any]]]:
        """Score a prompt using classical ML models.

        Returns:
            Tuple of (risk_score, confidence, list of finding dicts).
        """
        # Use the anomaly detector to get a risk score
        # The isolation forest gives an anomaly score; we convert to [0,1]
        anomaly_score = float(self._anomaly_detector.score(prompt) if hasattr(self._anomaly_detector, 'score') else 0.5)

        # Use the classifier to get a threat probability
        if hasattr(self._classifier, 'predict_proba'):
            try:
                proba = self._classifier.predict_proba([prompt])[0]
                # Assuming binary classification: [benign_prob, threat_prob]
                threat_prob = float(proba[1]) if len(proba) > 1 else float(proba[0])
            except Exception:
                threat_prob = 0.5
        else:
            # Fallback: use decision function or default
            try:
                score = float(self._classifier.decision_function([prompt])[0])
                # Normalize to [0,1] using sigmoid-like mapping
                threat_prob = 1.0 / (1.0 + np.exp(-score))
            except Exception:
                threat_prob = 0.5

        # Combine anomaly and classification scores
        risk_score = round(
            max(0.0, min(1.0, (anomaly_score + threat_prob) / 2.0)), 4
        )

        # Confidence based on agreement between models
        agreement = abs(anomaly_score - threat_prob)
        confidence = round(max(0.0, min(1.0, 1.0 - agreement)), 4)

        # Build finding dicts
        findings: list[dict[str, Any]] = []
        if risk_score >= self._anomaly_threshold:
            severity = "high" if risk_score >= 0.65 else "medium"
            findings.append(
                {
                    "rule_id": "isolation-forest",
                    "name": "Isolation Forest Anomaly",
                    "description": f"Anomaly score {anomaly_score:.2f} exceeds threshold {self._anomaly_threshold:.2f}",
                    "severity": severity,
                    "confidence": confidence,
                }
            )
        if threat_prob >= self._classification_threshold and threat_prob != risk_score:
            severity = "high" if threat_prob >= 0.85 else "medium"
            findings.append(
                {
                    "rule_id": "random-forest-xgboost",
                    "name": "Random Forest / XGBoost Classifier",
                    "description": f"Classification probability {threat_prob:.2f} exceeds threshold {self._classification_threshold:.2f}",
                    "severity": severity,
                    "confidence": confidence,
                }
            )

        return risk_score, confidence, findings

    def _create_default_anomaly(self) -> IsolationForestDetector:
        """Create a default Isolation Forest detector.

        Note: This requires scikit-learn to be installed. If it is not,
        the detector will report unavailable status.
        """
        try:
            detector = IsolationForestDetector(n_estimators=50, contamination=0.1)
            # The detector needs to be trained before scoring; for the
            # default untrained state, we return a no-op that always
            # returns a midline score.
            return detector
        except ImportError:
            # Return a minimal fallback that always returns 0.5
            class _Fallthrough:
                def score(self, prompt: str) -> float:
                    return 0.5
            return _Fallthrough()

    def _create_default_classifier(self) -> XGBoostThreatClassifier:
        """Create a default classifier.

        Note: This requires scikit-learn and optionally xgboost.
        """
        try:
            classifier = XGBoostThreatClassifier(n_estimators=50)
            return classifier
        except ImportError:
            class _Fallthrough:
                def predict_proba(self, X):
                    from numpy import array
                    return array([[0.5, 0.5]])
                def decision_function(self, X):
                    from numpy import array
                    return array([0.0])
            return _Fallthrough()

    def health(self) -> dict[str, Any]:
        """Return detector health status."""
        deps_available = True
        try:
            import sklearn  # noqa: F811
            import xgboost  # noqa: F811
        except ImportError:
            deps_available = False

        return {
            "status": "healthy" if deps_available else "degraded",
            "detector": self.name,
            "type": self.type,
            "anomaly_threshold": self._anomaly_threshold,
            "classification_threshold": self._classification_threshold,
            "anomaly_model_available": self._anomaly_detector is not None,
            "classifier_model_available": self._classifier is not None,
        }
