"""Advanced Policy Evaluator — evaluates policies against contexts with full condition support."""

from __future__ import annotations

import copy
import time
from typing import Any

import structlog

from q_guardian.policy.core import safe_regex
from q_guardian.policy.data import (
    AdvancedPolicyDefinition,
    AdvancedRule,
    PolicyEvaluationResult,
)
from q_guardian.policy.exceptions import PolicyEvaluationError

logger = structlog.get_logger(__name__)

_DENY_ACTIONS = frozenset({"deny", "block"})


def _rule_order(rule: AdvancedRule) -> tuple[int, int, str]:
    """Lower priority number wins; on a tie an explicit deny wins; then rule_id for stability."""
    return (rule.priority, 0 if rule.action.lower() in _DENY_ACTIONS else 1, rule.rule_id)


def _check_inputs(policy: object, context: object) -> None:
    if not isinstance(policy, AdvancedPolicyDefinition):
        raise PolicyEvaluationError("policy must be an AdvancedPolicyDefinition")
    if not isinstance(context, dict):
        raise PolicyEvaluationError("context must be a dict")


class PolicyEvaluator:
    """Evaluates advanced policies with rich condition support.

    Fails closed: if a rule that could decide the outcome cannot be evaluated (error, bad
    value, timeout), the result is ``on_error_action`` (default deny), never the policy default.
    """

    def __init__(self, timeout_seconds: float = 5.0, on_error_action: str = "deny") -> None:
        self._timeout_seconds = timeout_seconds
        self._on_error_action = on_error_action

    def __setattr__(self, name: str, value: Any) -> None:
        # Fail-closed config is write-once: `evaluator._on_error_action = "allow"` is refused.
        if name in ("_timeout_seconds", "_on_error_action") and name in self.__dict__:
            raise AttributeError(f"{name} is read-only")
        object.__setattr__(self, name, value)

    @property
    def on_error_action(self) -> str:
        return self._on_error_action

    @property
    def timeout_seconds(self) -> float:
        return self._timeout_seconds

    def evaluate(
        self,
        policy: AdvancedPolicyDefinition,
        context: dict[str, Any],
    ) -> PolicyEvaluationResult:
        """Evaluate a policy against a context dict."""
        _check_inputs(policy, context)
        start = time.monotonic()
        reasoning: list[str] = [
            f"Evaluating policy '{policy.name}' (v{policy.version})",
            f"Context keys: {list(context.keys())}",
        ]
        all_matching: list[str] = []
        errored: list[str] = []
        winning_rule: AdvancedRule | None = None
        error_before_winner = False

        sorted_rules = sorted(policy.enabled_rules(), key=_rule_order)
        reasoning.append(f"Enabled rules: {len(sorted_rules)}")

        token = safe_regex.deadline.set(start + self._timeout_seconds)
        try:
            for index, rule in enumerate(sorted_rules):
                try:
                    matched = rule.evaluate(context)
                except Exception as e:
                    # Type name only: the message can quote request values.
                    reasoning.append(f"Rule '{rule.rule_id}' evaluation error: {type(e).__name__}")
                    errored.append(rule.rule_id)
                    matched = False
                    if winning_rule is None:
                        error_before_winner = True

                if matched:
                    all_matching.append(rule.rule_id)
                    reasoning.append(
                        f"Rule '{rule.name or rule.rule_id[:8]}' matched "
                        f"(action={rule.action}, priority={rule.priority})"
                    )
                    if winning_rule is None:
                        winning_rule = rule

                if (time.monotonic() - start) > self._timeout_seconds:
                    reasoning.append("Evaluation timed out")
                    rest = [r.rule_id for r in sorted_rules[index + 1 :]]
                    errored.extend(rest)
                    if rest and winning_rule is None:
                        error_before_winner = True
                    break
        finally:
            safe_regex.deadline.reset(token)

        if winning_rule is not None and not error_before_winner:
            action = winning_rule.action
            action_params = copy.deepcopy(winning_rule.action_params)
            severity = winning_rule.severity
            reasoning.append(f"Winning rule: '{winning_rule.name or winning_rule.rule_id[:8]}'")
        elif error_before_winner:
            winning_rule = None
            all_matching = []
            action = self._on_error_action
            action_params = {}
            severity = "high"
            reasoning.append(f"Rule evaluation failed -> fail closed, action={action}")
        else:
            action = policy.default_action
            action_params = copy.deepcopy(policy.default_action_params)
            severity = policy.default_severity
            reasoning.append(f"No rules matched -> default action={action}")

        elapsed_ms = (time.monotonic() - start) * 1000
        result = PolicyEvaluationResult(
            policy_id=policy.policy_id,
            policy_name=policy.name,
            policy_version=policy.version,
            matched_rules=[winning_rule.rule_id] if winning_rule else [],
            all_matching_rules=all_matching,
            errored_rules=errored,
            action=action,
            action_params=action_params,
            severity=severity,
            reasoning=reasoning,
            context=context,
            execution_time_ms=elapsed_ms,
        )
        logger.info(
            "policy_evaluated",
            policy_id=policy.policy_id,
            action=action,
            matched_count=len(all_matching),
            errored_count=len(errored),
            elapsed_ms=round(elapsed_ms, 2),
        )
        return result

    def evaluate_rules(
        self,
        rules: list[AdvancedRule],
        context: dict[str, Any],
    ) -> list[str]:
        """Return IDs of all matching rules; a rule that cannot be evaluated raises."""
        if not isinstance(context, dict):
            raise PolicyEvaluationError("context must be a dict")
        matching: list[str] = []
        for rule in sorted(rules, key=_rule_order):
            try:
                if rule.enabled and rule.evaluate(context):
                    matching.append(rule.rule_id)
            except PolicyEvaluationError:
                raise
            except Exception as e:
                raise PolicyEvaluationError(
                    f"rule could not be evaluated: {type(e).__name__}"
                ) from None
        return matching
