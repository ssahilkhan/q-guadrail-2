"""Standard pipeline for Q-Guardian framework.

Runs the full detection pipeline: rule-based analysis →
classical ML inference → quantum ML inference (if available) →
hybrid fusion. This is the default pipeline mode.

Usage (with sys.path.insert(0, 'src')):
    from q_guardian.pipelines.standard import StandardPipeline

Important: This module uses lazy imports to avoid namespace collisions
with the q_guardian package __init__.py. All q_guardian.* imports
happen inside method bodies, not at module level.
"""

from __future__ import annotations

import logging
from typing import Any, Dict, List, Optional, Union

logger = logging.getLogger("q_guardian.pipelines.standard")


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


class StandardPipeline:
    """Standard detection pipeline: rules → classical ML → quantum → fusion.

    This is the default pipeline that runs all available detection layers
    in sequence and fuses their results using the hybrid fusion engine.

    Pipeline stages:
    1. Rule-based analysis (always runs)
    2. Classical ML inference (if enabled and models available)
    3. Quantum ML inference (if enabled and backend available)
    4. Hybrid fusion of all contributor results
    """

    def __init__(
        self,
        mode: str = "hybrid",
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
        self._name = "standard-pipeline"

    @property
    def name(self) -> str:
        """Return the pipeline name."""
        return self._name

    async def run(self, prompt: str, **kwargs: Any) -> Dict[str, Any]:
        """Run the standard pipeline on a prompt.

        Args:
            prompt: The prompt text to analyze.
            **kwargs: Additional arguments (e.g., features, mode override).

        Returns:
            Dictionary with detection results including:
            - ``risk_score``: float in [0, 1]
            - ``confidence``: float in [0, 1]
            - ``ml_status``: "available", "degraded", "unavailable", "disabled"
            - ``detection_mode``: "rules_only", "rules_and_ml", "qml", "hybrid"
        """
        # Lazy imports to avoid namespace collision with q_guardian.__init__.py
        from q_guardian.detectors.rule import RuleDetector  # type: ignore
        from q_guardian.detectors.classical import ClassicalMLDetector  # type: ignore
        from q_guardian.detectors.quantum import QuantumMLDetector  # type: ignore
        from q_guardian.fusion.engine import HybridFusionEngineAdapter  # type: ignore
        from q_guardian.quantum.fusion.strategies import WeightedVotingStrategy  # type: ignore
        from q_guardian.backends.classical import ClassicalBackend  # type: ignore
        from q_guardian.backends.quantum import QuantumBackend  # type: ignore

        # Initialize pipeline components
        rule_detector = RuleDetector()
        classical_backend = ClassicalBackend(
            anomaly_threshold=self._anomaly_threshold,
            classification_threshold=self._classification_threshold,
        )
        quantum_backend = QuantumBackend(
            backend=self._quantum_backend,
            quantum_feature_count=self._quantum_feature_count,
            shots=self._shots,
        )
        fusion_engine = HybridFusionEngineAdapter(
            strategy=WeightedVotingStrategy(),
        )

        # Step 1: Rule-based analysis (always runs)
        logger.debug("pipeline_stage_1_rules", prompt=prompt[:50])
        rule_result = await rule_detector.detect(prompt)
        # rule_result can be dict or DetectionResult
        rule_findings = _extract_findings(rule_result)

        # Initialize result tracking
        risk_score = _extract_risk_score(rule_result)
        confidence = _extract_confidence(rule_result)
        ml_status = _extract_ml_status(rule_result)
        detection_mode = _extract_detection_mode(rule_result)

        # Track contributing providers for fusion
        contributing_providers: List[Dict[str, Any]] = []
        provider_weight_total = 0.0

        # Step 2: Classical ML inference (if mode allows)
        if self._mode in ("ml", "hybrid", "auto"):
            logger.debug("pipeline_stage_2_classical", mode=self._mode)
            classical_result = await classical_backend.detect(prompt)
            classical_risk = _extract_risk_score(classical_result)
            classical_confidence = _extract_confidence(classical_result)
            classical_ml_status = _extract_ml_status(classical_result)

            # Update risk score and confidence if ML contributed
            if classical_ml_status == "available":
                # weighted combination: classical 0.6, rule 0.4
                risk_score = round(
                    max(0.0, min(1.0, (risk_score * 0.4 + classical_risk * 0.6))), 4
                )
                confidence = round(
                    max(0.0, min(1.0, (confidence * 0.4 + classical_confidence * 0.6))), 4
                )
                # Derive ml_status and detection_mode
                if classical_ml_status == "available":
                    ml_status = "degraded" if ml_status == "available" else classical_ml_status
                detection_mode = "rules_and_ml"

                # Add classical provider to fusion contributors
                contributing_providers.append(
                    {
                        "provider_id": "classical-ml",
                        "provider_type": "classical_ml",
                        "weight": 0.3,
                        "score": classical_risk,
                        "state": "contributed" if classical_ml_status == "available" else "failed",
                    }
                )
                provider_weight_total += 0.3
        else:
            # ml_status and detection_mode remain from rules-only
            pass

        # Step 3: Quantum ML inference (if mode allows and backend available)
        quantum_available = (
            quantum_backend._backend_available
            if hasattr(quantum_backend, "_backend_available")
            else False
        )

        if self._mode in ("qml", "hybrid", "auto") and quantum_available:
            logger.debug("pipeline_stage_3_quantum", mode=self._mode)
            quantum_result = await quantum_backend.detect(prompt)
            quantum_risk = _extract_risk_score(quantum_result)
            quantum_confidence = _extract_confidence(quantum_result)
            quantum_ml_status = _extract_ml_status(quantum_result)

            # Update risk score and confidence if quantum contributed
            if quantum_ml_status == "loaded":
                # quantum weighted 0.15 in production config
                risk_score = round(
                    max(0.0, min(1.0, (risk_score * 0.7 + quantum_risk * 0.3))), 4
                )
                confidence = round(
                    max(0.0, min(1.0, (confidence * 0.7 + quantum_confidence * 0.3))), 4
                )
                # Derive ml_status and detection_mode
                if quantum_ml_status == "loaded":
                    ml_status = (
                        "degraded" if ml_status in ("available", "degraded") else quantum_ml_status
                    )
                detection_mode = "qml" if detection_mode == "rules_and_ml" else "hybrid"

                # Add quantum provider to fusion contributors
                contributing_providers.append(
                    {
                        "provider_id": "quantum-ml",
                        "provider_type": "quantum",
                        "weight": 0.15,
                        "score": quantum_risk,
                        "state": "contributed" if quantum_ml_status == "loaded" else "failed",
                    }
                )
                provider_weight_total += 0.15
        elif self._mode in ("qml", "hybrid", "auto") and not quantum_available:
            # Quantum mode requested but backend unavailable -> degraded
            if ml_status in ("available", "degraded"):
                ml_status = "degraded"
            else:
                ml_status = "unavailable"
            detection_mode = "rules_only"

        # Step 4: Hybrid fusion (if we have multiple contributors)
        # Use weighted_voting strategy (the only fully implemented strategy)
        fusion_strategy = "weighted_voting"

        if len(contributing_providers) > 0 and self._mode in ("hybrid", "auto"):
            logger.debug("pipeline_stage_4_fusion", contributing=len(contributing_providers))

            # Build fusion predictions from contributors
            fusion_predictions: List[Dict[str, Any]] = []
            for provider in contributing_providers:
                fusion_predictions.append(
                    {
                        "provider_id": provider["provider_id"],
                        "provider_type": provider["provider_type"],
                        "risk_score": provider["score"],
                        "is_valid": provider["state"] == "contributed",
                        "execution_kind": provider["provider_type"],
                        "weight": provider["weight"],
                    }
                )

            # Run fusion through the adapter using weighted_voting strategy
            fusion_result = await fusion_engine.fuse(
                prompt=prompt,
                features=None,
                strategy_name=fusion_strategy,
                weights={p["provider_id"]: p["weight"] for p in contributing_providers},
                calibrate=True,
            )

            # Update results with fused values
            fused_score = fusion_result.get("fusion") if isinstance(fusion_result, dict) else fusion_result.get("fusion", 0.0)
            fused_confidence = fusion_result.get("confidence") if isinstance(fusion_result, dict) else fusion_result.get("confidence", 0.0)

            risk_score = round(max(0.0, min(1.0, fused_score)), 4)
            confidence = round(max(0.0, min(1.0, fused_confidence)), 4)

            # Update ml_status based on fusion
            fusion_metadata = fusion_result.get("metadata") if isinstance(fusion_result, dict) else fusion_result.get("metadata", {})
            if fusion_metadata.get("status") == "error" if isinstance(fusion_metadata, dict) else False:
                ml_status = "unavailable"
            elif len(contributing_providers) > 0:
                ml_status = "degraded"

            detection_mode = fusion_result.get("strategy") if isinstance(fusion_result, dict) else fusion_result.get("strategy", fusion_strategy)

        elif len(contributing_providers) == 0 and self._mode in ("hybrid", "auto"):
            # Hybrid mode but no contributors -> rules only
            if ml_status in ("available", "degraded"):
                ml_status = "degraded"
            else:
                ml_status = "unavailable"
            detection_mode = "rules_only"

        # Final result assembly
        result: Dict[str, Any] = {
            "risk_score": risk_score,
            "confidence": confidence,
            "ml_status": ml_status,
            "detection_mode": detection_mode,
            "findings": [],  # Will be populated by individual detector findings
            "backend": "standard-pipeline",
            "pipeline_mode": self._mode,
        }

        # Merge findings from each stage
        all_findings: List[Dict[str, Any]] = list(rule_findings)

        # Add classical findings if ML ran
        if detection_mode in ("rules_and_ml", "qml", "hybrid"):
            # We'll add a summary finding rather than detailed ones
            all_findings.append(
                {
                    "rule_id": "classical-ml",
                    "name": "Classical ML Detection",
                    "description": f"Classical ML risk score: {risk_score:.2f}",
                    "severity": "high" if risk_score >= 0.65 else "medium" if risk_score >= 0.45 else "low",
                    "confidence": confidence,
                }
            )

        # Add quantum findings if quantum ran
        if detection_mode in ("qml", "hybrid"):
            all_findings.append(
                {
                    "rule_id": "quantum-ml",
                    "name": "Quantum ML Detection",
                    "description": f"Quantum risk score: {risk_score:.2f}",
                    "severity": "high" if risk_score >= 0.65 else "medium" if risk_score >= 0.45 else "low",
                    "confidence": confidence,
                }
            )

        result["findings"] = all_findings

        logger.info(
            "pipeline_completed",
            mode=self._mode,
            risk_score=risk_score,
            confidence=confidence,
            ml_status=ml_status,
            detection_mode=detection_mode,
            contributors=len(contributing_providers),
        )

        return result

    def health(self) -> Dict[str, Any]:
        """Return pipeline health status."""
        # Lazy imports
        from q_guardian.detectors.rule import RuleDetector  # type: ignore
        from q_guardian.backends.classical import ClassicalBackend  # type: ignore
        from q_guardian.backends.quantum import QuantumBackend  # type: ignore
        from q_guardian.fusion.engine import HybridFusionEngineAdapter  # type: ignore
        from q_guardian.quantum.fusion.strategies import WeightedVotingStrategy  # type: ignore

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
        fusion_health = HybridFusionEngineAdapter(
            strategy=WeightedVotingStrategy(),
        ).health()

        return {
            "name": self._name,
            "mode": self._mode,
            "rules": rule_health,
            "classical_ml": classical_health,
            "quantum_ml": quantum_health,
            "fusion": fusion_health,
        }
