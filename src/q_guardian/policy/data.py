"""Data models for the Advanced Policy Engine."""

from __future__ import annotations

import math
import uuid
from datetime import UTC, datetime
from typing import Any

from pydantic import BaseModel, Field, field_validator

from q_guardian.policy.core import safe_regex
from q_guardian.policy.enums import (
    ComparisonOperator,
    ConditionType,
    ConflictResolution,
    ConflictType,
    DSLFormat,
    LogicalOperator,
    Permission,
    PolicyStatus,
)
from q_guardian.policy.exceptions import PolicyEvaluationError


def _utcnow() -> datetime:
    return datetime.now(UTC)


def _uuid() -> str:
    return str(uuid.uuid4())


MAX_CONDITION_DEPTH = 32


def _finite(value: Any) -> float:
    """float(value), refusing NaN/inf (they compare False, so a deny rule would miss)."""
    number = float(value)
    if not math.isfinite(number):
        raise PolicyEvaluationError("numeric comparison needs a finite number")
    return number


# ---------------------------------------------------------------------------
# Condition models
# ---------------------------------------------------------------------------


class Condition(BaseModel):
    """A single comparison condition: ``field operator value``."""

    condition_id: str = Field(default_factory=_uuid)
    field: str
    operator: ComparisonOperator
    value: Any
    negated: bool = False
    condition_type: ConditionType = ConditionType.COMPARISON
    metadata: dict[str, Any] = Field(default_factory=dict)

    def evaluate(self, context: dict[str, Any], _depth: int = 0) -> bool:
        """Evaluate this condition against a context dict."""
        actual = context.get(self.field)
        # Missing-field rule: the positive comparison is false (EQ/NEQ compare against None);
        # only the "not" operators are true for a missing field. ``negated`` then inverts.
        if actual is None and self.operator not in (
            ComparisonOperator.EQ,
            ComparisonOperator.NEQ,
        ):
            result = self.operator in (ComparisonOperator.NOT_IN, ComparisonOperator.NOT_MATCHES)
        else:
            result = self._compare(actual, self.operator, self.value)
        return not result if self.negated else result

    def _compare(self, actual: Any, op: ComparisonOperator, expected: Any) -> bool:
        if op == ComparisonOperator.EQ:
            return self._coerce_equal(actual, expected)
        if op == ComparisonOperator.NEQ:
            return not self._coerce_equal(actual, expected)
        if op == ComparisonOperator.GT:
            return _finite(actual) > _finite(expected)
        if op == ComparisonOperator.GTE:
            return _finite(actual) >= _finite(expected)
        if op == ComparisonOperator.LT:
            return _finite(actual) < _finite(expected)
        if op == ComparisonOperator.LTE:
            return _finite(actual) <= _finite(expected)
        if op == ComparisonOperator.MATCHES:
            return safe_regex.search(str(expected), str(actual))
        if op == ComparisonOperator.NOT_MATCHES:
            return not safe_regex.search(str(expected), str(actual))
        if op in (ComparisonOperator.IN, ComparisonOperator.NOT_IN):
            # A str is iterable: ``"a" in "admin"`` style matching would hit single characters.
            if not isinstance(expected, (list, tuple, set, frozenset)):
                raise PolicyEvaluationError("IN/NOT_IN needs a list of values")
            found = str(actual) in [str(v) for v in expected]
            return found if op == ComparisonOperator.IN else not found
        if op == ComparisonOperator.CONTAINS:
            return str(expected) in str(actual)
        if op == ComparisonOperator.STARTS_WITH:
            return str(actual).startswith(str(expected))
        if op == ComparisonOperator.ENDS_WITH:
            return str(actual).endswith(str(expected))
        return False

    @staticmethod
    def _coerce_equal(actual: Any, expected: Any) -> bool:
        try:
            if float(actual) == float(expected):
                return True
        except (ValueError, TypeError):
            pass
        return str(actual) == str(expected)


class CompoundCondition(BaseModel):
    """A logical combination of conditions: ``AND / OR / NOT``."""

    condition_id: str = Field(default_factory=_uuid)
    operator: LogicalOperator
    conditions: list[Condition | CompoundCondition] = Field(default_factory=list)
    metadata: dict[str, Any] = Field(default_factory=dict)

    def evaluate(self, context: dict[str, Any], _depth: int = 0) -> bool:
        """Evaluate this compound condition against a context dict."""
        if _depth > MAX_CONDITION_DEPTH:
            raise PolicyEvaluationError("condition nesting is too deep")
        if not self.conditions:
            return True

        def sub(c: Condition | CompoundCondition) -> bool:
            return c.evaluate(context, _depth + 1)

        if self.operator == LogicalOperator.NOT:
            return not sub(self.conditions[0])
        if self.operator == LogicalOperator.AND:
            return all(sub(c) for c in self.conditions)
        if self.operator == LogicalOperator.OR:
            return any(sub(c) for c in self.conditions)

        return False


# ---------------------------------------------------------------------------
# Rule & Policy models
# ---------------------------------------------------------------------------


class AdvancedRule(BaseModel):
    """An advanced policy rule with rich conditions and action parameters."""

    rule_id: str = Field(default_factory=_uuid)
    name: str = ""
    description: str = ""
    condition: Condition | CompoundCondition
    action: str = "allow"
    action_params: dict[str, Any] = Field(default_factory=dict)
    severity: str = "medium"
    priority: int = 0
    enabled: bool = True
    tags: list[str] = Field(default_factory=list)
    valid_from: datetime | None = None
    valid_until: datetime | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)

    @field_validator("valid_from", "valid_until")
    @classmethod
    def _require_timezone(cls, value: datetime | None) -> datetime | None:
        # A naive datetime cannot be compared with the UTC clock; reject it at the boundary.
        if value is not None and value.tzinfo is None:
            msg = "validity timestamps must be timezone-aware"
            raise ValueError(msg)
        return value

    def is_temporal(self) -> bool:
        return self.valid_from is not None or self.valid_until is not None

    def is_valid_now(self) -> bool:
        now = _utcnow()
        if self.valid_from and now < self.valid_from:
            return False
        return not (self.valid_until and now > self.valid_until)

    def evaluate(self, context: dict[str, Any]) -> bool:
        if not self.enabled:
            return False
        if self.is_temporal() and not self.is_valid_now():
            return False
        return self.condition.evaluate(context)


class AdvancedPolicyDefinition(BaseModel):
    """Full policy definition with versioning and lifecycle."""

    policy_id: str = Field(default_factory=_uuid)
    name: str
    description: str = ""
    version: str = "1.0.0"
    status: PolicyStatus = PolicyStatus.DRAFT
    rules: list[AdvancedRule] = Field(default_factory=list)
    default_action: str = "deny"
    default_action_params: dict[str, Any] = Field(default_factory=dict)
    default_severity: str = "low"
    tags: list[str] = Field(default_factory=list)
    metadata: dict[str, Any] = Field(default_factory=dict)
    created_at: datetime = Field(default_factory=_utcnow)
    updated_at: datetime = Field(default_factory=_utcnow)
    created_by: str = ""
    parent_policy_id: str | None = None  # for composition/inheritance

    def enabled_rules(self) -> list[AdvancedRule]:
        return [r for r in self.rules if r.enabled]

    @classmethod
    def from_persisted(cls, data: dict[str, Any]) -> AdvancedPolicyDefinition:
        """Load a stored policy without changing what it meant when it was saved.

        Policies written before default-deny had no stored ``default_action`` and
        behaved as "allow"; keep that for them. New policies omit it and deny.
        """
        if "default_action" not in data:
            data = {**data, "default_action": "allow"}
        return cls(**data)

    @field_validator("default_action")
    @classmethod
    def _validate_default_action(cls, value: str) -> str:
        allowed = {"allow", "deny", "review", "warn", "block"}
        if value not in allowed:
            raise ValueError(f"default_action must be one of {allowed}, got {value!r}")
        return value


class PolicyVersion(BaseModel):
    """A snapshot of a policy version for lifecycle management."""

    version_id: str = Field(default_factory=_uuid)
    policy_id: str
    version: str
    policy_snapshot: AdvancedPolicyDefinition
    changelog: str = ""
    created_at: datetime = Field(default_factory=_utcnow)
    created_by: str = ""


# ---------------------------------------------------------------------------
# Conflict & Simulation models
# ---------------------------------------------------------------------------


class ConflictResult(BaseModel):
    """Result of conflict detection between two rules or policies."""

    conflict_id: str = Field(default_factory=_uuid)
    conflict_type: ConflictType
    rule_id_a: str
    rule_id_b: str
    policy_id_a: str = ""
    policy_id_b: str = ""
    description: str = ""
    resolution: ConflictResolution = ConflictResolution.PRIORITY
    resolved: bool = False
    winning_rule_id: str = ""
    metadata: dict[str, Any] = Field(default_factory=dict)


class SimulationResult(BaseModel):
    """Result of a policy simulation (dry-run)."""

    simulation_id: str = Field(default_factory=_uuid)
    policy_id: str
    policy_name: str
    input_context: dict[str, Any]
    matched_rules: list[str] = Field(default_factory=list)
    action: str = "allow"
    action_params: dict[str, Any] = Field(default_factory=dict)
    severity: str = "low"
    reasoning: list[str] = Field(default_factory=list)
    would_execute: bool = True
    execution_time_ms: float = 0.0
    metadata: dict[str, Any] = Field(default_factory=dict)


class PolicyEvaluationResult(BaseModel):
    """Result of evaluating a policy against a context."""

    evaluation_id: str = Field(default_factory=_uuid)
    policy_id: str
    policy_name: str
    policy_version: str = ""
    matched_rules: list[str] = Field(default_factory=list)
    all_matching_rules: list[str] = Field(default_factory=list)
    # Rules that raised or were skipped on timeout; if non-empty, `action` is unreliable.
    errored_rules: list[str] = Field(default_factory=list)
    action: str = "allow"
    action_params: dict[str, Any] = Field(default_factory=dict)
    severity: str = "low"
    reasoning: list[str] = Field(default_factory=list)
    context: dict[str, Any] = Field(default_factory=dict)
    execution_time_ms: float = 0.0
    timestamp: datetime = Field(default_factory=_utcnow)
    metadata: dict[str, Any] = Field(default_factory=dict)


# ---------------------------------------------------------------------------
# RBAC models
# ---------------------------------------------------------------------------


class RBACPermission(BaseModel):
    """A role-based access control permission entry."""

    permission_id: str = Field(default_factory=_uuid)
    role: str
    permissions: list[Permission] = Field(default_factory=list)
    policy_ids: list[str] = Field(default_factory=list)  # empty = all policies
    metadata: dict[str, Any] = Field(default_factory=dict)


# ---------------------------------------------------------------------------
# DSL adapter models
# ---------------------------------------------------------------------------


class DSLAdapterResult(BaseModel):
    """Result of converting a policy to/from an external DSL format."""

    result_id: str = Field(default_factory=_uuid)
    source_format: DSLFormat
    target_format: DSLFormat = DSLFormat.CUSTOM
    raw_source: str = ""
    policy: AdvancedPolicyDefinition | None = None
    success: bool = True
    errors: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    metadata: dict[str, Any] = Field(default_factory=dict)
