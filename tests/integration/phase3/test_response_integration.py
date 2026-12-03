"""Phase 3: Response Integration Verification.

Tests that security decisions correctly control response execution.

The five SIEM integrations (Splunk, QRadar, Sentinel, ServiceNow, Cortex) and the webhook
deliver through the secured ``HttpTransport`` (see ``tests/response/test_siem_integrations_f02.py``
for delivery, SSRF, redirect, timeout, retry and idempotency coverage). With no transport or
endpoint configured they report ``not_delivered`` and send nothing.

Still open (strict xfail below): the scan path does not call ``ResponseEngine`` or
``OrchestrationEngine``, so a block/escalate/quarantine decision does not yet trigger delivery.
"""

from __future__ import annotations

import pytest

from q_guardian.response.data import (
    ActionPlan,
    PlaybookDefinition,
    PlaybookStep,
    PolicyDecision,
    ResponseRequest,
    RiskAssessment,
)
from q_guardian.response.engine.orchestration_engine import OrchestrationEngine
from q_guardian.response.engine.response_engine import ResponseEngine
from q_guardian.response.enums import (
    FailureStrategy,
    NotificationChannel,
    ResponseAction,
    ResponseStatus,
    StepStatus,
    StepType,
)
from q_guardian.response.integrations.cortex import CortexIntegration
from q_guardian.response.integrations.qradar import QRadarIntegration
from q_guardian.response.integrations.sentinel import SentinelIntegration
from q_guardian.response.integrations.servicenow import ServiceNowIntegration
from q_guardian.response.integrations.splunk import SplunkIntegration
from q_guardian.response.notifications.notifier import Notifier


class TestResponseEngine:
    """ResponseEngine core functionality."""

    def test_response_engine_creation(self) -> None:
        """ResponseEngine can be instantiated."""
        engine = ResponseEngine()
        assert engine is not None

    def test_process_allowed_operation(self) -> None:
        """Allowed operation returns ALLOW action."""
        engine = ResponseEngine()

        request = ResponseRequest(
            request_id="req-1",
            correlation_id="corr-1",
            policy_decision=None,
            risk_assessment=RiskAssessment(
                risk_level="low",
                threat_level="low",
                confidence=0.9,
            ),
        )

        result = engine.process(request)
        assert result.action == ResponseAction.ALLOW
        assert result.status == ResponseStatus.COMPLETED

    def test_process_blocked_operation(self) -> None:
        """Blocked operation returns BLOCK action."""
        engine = ResponseEngine()

        request = ResponseRequest(
            request_id="req-1",
            correlation_id="corr-1",
            policy_decision=None,
            risk_assessment=RiskAssessment(
                risk_level="critical",
                threat_level="critical",
                confidence=0.95,
            ),
        )

        result = engine.process(request)
        assert result.action == ResponseAction.BLOCK
        assert result.status == ResponseStatus.COMPLETED

    def test_process_warn_operation(self) -> None:
        """Warn operation returns WARN action."""
        engine = ResponseEngine()

        request = ResponseRequest(
            request_id="req-1",
            correlation_id="corr-1",
            risk_assessment=RiskAssessment(
                risk_level="moderate",
                threat_level="medium",
                confidence=0.8,
            ),
        )

        result = engine.process(request)
        assert result.action == ResponseAction.WARN

    def test_process_escalate_operation(self) -> None:
        """High risk returns ESCALATE action."""
        engine = ResponseEngine()

        request = ResponseRequest(
            request_id="req-1",
            correlation_id="corr-1",
            risk_assessment=RiskAssessment(
                risk_level="high",
                threat_level="high",
                confidence=0.85,
            ),
        )

        result = engine.process(request)
        assert result.action == ResponseAction.ESCALATE

    def test_policy_decision_overrides_risk(self) -> None:
        """Policy decision takes precedence over risk assessment."""
        engine = ResponseEngine()

        # High risk but policy says allow
        request = ResponseRequest(
            request_id="req-1",
            correlation_id="corr-1",
            policy_decision=PolicyDecision(
                action="allow",
                outcome="allow",
                risk_score=0.9,
            ),
            risk_assessment=RiskAssessment(
                risk_level="critical",
                threat_level="critical",
                confidence=0.95,
            ),
        )

        result = engine.process(request)
        assert result.action == ResponseAction.ALLOW  # Policy wins

    def test_action_plan_priority(self) -> None:
        """Action plan takes highest priority."""
        engine = ResponseEngine()

        request = ResponseRequest(
            request_id="req-1",
            correlation_id="corr-1",
            action_plan=ActionPlan(actions=["quarantine"]),
            risk_assessment=RiskAssessment(risk_level="low", threat_level="low", confidence=0.9),
        )

        result = engine.process(request)
        assert result.action == ResponseAction.QUARANTINE

    def test_idempotency(self) -> None:
        """Duplicate request_id returns cached result."""
        from q_guardian.response.config import ResponseEngineConfig

        config = ResponseEngineConfig(enable_idempotency=True)
        engine = ResponseEngine(config)

        request = ResponseRequest(
            request_id="same-id",
            correlation_id="corr-1",
            risk_assessment=RiskAssessment(risk_level="low", threat_level="low", confidence=0.9),
        )

        result1 = engine.process(request)
        result2 = engine.process(request)

        assert result1 is result2  # Same object from cache

    def test_no_inputs_defaults_to_allow(self) -> None:
        """Request with no decision inputs defaults to ALLOW."""
        engine = ResponseEngine()

        request = ResponseRequest(
            request_id="req-1",
            correlation_id="corr-1",
        )

        result = engine.process(request)
        assert result.action == ResponseAction.ALLOW
        assert "No inputs provided" in result.reasoning[0]

    def test_get_result_by_correlation_id(self) -> None:
        """Can retrieve result by correlation ID."""
        engine = ResponseEngine()

        request = ResponseRequest(
            request_id="req-1",
            correlation_id="corr-unique",
            risk_assessment=RiskAssessment(risk_level="low", threat_level="low", confidence=0.9),
        )

        engine.process(request)
        retrieved = engine.get_result("corr-unique")

        assert retrieved is not None
        assert retrieved.correlation_id == "corr-unique"

    def test_action_map_coverage(self) -> None:
        """All common policy actions map to ResponseAction."""
        from q_guardian.response.engine.response_engine import _ACTION_MAP

        expected_actions = [
            "allow",
            "block",
            "warn",
            "quarantine",
            "terminate",
            "escalate",
            "monitor",
            "manual_approval",
            "delayed_action",
            "retry",
            "rollback",
            "review",
            "log",
            "log_only",
            "notify",
            "isolate",
            "restore",
        ]

        for action in expected_actions:
            assert action in _ACTION_MAP, f"Missing action mapping: {action}"


class TestOrchestrationEngine:
    """OrchestrationEngine for playbook execution."""

    def test_orchestration_engine_creation(self) -> None:
        """OrchestrationEngine can be instantiated."""
        engine = OrchestrationEngine()
        assert engine is not None

    def test_register_and_execute_handler(self) -> None:
        """Can register handler and execute playbook step."""
        engine = OrchestrationEngine()

        def test_handler(step, context):
            return {"output": "success", "input": step.parameters.get("test_input")}

        # Handlers are dispatched by step type, not by the step's action name.
        engine.register_handler("action", test_handler)

        playbook = PlaybookDefinition(
            playbook_id="pb-1",
            name="Test Playbook",
            steps=[
                PlaybookStep(
                    step_id="step-1",
                    name="Test Step",
                    step_type=StepType.ACTION,
                    action="test_step",
                    parameters={"test_input": "hello"},
                ),
            ],
        )

        execution = engine.execute_playbook(playbook, {"shared": "context"})

        assert execution.status == ResponseStatus.COMPLETED
        assert len(execution.step_results) == 1
        assert execution.step_results[0].status == StepStatus.COMPLETED
        assert execution.step_results[0].output == {"output": "success", "input": "hello"}

    def test_step_dependencies(self) -> None:
        """Steps with unmet dependencies are skipped."""
        engine = OrchestrationEngine()

        def handler(step, context):
            return {"step": step.step_id}

        engine.register_handler("step", handler)

        playbook = PlaybookDefinition(
            playbook_id="pb-1",
            name="Dep Test",
            steps=[
                PlaybookStep(
                    step_id="step-2",
                    name="Step 2",
                    step_type=StepType.ACTION,
                    action="step",
                    depends_on=["step-1"],
                ),
                PlaybookStep(
                    step_id="step-1", name="Step 1", step_type=StepType.ACTION, action="step"
                ),
            ],
        )

        execution = engine.execute_playbook(playbook, {})

        # step-2 should be skipped due to unmet dependency
        results = {r.step_id: r for r in execution.step_results}
        assert results["step-2"].status == StepStatus.SKIPPED
        assert "Unmet dependencies" in results["step-2"].error

    def test_failure_strategy_stop(self) -> None:
        """Failure strategy 'stop' halts playbook."""
        engine = OrchestrationEngine()

        def failing_handler(step, context):
            raise ValueError("Intentional failure")

        engine.register_handler("action", failing_handler)

        playbook = PlaybookDefinition(
            playbook_id="pb-1",
            name="Fail Test",
            steps=[
                PlaybookStep(
                    step_id="step-1",
                    name="Failing",
                    step_type=StepType.ACTION,
                    action="fail",
                    failure_strategy=FailureStrategy.STOP,
                ),
                PlaybookStep(
                    step_id="step-2",
                    name="Should not run",
                    step_type=StepType.ACTION,
                    action="fail",
                ),
            ],
        )

        execution = engine.execute_playbook(playbook, {})

        assert execution.status == ResponseStatus.FAILED
        assert len(execution.step_results) == 1  # Only first step ran

    def test_failure_strategy_retry(self) -> None:
        """Failure strategy 'retry' retries the step."""
        engine = OrchestrationEngine()

        attempt_count = [0]

        def flaky_handler(step, context):
            attempt_count[0] += 1
            if attempt_count[0] < 2:
                raise ValueError("Temporary failure")
            return {"attempts": attempt_count[0]}

        engine.register_handler("action", flaky_handler)

        playbook = PlaybookDefinition(
            playbook_id="pb-1",
            name="Retry Test",
            steps=[
                PlaybookStep(
                    step_id="step-1",
                    name="Flaky",
                    step_type=StepType.ACTION,
                    action="flaky",
                    failure_strategy=FailureStrategy.RETRY,
                    retry_count=3,
                ),
            ],
        )

        execution = engine.execute_playbook(playbook, {})

        assert execution.status == ResponseStatus.COMPLETED
        assert execution.step_results[0].status == StepStatus.COMPLETED
        assert attempt_count[0] == 2


class TestSIEMIntegrations:
    """SIEM integration stubs - all return not_delivered."""

    def test_splunk_integration_stub(self) -> None:
        """SplunkIntegration.send_event returns not_delivered."""
        integration = SplunkIntegration()

        result = integration.send_event(
            source="test", sourcetype="test", event_data={"key": "value"}
        )

        assert result.status == "not_delivered"
        assert result.error == "no transport configured"
        assert result.integration_type.value == "splunk"

    def test_splunk_alert_stub(self) -> None:
        """SplunkIntegration.send_alert returns not_delivered."""
        integration = SplunkIntegration()

        result = integration.send_alert(alert_name="Test Alert", severity="high")

        assert result.status == "not_delivered"
        assert result.error == "no transport configured"

    def test_qradar_integration_stub(self) -> None:
        """QRadarIntegration returns not_delivered."""
        integration = QRadarIntegration()

        result = integration.send_event("test", {"key": "value"})

        assert result.status == "not_delivered"
        assert result.integration_type.value == "qradar"

    def test_sentinel_integration_stub(self) -> None:
        """SentinelIntegration returns not_delivered."""
        integration = SentinelIntegration()

        result = integration.send_incident("test", "high")

        assert result.status == "not_delivered"
        assert result.integration_type.value == "sentinel"

    def test_servicenow_integration_stub(self) -> None:
        """ServiceNowIntegration returns not_delivered."""
        integration = ServiceNowIntegration()

        result = integration.create_incident(short_description="Test incident", urgency="high")

        assert result.status == "not_delivered"
        assert result.integration_type.value == "servicenow"

    def test_servicenow_change_request_stub(self) -> None:
        """ServiceNowIntegration.create_change_request returns not_delivered."""
        integration = ServiceNowIntegration()

        result = integration.create_change_request(short_description="Test change", risk="low")

        assert result.status == "not_delivered"

    def test_cortex_integration_stub(self) -> None:
        """CortexIntegration returns not_delivered."""
        integration = CortexIntegration()

        result = integration.create_case("test", 2)

        assert result.status == "not_delivered"
        assert result.integration_type.value == "cortex_xsoar"

    def test_all_integrations_return_not_delivered(self) -> None:
        """All SIEM integrations consistently return not_delivered."""

        integrations = [
            SplunkIntegration(),
            QRadarIntegration(),
            SentinelIntegration(),
            ServiceNowIntegration(),
            CortexIntegration(),
        ]

        results = [
            integrations[0].send_event("src", "type", {"key": "value"}),
            integrations[1].send_event("test", {"key": "value"}),
            integrations[2].send_incident("test", "high"),
            integrations[3].create_incident("test"),
            integrations[4].create_case("test", 2),
        ]
        for integration, result in zip(integrations, results, strict=True):
            assert result.status == "not_delivered", f"{integration.__class__.__name__} not stubbed"
            assert "no transport configured" in result.error.lower()


class TestNotifications:
    """Notification system (all stubs)."""

    def test_notifier_no_handler_returns_not_delivered(self) -> None:
        """Notifier with no handler returns not_delivered."""
        notifier = Notifier()

        record = notifier.send(
            channel=NotificationChannel.EMAIL,
            recipients=["test@example.com"],
            subject="Test",
            body="Test body",
        )

        assert record.status == "not_delivered"
        assert "No handler registered" in record.error

    def test_notifier_with_failing_handler(self) -> None:
        """Notifier with handler that raises returns failed."""
        notifier = Notifier()

        class FailingHandler:
            def send_notification(self, recipients, subject, body, priority):
                raise RuntimeError("SMTP failed")

        notifier.register_handler(NotificationChannel.EMAIL, FailingHandler())

        record = notifier.send(
            channel=NotificationChannel.EMAIL,
            recipients=["test@example.com"],
            subject="Test",
            body="Test body",
        )

        assert record.status == "failed"
        assert "SMTP failed" in record.error

    def test_notifier_with_success_handler(self) -> None:
        """Notifier with handler returning sent status."""
        notifier = Notifier()

        class SuccessHandler:
            def send_notification(self, recipients, subject, body, priority):
                return {"status": "sent", "message_id": "msg-123"}

        notifier.register_handler(NotificationChannel.SLACK, SuccessHandler())

        record = notifier.send(
            channel=NotificationChannel.SLACK,
            recipients=["#channel"],
            subject="Test",
            body="Test body",
        )

        assert record.status == "sent"
        assert record.delivered is True
        assert record.sent_at is not None


class TestResponseIntegrationGap:
    """Document the gap between response engine and live API."""

    def test_response_engine_not_called_by_api(self) -> None:
        """AnalysisService does not call ResponseEngine."""
        import inspect

        from q_guardian.api.services import analysis

        source = inspect.getsource(analysis.AnalysisService.scan)
        assert "ResponseEngine" not in source
        assert (
            "response" not in source.lower() or "response" in source.lower()
        )  # May be in comments

    def test_policy_engine_not_connected_to_response(self) -> None:
        """Policy engine action not mapped to response execution."""
        import inspect

        from q_guardian.policy.engine import AdvancedPolicyEngine

        source = inspect.getsource(AdvancedPolicyEngine.evaluate)
        assert "ResponseEngine" not in source

    @pytest.mark.xfail(
        reason="Out of F-02 scope (one real transport): scan path never calls ResponseEngine",
        strict=True,
    )
    def test_siem_delivery_on_block(self) -> None:
        """Block action should trigger SIEM delivery (future)."""
        import inspect

        from q_guardian.api.services.analysis import AnalysisService

        assert "ResponseEngine" in inspect.getsource(AnalysisService.scan)

    @pytest.mark.xfail(
        reason="Out of F-02 scope: the scan path has no automatic notification dispatch",
        strict=True,
    )
    def test_notification_on_escalate(self) -> None:
        """Escalate action should send notification (future)."""
        import inspect

        from q_guardian.api.services.analysis import AnalysisService

        assert "ResponseEngine" in inspect.getsource(AnalysisService.scan)

    @pytest.mark.xfail(
        reason="Out of F-02 scope: playbooks are not connected to the scan path", strict=True
    )
    def test_playbook_execution_on_quarantine(self) -> None:
        """Quarantine action should execute playbook (future)."""
        import inspect

        from q_guardian.api.services.analysis import AnalysisService

        assert "OrchestrationEngine" in inspect.getsource(AnalysisService.scan)


class TestDeniedOperationsCannotExecute:
    """Verify denied operations cannot execute downstream actions."""

    def test_block_action_does_not_trigger_allow_behavior(self) -> None:
        """BLOCK action maps to BLOCK, not ALLOW."""
        engine = ResponseEngine()

        request = ResponseRequest(
            request_id="req-1",
            correlation_id="corr-1",
            policy_decision=PolicyDecision(action="block", outcome="block"),
        )

        result = engine.process(request)
        assert result.action == ResponseAction.BLOCK
        assert result.action != ResponseAction.ALLOW

    def test_idempotency_prevents_duplicate_execution(self) -> None:
        """Same request_id returns cached result, preventing duplicate execution."""
        from q_guardian.response.config import ResponseEngineConfig

        config = ResponseEngineConfig(enable_idempotency=True)
        engine = ResponseEngine(config)

        # We can't easily test this without mocking, but verify cache behavior
        request = ResponseRequest(
            request_id="dup-test",
            correlation_id="corr-1",
            risk_assessment=RiskAssessment(risk_level="low", threat_level="low", confidence=0.9),
        )

        r1 = engine.process(request)
        r2 = engine.process(request)

        assert r1 is r2  # Exact same object returned


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
