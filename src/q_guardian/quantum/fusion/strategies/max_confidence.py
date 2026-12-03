"""MaxConfidenceFusionStrategy — selects the highest-confidence prediction.

The fused result is taken from the single provider whose prediction carries
the highest confidence score. This is a deterministic, explainable fusion
rule: the provider with the greatest confidence "wins", and its label,
confidence, and probabilities become the fused output.

Tie-breaking
------------
When two or more providers share the maximum confidence, the winner is the
provider with the lexicographically smallest ``provider_id``. This makes the
selection fully deterministic and independent of provider registration order.

Input handling
--------------
Predictions that are invalid (``is_valid == False``) are excluded. A
prediction whose confidence is not a finite number in ``[0, 1]`` is treated
as having no usable evidence and is excluded. If every provider is excluded,
an ``unknown`` result with confidence 0 is returned.
"""

from __future__ import annotations

import math
from typing import TYPE_CHECKING, Any

from q_guardian.quantum.fusion.strategies.base import FusedPrediction, FusionStrategy

if TYPE_CHECKING:
    from q_guardian.quantum.fusion.prediction import ThreatPrediction


class MaxConfidenceFusionStrategy(FusionStrategy):
    """Fuse by selecting the highest-confidence provider prediction."""

    @property
    def name(self) -> str:
        return "max_confidence"

    @property
    def display_name(self) -> str:
        return "Max Confidence"

    @property
    def description(self) -> str:
        return "Selects the prediction from the provider with the highest confidence"

    def fuse(
        self,
        predictions: list[ThreatPrediction],
        weights: dict[str, float] | None = None,
        **kwargs: Any,
    ) -> FusedPrediction:
        """Select the highest-confidence prediction.

        Args:
            predictions: Valid predictions from registered providers.
            weights: Accepted for interface compatibility but ignored — this
                strategy relies solely on each prediction's own confidence.
            **kwargs: Strategy-specific parameters (unused).

        Returns:
            A FusedPrediction mirroring the winning provider's output.
        """
        del weights  # unused: max confidence is intrinsic to each prediction
        all_predictions = list(predictions)
        valid = self._usable_predictions(predictions)
        num_failed = len(all_predictions) - len(valid)

        if not valid:
            return self._empty_result(all_predictions)

        # Deterministic tie-break: highest confidence first, then smallest
        # provider_id so the winner is independent of registration order.
        winner = sorted(
            valid, key=lambda p: (-p.confidence, p.provider_id)
        )[0]

        probabilities = dict(winner.probabilities) if winner.probabilities else {}
        if probabilities:
            self._validate_probabilities(probabilities)

        provider_contributions = {
            p.provider_id: (1.0 if p.provider_id == winner.provider_id else 0.0)
            for p in valid
        }

        return FusedPrediction(
            predicted_label=winner.predicted_label,
            confidence=round(float(winner.confidence), 6),
            probabilities={
                k: round(float(v), 6) for k, v in probabilities.items()
            },
            risk_score=round(float(winner.risk_score), 6),
            strategy_name="max_confidence",
            provider_contributions=provider_contributions,
            source_predictions=valid,
            num_providers=len(valid),
            num_failed=num_failed,
            reasoning_summary=(
                f"Max confidence: {winner.provider_id} wins at "
                f"{winner.confidence:.3f} ({winner.predicted_label})"
            ),
        )

    # ── Helpers ─────────────────────────────────────────────────────

    def _usable_predictions(
        self, predictions: list[ThreatPrediction]
    ) -> list[ThreatPrediction]:
        """Return predictions that are valid and have a usable confidence."""
        usable: list[ThreatPrediction] = []
        for pred in predictions:
            if not pred.is_valid:
                continue
            conf = pred.confidence
            if not isinstance(conf, (int, float)) or not math.isfinite(conf):
                continue
            if conf < 0.0 or conf > 1.0:
                continue
            usable.append(pred)
        return usable

    @staticmethod
    def _validate_probabilities(probabilities: dict[str, float]) -> None:
        for key, value in probabilities.items():
            if not isinstance(value, (int, float)) or not math.isfinite(value):
                msg = f"Probability for '{key}' is not a finite number: {value!r}"
                raise ValueError(msg)
            if value < 0.0 or value > 1.0:
                msg = f"Probability for '{key}' out of range [0, 1]: {value!r}"
                raise ValueError(msg)

    def _empty_result(
        self, all_predictions: list[ThreatPrediction]
    ) -> FusedPrediction:
        return FusedPrediction(
            predicted_label="unknown",
            confidence=0.0,
            probabilities={},
            risk_score=0.0,
            strategy_name="max_confidence",
            source_predictions=all_predictions,
            num_providers=0,
            num_failed=len(all_predictions),
            reasoning_summary="No valid predictions to fuse",
        )
