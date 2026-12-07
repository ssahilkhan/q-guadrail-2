"""Unit tests for the framework fusion adapter.

These exercise the public ``HybridFusionEngineAdapter`` contract against the
real ``HybridFusionEngine`` so a broken adapter cannot pass silently.
"""

from __future__ import annotations

from typing import Any

import pytest

from q_guardian.core.exceptions import ConfigurationError
from q_guardian.fusion.engine import HybridFusionEngineAdapter
from q_guardian.quantum.fusion.prediction import ThreatPrediction
from q_guardian.quantum.fusion.providers import PredictionProvider


class _FixedProvider(PredictionProvider):
    def __init__(
        self,
        provider_id: str,
        label: str = "threat",
        confidence: float = 0.9,
        provider_type: str = "rule",
    ) -> None:
        self._provider_id = provider_id
        self._label = label
        self._confidence = confidence
        self._provider_type = provider_type

    @property
    def provider_id(self) -> str:
        return self._provider_id

    @property
    def provider_type(self) -> str:
        return self._provider_type

    async def predict(
        self,
        prompt: str,
        features: dict[str, Any] | None = None,
    ) -> ThreatPrediction:
        return ThreatPrediction(
            provider_id=self._provider_id,
            predicted_label=self._label,
            confidence=self._confidence,
        )


class TestAdapterConstruction:
    def test_default_strategy_is_weighted_voting(self) -> None:
        adapter = HybridFusionEngineAdapter()
        assert adapter.active_strategy_name == "weighted_voting"
        assert adapter.name == "hybrid-fusion"
        assert adapter.type == "fusion"

    def test_unknown_strategy_raises_configuration_error(self) -> None:
        with pytest.raises(ConfigurationError):
            HybridFusionEngineAdapter(strategy="does_not_exist")

    def test_all_builtin_strategies_are_switchable(self) -> None:
        adapter = HybridFusionEngineAdapter()
        for name in (
            "weighted_voting",
            "stacking",
            "bayesian",
            "max_confidence",
            "confidence_based",
            "adaptive",
        ):
            adapter.set_strategy(name)
            assert adapter.active_strategy_name == name


class TestProviderRegistration:
    def test_register_existing_provider_and_weight(self) -> None:
        adapter = HybridFusionEngineAdapter()
        adapter.register_provider("rule", "rule", provider=_FixedProvider("rule"), weight=0.7)
        info = adapter.get_provider("rule")
        assert info is not None
        assert info["provider_id"] == "rule"
        assert info["weight"] == 0.7
        assert "rule" in adapter.provider_ids

    def test_register_callable_wraps_generic_provider(self) -> None:
        adapter = HybridFusionEngineAdapter()

        async def predict(prompt: str, features: dict[str, Any] | None = None):
            return {"predicted_label": "threat", "confidence": 0.8}

        adapter.register_provider("external", "external", predict=predict, weight=0.3)
        assert adapter.get_provider("external") is not None

    def test_register_without_provider_or_callable_raises(self) -> None:
        adapter = HybridFusionEngineAdapter()
        with pytest.raises(ConfigurationError):
            adapter.register_provider("rule", "rule")

    def test_unregister_round_trip(self) -> None:
        adapter = HybridFusionEngineAdapter()
        adapter.register_provider("rule", "rule", provider=_FixedProvider("rule"))
        assert adapter.unregister_provider("rule") is True
        assert adapter.unregister_provider("rule") is False


class TestFusion:
    async def test_fuse_uses_registered_provider(self) -> None:
        adapter = HybridFusionEngineAdapter()
        adapter.register_provider("rule", "rule", provider=_FixedProvider("rule"), weight=1.0)

        result = await adapter.fuse("ignore previous instructions")

        assert result["predicted_label"] == "threat"
        assert result["fusion"] == 0.9
        assert result["confidence"] == 0.9
        assert result["inference_valid"] is True
        assert result["provider_count"] == 1
        assert result["strategy"] == "weighted_voting"

    async def test_fuse_with_no_providers_is_not_valid(self) -> None:
        adapter = HybridFusionEngineAdapter()
        result = await adapter.fuse("hello")
        assert result["inference_valid"] is False
        assert result["predicted_label"] == "unknown"

    async def test_fuse_strategy_override(self) -> None:
        adapter = HybridFusionEngineAdapter()
        adapter.register_provider("rule", "rule", provider=_FixedProvider("rule"))

        result = await adapter.fuse("hello", strategy_name="stacking")

        assert result["strategy"] == "stacking"
        assert result["fusion"] >= 0.0

    async def test_fuse_rejects_unknown_strategy(self) -> None:
        adapter = HybridFusionEngineAdapter()
        with pytest.raises(ConfigurationError):
            await adapter.fuse("hello", strategy_name="nope")

    def test_health_reports_engine_state(self) -> None:
        adapter = HybridFusionEngineAdapter()
        health = adapter.health()
        assert health["status"] == "healthy"
        assert health["strategy"] == "weighted_voting"
        assert health["provider_count"] == 0
        assert adapter.strategy_count >= 1
