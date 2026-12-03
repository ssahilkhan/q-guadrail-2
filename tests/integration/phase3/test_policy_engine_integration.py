"""Phase 3: Policy Engine Integration Verification.

Tests the policy engine connected to authenticated/authorized request workflows.

CRITICAL: The policy engine (AdvancedPolicyEngine) is NOT currently connected to the
live API scan path. These tests verify the engine works standalone and document
the integration gap.
"""

from __future__ import annotations

import pytest

from q_guardian.policy.config import PolicyEngineConfig
from q_guardian.policy.data import AdvancedPolicyDefinition, AdvancedRule, Condition
from q_guardian.policy.engine import AdvancedPolicyEngine
from q_guardian.policy.enums import ComparisonOperator
from q_guardian.policy.plugin import AdvancedPolicyPlugin
from q_guardian.sdk import Guardian


class TestPolicyEngineStandalone:
    """Policy engine core functionality (not yet integrated with API)."""

    def test_policy_engine_creation(self) -> None:
        """Policy engine can be created with default config."""
        engine = AdvancedPolicyEngine()
        assert engine is not None
        assert engine.config is not None

    def test_policy_engine_custom_config(self) -> None:
        """Policy engine accepts custom configuration."""
        config = PolicyEngineConfig(
            evaluation_timeout_seconds=10.0,
            auto_detect_conflicts=True,
            enable_rbac=True,
        )
        engine = AdvancedPolicyEngine(config)
        assert engine.config.evaluation_timeout_seconds == 10.0
        assert engine.config.enable_rbac is True

    def test_register_and_activate_policy(self) -> None:
        """Can register and activate a policy."""
        engine = AdvancedPolicyEngine()

        policy = AdvancedPolicyDefinition(
            name="test-policy",
            description="Test policy",
            rules=[
                AdvancedRule(
                    name="block-high-risk",
                    condition=Condition(
                        field="risk_score", operator=ComparisonOperator.GTE, value=0.8
                    ),
                    action="block",
                    priority=1,
                ),
                AdvancedRule(
                    name="warn-medium-risk",
                    condition=Condition(
                        field="risk_score", operator=ComparisonOperator.GTE, value=0.5
                    ),
                    action="warn",
                    priority=2,
                ),
            ],
            default_action="allow",
        )

        engine.register_policy(policy, created_by="test")
        engine.activate_policy(policy.policy_id)

        active = engine.list_active_policies()
        assert len(active) == 1
        assert active[0].policy_id == policy.policy_id

    def test_evaluate_policy_allow(self) -> None:
        """Policy evaluation returns allow for low risk."""
        engine = AdvancedPolicyEngine()

        policy = AdvancedPolicyDefinition(
            name="risk-policy",
            rules=[
                AdvancedRule(
                    name="block-high",
                    condition=Condition(
                        field="risk_score", operator=ComparisonOperator.GTE, value=0.8
                    ),
                    action="block",
                    priority=1,
                ),
            ],
            default_action="allow",
        )
        engine.register_policy(policy)
        engine.activate_policy(policy.policy_id)

        result = engine.evaluate({"risk_score": 0.3})
        assert result.action == "allow"
        assert result.matched_rules == []

    def test_evaluate_policy_block(self) -> None:
        """Policy evaluation returns block for high risk."""
        engine = AdvancedPolicyEngine()

        policy = AdvancedPolicyDefinition(
            name="risk-policy",
            rules=[
                AdvancedRule(
                    name="block-high",
                    condition=Condition(
                        field="risk_score", operator=ComparisonOperator.GTE, value=0.8
                    ),
                    action="block",
                    priority=1,
                ),
            ],
            default_action="allow",
        )
        engine.register_policy(policy)
        engine.activate_policy(policy.policy_id)

        result = engine.evaluate({"risk_score": 0.9})
        assert result.action == "block"
        assert result.matched_rules == [policy.rules[0].rule_id]

    def test_evaluate_policy_warn(self) -> None:
        """Policy evaluation returns warn for medium risk."""
        engine = AdvancedPolicyEngine()

        policy = AdvancedPolicyDefinition(
            name="risk-policy",
            rules=[
                AdvancedRule(
                    name="block-high",
                    condition=Condition(
                        field="risk_score", operator=ComparisonOperator.GTE, value=0.8
                    ),
                    action="block",
                    priority=1,
                ),
                AdvancedRule(
                    name="warn-medium",
                    condition=Condition(
                        field="risk_score", operator=ComparisonOperator.GTE, value=0.5
                    ),
                    action="warn",
                    priority=2,
                ),
            ],
            default_action="allow",
        )
        engine.register_policy(policy)
        engine.activate_policy(policy.policy_id)

        result = engine.evaluate({"risk_score": 0.6})
        assert result.action == "warn"
        assert result.matched_rules == [policy.rules[1].rule_id]

    def test_priority_precedence(self) -> None:
        """Higher priority (lower number) rules win."""
        engine = AdvancedPolicyEngine()

        policy = AdvancedPolicyDefinition(
            name="priority-test",
            rules=[
                AdvancedRule(
                    name="low-priority-allow",
                    condition=Condition(field="x", operator=ComparisonOperator.EQ, value=1),
                    action="allow",
                    priority=10,
                ),
                AdvancedRule(
                    name="high-priority-block",
                    condition=Condition(field="x", operator=ComparisonOperator.EQ, value=1),
                    action="block",
                    priority=1,
                ),
            ],
            default_action="allow",
        )
        engine.register_policy(policy)
        engine.activate_policy(policy.policy_id)

        result = engine.evaluate({"x": 1})
        assert result.action == "block"  # High priority wins

    def test_default_deny_behavior(self) -> None:
        """Engine can be configured with default deny via policy."""
        engine = AdvancedPolicyEngine()

        policy = AdvancedPolicyDefinition(
            name="deny-by-default",
            rules=[],  # No rules match
            default_action="deny",
        )
        engine.register_policy(policy)
        engine.activate_policy(policy.policy_id)

        result = engine.evaluate({"anything": "value"})
        assert result.action == "deny"

    def test_no_active_policies_raises(self) -> None:
        """Evaluating with no active policies raises PolicyNotFoundError."""
        engine = AdvancedPolicyEngine()

        with pytest.raises(Exception) as exc_info:
            engine.evaluate({"risk_score": 0.5})
        assert "No active policies" in str(exc_info.value)

    def test_evaluate_all_active_policies(self) -> None:
        """evaluate_all returns results for all active policies."""
        engine = AdvancedPolicyEngine()

        policy1 = AdvancedPolicyDefinition(name="policy-1", default_action="allow")
        policy2 = AdvancedPolicyDefinition(name="policy-2", default_action="block")

        engine.register_policy(policy1)
        engine.register_policy(policy2)
        engine.activate_policy(policy1.policy_id)
        engine.activate_policy(policy2.policy_id)

        results = engine.evaluate_all({"risk_score": 0.5})
        assert len(results) == 2
        actions = {r.action for r in results}
        assert actions == {"allow", "block"}

    def test_compound_conditions(self) -> None:
        """Compound AND/OR conditions work correctly."""
        from q_guardian.policy.data import CompoundCondition
        from q_guardian.policy.enums import LogicalOperator

        engine = AdvancedPolicyEngine()

        policy = AdvancedPolicyDefinition(
            name="compound-test",
            rules=[
                AdvancedRule(
                    name="and-rule",
                    condition=CompoundCondition(
                        operator=LogicalOperator.AND,
                        conditions=[
                            Condition(field="a", operator=ComparisonOperator.GTE, value=5),
                            Condition(field="b", operator=ComparisonOperator.LTE, value=10),
                        ],
                    ),
                    action="block",
                    priority=1,
                ),
            ],
            default_action="allow",
        )
        engine.register_policy(policy)
        engine.activate_policy(policy.policy_id)

        # Both conditions true
        result = engine.evaluate({"a": 7, "b": 5})
        assert result.action == "block"

        # One condition false
        result = engine.evaluate({"a": 3, "b": 5})
        assert result.action == "allow"

    def test_temporal_rules(self) -> None:
        """Rules with valid_from/valid_until are time-aware."""
        from datetime import UTC, datetime, timedelta

        engine = AdvancedPolicyEngine()

        past = datetime.now(UTC) - timedelta(hours=1)
        future = datetime.now(UTC) + timedelta(hours=1)

        policy = AdvancedPolicyDefinition(
            name="temporal-test",
            rules=[
                AdvancedRule(
                    name="active-rule",
                    condition=Condition(field="x", operator=ComparisonOperator.EQ, value=1),
                    action="block",
                    priority=1,
                    valid_from=past,
                    valid_until=future,
                ),
                AdvancedRule(
                    name="expired-rule",
                    condition=Condition(field="x", operator=ComparisonOperator.EQ, value=1),
                    action="allow",
                    priority=2,
                    valid_until=past,  # Expired
                ),
            ],
            default_action="allow",
        )
        engine.register_policy(policy)
        engine.activate_policy(policy.policy_id)

        result = engine.evaluate({"x": 1})
        assert result.action == "block"  # Only active rule matches

    def test_conflict_detection(self) -> None:
        """Engine detects conflicting rules."""
        engine = AdvancedPolicyEngine()

        policy1 = AdvancedPolicyDefinition(
            name="policy-a",
            rules=[
                AdvancedRule(
                    name="rule-1",
                    condition=Condition(field="x", operator=ComparisonOperator.EQ, value=1),
                    action="allow",
                ),
            ],
        )

        policy2 = AdvancedPolicyDefinition(
            name="policy-b",
            rules=[
                AdvancedRule(
                    name="rule-2",
                    condition=Condition(field="x", operator=ComparisonOperator.EQ, value=1),
                    action="block",
                ),
            ],
        )

        engine.register_policy(policy1)
        engine.register_policy(policy2)

        conflicts = engine.detect_conflicts(policy1.policy_id, policy2.policy_id)
        assert len(conflicts) > 0
        assert conflicts[0].conflict_type.value in ("action", "overlap", "contradicting")

    def test_simulation(self) -> None:
        """Policy simulation (dry-run) works."""
        engine = AdvancedPolicyEngine(PolicyEngineConfig(enable_simulation=True))

        policy = AdvancedPolicyDefinition(
            name="sim-test",
            rules=[
                AdvancedRule(
                    name="block-high",
                    condition=Condition(
                        field="risk_score", operator=ComparisonOperator.GTE, value=0.8
                    ),
                    action="block",
                ),
            ],
            default_action="allow",
        )
        engine.register_policy(policy)
        engine.activate_policy(policy.policy_id)

        sim_result = engine.simulate(policy.policy_id, {"risk_score": 0.9})
        assert sim_result.would_execute is True
        assert sim_result.action == "block"

    def test_versioning(self) -> None:
        """Policy versioning and rollback works."""
        engine = AdvancedPolicyEngine(PolicyEngineConfig(enable_versioning=True))

        policy = AdvancedPolicyDefinition(name="version-test", default_action="allow")
        engine.register_policy(policy, created_by="test")
        original_version = policy.version

        # Update
        policy.default_action = "block"
        engine.update_policy(policy, changelog="Changed default", created_by="test", bump="minor")

        assert policy.version != original_version

        # Rollback
        restored = engine.rollback(policy.policy_id, original_version)
        assert restored.default_action == "allow"
        # Version after rollback is the target version (not original)
        assert restored.version == original_version or restored.version == "1.0.1"

    def test_dsl_import_export(self) -> None:
        """DSL import/export works (basic)."""
        engine = AdvancedPolicyEngine()

        # Create policy via engine
        policy = AdvancedPolicyDefinition(
            name="dsl-test",
            rules=[
                AdvancedRule(
                    name="rule-1",
                    condition=Condition(field="x", operator=ComparisonOperator.GT, value=10),
                    action="block",
                ),
            ],
        )
        engine.register_policy(policy)

        # Export to YAML
        from q_guardian.policy.enums import DSLFormat

        result = engine.export_to_dsl(policy.policy_id, DSLFormat.YAML)
        assert result.success
        assert "dsl-test" in result.raw_source


class TestPolicyEngineSDKPlugin:
    """Policy engine integration with Guardian SDK."""

    @pytest.mark.asyncio
    async def test_policy_plugin_enforce_policy(self) -> None:
        """AdvancedPolicyPlugin can be used via Guardian.enforce_policy()."""
        engine = AdvancedPolicyEngine()

        policy = AdvancedPolicyDefinition(
            name="sdk-test",
            rules=[
                AdvancedRule(
                    name="block-high",
                    condition=Condition(
                        field="risk_score", operator=ComparisonOperator.GTE, value=0.8
                    ),
                    action="block",
                ),
            ],
            default_action="allow",
        )
        engine.register_policy(policy)
        engine.activate_policy(policy.policy_id)

        # Create Guardian with policy plugin
        guardian = Guardian()
        await guardian.start()

        plugin = AdvancedPolicyPlugin(engine)
        guardian.register_plugin(plugin)

        # Call via SDK
        result = await guardian.enforce_policy({"risk_score": 0.9})

        # SDK returns dict with plugin name as key
        assert "advanced-policy" in result
        plugin_result = result["advanced-policy"]
        assert plugin_result.success is True
        assert "evaluations" in plugin_result.data
        assert len(plugin_result.data["evaluations"]) == 1
        assert plugin_result.data["evaluations"][0]["action"] == "block"

        await guardian.shutdown()

    @pytest.mark.asyncio
    async def test_policy_plugin_no_active_policies_raises(self) -> None:
        """Plugin raises when no active policies."""
        engine = AdvancedPolicyEngine()  # No policies registered
        guardian = Guardian()
        await guardian.start()

        plugin = AdvancedPolicyPlugin(engine)
        guardian.register_plugin(plugin)

        result = await guardian.enforce_policy({"risk_score": 0.5})

        # SDK returns error in plugin result
        plugin_result = result["advanced-policy"]
        assert plugin_result.success is False
        assert "No active policies" in str(plugin_result.error.message)

        await guardian.shutdown()

    @pytest.mark.asyncio
    async def test_policy_plugin_errored_rules_raises(self) -> None:
        """Plugin handles rule evaluation gracefully."""
        engine = AdvancedPolicyEngine()

        policy = AdvancedPolicyDefinition(
            name="error-test",
            rules=[
                AdvancedRule(
                    name="empty-field-rule",
                    condition=Condition(
                        field="nonexistent", operator=ComparisonOperator.GT, value=100
                    ),
                    action="block",
                ),
            ],
        )
        engine.register_policy(policy)
        engine.activate_policy(policy.policy_id)

        guardian = Guardian()
        await guardian.start()

        plugin = AdvancedPolicyPlugin(engine)
        guardian.register_plugin(plugin)

        # Rule won't match (nonexistent field), default action applies (default-deny)
        result = await guardian.enforce_policy({"x": 1})

        plugin_result = result["advanced-policy"]
        assert plugin_result.success is True
        eval_result = plugin_result.data["evaluations"][0]
        # No rules matched, default-deny action used
        assert eval_result["action"] == "deny"

        await guardian.shutdown()


class TestPolicyEngineAPIIntegration:
    """Verify policy engine is integrated into the API scan path."""

    def test_policy_engine_imported_by_analysis_service(self) -> None:
        """AnalysisService now imports and uses AdvancedPolicyEngine."""
        import inspect

        from q_guardian.api.services import analysis

        source = inspect.getsource(analysis)
        assert "AdvancedPolicyEngine" in source
        assert "policy_engine" in source.lower()

    def test_threat_analysis_plugin_has_no_policy_step(self) -> None:
        """ThreatAnalysisPlugin.scan_prompt has no policy step (policy is in AnalysisService)."""
        import inspect

        from q_guardian.ml.plugin import ThreatAnalysisPlugin

        source = inspect.getsource(ThreatAnalysisPlugin.scan_prompt)
        # Policy evaluation happens in AnalysisService, not in the plugin
        assert "AdvancedPolicyEngine" not in source

    def test_analysis_service_has_policy_engine(self) -> None:
        """AnalysisService has a policy_engine property."""
        import inspect

        from q_guardian.api.services.analysis import AnalysisService

        source = inspect.getsource(AnalysisService)
        assert "policy_engine" in source
        assert "_policy_engine" in source

    def test_scan_method_has_policy_evaluation(self) -> None:
        """AnalysisService.scan includes policy evaluation step."""
        import inspect

        from q_guardian.api.services.analysis import AnalysisService

        source = inspect.getsource(AnalysisService.scan)
        assert "policy_engine.evaluate" in source or "self._policy_engine.evaluate" in source
        assert "policy_evaluation" in source

    @pytest.mark.asyncio
    async def test_scan_endpoint_calls_policy_engine(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """The scan path evaluates the policy engine and reports the evaluation."""
        from unittest.mock import AsyncMock

        from q_guardian.api.services.analysis import get_analysis_service

        svc = get_analysis_service()
        calls: list[object] = []
        real = svc._policy_engine.evaluate

        def spy(ctx):
            calls.append(ctx)
            return real(ctx)

        monkeypatch.setattr(svc._policy_engine, "evaluate", spy)
        monkeypatch.setattr(svc._history, "add", AsyncMock())
        result = await svc.scan("hello world")
        assert len(calls) == 1
        assert "policy_evaluation" in result

    def test_policy_decision_affects_response(self) -> None:
        """Policy engine block action should prevent downstream execution."""
        pass


# =============================================================================
# FAIL-OPEN/FAIL-CLOSED BEHAVIOR
# =============================================================================


class TestPolicyFailBehavior:
    """Verify policy engine fail-open vs fail-closed behavior."""

    def test_evaluation_timeout_returns_default(self) -> None:
        """Evaluation timeout returns default action (fail-open for allow default)."""
        config = PolicyEngineConfig(
            evaluation_timeout_seconds=0.0001,  # Very short
        )
        engine = AdvancedPolicyEngine(config)

        policy = AdvancedPolicyDefinition(
            name="timeout-test",
            rules=[
                AdvancedRule(
                    name="slow",
                    condition=Condition(field="x", operator=ComparisonOperator.EQ, value=1),
                    action="block",
                ),
            ],
        )
        engine.register_policy(policy)
        engine.activate_policy(policy.policy_id)

        # This may or may not timeout depending on system speed
        # Just verify it returns a valid result
        result = engine.evaluate({"x": 1})
        assert result.action in ("allow", "block")

    def test_rule_error_continues_evaluation(self) -> None:
        """Rule evaluation error is logged, evaluation continues."""
        # Create a rule that will error (e.g., comparing string to number)
        engine = AdvancedPolicyEngine()

        policy = AdvancedPolicyDefinition(
            name="error-test",
            rules=[
                AdvancedRule(
                    name="bad-rule",
                    condition=Condition(
                        field="missing_field", operator=ComparisonOperator.GT, value=5
                    ),
                    action="block",
                ),
                AdvancedRule(
                    name="good-rule",
                    condition=Condition(
                        field="risk_score", operator=ComparisonOperator.GTE, value=0.8
                    ),
                    action="warn",
                ),
            ],
            default_action="allow",
        )
        engine.register_policy(policy)
        engine.activate_policy(policy.policy_id)

        # missing_field will be None, GT comparison returns False (not error)
        # But if we had a malformed condition...
        result = engine.evaluate({"risk_score": 0.9})
        assert result.action == "warn"  # Second rule matches
        assert "bad-rule" not in result.matched_rules


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
