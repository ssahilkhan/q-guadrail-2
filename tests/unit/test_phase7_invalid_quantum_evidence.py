"""Phase 7 P1: an invalid quantum prediction must never become threat evidence.

The existing all-strategy exclusion test (test_scan_quantum_integration.py) uses an invalid
prediction with no risk attached and leaves out stacking, the HybridFusionEngine default. Here the
invalid prediction is adversarial - it claims "threat" with risk 1.0 - and every strategy,
including trained stacking, must fuse exactly as if it were absent.
"""

from __future__ import annotations

import random

import pytest

from q_guardian.quantum.fusion.prediction import ThreatPrediction
from q_guardian.quantum.fusion.strategies import (
    AdaptiveFusionStrategy,
    BayesianFusionStrategy,
    ConfidenceFusionStrategy,
    MaxConfidenceFusionStrategy,
    WeightedVotingStrategy,
)
from q_guardian.quantum.fusion.strategies.stacking import StackingFusionStrategy

WEIGHTS = {"random-forest": 0.35, "xgboost": 0.25, "qsvm": 0.15}


def _valid(pid: str, threat: float) -> ThreatPrediction:
    return ThreatPrediction(
        provider_id=pid,
        predicted_label="threat" if threat >= 0.5 else "benign",
        confidence=max(threat, 1 - threat),
        probabilities={"threat": threat, "benign": 1 - threat},
        risk_score=threat,
    )


def _poisoned_qsvm() -> ThreatPrediction:
    return ThreatPrediction(
        provider_id="qsvm",
        predicted_label="threat",
        confidence=1.0,
        probabilities={"threat": 1.0, "benign": 0.0},
        risk_score=1.0,
        is_valid=False,
        error_message="quantum inference timed out after 20.0s",
        execution_kind="simulated",
    )


def _trained_stacking() -> StackingFusionStrategy:
    rng = random.Random(5)
    samples, truth = [], []
    for _ in range(200):
        is_threat = rng.random() < 0.5
        centre = 0.8 if is_threat else 0.2
        samples.append(
            [
                _valid("random-forest", min(1, max(0, centre + rng.uniform(-0.1, 0.1)))),
                _valid("xgboost", min(1, max(0, centre + rng.uniform(-0.2, 0.2)))),
                _valid("qsvm", min(1, max(0, centre + rng.uniform(-0.1, 0.1)))),
            ]
        )
        truth.append("threat" if is_threat else "benign")
    strategy = StackingFusionStrategy()
    strategy.train_metalearner(samples, truth)
    return strategy


STRATEGIES = {
    "weighted_voting": WeightedVotingStrategy,
    "confidence": ConfidenceFusionStrategy,
    "max_confidence": MaxConfidenceFusionStrategy,
    "adaptive": AdaptiveFusionStrategy,
    "bayesian": BayesianFusionStrategy,
    "stacking_untrained": StackingFusionStrategy,
    "stacking_trained": _trained_stacking,
}


@pytest.mark.parametrize("name", sorted(STRATEGIES))
def test_invalid_threat_claim_is_inert(name: str) -> None:
    strategy = STRATEGIES[name]()
    benign = [_valid("random-forest", 0.1), _valid("xgboost", 0.2)]
    without = strategy.fuse(list(benign), weights=WEIGHTS)
    with_poison = strategy.fuse([*benign, _poisoned_qsvm()], weights=WEIGHTS)

    assert with_poison.predicted_label == without.predicted_label == "benign"
    assert with_poison.risk_score == pytest.approx(without.risk_score)
    assert with_poison.num_failed == 1
    assert with_poison.num_providers == without.num_providers == 2
    assert "qsvm" not in with_poison.provider_contributions


@pytest.mark.parametrize("name", sorted(STRATEGIES))
def test_only_invalid_predictions_yield_no_evidence(name: str) -> None:
    strategy = STRATEGIES[name]()
    fused = strategy.fuse([_poisoned_qsvm()], weights=WEIGHTS)
    assert fused.num_providers == 0
    assert fused.risk_score == 0.0
    assert fused.predicted_label != "threat"
