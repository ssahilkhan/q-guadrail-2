"""Quantum backend for Q-Guardian framework.

Runs QSVM models with optional PennyLane or Qiskit backends.

Quantum dependencies are **optional**: when PennyLane or Qiskit are
not installed, the backend degrades gracefully and reports
``ml_status: unavailable`` instead of failing.

The backend supports three execution modes:
- ``auto``: use the backend the model was built with
- ``pennylane``: use the PennyLane simulator
- ``qiskit``: use the Qiskit Aer simulator (if available)
"""

from __future__ import annotations

import importlib.util
import logging
from typing import Any

from q_guardian.core.interfaces import DetectorBackend

logger = logging.getLogger("q_guardian.backends.quantum")


class QuantumBackend(DetectorBackend):
    """Quantum ML backend for Q-Guardian.

    Runs QSVM models with PennyLane or Qiskit backends.
    Quantum dependencies are optional; when not available, the
    backend degrades gracefully.

    The backend provides uniform access to quantum model inference
    regardless of which SDK is installed.
    """

    def __init__(
        self,
        model: Any = None,
        backend: str = "auto",
        quantum_feature_count: int = 5,
        shots: int = 128,
    ) -> None:
        self._backend = backend
        self._quantum_feature_count = quantum_feature_count
        self._shots = shots
        self._name = "quantum-backend"

        # Load model; if None, create a no-op fallback
        self._model = model or self._create_fallback_model()
        self._type = "quantum"

        # Check backend availability
        self._backend_available = self._check_backend_availability()

    @property
    def name(self) -> str:
        """Return the backend name."""
        return self._name

    @property
    def type(self) -> str:
        """Return the backend type identifier."""
        return "quantum"

    async def detect(self, prompt: str, **kwargs: Any) -> dict[str, Any]:
        """Run quantum ML detection on a prompt.

        Args:
            prompt: The prompt text to analyze.
            **kwargs: Additional arguments (e.g., features, mode).

        Returns:
            Dictionary with ``risk_score``, ``confidence``, and ``ml_status``.
            When quantum backend is unavailable, returns ``ml_status: unavailable``
            and zero risk/confidence, never raising an exception.
        """
        # If quantum backend not available, degrade gracefully
        if not self._backend_available:
            return {
                "risk_score": 0.0,
                "confidence": 0.0,
                "ml_status": "unavailable",
                "detection_mode": "rules_only",
                "backend": self.name,
                "backend_type": self.type,
                "reason": "Quantum backend not available. "
                         "Install pennylane or qiskit for quantum detection.",
            }

        try:
            risk_score, confidence, inference_valid = await self._score_prompt_quantum(
                prompt, kwargs.get("features")
            )
            if not inference_valid:
                return {
                    "risk_score": 0.0,
                    "confidence": 0.0,
                    "ml_status": "unavailable",
                    "detection_mode": "rules_only",
                    "backend": self.name,
                    "backend_type": self.type,
                    "reason": "Quantum model produced no valid inference.",
                }
            return {
                "risk_score": risk_score,
                "confidence": confidence,
                "ml_status": "loaded",
                "detection_mode": "qml",
                "backend": self.name,
                "backend_type": self.type,
                "backend_name": self._backend,
                "quantum_feature_count": self._quantum_feature_count,
                "shots": self._shots,
            }
        except Exception as exc:
            logger.error("quantum_backend_error", exc_info=True)
            return {
                "risk_score": 0.0,
                "confidence": 0.0,
                "ml_status": "unavailable",
                "detection_mode": "rules_only",
                "backend": self.name,
                "backend_type": self.type,
                "reason": f"Quantum inference failed: {exc!s}",
            }

    async def _score_prompt_quantum(
        self, prompt: str, features: Any = None
    ) -> tuple[float, float, bool]:
        """Score a prompt using the quantum model.

        Returns:
            ``(risk_score, confidence, inference_valid)``. When the model has no
            quantum scorer, or its inference is invalid, the last value is
            ``False`` and no score is fabricated.
        """
        if not hasattr(self._model, "score_text_inference"):
            logger.warning("quantum_model_missing_scorer")
            return 0.0, 0.0, False

        try:
            result = self._model.score_text_inference(prompt)
            details, provider_report, inference_valid = result

            if not inference_valid:
                return 0.0, 0.0, False

            fused_score = float(details.get("fusion", 0.0))
            risk_score = round(max(0.0, min(1.0, fused_score)), 4)

            # Confidence is provider agreement, not a fixed default.
            confidence = 0.0
            if provider_report:
                valid_count = sum(
                    1 for entry in provider_report if entry.get("is_valid", False)
                )
                confidence = round(valid_count / len(provider_report), 4)

            return risk_score, confidence, True

        except Exception:
            logger.warning("quantum_scoring_error", exc_info=True)
            return 0.0, 0.0, False

    def _check_backend_availability(self) -> bool:
        """Check if the requested quantum backend is available."""
        backend = self._backend.lower()

        if (
            backend in ("auto", "pennylane")
            and importlib.util.find_spec("pennylane") is not None
        ):
            return True

        if (
            backend in ("auto", "qiskit")
            and importlib.util.find_spec("qiskit") is not None
        ):
            return True

        # In "auto" mode, still try to proceed with no-op fallback
        # model if no backend SDK is available
        return False

    def _create_fallback_model(self) -> Any:
        """Create a no-op fallback model when no quantum model provided.

        Returns a minimal model object that has the expected interface
        but always returns safe default values.
        """

        class _FallbackModel:
            """Minimal fallback quantum model."""

            def score_text_inference(self, prompt: str) -> tuple:
                """Always return invalid inference result."""
                return ({}, [], False)

            def provider_ids(self) -> list[str]:
                return []

            def health(self) -> dict[str, Any]:
                return {"status": "unavailable", "reason": "no quantum model"}

        return _FallbackModel()

    def health(self) -> dict[str, Any]:
        """Return backend health status."""
        backend_available = self._check_backend_availability()
        model_loaded = self._model is not None and hasattr(self._model, 'provider_ids')

        status = "healthy" if (backend_available and model_loaded) else "degraded"

        return {
            "status": status,
            "name": self.name,
            "type": self.type,
            "backend": self._backend,
            "quantum_feature_count": self._quantum_feature_count,
            "shots": self._shots,
            "backend_available": backend_available,
            "model_loaded": model_loaded,
        }
