"""F-07: errors, timeouts, missing or malformed input can never turn into an allow."""

from __future__ import annotations

import pytest

from q_guardian.policy.core.evaluator import PolicyEvaluator
from q_guardian.policy.data import AdvancedPolicyDefinition, AdvancedRule, Condition
from q_guardian.policy.engine import AdvancedPolicyEngine
from q_guardian.policy.enums import ComparisonOperator
from q_guardian.policy.exceptions import PolicyNotFoundError

NAN = float("nan")


def _rule(field: str, op: ComparisonOperator, value: object, action: str, **kw) -> AdvancedRule:
    return AdvancedRule(
        name=f"{field}-{action}",
        condition=Condition(field=field, operator=op, value=value),
        action=action,
        **kw,
    )


def _erroring_deny(priority: int = 0) -> AdvancedRule:
    # A NaN input makes the numeric comparison raise PolicyEvaluationError.
    return _rule("score", ComparisonOperator.GT, 0.5, "deny", priority=priority)


class TestRuleErrorsFailClosed:
    def test_errored_deny_rule_with_default_allow_does_not_allow(self) -> None:
        policy = AdvancedPolicyDefinition(
            name="p", default_action="allow", rules=[_erroring_deny()]
        )
        result = PolicyEvaluator().evaluate(policy, {"score": NAN})
        assert result.action == "deny"
        assert result.errored_rules
        assert any("fail closed" in line for line in result.reasoning)

    def test_errored_higher_priority_rule_beats_lower_priority_allow(self) -> None:
        policy = AdvancedPolicyDefinition(
            name="p",
            rules=[
                _erroring_deny(priority=0),
                _rule("role", ComparisonOperator.EQ, "admin", "allow", priority=5),
            ],
        )
        result = PolicyEvaluator().evaluate(policy, {"score": NAN, "role": "admin"})
        assert result.action == "deny"

    def test_errored_rule_never_downgrades_an_existing_block(self) -> None:
        policy = AdvancedPolicyDefinition(
            name="p",
            default_action="allow",
            rules=[
                _erroring_deny(priority=1),
                _rule("role", ComparisonOperator.EQ, "guest", "block", priority=0),
            ],
        )
        result = PolicyEvaluator().evaluate(policy, {"score": NAN, "role": "guest"})
        assert result.action == "block"

    def test_timeout_skips_rules_and_fails_closed(self) -> None:
        policy = AdvancedPolicyDefinition(
            name="p",
            default_action="allow",
            rules=[
                _rule("a", ComparisonOperator.EQ, 1, "warn", priority=0),
                _rule("role", ComparisonOperator.EQ, "x", "deny", priority=1),
            ],
        )
        result = PolicyEvaluator(timeout_seconds=-1).evaluate(policy, {"a": 2})
        assert result.errored_rules  # the unevaluated rule is recorded
        assert result.action == "deny"

    def test_healthy_evaluation_is_unchanged(self) -> None:
        ev = PolicyEvaluator()
        allow = AdvancedPolicyDefinition(
            name="p", rules=[_rule("role", ComparisonOperator.EQ, "admin", "allow")]
        )
        assert ev.evaluate(allow, {"role": "admin"}).action == "allow"
        assert ev.evaluate(allow, {"role": "guest"}).action == "deny"
        deny = AdvancedPolicyDefinition(
            name="e",
            default_action="allow",
            rules=[_rule("role", ComparisonOperator.EQ, "bad", "deny")],
        )
        assert ev.evaluate(deny, {"role": "bad"}).action == "deny"
        assert ev.evaluate(deny, {"role": "good"}).action == "allow"


class TestEngineFailsClosed:
    def test_no_active_policy_raises_instead_of_allowing(self) -> None:
        with pytest.raises(PolicyNotFoundError):
            AdvancedPolicyEngine().evaluate({"role": "admin"})

    def test_unknown_policy_id_raises(self) -> None:
        with pytest.raises(PolicyNotFoundError):
            AdvancedPolicyEngine().evaluate({"role": "admin"}, policy_id="does-not-exist")

    def test_registered_but_inactive_policy_is_not_used(self) -> None:
        engine = AdvancedPolicyEngine()
        engine.register_policy(AdvancedPolicyDefinition(name="p", default_action="allow"))
        with pytest.raises(PolicyNotFoundError):
            engine.evaluate({"role": "admin"})

    def test_invalid_policy_is_rejected_at_construction(self) -> None:
        with pytest.raises(ValueError):
            AdvancedPolicyDefinition(name="p", default_action="permit")

    @pytest.mark.parametrize("bad_context", [None, [], "admin", 5])
    def test_malformed_context_never_allows(self, bad_context: object) -> None:
        engine = AdvancedPolicyEngine()
        policy = AdvancedPolicyDefinition(
            name="p", default_action="allow", rules=[_erroring_deny()]
        )
        engine.register_policy(policy)
        engine.activate_policy(policy.policy_id)
        try:
            result = engine.evaluate(bad_context)  # type: ignore[arg-type]
        except Exception:
            return  # raising is fail-closed
        assert result.action != "allow"

    def test_unexpected_evaluator_exception_propagates_and_grants_nothing(self) -> None:
        engine = AdvancedPolicyEngine()
        policy = AdvancedPolicyDefinition(name="p", default_action="allow")
        engine.register_policy(policy)
        engine.activate_policy(policy.policy_id)

        def boom(*_a: object, **_k: object) -> None:
            raise RuntimeError("evaluator crashed")

        engine._evaluator.evaluate = boom  # type: ignore[method-assign]
        with pytest.raises(RuntimeError):
            engine.evaluate({"role": "admin"})
