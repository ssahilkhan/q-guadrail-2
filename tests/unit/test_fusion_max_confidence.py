"""Tests for MaxConfidenceFusionStrategy."""

from __future__ import annotations

import math
from types import SimpleNamespace
from typing import Any

import pytest

from q_guardian.quantum.fusion.prediction import ThreatPrediction
from q_guardian.quantum.fusion.strategies import (
    IMPLEMENTED_STRATEGIES,
    INTERFACE_ONLY_STRATEGIES,
)
from q_guardian.quantum.fusion.strategies.base import FusedPrediction
from q_guardian.quantum.fusion.strategies.max_confidence import (
    MaxConfidenceFusionStrategy,
)
from q_guardian.quantum.enums import FusionStrategyType


def _pred(
    provider_id: str,
    label: str,
    confidence: float,
    risk_score: float | None = None,
    probabilities: dict[str, float] | None = None,
    is_valid: bool = True,
) -> ThreatPrediction:
    if probabilities is None:
        probabilities = {"benign": 1.0 - confidence, "threat": confidence}
    return ThreatPrediction(
        provider_id=provider_id,
        predicted_label=label,
        confidence=confidence,
        risk_score=(
            risk_score if risk_score is not None else confidence
        ),
        probabilities=probabilities,
        is_valid=is_valid,
    )


# ── Registration ────────────────────────────────────────────────────


class TestRegistration:
    def test_implemented(self) -> None:
        assert FusionStrategyType.MAX_CONFIDENCE.value in IMPLEMENTED_STRATEGIES
        assert IMPLEMENTED_STRATEGIES["max_confidence"] is MaxConfidenceFusionStrategy

    def test_not_interface_only(self) -> None:
        assert FusionStrategyType.MAX_CONFIDENCE.value not in INTERFACE_ONLY_STRATEGIES

    def test_name(self) -> None:
        s = MaxConfidenceFusionStrategy()
        assert s.name == "max_confidence"


# ── Selection ───────────────────────────────────────────────────────


class TestSelection:
    def test_picks_highest_confidence(self) -> None:
        s = MaxConfidenceFusionStrategy()
        r = s.fuse(
            [
                _pred("a", "benign", 0.6),
                _pred("b", "threat", 0.9),
                _pred("c", "benign", 0.3),
            ]
        )
        assert r.predicted_label == "threat"
        assert r.confidence == pytest.approx(0.9)
        assert r.num_providers == 3

    def test_uses_winner_probabilities(self) -> None:
        s = MaxConfidenceFusionStrategy()
        r = s.fuse(
            [
                _pred("a", "benign", 0.5, probabilities={"benign": 0.5, "threat": 0.5}),
                _pred("b", "threat", 0.9, probabilities={"benign": 0.1, "threat": 0.9}),
            ]
        )
        assert r.probabilities == {"benign": 0.1, "threat": 0.9}
        assert r.risk_score == pytest.approx(0.9)

    def test_single_provider(self) -> None:
        s = MaxConfidenceFusionStrategy()
        r = s.fuse([_pred("a", "threat", 0.8)])
        assert r.predicted_label == "threat"
        assert r.confidence == pytest.approx(0.8)
        assert r.num_providers == 1
        assert r.num_failed == 0


# ── Tie-breaking ────────────────────────────────────────────────────


class TestTieBreaking:
    def test_tie_broken_by_provider_id(self) -> None:
        s = MaxConfidenceFusionStrategy()
        # "a" and "c" both 0.9; lexicographically smallest provider_id wins.
        r = s.fuse(
            [
                _pred("c", "threat", 0.9),
                _pred("a", "benign", 0.9),
                _pred("b", "threat", 0.5),
            ]
        )
        assert r.predicted_label == "benign"
        assert r.provider_contributions["a"] == pytest.approx(1.0)

    def test_tie_independent_of_input_order(self) -> None:
        s = MaxConfidenceFusionStrategy()
        forward = s.fuse(
            [_pred("c", "threat", 0.9), _pred("a", "benign", 0.9)]
        )
        reversed_ = s.fuse(
            [_pred("a", "benign", 0.9), _pred("c", "threat", 0.9)]
        )
        assert forward.predicted_label == reversed_.predicted_label
        assert forward.confidence == reversed_.confidence


# ── Invalid / missing confidence ────────────────────────────────────

class TestInvalidHandling:
    def test_invalid_prediction_excluded(self) -> None:
        s = MaxConfidenceFusionStrategy()
        r = s.fuse(
            [
                _pred("a", "threat", 0.9, is_valid=False),
                _pred("b", "benign", 0.4),
            ]
        )
        assert r.predicted_label == "benign"
        assert r.num_providers == 1
        assert r.num_failed == 1

    def test_all_invalid_unknown(self) -> None:
        s = MaxConfidenceFusionStrategy()
        r = s.fuse(
            [
                _pred("a", "threat", 0.9, is_valid=False),
                _pred("b", "benign", 0.4, is_valid=False),
            ]
        )
        assert r.predicted_label == "unknown"
        assert r.confidence == 0.0
        assert r.num_providers == 0

    def test_empty_input_unknown(self) -> None:
        s = MaxConfidenceFusionStrategy()
        r = s.fuse([])
        assert r.predicted_label == "unknown"
        assert r.confidence == 0.0

    def test_usable_excludes_non_finite_confidence(self) -> None:
        s = MaxConfidenceFusionStrategy()
        preds = [
            SimpleNamespace(is_valid=True, confidence=float("nan")),
            SimpleNamespace(is_valid=True, confidence=float("inf")),
            SimpleNamespace(is_valid=True, confidence=0.4),
        ]
        usable = s._usable_predictions(preds)  # type: ignore[arg-type]
        assert len(usable) == 1
        assert usable[0].confidence == 0.4

    def test_usable_excludes_out_of_range_confidence(self) -> None:
        s = MaxConfidenceFusionStrategy()
        preds = [
            SimpleNamespace(is_valid=True, confidence=1.5),
            SimpleNamespace(is_valid=True, confidence=-0.2),
            SimpleNamespace(is_valid=True, confidence=0.4),
        ]
        usable = s._usable_predictions(preds)  # type: ignore[arg-type]
        assert len(usable) == 1
        assert usable[0].confidence == 0.4

    def test_usable_excludes_invalid(self) -> None:
        s = MaxConfidenceFusionStrategy()
        preds = [
            SimpleNamespace(is_valid=False, confidence=0.9),
            SimpleNamespace(is_valid=True, confidence=0.4),
        ]
        usable = s._usable_predictions(preds)  # type: ignore[arg-type]
        assert len(usable) == 1
        assert usable[0].confidence == 0.4


# ── Probability validation ──────────────────────────────────────────


class TestProbabilityValidation:
    def test_out_of_range_probability_raises(self) -> None:
        s = MaxConfidenceFusionStrategy()
        with pytest.raises(ValueError, match="out of range"):
            s.fuse(
                [
                    _pred(
                        "a",
                        "threat",
                        0.9,
                        probabilities={"benign": 1.5, "threat": -0.5},
                    )
                ]
            )

    def test_non_finite_probability_raises(self) -> None:
        s = MaxConfidenceFusionStrategy()
        with pytest.raises(ValueError, match="finite"):
            s.fuse(
                [
                    _pred(
                        "a",
                        "threat",
                        0.9,
                        probabilities={"benign": float("nan"), "threat": 0.9},
                    )
                ]
            )
