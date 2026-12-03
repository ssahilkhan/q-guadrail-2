"""Guardian.enforce_policy() must reach the Advanced Policy Engine and never invent an allow."""

from __future__ import annotations

from q_guardian.policy.data import AdvancedPolicyDefinition, AdvancedRule, Condition
from q_guardian.policy.engine import AdvancedPolicyEngine
from q_guardian.policy.enums import ComparisonOperator
from q_guardian.policy.plugin import AdvancedPolicyPlugin
from q_guardian.sdk.guardian import Guardian


def _engine(*, activate: bool = True) -> AdvancedPolicyEngine:
    engine = AdvancedPolicyEngine()
    policy = AdvancedPolicyDefinition(
        name="tool-risk",
        rules=[
            AdvancedRule(
                rule_id="block-high-risk",
                condition=Condition(field="risk", operator=ComparisonOperator.GT, value=0.5),
                action="block",
                severity="high",
            )
        ],
    )
    engine.register_policy(policy)
    if activate:
        engine.activate_policy(policy.policy_id)
    return engine


async def _run(engine: AdvancedPolicyEngine, data: dict) -> dict:
    guardian = Guardian()
    guardian.register_plugin(AdvancedPolicyPlugin(engine))
    await guardian.start()
    try:
        return await guardian.enforce_policy(data)
    finally:
        await guardian.shutdown()


async def test_enforce_policy_returns_the_engine_decision_without_echoing_context() -> None:
    results = await _run(_engine(), {"risk": 0.9, "token": "SENSITIVE-VALUE"})

    outcome = results["advanced-policy"]
    assert outcome.success is True, outcome.error
    [evaluation] = outcome.data["evaluations"]
    assert evaluation["action"] == "block"
    assert evaluation["matched_rules"] == ["block-high-risk"]
    assert "SENSITIVE-VALUE" not in str(outcome.data)


async def test_enforce_policy_fails_when_no_policy_is_active() -> None:
    results = await _run(_engine(activate=False), {"risk": 0.9})

    outcome = results["advanced-policy"]
    assert outcome.success is False
    assert outcome.data is None or "evaluations" not in outcome.data
    assert "no active policies" in outcome.error.message.lower()


async def test_enforce_policy_does_not_fall_back_to_allow_when_a_rule_cannot_be_evaluated() -> None:
    results = await _run(_engine(), {"risk": "SENSITIVE-VALUE"})

    outcome = results["advanced-policy"]
    assert outcome.success is False
    assert "block-high-risk" in outcome.error.message
    assert "SENSITIVE-VALUE" not in outcome.error.message
