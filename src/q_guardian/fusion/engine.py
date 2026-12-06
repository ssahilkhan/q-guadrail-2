"""Hybrid fusion engine adapter for Q-Guardian framework.

Wraps the existing ``q_guardian.quantum.fusion.HybridFusionEngine``
to conform to the ``FusionStrategy`` interface defined in ``q_guardian.core.interfaces``.

This adapter allows the framework to use the production-grade fusion
engine while maintaining a clean abstraction boundary.
"""

from __future__ import annotations

import logging
from typing import Any, Dict, List, Optional

from q_guardian.core.interfaces import FusionStrategy
from q_guardian.quantum.fusion.engine import HybridFusionEngine
from q_guardian.quantum.fusion.prediction import ThreatPrediction
from q_guardian.quantum.fusion.strategies.base import FusedPrediction

logger = logging.getLogger("q_guardian.fusion.engine")


class HybridFusionEngineAdapter(FusionStrategy):
    """Adapter wrapping ``HybridFusionEngine`` to conform to ``FusionStrategy``.

    The adapter provides:
    - Dynamic strategy switching (stacking, weighted_voting, Bayesian, etc.)
    - Provider weight management
    - Confidence calibration
    - Fusion metadata generation

    Architecture:
      1. Register PredictionProviders (rule, classical, quantum, external)
      2. Register/Fuse with active strategy
      3. Fuse() collects predictions, calibrates, and delegates to strategy
      4. Produces FusedPrediction with explainability metadata
    """

    def __init__(
        self,
        strategy: str = "weighted_voting",
        calibrator_method: str = "none",
        provider_weights: Optional[Dict[str, float]] = None,
    ) -> None:
        self._provider_weights: Dict[str, float] = provider_weights or {}
        self._calibrator_method = calibrator_method

        # Load the production fusion engine
        self._engine = HybridFusionEngine(
            strategy=strategy,
            calibrator=None,  # No calibration by default; can be set separately
            provider_weights=self._provider_weights,
        )

        # Track the currently active strategy name
        self._active_strategy_name = strategy

        # Register the initial strategy
        self._register_strategy(strategy)

        logger.info(
            "hybrid_fusion_engine_adapter_initialized",
            strategy=strategy,
            provider_count=len(self._engine._providers),
        )

    # ── Strategy management ─────────────────────────────────────────────

    def _register_strategy(self, strategy_name: str) -> None:
        """Register a fusion strategy on the engine."""
        try:
            # The engine already has strategies built in; we just set the active one
            if strategy_name == "weighted_voting":
                from q_guardian.quantum.fusion.strategies.weighted_voting import WeightedVotingStrategy
                engine_strategy = WeightedVotingStrategy()
            elif strategy_name == "stacking":
                from q_guardian.quantum.fusion.strategies.stacking import StackingFusionStrategy
                engine_strategy = StackingFusionStrategy()
            elif strategy_name == "bayesian":
                from q_guardian.quantum.fusion.strategies.bayesian import BayesianFusionStrategy
                engine_strategy = BayesianFusionStrategy()
            elif strategy_name == "max_confidence":
                from q_guardian.quantum.fusion.strategies.max_confidence import MaxConfidenceStrategy
                engine_strategy = MaxConfidenceStrategy()
            else:
                from q_guardian.quantum.fusion.strategies.weighted_voting import WeightedVotingStrategy
                engine_strategy = WeightedVotingStrategy()
                strategy_name = "weighted_voting"

            self._engine._active_strategy = engine_strategy
            self._active_strategy_name = strategy_name
            logger.info("fusion_strategy_set", strategy=strategy_name)
        except Exception as exc:
            logger.error("fusion_strategy_registration_failed", error=str(exc))
            raise

    @property
    def name(self) -> str:
        """Return the strategy name."""
        return "hybrid-fusion"

    @property
    def type(self) -> str:
        """Return the strategy type identifier."""
        return "fusion"

    @property
    def active_strategy_name(self) -> str:
        """Return the currently active strategy name."""
        return self._active_strategy_name

    # The FusionStrategy interface doesn't have a type property, but we add it for consistency

    def set_strategy(self, strategy_name: str) -> None:
        """Switch the active fusion strategy at runtime."""
        try:
            self._register_strategy(strategy_name)
            self._active_strategy_name = strategy_name
            logger.info("fusion_strategy_switched", old=self._active_strategy_name, new=strategy_name)
        except Exception as exc:
            logger.error("fusion_strategy_switch_failed", error=str(exc))
            raise ConfigurationError(
                f"Failed to switch fusion strategy to '{strategy_name}': {exc}"
            )

    def health(self) -> dict[str, Any]:
        """Return fusion engine health status."""
        try:
            engine_health = self._engine.health()
            return {
                "status": "healthy",
                "strategy": self._active_strategy_name,
                "provider_count": self._engine.provider_count,
                "total_fusions": self._engine.total_fusions,
                "total_provider_failures": self._engine.total_provider_failures,
                "strategy_usage": self._engine._get_strategy_usage(),
                "calibration": engine_health.get("calibration", {}),
            }
        except Exception as exc:
            return {
                "status": "error",
                "strategy": self._active_strategy_name,
                "error": str(exc),
            }

    # ── Core fusion ─────────────────────────────────────────────────────

    async def fuse(
        self,
        prompt: str,
        features: Optional[Dict[str, Any]] = None,
        strategy_name: Optional[str] = None,
        weights: Optional[Dict[str, float]] = None,
        calibrate: bool = True,
        **kwargs: Any,
    ) -> Dict[str, Any]:
        """Fuse predictions from all registered providers.

        Args:
            prompt: The raw prompt text.
            features: Optional pre-extracted features dict.
            strategy_name: Override the active strategy for this call.
            weights: Override provider weights for this call.
            calibrate: Whether to apply confidence calibration.
            **kwargs: Extra arguments passed to the strategy.

        Returns:
            Dictionary with at least ``fusion`` (fused risk score),
            ``confidence`` (ensemble agreement), and ``metadata`` keys.
        """
        # Use specified strategy or fall back to active
        strategy = strategy_name or self._active_strategy_name

        # If strategy changed, switch to it
        if strategy != self._active_strategy_name:
            self.set_strategy(strategy)

        # Override weights if provided
        effective_weights = {**self._engine._provider_weights, **(weights or {})}

        try:
            # Run fusion through the engine
            # The engine's fuse method is async and expects prompt + features
            fused = await self._engine.fuse(
                prompt=prompt,
                features=features,
                strategy_name=strategy,
                weights=effective_weights,
                calibrate=calibrate,
                **kwargs,
            )

            # Convert engine result to framework format
            result: Dict[str, Any] = {
                "fusion": round(max(0.0, min(1.0, fused.risk_score)), 4) if hasattr(fused, 'risk_score') else 0.0,
                "confidence": round(fused.confidence, 4) if hasattr(fused, 'confidence') else 0.5,
                "metadata": getattr(fused, 'metadata', {}),
                "strategy": strategy,
                "provider_count": fused.num_providers if hasattr(fused, 'num_providers') else 0,
                "num_failed": fused.num_failed if hasattr(fused, 'num_failed') else 0,
                "predicted_label": getattr(fused, 'predicted_label', "unknown"),
                "reasoning_summary": getattr(fused, 'reasoning_summary', ""),
            }

            # Add excluded providers info
            if hasattr(fused, 'metadata') and fused.metadata:
                result["excluded_providers"] = fused.metadata.get("excluded_providers", [])

            logger.info(
                "fusion_completed",
                strategy=strategy,
                predicted_label=result["predicted_label"],
                confidence=result["confidence"],
                num_providers=result["provider_count"],
            )

            return result

        except Exception as exc:
            logger.error("fusion_engine_failed", error=str(exc), exc_info=True)
            return {
                "fusion": 0.0,
                "confidence": 0.0,
                "metadata": {"status": "error", "error": str(exc)},
                "strategy": strategy,
                "provider_count": 0,
                "num_failed": 0,
                "predicted_label": "unknown",
                "reasoning_summary": f"Fusion failed: {exc}",
            }

    def register_provider(
        self,
        provider_id: str,
        provider_type: str,
        **kwargs: Any,
    ) -> None:
        """Register a prediction provider with the fusion engine.

        Args:
            provider_id: Unique identifier for the provider.
            provider_type: Type of provider: ``rule``, ``classical_ml``, ``quantum``.
            **kwargs: Additional provider-specific configuration.
        """
        try:
            weight = kwargs.get("weight", self._provider_weights.get(provider_id, 1.0 / 5.0))
            self._engine.register_provider(
                provider_id=provider_id,
                weight=weight,
            )
            self._provider_weights[provider_id] = weight
            logger.info("provider_registered", provider_id=provider_id, provider_type=provider_type, weight=weight)
        except Exception as exc:
            logger.error("provider_registration_failed", error=str(exc))
            raise

    def unregister_provider(self, provider_id: str) -> bool:
        """Unregister a prediction provider."""
        try:
            result = self._engine.unregister_provider(provider_id)
            self._provider_weights.pop(provider_id, None)
            logger.info("provider_unregistered", provider_id=provider_id)
            return result
        except Exception as exc:
            logger.error("provider_unregistration_failed", error=str(exc))
            return False

    def get_provider(self, provider_id: str) -> Optional[dict[str, Any]]:
        """Get provider information by ID."""
        provider = self._engine.get_provider(provider_id)
        if provider is None:
            return None
        return {
            "provider_id": provider.provider_id,
            "provider_type": provider.provider_type,
            "weight": getattr(provider, 'weight', 1.0),
            "health": provider.health() if hasattr(provider, 'health') else {},
        }

    @property
    def provider_ids(self) -> List[str]:
        """Return registered provider IDs."""
        return self._engine.provider_ids

    @property
    def strategy_count(self) -> int:
        """Return the number of registered strategies."""
        return len(self._engine._strategies)
