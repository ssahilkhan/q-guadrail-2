"""Advanced Policy Engine — main orchestrator tying all components together."""

from __future__ import annotations

import json
import time
from collections import deque
from typing import TYPE_CHECKING, Any

import structlog

from q_guardian.audit import EventType, Outcome, emit_audit_event_nowait
from q_guardian.logging.redaction import redact_sensitive
from q_guardian.policy.config import PolicyEngineConfig
from q_guardian.policy.core.condition_parser import parse_condition
from q_guardian.policy.core.conflict_detector import ConflictDetector
from q_guardian.policy.core.evaluator import PolicyEvaluator
from q_guardian.policy.core.registry import PolicyRegistry
from q_guardian.policy.core.simulation import SimulationEngine
from q_guardian.policy.core.version_manager import VersionManager
from q_guardian.policy.enums import Permission
from q_guardian.policy.events import (
    PolicyActivated,
    PolicyConflictDetected,
    PolicyDeactivated,
    PolicyEvaluated,
    PolicyRegistered,
    PolicySimulated,
    PolicyUpdated,
)
from q_guardian.policy.exceptions import (
    DSLAdapterError,
    PolicyConflictError,
    PolicyEngineError,
    PolicyNotFoundError,
    RBACError,
)

if TYPE_CHECKING:
    from q_guardian.policy.data import (
        AdvancedPolicyDefinition,
        CompoundCondition,
        Condition,
        ConflictResult,
        DSLAdapterResult,
        PolicyEvaluationResult,
        SimulationResult,
    )
    from q_guardian.policy.enums import DSLFormat

logger = structlog.get_logger(__name__)

MAX_EVENTS = 10_000  # bounded: the oldest events are dropped


_ALLOW_ACTIONS = frozenset({"allow", "permit", "warn"})  # warn does not block
_DENY_ACTIONS = frozenset({"deny", "block", "reject"})


def _outcome_for_action(action: str) -> str:
    """Map a policy action onto the audit outcome vocabulary."""
    if action in _ALLOW_ACTIONS:
        return Outcome.ALLOWED
    if action in _DENY_ACTIONS:
        return Outcome.DENIED
    return Outcome.PENDING  # review / unknown: no final decision yet


def _audit_context(context: dict[str, Any]) -> dict[str, Any]:
    # Only real values: an empty string would overwrite the middleware's request context.
    wanted = (str(context.get("request_id", "")), str(context.get("client_ip", "")))
    return {k: v for k, v in zip(("request_id", "client_ip"), wanted, strict=True) if v}


class AdvancedPolicyEngine:
    """Full-featured policy engine with advanced conditions, versioning,
    conflict detection, simulation, DSL adapters, RBAC, and composition.
    """

    def __init__(self, config: PolicyEngineConfig | None = None) -> None:
        # Private copy: later mutation of the caller's config object cannot change the engine.
        self._config = (config or PolicyEngineConfig()).model_copy(deep=True)

        # Core components
        self._registry = PolicyRegistry(
            storage_path=self._config.storage_path if self._config.persist_to_file else None,
            auto_save=self._config.auto_save,
        )
        self._evaluator = PolicyEvaluator(
            timeout_seconds=self._config.evaluation_timeout_seconds,
            on_error_action=self._config.on_error_action,
        )
        self._conflict_detector = ConflictDetector(
            resolution=self._config.default_conflict_resolution
        )
        self._version_manager = VersionManager(max_versions=self._config.max_versions_per_policy)
        self._simulation_engine = SimulationEngine(evaluator=self._evaluator)

        # Optional components (initialized lazily)
        self._rbac: Any = None
        self._composer: Any = None
        self._events: deque[Any] = deque(maxlen=MAX_EVENTS)

    # ------------------------------------------------------------------
    # Guards
    # ------------------------------------------------------------------

    def _authorize(self, actor: str | None, permission: Permission) -> None:
        """RBAC gate. Off: no check. On: fails closed if RBAC was never initialised or no
        actor is given."""
        if not self._config.enable_rbac:
            return
        if self._rbac is None:
            raise RBACError("RBAC is enabled but not initialised")
        if not actor:
            raise RBACError("An actor is required when RBAC is enabled")
        self._rbac.require_permission(actor, permission)

    @staticmethod
    def _check_id(policy_id: str | None) -> None:
        if policy_id is not None and (not isinstance(policy_id, str) or not policy_id.strip()):
            raise PolicyEngineError("policy_id must be a non-empty string")

    def _check_limits(self, policy: AdvancedPolicyDefinition) -> None:
        if len(policy.rules) > self._config.max_rules_per_policy:
            raise PolicyEngineError(
                f"Policy exceeds max_rules_per_policy ({self._config.max_rules_per_policy})"
            )
        limit = self._config.max_nested_depth
        for rule in policy.rules:
            if _depth(rule.condition, limit) > limit:
                raise PolicyEngineError(f"Rule condition exceeds max_nested_depth ({limit})")

    # ------------------------------------------------------------------
    # Registry operations
    # ------------------------------------------------------------------

    def register_policy(
        self,
        policy: AdvancedPolicyDefinition,
        created_by: str = "",
        actor: str | None = None,
    ) -> None:
        """Register a new policy with optional conflict detection."""
        self._authorize(actor, Permission.POLICY_CREATE)
        self._check_limits(policy)
        policy = policy.model_copy(deep=True)  # the registry never aliases the caller object

        # Auto-detect conflicts
        if self._config.auto_detect_conflicts:
            existing = self._registry.list_policies()
            for other in existing:
                conflicts = self._conflict_detector.detect_policy_conflicts(policy, other)
                for conflict in conflicts:
                    self._events.append(
                        PolicyConflictDetected(
                            conflict_type=conflict.conflict_type.value,
                            rule_id_a=conflict.rule_id_a,
                            rule_id_b=conflict.rule_id_b,
                            policy_id_a=conflict.policy_id_a,
                            policy_id_b=conflict.policy_id_b,
                        )
                    )
                    if not self._config.allow_overlapping_rules:
                        raise PolicyConflictError(
                            f"Conflicting rules detected: {conflict.description}"
                        )

        policy.created_by = created_by
        self._registry.register(policy)

        # Create initial version snapshot
        if self._config.enable_versioning:
            self._version_manager.create_snapshot(
                policy, changelog="Initial registration", created_by=created_by
            )

        self._events.append(
            PolicyRegistered(
                policy_id=policy.policy_id,
                policy_name=policy.name,
                version=policy.version,
            )
        )
        logger.info("policy_registered", policy_id=policy.policy_id, name=policy.name)

    def update_policy(
        self,
        policy: AdvancedPolicyDefinition,
        changelog: str = "",
        created_by: str = "",
        bump: str = "patch",
        actor: str | None = None,
    ) -> None:
        """Update a policy with version snapshot."""
        self._authorize(actor, Permission.POLICY_UPDATE)
        self._check_limits(policy)
        if self._config.enable_versioning:
            if self._config.auto_snapshot_on_update:
                self._version_manager.create_snapshot(
                    policy, changelog=changelog, created_by=created_by
                )
            self._version_manager.bump_version(policy, level=bump)

        self._registry.update(policy.model_copy(deep=True))
        self._events.append(
            PolicyUpdated(
                policy_id=policy.policy_id,
                policy_name=policy.name,
                new_version=policy.version,
            )
        )

    def activate_policy(self, policy_id: str, actor: str | None = None) -> None:
        self._authorize(actor, Permission.POLICY_ACTIVATE)
        self._check_id(policy_id)
        self._registry.activate(policy_id)
        policy = self._registry.get(policy_id)
        self._events.append(PolicyActivated(policy_id=policy_id, policy_name=policy.name))

    def deactivate_policy(self, policy_id: str, actor: str | None = None) -> None:
        self._authorize(actor, Permission.POLICY_DEACTIVATE)
        self._check_id(policy_id)
        self._registry.deactivate(policy_id)
        policy = self._registry.get(policy_id)
        self._events.append(PolicyDeactivated(policy_id=policy_id, policy_name=policy.name))

    def save(self, actor: str | None = None) -> None:
        """Persist now (for auto_save=False)."""
        self._authorize(actor, Permission.POLICY_UPDATE)
        self._registry.save()

    def get_policy(self, policy_id: str, actor: str | None = None) -> AdvancedPolicyDefinition:
        """A deep copy: editing it does not change the registered policy (use update_policy)."""
        self._authorize(actor, Permission.POLICY_READ)
        self._check_id(policy_id)
        return self._registry.get(policy_id).model_copy(deep=True)

    def list_policies(self, actor: str | None = None) -> list[AdvancedPolicyDefinition]:
        self._authorize(actor, Permission.POLICY_READ)
        return [p.model_copy(deep=True) for p in self._registry.list_policies()]

    def list_active_policies(self, actor: str | None = None) -> list[AdvancedPolicyDefinition]:
        self._authorize(actor, Permission.POLICY_READ)
        return [p.model_copy(deep=True) for p in self._registry.list_active()]

    # ------------------------------------------------------------------
    # Evaluation
    # ------------------------------------------------------------------

    def evaluate(
        self,
        context: dict[str, Any],
        policy_id: str | None = None,
        actor: str | None = None,
    ) -> PolicyEvaluationResult:
        """Evaluate a policy (or all active policies) against a context."""
        self._authorize(actor, Permission.POLICY_EVALUATE)
        self._check_id(policy_id)
        start = time.monotonic()

        if policy_id is not None:
            policy = self._registry.get(policy_id)
            result = self._evaluator.evaluate(policy, context)
        else:
            active = self._registry.list_active()
            if not active:
                raise PolicyNotFoundError("No active policies found")
            if len(active) > 1:
                # Picking one at random would make the decision depend on registration order.
                raise PolicyEngineError("policy_id is required when several policies are active")
            result = self._evaluator.evaluate(active[0], context)

        result.execution_time_ms = (time.monotonic() - start) * 1000
        # The result carries a redacted copy, never the caller dict or secret-looking values.
        result.context = redact_sensitive(None, "", {"context": result.context})["context"]

        self._events.append(
            PolicyEvaluated(
                policy_id=result.policy_id,
                policy_name=result.policy_name,
                action=result.action,
                matched_rules=result.matched_rules,
                execution_time_ms=result.execution_time_ms,
            )
        )

        # Audit (F-08): fail-open, synchronous-safe.
        emit_audit_event_nowait(
            source_module="policy.engine",
            event_type=EventType.POLICY_EVALUATED,
            resource={"type": "policy", "identifier": result.policy_id, "action": "evaluate"},
            decision={
                "outcome": _outcome_for_action(result.action),
                "reason": "policy_evaluation",
                "policy_id": result.policy_id,
                "matched_rules": list(result.matched_rules),
                "default_action": result.action,
            },
            context=_audit_context(context),
        )

        if self._config.log_evaluations:
            logger.info(
                "policy_evaluated",
                policy_id=result.policy_id,
                action=result.action,
                matched_count=len(result.matched_rules),
            )

        return result

    def evaluate_all(
        self,
        context: dict[str, Any],
        actor: str | None = None,
    ) -> list[PolicyEvaluationResult]:
        """Evaluate all active policies against a context."""
        self._authorize(actor, Permission.POLICY_EVALUATE)
        results: list[PolicyEvaluationResult] = []
        for policy in self._registry.list_active():
            result = self._evaluator.evaluate(policy, context)
            result.context = redact_sensitive(None, "", {"context": result.context})["context"]
            results.append(result)
        return results

    # ------------------------------------------------------------------
    # Simulation
    # ------------------------------------------------------------------

    def simulate(
        self,
        policy_id: str,
        context: dict[str, Any],
        actor: str | None = None,
    ) -> SimulationResult:
        """Dry-run evaluation of a policy."""
        self._authorize(actor, Permission.POLICY_SIMULATE)
        if not self._config.enable_simulation:
            raise PolicyEngineError("Simulation is disabled")
        self._check_sim_context(context)
        self._check_id(policy_id)
        policy = self._registry.get(policy_id)
        result = self._simulation_engine.simulate(policy, context)
        self._events.append(
            PolicySimulated(
                policy_id=policy_id,
                policy_name=policy.name,
                action=result.action,
                would_execute=result.would_execute,
            )
        )

        # Audit (F-08): fail-open, synchronous-safe.
        emit_audit_event_nowait(
            source_module="policy.engine",
            event_type=EventType.POLICY_SIMULATION,
            resource={"type": "policy", "identifier": policy_id, "action": "simulate"},
            decision={
                "outcome": _outcome_for_action(result.action),
                "reason": "policy_simulation",
                "policy_id": policy_id,
                "matched_rules": list(result.matched_rules),
                "default_action": result.action,
            },
            context=_audit_context(context),
        )

        return result

    def simulate_batch(
        self,
        policy_id: str,
        contexts: list[dict[str, Any]],
        actor: str | None = None,
    ) -> list[SimulationResult]:
        self._authorize(actor, Permission.POLICY_SIMULATE)
        if not self._config.enable_simulation:
            raise PolicyEngineError("Simulation is disabled")
        for c in contexts:
            self._check_sim_context(c)
        self._check_id(policy_id)
        policy = self._registry.get(policy_id)
        return self._simulation_engine.simulate_batch(policy, contexts)

    def _check_sim_context(self, context: Any) -> None:
        if not isinstance(context, dict):
            raise PolicyEngineError("context must be a dict")
        if len(json.dumps(context, default=str)) > self._config.simulation_max_context_size:
            raise PolicyEngineError("Simulation context exceeds simulation_max_context_size")

    # ------------------------------------------------------------------
    # Conflict detection
    # ------------------------------------------------------------------

    def detect_conflicts(
        self,
        policy_id_a: str,
        policy_id_b: str,
        actor: str | None = None,
    ) -> list[ConflictResult]:
        self._authorize(actor, Permission.POLICY_READ)
        a = self._registry.get(policy_id_a)
        b = self._registry.get(policy_id_b)
        return self._conflict_detector.detect_policy_conflicts(a, b)

    def detect_internal_conflicts(
        self, policy_id: str, actor: str | None = None
    ) -> list[ConflictResult]:
        self._authorize(actor, Permission.POLICY_READ)
        policy = self._registry.get(policy_id)
        return self._conflict_detector.detect_internal_conflicts(policy)

    # ------------------------------------------------------------------
    # Versioning
    # ------------------------------------------------------------------

    def get_versions(self, policy_id: str, actor: str | None = None) -> list[Any]:
        self._authorize(actor, Permission.POLICY_READ)
        return self._version_manager.get_versions(policy_id)

    def rollback(
        self, policy_id: str, target_version: str, actor: str | None = None
    ) -> AdvancedPolicyDefinition:
        self._authorize(actor, Permission.POLICY_UPDATE)
        restored = self._version_manager.rollback(policy_id, target_version)
        self._registry.update(restored)
        return restored

    # ------------------------------------------------------------------
    # DSL adapters
    # ------------------------------------------------------------------

    def import_from_dsl(
        self,
        raw: str,
        dsl_format: DSLFormat,
        actor: str | None = None,
    ) -> AdvancedPolicyDefinition:
        """Import a policy from an external DSL format."""
        from q_guardian.policy.adapters import get_adapter

        self._authorize(actor, Permission.POLICY_IMPORT)
        self._check_adapter(dsl_format)
        adapter = get_adapter(dsl_format)
        result = adapter.to_policy(raw)
        if not result.success:
            raise DSLAdapterError(f"Failed to import from {dsl_format.value}: {result.errors}")
        if result.policy:
            self.register_policy(result.policy, actor=actor)
            return result.policy.model_copy(deep=True)
        raise PolicyEngineError("Import produced no policy")

    def export_to_dsl(
        self,
        policy_id: str,
        dsl_format: DSLFormat,
        actor: str | None = None,
    ) -> DSLAdapterResult:
        """Export a policy to an external DSL format."""
        from q_guardian.policy.adapters import get_adapter

        self._authorize(actor, Permission.POLICY_EXPORT)
        self._check_adapter(dsl_format)
        self._check_id(policy_id)

        policy = self._registry.get(policy_id)
        adapter = get_adapter(dsl_format)
        return adapter.from_policy(policy)

    def _check_adapter(self, dsl_format: DSLFormat) -> None:
        if dsl_format not in self._config.enabled_adapters:
            raise DSLAdapterError(f"DSL adapter '{dsl_format.value}' is not enabled")

    # ------------------------------------------------------------------
    # RBAC
    # ------------------------------------------------------------------

    def init_rbac(self) -> None:
        """One-time bootstrap. Roles come only from the construction-time config
        (`initial_roles`); there is no argument to seed or replace admins, and a second call
        cannot replace the live manager (use the ADMIN-gated reset_rbac)."""
        if self._rbac is not None:
            raise RBACError("RBAC is already initialised; use reset_rbac(actor)")
        self._build_rbac()

    def _build_rbac(self) -> None:
        from q_guardian.policy.rbac import RBACManager

        mgr = RBACManager(default_role=self._config.default_role)
        for user, role in self._config.initial_roles.items():
            mgr.assign_role(user, role)
        self._rbac = mgr

    def reset_rbac(self, actor: str | None = None) -> None:
        """Explicit, ADMIN-gated reset to the bootstrap roles (drops runtime role changes)."""
        self._authorize(actor, Permission.POLICY_ADMIN)
        self._build_rbac()

    def assign_role(self, user_id: str, role: str, actor: str | None = None) -> None:
        self._authorize(actor, Permission.POLICY_ADMIN)
        if self._rbac is None:
            raise RBACError("RBAC is not initialised")
        self._rbac.assign_role(user_id, role)

    def revoke_role(self, user_id: str, actor: str | None = None) -> None:
        self._authorize(actor, Permission.POLICY_ADMIN)
        if self._rbac is None:
            raise RBACError("RBAC is not initialised")
        self._rbac.revoke_role(user_id)

    def check_permission(self, user_id: str, permission: Permission) -> bool:
        if self._rbac is None:
            return not self._config.enable_rbac  # enabled but uninitialised: deny
        return bool(self._rbac.check_permission(user_id, permission))

    @property
    def rbac(self) -> _RBACView | None:
        """Read-only, admin-gated view. The live RBACManager is never exposed."""
        return None if self._rbac is None else _RBACView(self)

    # ------------------------------------------------------------------
    # Composition
    # ------------------------------------------------------------------

    def init_composition(self) -> None:
        if not self._config.enable_composition:
            raise PolicyEngineError("Composition is disabled")
        from q_guardian.policy.composition import PolicyComposer

        self._composer = PolicyComposer(max_inheritance_depth=self._config.max_inheritance_depth)

    @property
    def composer(self) -> _ComposerView | None:
        """Authorization-gated facade; the live composer (and its templates) is not exposed."""
        return None if self._composer is None else _ComposerView(self)

    # ------------------------------------------------------------------
    # Utilities
    # ------------------------------------------------------------------

    @staticmethod
    def parse_condition(expression: str) -> Condition | CompoundCondition:
        return parse_condition(expression)

    def get_events(self) -> list[Any]:
        return [e.model_copy(deep=True) for e in self._events]

    def clear_events(self, actor: str | None = None) -> None:
        self._authorize(actor, Permission.POLICY_ADMIN)
        self._events.clear()

    @property
    def registry(self) -> _RegistryView:
        """Read-only, authorized view. The live registry is never exposed."""
        return _RegistryView(self)

    @property
    def evaluator(self) -> _EvaluatorView:
        """Read-only config view; the live evaluator (fail-closed settings) is not exposed."""
        return _EvaluatorView(self)

    @property
    def version_manager(self) -> _VersionView:
        """Read-only, authorized view of version history (copies only)."""
        return _VersionView(self)

    def clear_versions(self, policy_id: str | None = None, actor: str | None = None) -> None:
        self._authorize(actor, Permission.POLICY_ADMIN)
        self._version_manager.clear(policy_id)

    @property
    def simulation_engine(self) -> _SimulationView:
        """Authorization-gated facade; history and the shared evaluator are not exposed."""
        return _SimulationView(self)

    @property
    def conflict_detector(self) -> _ConflictView:
        """Authorization-gated, read-only facade (resolution cannot be changed)."""
        return _ConflictView(self)

    @property
    def config(self) -> PolicyEngineConfig:
        return self._config.model_copy(deep=True)


class _RegistryView:
    """Read-only facade over the live registry: deep copies, RBAC-checked, no mutators."""

    def __init__(self, engine: AdvancedPolicyEngine) -> None:
        self._e = engine

    def _read(self, actor: str | None) -> PolicyRegistry:
        self._e._authorize(actor, Permission.POLICY_READ)
        return self._e._registry

    def count(self, actor: str | None = None) -> int:
        return self._read(actor).count()

    def has(self, policy_id: str, actor: str | None = None) -> bool:
        return self._read(actor).has(policy_id)

    def get(self, policy_id: str, actor: str | None = None) -> AdvancedPolicyDefinition:
        return self._read(actor).get(policy_id).model_copy(deep=True)

    def list_policies(self, actor: str | None = None) -> list[AdvancedPolicyDefinition]:
        return [p.model_copy(deep=True) for p in self._read(actor).list_policies()]


class _EvaluatorView:
    """Read-only view of evaluator settings (no evaluate, no setters, no live evaluator)."""

    __slots__ = ("_e",)

    def __init__(self, engine: AdvancedPolicyEngine) -> None:
        self._e = engine

    @property
    def on_error_action(self) -> str:
        return self._e._evaluator.on_error_action

    @property
    def timeout_seconds(self) -> float:
        return self._e._evaluator.timeout_seconds


class _SimulationView:
    """Gated simulation facade: operates by policy id; history is copies; no evaluator."""

    __slots__ = ("_e",)

    def __init__(self, engine: AdvancedPolicyEngine) -> None:
        self._e = engine

    def simulate(self, policy_id: str, context: dict[str, Any], actor: str | None = None) -> Any:
        return self._e.simulate(policy_id, context, actor=actor)

    def simulate_batch(
        self, policy_id: str, contexts: list[dict[str, Any]], actor: str | None = None
    ) -> Any:
        return self._e.simulate_batch(policy_id, contexts, actor=actor)

    def simulate_with_overrides(
        self, policy_id: str, context: dict[str, Any], actor: str | None = None, **overrides: Any
    ) -> Any:
        self._e._authorize(actor, Permission.POLICY_SIMULATE)
        policy = self._e._registry.get(policy_id)
        return self._e._simulation_engine.simulate_with_overrides(policy, context, **overrides)

    def replay(
        self, policy_id: str, simulation_ids: list[str] | None = None, actor: str | None = None
    ) -> Any:
        self._e._authorize(actor, Permission.POLICY_SIMULATE)
        policy = self._e._registry.get(policy_id)
        return self._e._simulation_engine.replay(policy, simulation_ids)

    def compare_policies(
        self, policy_id_a: str, policy_id_b: str, context: dict[str, Any], actor: str | None = None
    ) -> Any:
        self._e._authorize(actor, Permission.POLICY_SIMULATE)
        a, b = self._e._registry.get(policy_id_a), self._e._registry.get(policy_id_b)
        return self._e._simulation_engine.compare_policies(a, b, context)

    def get_history(self, actor: str | None = None) -> list[Any]:
        self._e._authorize(actor, Permission.POLICY_READ)
        return self._e._simulation_engine.get_history()

    def clear_history(self, actor: str | None = None) -> None:
        self._e._authorize(actor, Permission.POLICY_ADMIN)
        self._e._simulation_engine.clear_history()


class _ConflictView:
    """Gated, read-only conflict detection; `resolution` is readable, never settable."""

    __slots__ = ("_e",)

    def __init__(self, engine: AdvancedPolicyEngine) -> None:
        self._e = engine

    @property
    def resolution(self) -> Any:
        return self._e._conflict_detector.resolution

    def detect_rule_conflicts(self, *a: Any, actor: str | None = None, **k: Any) -> Any:
        self._e._authorize(actor, Permission.POLICY_READ)
        return self._e._conflict_detector.detect_rule_conflicts(*a, **k)

    def detect_policy_conflicts(self, *a: Any, actor: str | None = None, **k: Any) -> Any:
        self._e._authorize(actor, Permission.POLICY_READ)
        return self._e._conflict_detector.detect_policy_conflicts(*a, **k)

    def detect_internal_conflicts(self, *a: Any, actor: str | None = None, **k: Any) -> Any:
        self._e._authorize(actor, Permission.POLICY_READ)
        return self._e._conflict_detector.detect_internal_conflicts(*a, **k)


class _ComposerView:
    """Gated composer facade: templates are stored/returned as copies; no live store."""

    __slots__ = ("_e",)

    def __init__(self, engine: AdvancedPolicyEngine) -> None:
        self._e = engine

    def _c(self, actor: str | None, perm: Permission) -> Any:
        self._e._authorize(actor, perm)
        return self._e._composer

    def register_template(self, template: Any, actor: str | None = None) -> None:
        self._c(actor, Permission.POLICY_CREATE).register_template(template.model_copy(deep=True))

    def get_template(self, template_id: str, actor: str | None = None) -> Any:
        t = self._c(actor, Permission.POLICY_READ).get_template(template_id)
        return None if t is None else t.model_copy(deep=True)

    def list_templates(self, actor: str | None = None) -> list[Any]:
        return [
            t.model_copy(deep=True) for t in self._c(actor, Permission.POLICY_READ).list_templates()
        ]

    def inherit(self, *a: Any, actor: str | None = None, **k: Any) -> Any:
        return self._c(actor, Permission.POLICY_CREATE).inherit(*a, **k)

    def merge(self, *a: Any, actor: str | None = None, **k: Any) -> Any:
        return self._c(actor, Permission.POLICY_CREATE).merge(*a, **k)

    def apply_template(self, *a: Any, actor: str | None = None, **k: Any) -> Any:
        return self._c(actor, Permission.POLICY_CREATE).apply_template(*a, **k)

    def get_inheritance_chain(self, *a: Any, actor: str | None = None, **k: Any) -> Any:
        return self._c(actor, Permission.POLICY_READ).get_inheritance_chain(*a, **k)


class _RBACView:
    """Read-only facade over the live RBACManager: ADMIN-gated, copies, no mutators."""

    def __init__(self, engine: AdvancedPolicyEngine) -> None:
        self._e = engine

    def _read(self, actor: str | None) -> Any:
        self._e._authorize(actor, Permission.POLICY_ADMIN)
        return self._e._rbac

    def get_role(self, user_id: str, actor: str | None = None) -> str:
        return str(self._read(actor).get_role(user_id))

    def list_roles(self, actor: str | None = None) -> list[str]:
        return list(self._read(actor).list_roles())

    def list_user_roles(self, actor: str | None = None) -> dict[str, str]:
        return dict(self._read(actor).list_user_roles())

    def get_role_permissions(self, role: str, actor: str | None = None) -> Any:
        p = self._read(actor).get_role_permissions(role)
        return None if p is None else p.model_copy(deep=True)


class _VersionView:
    """Read-only facade over the VersionManager: POLICY_READ-gated, deep copies, no mutators."""

    def __init__(self, engine: AdvancedPolicyEngine) -> None:
        self._e = engine

    def _vm(self, actor: str | None) -> VersionManager:
        self._e._authorize(actor, Permission.POLICY_READ)
        return self._e._version_manager

    def get_versions(self, policy_id: str, actor: str | None = None) -> list[Any]:
        return self._vm(actor).get_versions(policy_id)

    def get_version(self, policy_id: str, version: str, actor: str | None = None) -> Any:
        return self._vm(actor).get_version(policy_id, version)

    def get_latest(self, policy_id: str, actor: str | None = None) -> Any:
        return self._vm(actor).get_latest(policy_id)

    def count_versions(self, policy_id: str, actor: str | None = None) -> int:
        return self._vm(actor).count_versions(policy_id)


def _depth(node: Any, limit: int, level: int = 1) -> int:
    """Nesting depth of a condition tree; stops early once ``limit`` is exceeded."""
    children = getattr(node, "conditions", None)
    if not children or level > limit:
        return level
    return max(_depth(c, limit, level + 1) for c in children)
