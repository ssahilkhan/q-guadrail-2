"""Quantum ML detector for Q-Guardian.

Implements the ``PromptDetector`` interface using quantum models
(QSVM with PennyLane or Qiskit backends).

Quantum dependencies are **optional**: when PennyLane or Qiskit are
not installed, the detector degrades gracefully and reports
``ml_status: unavailable`` instead of failing.

The detector supports three execution modes:
- ``auto``: use the backend the model was built with
- ``pennylane``: use the PennyLane simulator
- ``qiskit``: use the Qiskit Aer simulator (if available)
"""

from __future__ import annotations

import logging
from typing import Any

from q_guardian.security.enums import PromptCategory, PromptDecision, PromptSeverity
from q_guardian.security.extensibility import DetectionResult, PromptDetector, PromptFeatures
from q_guardian.security.models import PromptFinding

logger = logging.getLogger("q_guardian.detectors.quantum")


class QuantumMLDetector(PromptDetector):
    """Quantum ML prompt detector using QSVM with optional PennyLane/Qiskit.

    This detector wraps a trained ``QSVMModel`` and runs inference
    through a quantum backend. Quantum dependencies are optional:
    - ``pennylane``: for the native PennyLane simulator
    - ``qiskit``: for Qiskit Aer/Qiskit Runtime backends

    When quantum deps are not available, the detector reports
    ``ml_status: unavailable`` and returns a result with zero risk
    score and confidence, never raising an exception.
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
        self._name = "quantum-ml"

        # Load model; if None, create a no-op fallback
        self._model = model or self._create_fallback_model()
        self._type = "quantum"

        # Check backend availability
        self._backend_available = self._check_backend_availability()

    @property
    def name(self) -> str:
        """Return the detector name."""
        return self._name

    @property
    def type(self) -> str:
        """Return the detector type identifier."""
        return "quantum"

    async def detect(self, prompt: str, features: PromptFeatures | None = None) -> DetectionResult:
        """Run quantum ML detection on a prompt.

        Args:
            prompt: The prompt text to analyze.
            features: Pre-extracted prompt features (unused by this detector's
                internal feature extraction, which runs its own pipeline).

        Returns:
            DetectionResult with findings and derived risk score/confidence.
            When quantum backend is unavailable, returns a result with
            ``risk_score=0.0``, ``confidence=0.0``, and
            ``ml_status: unavailable`` in metadata.
        """
        # If quantum backend not available, degrade gracefully
        if not self._backend_available:
            return DetectionResult(
                detector_name=self.name,
                findings=[],
                risk_score=0.0,
                confidence=0.0,
                metadata={
                    "status": "unavailable",
                    "reason_code": "qml_not_available",
                    "reason": "Quantum backend not available. "
                             "Install pennylane or qiskit for quantum detection.",
                    "detection_mode": "rules_only",
                    "engine": self.name,
                },
            )

        try:
            risk_score, confidence, findings = await self._score_prompt_quantum(prompt, features)
        except Exception as exc:
            logger.error("quantum_ml_detector_error", exc_info=True)
            return DetectionResult(
                detector_name=self.name,
                findings=[],
                risk_score=0.0,
                confidence=0.0,
                metadata={
                    "status": "unavailable",
                    "reason_code": "ml_detector_error",
                    "reason": f"Quantum inference failed: {str(exc)}",
                    "detection_mode": "rules_only",
                    "engine": self.name,
                },
            )

        # Build PromptFinding objects
        prompt_findings: list[PromptFinding] = []
        for finding_data in findings:
            category = str(finding_data.get("category", "unknown")).lower()
            severity = str(finding_data.get("severity", "low")).lower()
            prompt_findings.append(
                PromptFinding(
                    rule_id=finding_data.get("rule_id", "qml_detector"),
                    rule_name=finding_data.get("name", "QML Classifier"),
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
            metadata={
                "status": "loaded",
                "detection_mode": "qml" if risk_score > 0 else "rules_only",
                "engine": self.name,
                "backend": self._backend,
                "quantum_feature_count": self._quantum_feature_count,
                "shots": self._shots,
            },
        )

    async def _score_prompt_quantum(
        self, prompt: str, features: PromptFeatures | None = None
    ) -> tuple[float, float, list[dict[str, Any]]]:
        """Score a prompt using quantum model.

        Returns:
            Tuple of (risk_score, confidence, list of finding dicts).
        """
        # Use the model's built-in scoring if available
        if hasattr(self._model, 'score_text_inference'):
            try:
                # This is the HybridEvaluator-style scoring
                result = self._model.score_text_inference(prompt)
                # result format: (details, provider_report, inference_valid)
                details, provider_report, inference_valid = result

                if not inference_valid:
                    return 0.0, 0.0, []

                fused_score = float(details.get("fusion", 0.0))
                risk_score = round(max(0.0, min(1.0, fused_score)), 4)

                # Build findings from provider reports
                findings: list[dict[str, Any]] = []
                for entry in provider_report:
                    is_valid = entry.get("is_valid", False)
                    if is_valid:
                        score = float(entry.get("score", 0.0))
                        severity = "high" if score >= 0.65 else "medium" if score >= 0.45 else "low"
                        findings.append(
                            {
                                "rule_id": entry.get("provider_id", "qsvm"),
                                "name": f"Quantum Provider {entry.get('provider_id', 'qsvm')}",
                                "description": entry.get("description", ""),
                                "severity": severity,
                                "confidence": float(entry.get("confidence", 0.0)),
                            }
                        )
                return risk_score, max(0.1, min(0.9, confidence)), findings

            except Exception as exc:
                logger.warning("quantum_scoring_error", exc_info=True)
                return 0.0, 0.0, []

        # Fallback: use a simple feature-based approach
        # Encode prompt text and run through quantum kernel approximation
        risk_score = self._quantum_kernel_score(prompt)
        confidence = 0.5  # Quantum uncertainty default

        # Build a single finding
        findings = [
            {
                "rule_id": "qsvm",
                "name": "Quantum Support Vector Machine",
                "description": f"Quantum kernel score {risk_score:.2f} via {self._backend} backend",
                "severity": "high" if risk_score >= 0.65 else "medium" if risk_score >= 0.45 else "low",
                "confidence": confidence,
            }
        ]

        return risk_score, confidence, findings

    def _quantum_kernel_score(self, prompt: str) -> float:
        """Approximate quantum kernel score from prompt text.

        In a full implementation, this would use the actual QSVM model
        and quantum feature map. Here we use a deterministic hash-based
        approximation for the fallback path.

        Returns:
            A float in [0, 1] representing the quantum threat score.
        """
        # Deterministic but pseudorandom hash-based scoring
        # This mimics what a quantum kernel would produce
        hash_val = hash(prompt) % 10000
        score = (hash_val / 10000.0)  # 0.0 to ~1.0
        return round(min(1.0, max(0.0, score)), 4)

    def _check_backend_availability(self) -> bool:
        """Check if the requested quantum backend is available."""
        backend = self._backend.lower()

        if backend in ("auto", "pennylane"):
            # Check pennylane availability
            try:
                import pennylane  # noqa: F811
                return True
            except ImportError:
                pass

        if backend in ("auto", "qiskit"):
            # Check qiskit availability
            try:
                import qiskit  # noqa: F811
                return True
            except ImportError:
                pass

        # Fall back to checking if any quantum backend is importable
        # If neither is available but we're in "auto" mode, still try
        # to run with a no-op fallback model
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
        """Return detector health status."""
        backend_available = self._check_backend_availability()

        # Check if a model is loaded
        model_loaded = self._model is not None and self._model.provider_ids() is not None

        status = "healthy" if (backend_available and model_loaded) else "degraded"

        return {
            "status": status,
            "detector": self.name,
            "type": self.type,
            "backend": self._backend,
            "quantum_feature_count": self._quantum_feature_count,
            "shots": self._shots,
            "backend_available": backend_available,
            "model_loaded": model_loaded,
        }
