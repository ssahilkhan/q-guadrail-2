"""Hybrid fusion engine adapter for Q-Guardian framework.

Wraps the existing ``q_guardian.quantum.fusion.HybridFusionEngine``
to conform to the ``FusionStrategy`` interface defined in ``q_guardian.core.interfaces``.

This adapter allows the framework to use the production-grade fusion
engine while maintaining a clean abstraction boundary.
"""

from __future__ import annotations

import importlib
import logging
from typing import TYPE_CHECKING, Any

from q_guardian.core.exceptions import ConfigurationError
from q_guardian.core.interfaces import FusionStrategy
from q_guardian.quantum.fusion.adapters import GenericProvider
from q_guardian.quantum.fusion.calibrator import ConfidenceCalibrator
from q_guardian.quantum.fusion.engine import HybridFusionEngine
from q_guardian.quantum.fusion.strategies.base import FusionStrategy as EngineFusionStrategy

if TYPE_CHECKING:
    from q_guardian.quantum.fusion.providers import PredictionProvider

logger = logging.getLogger("q_guardian.fusion.engine")

#: Built-in strategy name -> dotted class path. Names match each strategy's
#: ``name`` property; imports are lazy so optional strategies cannot break
#: adapter construction.
_STRATEGY_FACTORIES = {
    "adaptive": (
        "q_guardian.quantum.fusion.strategies.adaptive.AdaptiveFusionStrategy"
    ),
    "bayesian": (
        "q_guardian.quantum.fusion.strategies.bayesian.BayesianFusionStrategy"
    ),
    "confidence_based": (
        "q_guardian.quantum.fusion.strategies.confidence.ConfidenceFusionStrategy"
    ),
    "max_confidence": (
        "q_guardian.quantum.fusion.strategies.max_confidence."
        "MaxConfidenceFusionStrategy"
    ),
    "stacking": (
        "q_guardian.quantum.fusion.strategies.stacking.StackingFusionStrategy"
    ),
    "weighted_voting": (
        "q_guardian.quantum.fusion.strategies.weighted_voting."
        "WeightedVotingStrategy"
    ),
}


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
        strategy: str | EngineFusionStrategy = "weighted_voting",
        calibrator_method: str = "none",
        provider_weights: dict[str, float] | None = None,
    ) -> None:
        self._provider_weights: dict[str, float] = dict(provider_weights or {})
        self._calibrator_method = calibrator_method

        calibrator = None
        if calibrator_method and calibrator_method != "none":
            calibrator = ConfidenceCalibrator(method=calibrator_method)

        active = self._resolve_strategy(strategy)
        self._engine = HybridFusionEngine(
            strategy=active,
            calibrator=calibrator,
            provider_weights=self._provider_weights,
        )

        # Register the remaining built-in strategies so runtime switching works.
        for name in _STRATEGY_FACTORIES:
            if name == active.name:
                continue
            try:
                self._engine.register_strategy(self._resolve_strategy(name))
            except Exception:  # pragma: no cover - optional strategy import failures
                logger.warning("fusion_strategy_unavailable strategy=%s", name)

        self._active_strategy_name = active.name

        logger.info(
            "hybrid_fusion_engine_adapter_initialized strategy=%s provider_count=%d",
            active.name,
            self._engine.provider_count,
        )

    # ── Strategy resolution ─────────────────────────────────────────────

    @staticmethod
    def _resolve_strategy(
        strategy: str | EngineFusionStrategy,
    ) -> EngineFusionStrategy:
        """Resolve a strategy name (or instance) to an engine ``FusionStrategy``."""
        if isinstance(strategy, EngineFusionStrategy):
            return strategy
        key = str(strategy or "").strip().lower()
        dotted = _STRATEGY_FACTORIES.get(key)
        if dotted is None:
            raise ConfigurationError(
                f"Unknown fusion strategy '{strategy}'. "
                f"Available: {sorted(_STRATEGY_FACTORIES)}"
            )
        try:
            module_name, class_name = dotted.rsplit(".", 1)
            module = importlib.import_module(module_name)
            factory = getattr(module, class_name)
        except (ImportError, AttributeError) as exc:
            raise ConfigurationError(
                f"Fusion strategy '{key}' is not available: {exc}"
            ) from exc
        return factory()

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

    def set_strategy(self, strategy_name: str) -> None:
        """Switch the active fusion strategy at runtime."""
        old = self._active_strategy_name
        try:
            self._engine.set_strategy(strategy_name)
        except Exception as exc:
            logger.error("fusion_strategy_switch_failed: %s", exc)
            raise ConfigurationError(
                f"Failed to switch fusion strategy to '{strategy_name}': {exc}"
            ) from exc
        self._active_strategy_name = self._engine.active_strategy.name
        logger.info(
            "fusion_strategy_switched old=%s new=%s",
            old,
            self._active_strategy_name,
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
        features: dict[str, Any] | None = None,
        strategy_name: str | None = None,
        weights: dict[str, float] | None = None,
        calibrate: bool = True,
        **kwargs: Any,
    ) -> dict[str, Any]:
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
        if (
            strategy_name is not None
            and strategy_name not in self._engine.available_strategies
        ):
            raise ConfigurationError(
                f"Unknown fusion strategy '{strategy_name}'. "
                f"Available: {self._engine.available_strategies}"
            )

        strategy = strategy_name or self._active_strategy_name
        effective_weights = {**self._provider_weights, **(weights or {})}

        try:
            fused = await self._engine.fuse(
                prompt=prompt,
                features=features,
                strategy_name=strategy_name,
                weights=effective_weights,
                calibrate=calibrate,
                **kwargs,
            )
        except Exception as exc:
            logger.error("fusion_engine_failed: %s", exc, exc_info=True)
            return {
                "fusion": 0.0,
                "confidence": 0.0,
                "metadata": {"status": "error", "error": str(exc)},
                "strategy": strategy,
                "provider_count": 0,
                "num_failed": 0,
                "predicted_label": "unknown",
                "reasoning_summary": f"Fusion failed: {exc}",
                "excluded_providers": [],
                "inference_valid": False,
            }

        metadata = dict(getattr(fused, "metadata", None) or {})
        result: dict[str, Any] = {
            "fusion": round(max(0.0, min(1.0, float(fused.risk_score))), 4),
            "confidence": round(float(fused.confidence), 4),
            "metadata": metadata,
            "strategy": fused.strategy_name,
            "provider_count": fused.num_providers,
            "num_failed": fused.num_failed,
            "predicted_label": fused.predicted_label,
            "reasoning_summary": fused.reasoning_summary,
            "excluded_providers": metadata.get("excluded_providers", []),
            "inference_valid": bool(metadata.get("inference_valid", False)),
        }

        logger.info(
            "fusion_completed strategy=%s label=%s confidence=%.4f providers=%d",
            result["strategy"],
            result["predicted_label"],
            result["confidence"],
            result["provider_count"],
        )

        return result

    def register_provider(
        self,
        provider_id: str,
        provider_type: str,
        provider: PredictionProvider | None = None,
        weight: float | None = None,
        **kwargs: Any,
    ) -> None:
        """Register a prediction provider with the fusion engine.

        Args:
            provider_id: Unique identifier for the provider.
            provider_type: Type of provider: ``rule``, ``classical``, ``quantum``.
            provider: An existing ``PredictionProvider`` instance.
            weight: Optional weight; defaults to a configured value or uniform.
            **kwargs: ``predict``/``callable_fn`` to wrap in a ``GenericProvider``
                when ``provider`` is not supplied.
        """
        if provider is None:
            predict_fn = kwargs.get("predict") or kwargs.get("callable_fn")
            if predict_fn is None:
                raise ConfigurationError(
                    "register_provider requires a PredictionProvider or a "
                    "predict/callable_fn argument"
                )
            provider = GenericProvider(provider_id, predict_fn, provider_type)

        if weight is None:
            weight = self._provider_weights.get(provider_id, 1.0 / 5.0)

        self._engine.register_provider(provider, weight=weight)
        self._provider_weights[provider_id] = weight
        logger.info(
            "provider_registered provider_id=%s provider_type=%s weight=%s",
            provider_id,
            provider_type,
            weight,
        )

    def unregister_provider(self, provider_id: str) -> bool:
        """Unregister a prediction provider."""
        try:
            result = self._engine.unregister_provider(provider_id)
            self._provider_weights.pop(provider_id, None)
            logger.info("provider_unregistered provider_id=%s", provider_id)
            return result
        except Exception as exc:
            logger.error("provider_unregistration_failed: %s", exc)
            return False

    def get_provider(self, provider_id: str) -> dict[str, Any] | None:
        """Get provider information by ID."""
        provider = self._engine.get_provider(provider_id)
        if provider is None:
            return None
        return {
            "provider_id": provider.provider_id,
            "provider_type": provider.provider_type,
            "weight": self._provider_weights.get(provider_id, 1.0),
            "health": provider.health() if hasattr(provider, "health") else {},
        }

    @property
    def provider_ids(self) -> list[str]:
        """Return registered provider IDs."""
        return self._engine.provider_ids

    @property
    def strategy_count(self) -> int:
        """Return the number of registered strategies."""
        return self._engine.strategy_count
