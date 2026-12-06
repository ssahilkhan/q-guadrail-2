"""Minimal pipeline for Q-Guardian framework.

Provides a configurable pipeline that can run in several modes:
- ``rules-only``: Rule-based detection only
- ``ml-only``: Classical ML detection only
- ``qml-only``: Quantum ML detection only (if backend available)
- ``hybrid``: All layers fused together (default)

The minimal pipeline is suitable for resource-constrained deployments
or when only specific detection layers are desired.

Usage (with sys.path.insert(0, 'src')):
    from q_guardian.pipelines.minimal import MinimalPipeline

Important: This module uses lazy imports to avoid namespace collisions
with the q_guardian package __init__.py. All q_guardian.* imports
happen inside method bodies, not at module level.
"""

from __future__ import annotations

import logging
from typing import Any, Dict, List, Optional, Union

logger = logging.getLogger("q_guardian.pipelines.minimal")


def _extract_risk_score(result: Union[Dict[str, Any], "DetectionResult"]) -> float:
    """Extract risk_score from a detection result (dict or DetectionResult)."""
    if isinstance(result, dict):
        return result.get("risk_score", 0.0)
    return result.risk_score


def _extract_confidence(result: Union[Dict[str, Any], "DetectionResult"]) -> float:
    """Extract confidence from a detection result (dict or DetectionResult)."""
    if isinstance(result, dict):
        return result.get("confidence", 0.0)
    return result.confidence


def _extract_ml_status(result: Union[Dict[str, Any], "DetectionResult"]) -> str:
    """Extract ml_status from a detection result (dict or DetectionResult)."""
    if isinstance(result, dict):
        return result.get("ml_status", "unavailable")
    return getattr(result, "ml_status", "unavailable")


def _extract_detection_mode(result: Union[Dict[str, Any], "DetectionResult"]) -> str:
    """Extract detection_mode from a detection result (dict or DetectionResult)."""
    if isinstance(result, dict):
        return result.get("detection_mode", "rules-only")
    return getattr(result, "detection_mode", "rules-only")


def _extract_findings(result: Union[Dict[str, Any], "DetectionResult"]) -> List[Dict[str, Any]]:
    """Extract findings from a detection result (dict or DetectionResult)."""
    if isinstance(result, dict):
        return result.get("findings", [])
    return getattr(result, "findings", [])


class MinimalPipeline:
    """Minimal detection pipeline with configurable mode.

    Supports the following modes:
    - ``rules-only``: Rule-based detection only (no ML dependencies)
    - ``ml-only``: Classical ML detection only (requires scikit-learn/xgboost)
    - ``qml-only``: Quantum ML detection only (requires PennyLane/Qiskit)
    - ``hybrid``: All available layers fused together

    The pipeline mode is configured at construction time and cannot
    be changed at runtime (for simplicity; dynamic mode switching
    can be achieved by creating separate pipeline instances).
    """

    def __init__(
        self,
        mode: str = "rules-only",
        anomaly_threshold: float = 0.5,
        classification_threshold: float = 0.5,
        quantum_backend: str = "auto",
        quantum_feature_count: int = 5,
        shots: int = 128,
    ) -> None:
        self._mode = mode
        self._anomaly_threshold = anomaly_threshold
        self._classification_threshold = classification_threshold
        self._quantum_backend = quantum_backend
        self._quantum_feature_count = quantum_feature_count
        self._shots = shots
        self._name = "minimal-pipeline"

    @property
    def name(self) -> str:
        """Return the pipeline name."""
        return self._name

    async def run(self, prompt: str, **kwargs: Any) -> Dict[str, Any]:
        """Run the minimal pipeline on a prompt.

        Args:
            prompt: The prompt text to analyze.
            **kwargs: Additional arguments.

        Returns:
            Dictionary with detection results.
        """
        mode = self._mode

        # Lazy imports
        from q_guardian.detectors.rule import RuleDetector  # type: ignore
        from q_guardian.backends.classical import ClassicalBackend  # type: ignore
        from q_guardian.backends.quantum import QuantumBackend  # type: ignore

        # Stage 1: Rule-based analysis (always runs in all modes)
        logger.debug(
            "minimal_pipeline_stage_1_rules", mode=mode, prompt=prompt[:50]
        )
        rule_detector = RuleDetector()
        rule_result = await rule_detector.detect(prompt)
        # rule_result can be dict or DetectionResult
        risk_score = _extract_risk_score(rule_result)
        confidence = _extract_confidence(rule_result)
        ml_status = _extract_ml_status(rule_result)
        detection_mode = _extract_detection_mode(rule_result)

        # Stage 2: Mode-specific processing
        if mode == "rules-only":
            # Rules only; no ML running
            ml_status = "not_configured"
            detection_mode = "rules-only"
            # Return rule result
            return {
                "risk_score": risk_score,
                "confidence": confidence,
                "ml_status": ml_status,
                "detection_mode": detection_mode,
                "findings": _extract_findings(rule_result),
                "backend": "minimal-pipeline",
                "pipeline_mode": "rules-only",
            }

        # mode is "ml-only", "qml-only", or "hybrid"
        # Initialize backends
        classical_backend = ClassicalBackend(
            anomaly_threshold=self._anomaly_threshold,
            classification_threshold=self._classification_threshold,
        )
        quantum_backend = QuantumBackend(
            backend=self._quantum_backend,
            quantum_feature_count=self._quantum_feature_count,
            shots=self._shots,
        )

        # Stage 2: Classical ML inference
        if mode in ("ml-only", "hybrid"):
            logger.debug("minimal_pipeline_stage_2_ml", mode=mode)
            classical_result = await classical_backend.detect(prompt)
            classical_ml_status = _extract_ml_status(classical_result)

            if classical_ml_status == "available":
                risk_score = _extract_risk_score(classical_result)
                confidence = _extract_confidence(classical_result)
                ml_status = "available"
                detection_mode = "ml" if mode == "ml-only" else "rules_and_ml"

                # Fusion not needed for ml-only; just use classical result
                if mode == "ml-only":
                    return {
                        "risk_score": risk_score,
                        "confidence": confidence,
                        "ml_status": ml_status,
                        "detection_mode": detection_mode,
                        "findings": _extract_findings(classical_result),
                        "backend": "minimal-pipeline",
                        "pipeline_mode": "ml-only",
                    }

        # Stage 3: Quantum ML inference
        quantum_available = (
            quantum_backend._backend_available
            if hasattr(quantum_backend, "_backend_available")
            else False
        )

        if mode in ("qml-only", "hybrid") and quantum_available:
            logger.debug("minimal_pipeline_stage_3_quantum", mode=mode)
            quantum_result = await quantum_backend.detect(prompt)
            quantum_ml_status = _extract_ml_status(quantum_result)

            if quantum_ml_status == "loaded":
                risk_score = _extract_risk_score(quantum_result)
                confidence = _extract_confidence(quantum_result)
                ml_status = "loaded"
                detection_mode = "qml" if mode == "qml-only" else "hybrid"

                # For qml-only, return quantum result
                if mode == "qml-only":
                    return {
                        "risk_score": risk_score,
                        "confidence": confidence,
                        "ml_status": ml_status,
                        "detection_mode": detection_mode,
                        "findings": _extract_findings(quantum_result),
                        "backend": "minimal-pipeline",
                        "pipeline_mode": "qml-only",
                    }

        # Stage 4: For hybrid mode with no quantum, fall back to rules+ml
        if mode == "hybrid":
            if detection_mode == "rules-only" or ml_status == "unavailable":
                # No quantum available, fall back to rules-only
                ml_status = "not_configured"
                detection_mode = "rules-only"

        # Final result for hybrid or any mode not caught above
        return {
            "risk_score": risk_score,
            "confidence": confidence,
            "ml_status": ml_status,
            "detection_mode": detection_mode,
            "findings": _extract_findings(rule_result),
            "backend": "minimal-pipeline",
            "pipeline_mode": detection_mode,
        }

    def health(self) -> Dict[str, Any]:
        """Return pipeline health status."""
        # Lazy imports
        from q_guardian.detectors.rule import RuleDetector  # type: ignore
        from q_guardian.backends.classical import ClassicalBackend  # type: ignore
        from q_guardian.backends.quantum import QuantumBackend  # type: ignore

        rule_health = RuleDetector().health()
        classical_health = ClassicalBackend(
            anomaly_threshold=self._anomaly_threshold,
            classification_threshold=self._classification_threshold,
        ).health()
        quantum_health = QuantumBackend(
            backend=self._quantum_backend,
            quantum_feature_count=self._quantum_feature_count,
            shots=self._shots,
        ).health()

        return {
            "name": self._name,
            "mode": self._mode,
            "rules": rule_health,
            "classical_ml": classical_health,
            "quantum_ml": quantum_health,
        }
