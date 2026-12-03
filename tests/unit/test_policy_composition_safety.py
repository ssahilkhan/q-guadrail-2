"""Module D2: composition identity, inheritance limits, override validation, deny preservation."""

from __future__ import annotations

import pytest

from q_guardian.policy.composition import PolicyComposer
from q_guardian.policy.core.evaluator import PolicyEvaluator
from q_guardian.policy.data import AdvancedPolicyDefinition as P
from q_guardian.policy.data import AdvancedRule as R
from q_guardian.policy.data import Condition
from q_guardian.policy.enums import ComparisonOperator as Op
from q_guardian.policy.enums import PolicyStatus
from q_guardian.policy.exceptions import PolicyCompositionError

C = PolicyComposer()


def cond(field="x", value=1):
    return Condition(field=field, operator=Op.EQ, value=value)


def parent(**kw):
    return P(
        name="parent",
        status=PolicyStatus.ACTIVE,
        created_by="alice",
        default_action="deny",
        rules=[R(name="deny-x", action="deny", priority=5, condition=cond())],
        **kw,
    )


def test_child_has_fresh_identity_draft_status_new_rule_ids_and_no_inherited_creator():
    p = parent()
    child = C.inherit(p, "child")
    assert child.policy_id and child.policy_id != p.policy_id
    assert child.parent_policy_id == p.policy_id
    assert child.status is PolicyStatus.DRAFT
    assert child.created_by == ""
    assert child.rules[0].rule_id != p.rules[0].rule_id
    assert p.status is PolicyStatus.ACTIVE  # the parent is untouched


def test_merge_and_template_results_are_fresh_drafts():
    p = parent()
    m = C.merge(p, P(name="o", rules=[R(name="other", action="warn", condition=cond("y"))]))
    t = C.apply_template(p, "from-template")
    for out in (m, t):
        assert out.policy_id and out.policy_id != p.policy_id
        assert out.status is PolicyStatus.DRAFT and out.created_by == ""
        assert {r.rule_id for r in out.rules}.isdisjoint({r.rule_id for r in p.rules})


def test_sixth_inheritance_level_raises_and_five_are_allowed():
    node = parent()
    for i in range(5):
        node = C.inherit(node, f"c{i}")
    with pytest.raises(PolicyCompositionError):
        C.inherit(node, "too-deep")


def test_depth_cannot_be_reset_through_overrides():
    node = parent()
    for i in range(5):
        node = C.inherit(node, f"c{i}")
    with pytest.raises(PolicyCompositionError):
        C.inherit(node, "x", overrides={"metadata": {"inheritance_depth": 0}})
    forged = parent()
    forged.metadata["inheritance_depth"] = "zero"
    with pytest.raises(PolicyCompositionError):
        C.inherit(forged, "x")


@pytest.mark.parametrize(
    "key,value",
    [
        ("status", PolicyStatus.ACTIVE),
        ("created_by", "forged"),
        ("policy_id", "mine"),
        ("parent_policy_id", "other"),
        ("rules", ["not-a-rule"]),
        ("version", "9.9.9"),
        ("nonexistent", 1),
    ],
)
def test_identity_and_provenance_overrides_are_rejected(key, value):
    with pytest.raises(PolicyCompositionError):
        C.inherit(parent(), "child", overrides={key: value})


def test_override_with_wrong_type_is_rejected_by_the_model():
    with pytest.raises(PolicyCompositionError):
        C.inherit(parent(), "child", overrides={"tags": "not-a-list"})


def test_rule_override_cannot_set_arbitrary_rule_attributes():
    with pytest.raises(PolicyCompositionError):
        C.inherit(
            parent(),
            "c",
            rule_overrides=[{"match_by": "name", "match_value": "deny-x", "rule_id": "z"}],
        )


def test_inherit_cannot_turn_a_deny_rule_or_default_into_allow_without_opt_in():
    ro = [{"match_by": "name", "match_value": "deny-x", "action": "allow"}]
    with pytest.raises(PolicyCompositionError):
        C.inherit(parent(), "c", rule_overrides=ro)
    with pytest.raises(PolicyCompositionError):
        C.inherit(parent(), "c", overrides={"default_action": "allow"})
    child = C.inherit(parent(), "c", rule_overrides=ro, allow_deny_downgrade=True)
    assert child.rules[0].action == "allow"


def test_merge_override_cannot_replace_base_deny_with_allow():
    overlay = P(name="o", rules=[R(name="deny-x", action="allow", condition=cond())])
    with pytest.raises(PolicyCompositionError):
        C.merge(parent(), overlay, strategy="override")
    assert (
        C.merge(parent(), overlay, "override", allow_deny_downgrade=True).rules[0].action == "allow"
    )


@pytest.mark.parametrize("strategy", ["override", "append", "interleave"])
def test_overlay_allow_never_outranks_base_deny_in_evaluation(strategy):
    overlay = P(name="o", rules=[R(name="allow-all", action="allow", priority=0, condition=cond())])
    merged = C.merge(parent(), overlay, strategy)
    assert PolicyEvaluator().evaluate(merged, {"x": 1}).action == "deny"


def test_merge_with_opt_in_lets_the_overlay_win():
    overlay = P(name="o", rules=[R(name="allow-all", action="allow", priority=0, condition=cond())])
    merged = C.merge(parent(), overlay, "append", allow_deny_downgrade=True)
    assert PolicyEvaluator().evaluate(merged, {"x": 1}).action == "allow"


def test_merge_keeps_base_default_action_and_rejects_unknown_strategy():
    overlay = P(name="o", default_action="allow")
    assert C.merge(parent(), overlay).default_action == "deny"
    with pytest.raises(PolicyCompositionError):
        C.merge(parent(), overlay, strategy="bogus")


def test_interleave_order_is_deterministic_regardless_of_input_order():
    a = R(name="a", action="allow", priority=1, condition=cond("a"), rule_id="a")
    d = R(name="d", action="deny", priority=1, condition=cond("d"), rule_id="d")
    m1 = C.merge(P(name="b1", rules=[a]), P(name="o1", rules=[d]), "interleave", True)
    m2 = C.merge(P(name="b2", rules=[d]), P(name="o2", rules=[a]), "interleave", True)
    assert [r.action for r in m1.rules] == [r.action for r in m2.rules] == ["deny", "allow"]
