"""F4 / Q-F10: a quantum model with no decision is excluded, never voted as a threat."""

from __future__ import annotations

from typing import Any

import pytest

from q_guardian.quantum.fusion.adapters import QuantumModelProvider
from q_guardian.quantum.fusion.engine import HybridFusionEngine
from q_guardian.quantum.fusion.prediction import ThreatPrediction
from q_guardian.quantum.fusion.providers import PredictionProvider


class ViaPredictQuantum:
    name = "q1"

    def __init__(self, out: Any) -> None:
        self.out = out

    async def predict_quantum(self, fv: list[float]) -> Any:
        return self.out


class ViaPredict:
    name = "q2"

    def __init__(self, out: Any) -> None:
        self.out = out

    async def predict(self, fv: list[float]) -> Any:
        return self.out


NO_DECISION = [
    {},
    {"predicted_class": "unknown"},
    {"predicted_label": ""},
    {"predicted_class": None},
]


@pytest.mark.parametrize("out", NO_DECISION)
@pytest.mark.parametrize("model_cls", [ViaPredictQuantum, ViaPredict])
async def test_no_decision_is_invalid_and_not_a_threat(model_cls: Any, out: dict[str, Any]) -> None:
    p = await QuantumModelProvider(model_cls(out)).predict("x", {"feature_vector": [0.1]})
    assert p.is_valid is False
    assert p.predicted_label != "threat" and p.confidence == 0.0 and p.risk_score == 0.0


class Benign(PredictionProvider):
    provider_id = "classical"  # type: ignore[assignment]
    provider_type = "classical"  # type: ignore[assignment]

    async def predict(
        self, prompt: str, features: dict[str, Any] | None = None
    ) -> ThreatPrediction:
        return ThreatPrediction(
            provider_id="classical",
            predicted_label="benign",
            confidence=0.9,
            probabilities={"benign": 0.9, "threat": 0.1},
            risk_score=0.1,
        )


async def test_unknown_quantum_does_not_flip_fused_decision() -> None:
    engine = HybridFusionEngine()
    engine.register_provider(Benign())
    engine.register_provider(
        QuantumModelProvider(ViaPredictQuantum({"predicted_class": "unknown"}))
    )
    fused = await engine.fuse("hello", features={"feature_vector": [0.1]})
    assert fused.predicted_label == "benign"
    valid = [p for p in fused.source_predictions if p.is_valid]
    assert [p.provider_id for p in valid] == ["classical"]


@pytest.mark.parametrize(
    ("out", "label"),
    [
        ({"predicted_class": "benign", "probabilities": {"benign": 0.1, "threat": 0.9}}, "threat"),
        ({"predicted_class": "injection", "probabilities": {"benign": 0.8}}, "benign"),
        ({"predicted_class": "benign", "probabilities": {"benign": 0.9}}, "benign"),
        ({"predicted_class": "injection", "confidence": 0.8}, "threat"),
    ],
)
async def test_label_is_consistent_with_probabilities(out: dict[str, Any], label: str) -> None:
    p = await QuantumModelProvider(ViaPredictQuantum(out)).predict("x", {"feature_vector": []})
    assert p.is_valid and p.predicted_label == label
    top = max(p.probabilities, key=lambda k: p.probabilities[k])
    assert top == label
