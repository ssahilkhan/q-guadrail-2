"""F-07: default-deny, historical-policy compatibility, adapter defaults, malformed input."""

from __future__ import annotations

import json

import pytest

from q_guardian.policy.adapters import RegoAdapter
from q_guardian.policy.core.evaluator import PolicyEvaluator
from q_guardian.policy.core.registry import PolicyRegistry
from q_guardian.policy.data import (
    AdvancedPolicyDefinition,
    AdvancedRule,
    CompoundCondition,
    Condition,
)
from q_guardian.policy.enums import ComparisonOperator, LogicalOperator
from q_guardian.policy.exceptions import PolicyEvaluationError


def _rule(action: str = "allow") -> AdvancedRule:
    return AdvancedRule(
        name="r",
        condition=Condition(field="role", operator=ComparisonOperator.EQ, value="admin"),
        action=action,
    )


class TestDefaultDeny:
    def test_omitted_default_is_deny(self) -> None:
        assert AdvancedPolicyDefinition(name="p").default_action == "deny"

    def test_no_rule_match_denies_and_explicit_allow_rule_allows(self) -> None:
        policy = AdvancedPolicyDefinition(name="p", rules=[_rule("allow")])
        ev = PolicyEvaluator()
        assert ev.evaluate(policy, {"role": "admin"}).action == "allow"
        assert ev.evaluate(policy, {"role": "guest"}).action == "deny"

    def test_missing_field_does_not_match_allow_rule(self) -> None:
        policy = AdvancedPolicyDefinition(name="p", rules=[_rule("allow")])
        assert PolicyEvaluator().evaluate(policy, {}).action == "deny"

    @pytest.mark.parametrize("bad", ["", "ALLOW", "permit", "false", None])
    def test_invalid_default_action_rejected(self, bad: object) -> None:
        with pytest.raises(ValueError):
            AdvancedPolicyDefinition(name="p", default_action=bad)  # type: ignore[arg-type]


class TestHistoricalPolicies:
    def test_persisted_policy_without_default_keeps_allow(self) -> None:
        data = AdvancedPolicyDefinition(name="old", default_action="allow").model_dump(mode="json")
        del data["default_action"]
        assert AdvancedPolicyDefinition.from_persisted(data).default_action == "allow"

    def test_persisted_explicit_default_is_preserved(self) -> None:
        data = AdvancedPolicyDefinition(name="x", default_action="review").model_dump(mode="json")
        assert AdvancedPolicyDefinition.from_persisted(data).default_action == "review"

    def test_registry_file_load_honours_legacy_policy(self, tmp_path) -> None:
        legacy = AdvancedPolicyDefinition(name="old").model_dump(mode="json")
        del legacy["default_action"]
        path = tmp_path / "policies.json"
        path.write_text(json.dumps({legacy["policy_id"]: legacy}), encoding="utf-8")
        reg = PolicyRegistry(storage_path=str(path))
        assert reg.get(legacy["policy_id"]).default_action == "allow"


class TestRegoDefaults:
    @pytest.mark.parametrize(
        ("source", "expected"),
        [
            ("package p\ndefault allow = false\nallow {\n input.a == 1\n}\n", "deny"),
            ("package p\ndefault allow = true\n", "allow"),
            ("package p\ndefault block = false\nblock {\n input.a > 1\n}\n", "allow"),
            ("package p\nallow {\n input.a == 1\n}\n", "deny"),  # no default -> undefined -> deny
        ],
    )
    def test_default_mapping(self, source: str, expected: str) -> None:
        result = RegoAdapter().to_policy(source)
        assert result.policy is not None
        assert result.policy.default_action == expected

    @pytest.mark.parametrize("action", ["allow", "deny", "block"])
    def test_export_import_roundtrip_preserves_default(self, action: str) -> None:
        policy = AdvancedPolicyDefinition(name="rt", rules=[_rule("block")], default_action=action)
        raw = RegoAdapter().from_policy(policy).raw_source
        back = RegoAdapter().to_policy(raw).policy
        assert back is not None
        assert (back.default_action == "allow") == (action == "allow")


class TestHardening:
    def test_nan_comparison_raises_instead_of_silently_not_matching(self) -> None:
        cond = Condition(field="s", operator=ComparisonOperator.GT, value=0.5)
        with pytest.raises(PolicyEvaluationError):
            cond.evaluate({"s": float("nan")})

    def test_excessive_nesting_rejected(self) -> None:
        cond: Condition | CompoundCondition = Condition(
            field="a", operator=ComparisonOperator.EQ, value=1
        )
        for _ in range(60):
            cond = CompoundCondition(operator=LogicalOperator.NOT, conditions=[cond])
        with pytest.raises(PolicyEvaluationError):
            cond.evaluate({"a": 1})

    def test_in_operator_requires_list(self) -> None:
        cond = Condition(field="r", operator=ComparisonOperator.IN, value="admin")
        with pytest.raises(PolicyEvaluationError):
            cond.evaluate({"r": "a"})

    def test_naive_validity_timestamp_rejected(self) -> None:
        from datetime import datetime

        with pytest.raises(ValueError):
            AdvancedRule(
                name="r",
                condition=Condition(field="a", operator=ComparisonOperator.EQ, value=1),
                valid_from=datetime(2020, 1, 1),
            )
