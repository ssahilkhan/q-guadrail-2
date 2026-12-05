"""Fusion strategy implementations."""

from q_guardian.quantum.enums import FusionStrategyType
from q_guardian.quantum.fusion.strategies.adaptive import AdaptiveFusionStrategy
from q_guardian.quantum.fusion.strategies.base import FusedPrediction, FusionStrategy
from q_guardian.quantum.fusion.strategies.bayesian import BayesianFusionStrategy
from q_guardian.quantum.fusion.strategies.confidence import ConfidenceFusionStrategy
from q_guardian.quantum.fusion.strategies.max_confidence import MaxConfidenceFusionStrategy
from q_guardian.quantum.fusion.strategies.stacking import StackingFusionStrategy
from q_guardian.quantum.fusion.strategies.weighted_voting import WeightedVotingStrategy

__all__ = [
    "AdaptiveFusionStrategy",
    "BayesianFusionStrategy",
    "ConfidenceFusionStrategy",
    "FusedPrediction",
    "FusionStrategy",
    "MaxConfidenceFusionStrategy",
    "StackingFusionStrategy",
    "WeightedVotingStrategy",
]

# Single source of truth for fusion strategies the backend can actually
# execute at runtime.
IMPLEMENTED_STRATEGIES: dict[str, type[FusionStrategy]] = {
    FusionStrategyType.WEIGHTED_VOTING.value: WeightedVotingStrategy,
    FusionStrategyType.CONFIDENCE_BASED.value: ConfidenceFusionStrategy,
    FusionStrategyType.STACKING.value: StackingFusionStrategy,
    FusionStrategyType.ADAPTIVE.value: AdaptiveFusionStrategy,
    FusionStrategyType.BAYESIAN.value: BayesianFusionStrategy,
    FusionStrategyType.MAX_CONFIDENCE.value: MaxConfidenceFusionStrategy,
}

# Strategies whose interface exists but whose implementation is a stub.
INTERFACE_ONLY_STRATEGIES: tuple[str, ...] = ()

# Status values reported for each fusion strategy.
STATUS_IMPLEMENTED = "implemented"
STATUS_INTERFACE_ONLY = "interface_only"
STATUS_UNAVAILABLE = "unavailable"


def describe_strategies(scan_strategy: str | None = None) -> list[dict[str, object]]:
    """Describe every known fusion strategy honestly.

    ``status`` is ``implemented`` only when the class can actually be built;
    ``interface_only`` strategies are reserved names without an implementation;
    ``unavailable`` means an implementation is registered but could not be
    instantiated (``reason`` says why). ``used_by_scans`` is true only for the
    strategy named by ``scan_strategy`` - the one live scans really run - and is
    false for everything else, including strategies that work through the engine
    API.
    """
    described: list[dict[str, object]] = []
    for key, cls in IMPLEMENTED_STRATEGIES.items():
        entry: dict[str, object] = {"id": key, "status": STATUS_IMPLEMENTED}
        try:
            instance = cls()
        except Exception as exc:  # a broken strategy must be reported, not hide the others
            entry["status"] = STATUS_UNAVAILABLE
            entry["label"] = key
            entry["description"] = ""
            entry["reason"] = f"{type(exc).__name__}: {exc}"[:200]
        else:
            entry["label"] = instance.display_name
            entry["description"] = instance.description
        entry["used_by_scans"] = key == scan_strategy
        described.append(entry)
    for key in INTERFACE_ONLY_STRATEGIES:
        described.append(
            {
                "id": key,
                "status": STATUS_INTERFACE_ONLY,
                "label": key,
                "description": "",
                "reason": "Interface only - no implementation, not executable.",
                "used_by_scans": False,
            }
        )
    return described
