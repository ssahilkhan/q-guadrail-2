"""SDK plugin that exposes the Advanced Policy Engine to ``Guardian.enforce_policy()``."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from q_guardian.plugins.base import Plugin
from q_guardian.policy.exceptions import PolicyEngineError

if TYPE_CHECKING:
    from q_guardian.framework.context import FrameworkContext
    from q_guardian.policy.engine import AdvancedPolicyEngine

# Context and reasoning are left out: both can repeat sensitive input values.
_RESULT_FIELDS = {
    "policy_id",
    "policy_name",
    "policy_version",
    "matched_rules",
    "all_matching_rules",
    "action",
    "action_params",
    "severity",
}


class AdvancedPolicyPlugin(Plugin):
    """Evaluates every active policy and returns each decision.

    It decides only: acting on the returned ``action`` is the caller's job.
    The caller supplies the engine with its policies already registered and activated.
    """

    def __init__(self, engine: AdvancedPolicyEngine) -> None:
        self._engine = engine

    @property
    def name(self) -> str:
        return "advanced-policy"

    @property
    def version(self) -> str:
        return "1.0.0"

    @property
    def interfaces(self) -> list[str]:
        return ["policy_engine"]

    async def initialize(self, context: FrameworkContext) -> None:
        pass

    async def start(self) -> None:
        pass

    async def stop(self) -> None:
        pass

    async def enforce_policy(
        self, data: dict[str, Any], actor: str | None = None
    ) -> dict[str, Any]:
        """Evaluate ``data``; raise rather than let an unevaluated request look allowed.

        ``actor`` is the authenticated caller; the engine's RBAC (when enabled) checks it.
        """
        results = self._engine.evaluate_all(data, actor=actor)
        if not results:
            raise PolicyEngineError("No active policies: nothing was evaluated")
        errored = sorted({rule_id for r in results for rule_id in r.errored_rules})
        if errored:
            raise PolicyEngineError(f"Rules could not be evaluated: {', '.join(errored)}")
        return {"evaluations": [r.model_dump(include=_RESULT_FIELDS) for r in results]}
