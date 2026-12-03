"""Policy Composition — templates, inheritance, and overrides.

Composition never silently weakens a policy: a deny is not turned into an allow unless the caller
passes ``allow_deny_downgrade=True`` (which is logged), results are always new DRAFT policies with
their own identity, and identity/provenance fields cannot be overridden.
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

import structlog

from q_guardian.policy.core.evaluator import _rule_order as rule_order
from q_guardian.policy.data import AdvancedPolicyDefinition, AdvancedRule, _uuid
from q_guardian.policy.enums import PolicyStatus
from q_guardian.policy.exceptions import PolicyCompositionError

logger = structlog.get_logger(__name__)

_DEPTH_KEY = "inheritance_depth"
_DENY = frozenset({"deny", "block"})
_ALLOW = frozenset({"allow", "permit"})
# policy_id, status, created_by, rules, parent_policy_id, version... are set by the composer or
# the engine and are not overridable.
_OVERRIDABLE_FIELDS = frozenset(
    {
        "description",
        "default_action",
        "default_action_params",
        "default_severity",
        "tags",
        "metadata",
    }
)
_RULE_OVERRIDE_KEYS = frozenset({"action", "severity", "priority", "enabled", "action_params"})


class PolicyComposer:
    """Composes policies through templates, inheritance, and overrides."""

    def __init__(self, max_inheritance_depth: int = 5) -> None:
        self._templates: dict[str, AdvancedPolicyDefinition] = {}
        self._max_depth = max_inheritance_depth

    def register_template(self, template: AdvancedPolicyDefinition) -> None:
        self._templates[template.policy_id] = template
        logger.info("template_registered", template_id=template.policy_id, name=template.name)

    def get_template(self, template_id: str) -> AdvancedPolicyDefinition | None:
        return self._templates.get(template_id)

    def list_templates(self) -> list[AdvancedPolicyDefinition]:
        return list(self._templates.values())

    def inherit(
        self,
        parent: AdvancedPolicyDefinition,
        child_name: str,
        overrides: dict[str, Any] | None = None,
        rule_overrides: list[dict[str, Any]] | None = None,
        allow_deny_downgrade: bool = False,
    ) -> AdvancedPolicyDefinition:
        """Create a DRAFT child with its own identity."""
        depth = self._depth_of(parent) + 1
        if depth > self._max_depth:
            raise PolicyCompositionError(f"Maximum inheritance depth ({self._max_depth}) exceeded")

        child = self._fresh_copy(parent, child_name)
        child.parent_policy_id = parent.policy_id

        for key, value in (overrides or {}).items():
            if key not in _OVERRIDABLE_FIELDS:
                raise PolicyCompositionError(f"Field '{key}' cannot be overridden")
            setattr(child, key, value)
        if not isinstance(child.metadata, dict):
            raise PolicyCompositionError("metadata override must be a dict")
        child.metadata = {**child.metadata, _DEPTH_KEY: depth}  # not overridable via metadata
        for ro in rule_overrides or []:
            self._apply_rule_override(child, ro, allow_deny_downgrade)
        # Re-validate through the model so overrides cannot smuggle in wrong types.
        try:
            child = AdvancedPolicyDefinition.model_validate(child.model_dump())
        except ValueError as e:
            raise PolicyCompositionError("Override produced an invalid policy") from e
        if child.default_action.lower() in _ALLOW and parent.default_action.lower() not in _ALLOW:
            if not allow_deny_downgrade:
                raise PolicyCompositionError("Override would change the default action to allow")
            logger.warning("deny_downgrade_allowed", parent_id=parent.policy_id, scope="default")

        logger.info("policy_inherited", parent_id=parent.policy_id, child_name=child_name)
        return child

    def merge(
        self,
        base: AdvancedPolicyDefinition,
        overlay: AdvancedPolicyDefinition,
        strategy: str = "override",
        allow_deny_downgrade: bool = False,
    ) -> AdvancedPolicyDefinition:
        """Merge two policies into a new DRAFT. Strategy: 'override', 'append', 'interleave'.

        Base denies keep winning: an overlay rule that replaces a base deny with an allow
        raises, and overlay allow rules are placed below every base deny. The base default
        action is kept. ``allow_deny_downgrade=True`` opts out (logged).
        """
        if strategy not in ("override", "append", "interleave"):
            raise PolicyCompositionError(f"Unknown merge strategy '{strategy}'")
        merged = self._fresh_copy(base, f"{base.name}+{overlay.name}")
        merged.description = f"Merged from {base.name} and {overlay.name}"
        merged.parent_policy_id = None
        merged.metadata = {k: v for k, v in merged.metadata.items() if k != _DEPTH_KEY}
        deny_floor = max(
            (r.priority for r in base.rules if r.enabled and r.action.lower() in _DENY),
            default=None,
        )

        added: list[AdvancedRule] = []
        if strategy == "override":
            index = {r.name: i for i, r in enumerate(merged.rules) if r.name}
            for rule in overlay.rules:
                new = self._fresh_rule(rule)
                if rule.name and rule.name in index:
                    old = merged.rules[index[rule.name]]
                    if old.action.lower() in _DENY and new.action.lower() in _ALLOW:
                        if not allow_deny_downgrade:
                            raise PolicyCompositionError(
                                f"Overlay rule '{rule.name}' would replace a deny with an allow"
                            )
                        logger.warning("deny_downgrade_allowed", rule=rule.name, scope="merge")
                    merged.rules[index[rule.name]] = new
                else:
                    merged.rules.append(new)
                    added.append(new)
        else:
            added = [self._fresh_rule(r) for r in overlay.rules]
            merged.rules.extend(added)

        if deny_floor is not None and not allow_deny_downgrade:
            for rule in added:
                if rule.action.lower() in _ALLOW and rule.priority <= deny_floor:
                    rule.priority = deny_floor + 1

        if strategy == "interleave":
            merged.rules.sort(key=rule_order)  # same deterministic order the evaluator uses

        logger.info(
            "policies_merged",
            base_name=base.name,
            overlay_name=overlay.name,
            strategy=strategy,
            final_rule_count=len(merged.rules),
        )
        return merged

    def apply_template(
        self,
        template: AdvancedPolicyDefinition,
        policy_name: str,
        context: dict[str, Any] | None = None,
    ) -> AdvancedPolicyDefinition:
        """Apply a template to create a new DRAFT policy with optional variable substitution."""
        policy = self._fresh_copy(template, policy_name)

        if context:
            for key, value in context.items():
                placeholder = f"${{{key}}}"
                policy.description = policy.description.replace(placeholder, str(value))
                for rule in policy.rules:
                    rule.name = rule.name.replace(placeholder, str(value))
                    rule.description = rule.description.replace(placeholder, str(value))

        logger.info(
            "template_applied",
            template_id=template.policy_id,
            policy_name=policy_name,
        )
        return policy

    def get_inheritance_chain(
        self,
        policy: AdvancedPolicyDefinition,
        all_policies: dict[str, AdvancedPolicyDefinition],
    ) -> list[str]:
        """Get the full inheritance chain (list of policy IDs), stopping at cycles."""
        chain: list[str] = []
        current = policy
        visited: set[str] = set()

        while current.parent_policy_id and current.parent_policy_id not in visited:
            chain.append(current.parent_policy_id)
            visited.add(current.parent_policy_id)
            parent = all_policies.get(current.parent_policy_id)
            if parent is None:
                break
            current = parent

        return chain

    @staticmethod
    def _depth_of(policy: AdvancedPolicyDefinition) -> int:
        raw = policy.metadata.get(_DEPTH_KEY, 1 if policy.parent_policy_id else 0)
        if isinstance(raw, bool) or not isinstance(raw, int) or raw < 0:
            raise PolicyCompositionError("Invalid inheritance depth on parent policy")
        return raw

    @staticmethod
    def _fresh_rule(rule: AdvancedRule) -> AdvancedRule:
        new = rule.model_copy(deep=True)
        new.rule_id = _uuid()
        return new

    @classmethod
    def _fresh_copy(cls, source: AdvancedPolicyDefinition, name: str) -> AdvancedPolicyDefinition:
        """Deep copy with its own id, DRAFT status, new rule ids and no inherited creator."""
        now = datetime.now(UTC)
        copy = source.model_copy(deep=True)
        copy.policy_id = _uuid()
        copy.name = name
        copy.status = PolicyStatus.DRAFT
        copy.created_by = ""
        copy.created_at = copy.updated_at = now
        copy.rules = [cls._fresh_rule(r) for r in copy.rules]
        return copy

    @staticmethod
    def _apply_rule_override(
        policy: AdvancedPolicyDefinition,
        override: dict[str, Any],
        allow_deny_downgrade: bool = False,
    ) -> None:
        """Apply a rule override by matching name, index or action."""
        match_by = override.get("match_by", "name")
        match_value = override.get("match_value", "")
        unknown = set(override) - _RULE_OVERRIDE_KEYS - {"match_by", "match_value"}
        if unknown:
            raise PolicyCompositionError(f"Rule override keys not allowed: {sorted(unknown)}")

        for i, rule in enumerate(policy.rules):
            try:
                hit = (
                    (match_by == "name" and rule.name == match_value)
                    or (match_by == "index" and i == int(match_value))
                    or (match_by == "action" and rule.action == match_value)
                )
            except (TypeError, ValueError):
                raise PolicyCompositionError("Invalid rule override match value") from None
            if not hit:
                continue
            new_action = str(override.get("action", rule.action)).lower()
            if rule.action.lower() in _DENY and new_action in _ALLOW:
                if not allow_deny_downgrade:
                    raise PolicyCompositionError(
                        f"Override would turn deny rule '{rule.name or rule.rule_id}' into allow"
                    )
                logger.warning("deny_downgrade_allowed", rule=rule.name, scope="rule_override")
            for key in _RULE_OVERRIDE_KEYS:
                if key in override:
                    setattr(rule, key, override[key])
