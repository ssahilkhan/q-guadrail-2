"""Module D1: fail-closed evaluation and bounded execution of the policy engine."""

from __future__ import annotations

import time
from datetime import UTC, datetime, timedelta

import pytest
from pydantic import ValidationError

from q_guardian.policy.config import PolicyEngineConfig
from q_guardian.policy.core import safe_regex
from q_guardian.policy.core.condition_parser import parse_condition
from q_guardian.policy.core.evaluator import PolicyEvaluator
from q_guardian.policy.data import (
    AdvancedPolicyDefinition as P,
)
from q_guardian.policy.data import (
    AdvancedRule as R,
)
from q_guardian.policy.data import CompoundCondition, Condition
from q_guardian.policy.engine import AdvancedPolicyEngine
from q_guardian.policy.enums import ComparisonOperator as Op
from q_guardian.policy.enums import LogicalOperator
from q_guardian.policy.exceptions import ConditionParseError, PolicyEvaluationError


def cond(field, op, value, neg=False):
    return Condition(field=field, operator=op, value=value, negated=neg)


def deny_rule(c, **kw):
    return R(name="deny", action="deny", condition=c, **kw)


EV = PolicyEvaluator()


# A value no rule id can contain: rule ids are uuid4 hex plus "-", so the letter "z" never
# appears in one. The reasoning text embeds the rule id, so a value made of hex letters
# (such as "abc") collides with a random id now and then and makes the leak check flaky.
_LEAK_CANARY = "zq9-not-a-number"


def test_non_numeric_value_under_gt_denies_not_default_allow():
    p = P(name="p", default_action="allow", rules=[deny_rule(cond("score", Op.GT, 80))])
    r = EV.evaluate(p, {"score": _LEAK_CANARY})
    assert r.action == "deny" and r.errored_rules and r.matched_rules == []
    assert _LEAK_CANARY not in " ".join(r.reasoning)  # error text must not echo the value


def test_reasoning_check_is_independent_of_the_rule_id():
    """Deterministic regression: a rule id that contains the old value ("abc") is harmless.

    The reasoning embeds the rule id verbatim, so this id is exactly the collision that made
    the test above fail intermittently. The decision and the no-echo property must hold for it.
    """
    rule = deny_rule(cond("score", Op.GT, 80), rule_id="cfabc683-0000-4000-8000-000000000000")
    p = P(name="p", default_action="allow", rules=[rule])
    r = EV.evaluate(p, {"score": _LEAK_CANARY})
    text = " ".join(r.reasoning)
    assert rule.rule_id in text  # the id is echoed, which is the source of the old collision
    assert "abc" in text  # so a hex-letter value cannot be used as a canary
    assert r.action == "deny" and r.errored_rules == [rule.rule_id]
    assert _LEAK_CANARY not in text  # the real property: the offending value is never echoed
    assert "could not convert" not in text  # nor the exception message that quotes it


@pytest.mark.parametrize("bad", [float("nan"), float("inf"), "nan", "inf"])
def test_nan_and_inf_are_errors_not_silent_misses(bad):
    p = P(name="p", default_action="allow", rules=[deny_rule(cond("score", Op.GT, 80))])
    assert EV.evaluate(p, {"score": bad}).action == "deny"


def test_on_error_action_is_configurable_but_defaults_to_deny():
    p = P(name="p", default_action="allow", rules=[deny_rule(cond("s", Op.GT, 1))])
    assert PolicyEvaluator().evaluate(p, {"s": "x"}).action == "deny"
    assert PolicyEvaluator(on_error_action="review").evaluate(p, {"s": "x"}).action == "review"
    assert PolicyEngineConfig().on_error_action == "deny"


def test_error_after_the_winner_does_not_change_the_decision():
    p = P(
        name="p",
        default_action="deny",
        rules=[
            R(name="a", action="allow", priority=0, condition=cond("x", Op.EQ, 1)),
            R(name="b", action="deny", priority=5, condition=cond("s", Op.GT, 1)),
        ],
    )
    r = EV.evaluate(p, {"x": 1, "s": "oops"})
    assert r.action == "allow"  # decided by a lower-numbered rule before the broken one


def test_error_before_the_winner_fails_closed_even_when_a_later_rule_matches():
    p = P(
        name="p",
        default_action="allow",
        rules=[
            deny_rule(cond("s", Op.GT, 1), priority=0),
            R(name="allow", action="allow", priority=1, condition=cond("x", Op.EQ, 1)),
        ],
    )
    r = EV.evaluate(p, {"x": 1, "s": "oops"})
    assert r.action == "deny" and r.all_matching_rules == []


def test_engine_evaluate_and_evaluate_all_agree_on_errors():
    e = AdvancedPolicyEngine()
    p = P(name="p", default_action="allow", rules=[deny_rule(cond("s", Op.GT, 1))])
    e.register_policy(p)
    e.activate_policy(p.policy_id)
    ctx = {"s": "oops"}
    assert e.evaluate(ctx, p.policy_id).action == "deny"
    assert [r.action for r in e.evaluate_all(ctx)] == ["deny"]


def test_naive_valid_until_is_rejected_at_construction():
    with pytest.raises(ValidationError):
        deny_rule(cond("x", Op.EQ, 1), valid_until=datetime.now() + timedelta(days=1))
    deny_rule(cond("x", Op.EQ, 1), valid_until=datetime.now(UTC) + timedelta(days=1))


def test_in_with_a_string_is_an_error_not_character_membership():
    p = P(name="p", default_action="allow", rules=[deny_rule(cond("v", Op.IN, "admin"))])
    r = EV.evaluate(p, {"v": "a"})
    assert r.action == "deny" and r.errored_rules  # fail closed, and never a character match
    assert cond("v", Op.IN, ["admin"]).evaluate({"v": "a"}) is False
    assert cond("v", Op.IN, ["admin", "x"]).evaluate({"v": "x"}) is True
    assert cond("v", Op.NOT_IN, ["admin"]).evaluate({"v": "a"}) is True
    with pytest.raises(PolicyEvaluationError):
        cond("v", Op.NOT_IN, "admin").evaluate({"v": "a"})


@pytest.mark.parametrize(
    "policy,ctx", [(None, {}), ("p", {}), (P(name="p"), None), (P(name="p"), [1])]
)
def test_invalid_inputs_raise(policy, ctx):
    with pytest.raises(PolicyEvaluationError):
        EV.evaluate(policy, ctx)  # type: ignore[arg-type]


def test_evaluate_rules_raises_instead_of_skipping_a_broken_rule():
    with pytest.raises(PolicyEvaluationError):
        EV.evaluate_rules([deny_rule(cond("s", Op.GT, 1))], {"s": "x"})


def test_equal_priority_is_deterministic_and_deny_wins_the_tie():
    allow = R(name="a", action="allow", priority=1, condition=cond("x", Op.EQ, 1), rule_id="a")
    deny = R(name="d", action="deny", priority=1, condition=cond("x", Op.EQ, 1), rule_id="z")
    for rules in ([allow, deny], [deny, allow]):
        assert EV.evaluate(P(name="p", rules=rules), {"x": 1}).action == "deny"
    # Lower number still beats a deny with a higher number.
    low_allow = R(name="a", action="allow", priority=0, condition=cond("x", Op.EQ, 1))
    assert EV.evaluate(P(name="p", rules=[deny, low_allow]), {"x": 1}).action == "allow"
    # Same priority and action: rule_id decides, regardless of input order.
    r1 = R(name="1", action="allow", priority=1, condition=cond("x", Op.EQ, 1), rule_id="b")
    r2 = R(name="2", action="allow", priority=1, condition=cond("x", Op.EQ, 1), rule_id="a")
    assert EV.evaluate(P(name="p", rules=[r1, r2]), {"x": 1}).matched_rules == ["a"]


# --- regex -----------------------------------------------------------------


def test_matches_still_works():
    assert cond("n", Op.MATCHES, r"^test_.*").evaluate({"n": "test_x"}) is True
    assert cond("n", Op.MATCHES, r"^test_.*").evaluate({"n": "other"}) is False
    assert cond("n", Op.NOT_MATCHES, r"^test_").evaluate({"n": "other"}) is True


def test_catastrophic_regex_is_killed_within_budget_and_denies(monkeypatch):
    monkeypatch.setattr(safe_regex, "REGEX_TIMEOUT_SECONDS", 0.5)
    p = P(name="p", default_action="allow", rules=[deny_rule(cond("s", Op.MATCHES, r"^(a+)+$"))])
    t = time.monotonic()
    r = PolicyEvaluator(timeout_seconds=5).evaluate(p, {"s": "a" * 40 + "b"})
    assert time.monotonic() - t < 3.0  # the child was killed, not waited for
    assert r.action == "deny" and r.errored_rules


def test_regex_respects_the_remaining_evaluation_deadline(monkeypatch):
    monkeypatch.setattr(safe_regex, "REGEX_TIMEOUT_SECONDS", 30)
    p = P(name="p", default_action="allow", rules=[deny_rule(cond("s", Op.MATCHES, r"^(a+)+$"))])
    t = time.monotonic()
    r = PolicyEvaluator(timeout_seconds=0.5).evaluate(p, {"s": "a" * 40 + "b"})
    assert time.monotonic() - t < 3.0
    assert r.action == "deny"


def test_invalid_pattern_and_oversize_inputs_error():
    for pat, subj in [("(", "x"), ("a" * 1000, "x"), ("a", "x" * 10_000)]:
        with pytest.raises(PolicyEvaluationError):
            safe_regex.search(pat, subj)


def test_regex_subject_is_not_executed_or_interpreted():
    assert safe_regex.search("a", 'x"; import os #') is False


# --- depth -----------------------------------------------------------------


def test_deeply_nested_parens_raise_parse_error_not_recursion_error():
    with pytest.raises(ConditionParseError):
        parse_condition("(" * 3000 + "a == 1" + ")" * 3000)
    with pytest.raises(ConditionParseError):
        parse_condition("a == 1 AND " * 5000 + "b == 2")  # expression-length cap


def test_deep_programmatic_tree_errors_and_denies():
    c: Condition | CompoundCondition = cond("x", Op.EQ, 1)
    for _ in range(200):
        c = CompoundCondition(operator=LogicalOperator.NOT, conditions=[c])
    with pytest.raises(PolicyEvaluationError):
        c.evaluate({"x": 1})
    r = EV.evaluate(P(name="p", default_action="allow", rules=[deny_rule(c)]), {"x": 1})
    assert r.action == "deny"


# --- adapters --------------------------------------------------------------


def test_adapters_never_turn_a_bad_rule_into_an_allow_policy():
    from q_guardian.policy.adapters import CedarAdapter, JSONAdapter, RegoAdapter

    rego = "package t\ndefault allow = true\ndeny {\n    nonsense here\n}\n"
    r = RegoAdapter().to_policy(rego)
    assert r.success is False and r.policy is None and r.warnings
    cedar = "deny(principal, action, resource) when { garbage };"
    r = CedarAdapter().to_policy(cedar)
    assert r.success is False and r.policy is None
    assert JSONAdapter().to_policy("[1,2]").success is False
    assert JSONAdapter().to_policy('{"rules":[{"operator":"bogus"}]}').success is False


def test_adapter_size_cap():
    from q_guardian.policy.adapters import JSONAdapter

    assert JSONAdapter().to_policy(" " * 2_000_000).success is False


def test_engine_import_of_a_bad_policy_raises():
    from q_guardian.policy.enums import DSLFormat
    from q_guardian.policy.exceptions import DSLAdapterError

    with pytest.raises(DSLAdapterError):
        AdvancedPolicyEngine().import_from_dsl("deny {\n bad line\n}", DSLFormat.REGO)


def test_parser_depth_limit_message_not_recursion_fallback():
    with pytest.raises(ConditionParseError, match="too deep"):
        parse_condition("(" * 40 + "a == 1" + ")" * 40)


def test_naive_valid_from_is_rejected_too():
    with pytest.raises(ValidationError, match="timezone-aware"):
        deny_rule(cond("x", Op.EQ, 1), valid_from=datetime.now())
