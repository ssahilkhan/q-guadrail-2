"""Phase 7 P7-D1: the trained stacking meta-learner was direction-blind.

Reproduction (PHASE7_FINAL_VERIFICATION_REPORT.md, fusion_verify.py): train on 200 samples
where the random forest is informative; afterwards RF 0.9 and RF 0.1 both fused to threat
0.500203. Root cause: the meta-learner feature was ``confidence = max(p, 1 - p)``, identical
for "90% threat" and "90% benign", and 100 gradient steps at lr 0.01 left it near 0.5.
"""

from __future__ import annotations

import random

import pytest

from q_guardian.quantum.fusion.engine import HybridFusionEngine
from q_guardian.quantum.fusion.prediction import ThreatPrediction
from q_guardian.quantum.fusion.strategies.stacking import StackingFusionStrategy


def _p(provider: str, threat: float, *, valid: bool = True) -> ThreatPrediction:
    return ThreatPrediction(
        provider_id=provider,
        predicted_label="threat" if threat >= 0.5 else "benign",
        confidence=max(threat, 1 - threat),
        probabilities={"threat": threat, "benign": 1 - threat},
        risk_score=threat,
        is_valid=valid,
        error_message="" if valid else "failed",
    )


def _trained(seed: int = 0, n: int = 200) -> StackingFusionStrategy:
    rng = random.Random(seed)
    samples, truth = [], []
    for _ in range(n):
        is_threat = rng.random() < 0.5
        centre = 0.8 if is_threat else 0.2
        rf = min(1.0, max(0.0, centre + rng.uniform(-0.15, 0.15)))
        samples.append([_p("random-forest", rf), _p("rule-engine", rng.random())])
        truth.append("threat" if is_threat else "benign")
    strategy = StackingFusionStrategy()
    strategy.train_metalearner(samples, truth)
    return strategy


def test_reported_reproduction_now_separates_threat_from_benign() -> None:
    strategy = _trained()
    high = strategy.fuse([_p("random-forest", 0.9), _p("rule-engine", 0.5)])
    low = strategy.fuse([_p("random-forest", 0.1), _p("rule-engine", 0.5)])
    assert high.predicted_label == "threat"
    assert low.predicted_label == "benign"
    assert high.risk_score > 0.8
    assert low.risk_score < 0.2
    assert high.risk_score != pytest.approx(low.risk_score)


def test_mirror_inputs_give_mirror_outputs() -> None:
    """Same confidence, opposite direction, must not fuse to the same probability."""
    strategy = _trained(seed=3)
    for threat in (0.6, 0.75, 0.95):
        up = strategy.fuse([_p("random-forest", threat), _p("rule-engine", 0.5)])
        down = strategy.fuse([_p("random-forest", 1 - threat), _p("rule-engine", 0.5)])
        assert up.probabilities["threat"] > 0.5 > down.probabilities["threat"]


def test_uninformative_provider_gets_small_weight() -> None:
    strategy = _trained(seed=7, n=400)
    order = strategy._provider_order
    weights = dict(zip(order, strategy._weights, strict=True))
    assert abs(weights["random-forest"]) > 5 * abs(weights["rule-engine"])


def test_inverted_provider_is_learned_with_negative_weight() -> None:
    """A provider that is reliably wrong carries information in the other direction."""
    rng = random.Random(11)
    samples, truth = [], []
    for _ in range(300):
        is_threat = rng.random() < 0.5
        inverted = 0.15 if is_threat else 0.85
        samples.append([_p("contrarian", inverted)])
        truth.append("threat" if is_threat else "benign")
    strategy = StackingFusionStrategy()
    strategy.train_metalearner(samples, truth)
    assert strategy.fuse([_p("contrarian", 0.1)]).predicted_label == "threat"
    assert strategy.fuse([_p("contrarian", 0.9)]).predicted_label == "benign"


def test_missing_or_invalid_provider_is_neutral_not_benign_evidence() -> None:
    strategy = _trained()
    base = strategy.fuse([_p("rule-engine", 0.5)])
    with_failed_rf = strategy.fuse([_p("random-forest", 0.95, valid=False), _p("rule-engine", 0.5)])
    assert with_failed_rf.num_failed == 1
    assert with_failed_rf.risk_score == pytest.approx(base.risk_score)
    assert 0.3 < base.risk_score < 0.7


def test_one_class_training_stays_finite() -> None:
    strategy = StackingFusionStrategy()
    strategy.train_metalearner([[_p("rf", 0.9)] for _ in range(20)], ["threat"] * 20)
    result = strategy.fuse([_p("rf", 0.9)])
    assert 0.0 <= result.risk_score <= 1.0


def test_engine_default_strategy_is_the_fixed_stacking() -> None:
    assert isinstance(HybridFusionEngine().active_strategy, StackingFusionStrategy)
