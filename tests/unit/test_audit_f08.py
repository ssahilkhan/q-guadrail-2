"""F-08: audit event schema, correlation, actor identity, redaction, fail-open delivery."""

from __future__ import annotations

import asyncio
import re

import pytest
from structlog.testing import capture_logs

from q_guardian.audit import (
    AuditEvent,
    build_event,
    emit_audit_event,
    emit_audit_event_nowait,
    redact,
    set_audit_actor,
    set_audit_request_context,
    set_correlation_id,
)
from q_guardian.audit.emitter import get_emitter_registry
from q_guardian.policy.engine import _outcome_for_action


@pytest.fixture(autouse=True)
def _reset() -> None:
    set_correlation_id(None)
    set_audit_actor(None)
    set_audit_request_context(None)


def _events(logs: list[dict]) -> list[dict]:
    return [r for r in logs if r.get("event") == "audit_event"]


class TestSchema:
    def test_event_has_contract_fields_and_integrity(self) -> None:
        ev = build_event(
            source_module="t",
            event_type="scan_completed",
            actor={"type": "jwt", "subject": "u1", "roles": ["analyst"], "jti": "j"},
            resource={"type": "scan", "identifier": "s1", "action": "scan"},
            decision={"outcome": "allowed", "reason": "ok"},
        )
        d = ev.model_dump()
        for key in (
            "event_id",
            "correlation_id",
            "timestamp",
            "source_module",
            "event_type",
            "actor",
            "resource",
            "decision",
            "context",
            "failure_details",
            "integrity",
        ):
            assert key in d
        assert d["actor"]["subject"] == "u1" and d["actor"]["jti"] == "j"
        assert d["integrity"]["hash"].startswith("sha256:")
        assert d["integrity"]["hash"] == ev.compute_hash()
        assert "+00:00" in str(d["timestamp"]) or str(d["timestamp"]).endswith("Z")

    def test_tampering_changes_hash(self) -> None:
        ev = build_event(source_module="t", event_type="x", decision={"outcome": "allowed"})
        ev.decision.outcome = "denied"
        assert ev.integrity.hash != ev.compute_hash()

    def test_unserializable_payload_yields_minimal_event_with_correlation(self) -> None:
        ev = build_event(
            source_module="t",
            event_type="x",
            correlation_id="cid-1",
            resource={"type": object()},  # not a valid string
        )
        assert isinstance(ev, AuditEvent)
        assert ev.correlation_id == "cid-1"
        assert ev.decision.outcome == "error"
        assert ev.failure_details is not None


class TestCorrelationAndActor:
    def test_correlation_id_propagates_and_defaults(self) -> None:
        set_correlation_id("abc123")
        assert build_event(source_module="t", event_type="x").correlation_id == "abc123"
        set_correlation_id(None)
        assert re.fullmatch(
            r"[0-9a-f]{32}", build_event(source_module="t", event_type="x").correlation_id
        )

    def test_actor_and_request_context_bound(self) -> None:
        set_audit_actor(
            {"type": "api_key", "subject": "k1", "roles": ["r"], "scopes": ["scan:create"]}
        )
        set_audit_request_context({"request_id": "r1", "client_ip": "10.0.0.1", "user_agent": "ua"})
        ev = build_event(source_module="t", event_type="x")
        assert ev.actor.subject == "k1" and ev.actor.scopes == ["scan:create"]
        assert ev.context.client_ip == "10.0.0.1" and ev.context.request_id == "r1"

    def test_default_actor_is_system(self) -> None:
        assert build_event(source_module="t", event_type="x").actor.type == "system"


class TestRedaction:
    @pytest.mark.parametrize(
        "secret",
        [
            "eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiIxIn0.abcdef-123",
            "Bearer abcdef0123456789",
            "qg_abcdefghijklmnop",
            "password=hunter2",
            "api_key: sk-123456",
        ],
    )
    def test_secrets_removed_from_reason_and_error_message(self, secret: str) -> None:
        assert secret.split("=")[-1].split()[-1] not in redact(f"failed with {secret} here")
        ev = build_event(
            source_module="t",
            event_type="x",
            decision={"outcome": "error", "reason": f"x {secret}"},
            failure_details={"error_type": "E", "message": f"boom {secret}"},
        )
        blob = ev.model_dump_json()
        assert "[REDACTED]" in blob
        assert secret not in blob

    def test_long_text_truncated(self) -> None:
        assert len(redact("a" * 5000)) <= 500


class TestDelivery:
    def test_async_emit_logs_event(self) -> None:
        with capture_logs() as logs:
            asyncio.run(
                emit_audit_event(source_module="t", event_type="x", decision={"outcome": "allowed"})
            )
        assert len(_events(logs)) == 1

    def test_sync_emit_outside_loop_delivers(self) -> None:
        with capture_logs() as logs:
            emit_audit_event_nowait(source_module="t", event_type="x")
        assert len(_events(logs)) == 1

    def test_sync_emit_inside_running_loop_delivers_without_blocking(self) -> None:
        async def run() -> None:
            emit_audit_event_nowait(source_module="t", event_type="x")
            await asyncio.sleep(0.05)

        with capture_logs() as logs:
            asyncio.run(run())
        assert len(_events(logs)) == 1

    def test_failing_emitter_is_fail_open_and_others_still_run(self) -> None:
        class Boom:
            async def emit(self, event: AuditEvent) -> None:
                msg = "sink down"
                raise RuntimeError(msg)

        class Ok:
            def __init__(self) -> None:
                self.seen: list[AuditEvent] = []

            async def emit(self, event: AuditEvent) -> None:
                self.seen.append(event)

        reg = get_emitter_registry()
        boom, ok = Boom(), Ok()
        reg.register(boom)
        reg.register(ok)
        try:
            with capture_logs() as logs:
                asyncio.run(emit_audit_event(source_module="t", event_type="x"))  # must not raise
            assert any(r.get("event") == "audit_emitter_failed" for r in logs)
            assert len(ok.seen) == 1
        finally:
            reg._emitters.remove(boom)
            reg._emitters.remove(ok)


class TestOutcomeMapping:
    @pytest.mark.parametrize(
        ("action", "outcome"),
        [
            ("allow", "allowed"),
            ("warn", "allowed"),
            ("deny", "denied"),
            ("block", "denied"),
            ("review", "pending"),
        ],
    )
    def test_policy_action_to_outcome(self, action: str, outcome: str) -> None:
        assert _outcome_for_action(action) == outcome


class TestIntegrationPoints:
    @staticmethod
    def _engine() -> object:
        from q_guardian.policy.data import AdvancedPolicyDefinition, AdvancedRule, Condition
        from q_guardian.policy.engine import AdvancedPolicyEngine
        from q_guardian.policy.enums import ComparisonOperator

        engine = AdvancedPolicyEngine()
        policy = AdvancedPolicyDefinition(
            name="p",
            rules=[
                AdvancedRule(
                    name="blk",
                    condition=Condition(field="score", operator=ComparisonOperator.GT, value=0.8),
                    action="block",
                    severity="high",
                )
            ],
            default_action="allow",
            default_severity="low",
        )
        engine.register_policy(policy)
        engine.activate_policy(policy.policy_id)
        return engine, policy

    def test_policy_evaluate_emits_outcome_for_block_and_allow(self) -> None:
        engine, policy = self._engine()
        with capture_logs() as logs:
            engine.evaluate({"score": 0.9, "request_id": "r-1"})
            engine.evaluate({"score": 0.1})
        evs = _events(logs)
        assert [e["decision"]["outcome"] for e in evs] == ["denied", "allowed"]
        assert evs[0]["decision"]["policy_id"] == policy.policy_id
        assert evs[0]["decision"]["matched_rules"]
        assert evs[0]["context"]["request_id"] == "r-1"

    def test_policy_evaluate_inside_running_loop_does_not_break(self) -> None:
        engine, _ = self._engine()

        async def run() -> str:
            result = engine.evaluate({"score": 0.9})
            await asyncio.sleep(0.05)
            return result.action

        with capture_logs() as logs:
            assert asyncio.run(run()) == "block"
        assert len(_events(logs)) == 1

    def test_integration_without_transport_emits_failed_with_redacted_error(self) -> None:
        from q_guardian.response.integrations._base import IntegrationBase

        with capture_logs() as logs:
            result = IntegrationBase()._deliver("/x", {}, {}, correlation_id="cid-9")
        assert result.success is False
        (ev,) = _events(logs)
        assert ev["event_type"] == "response_failed"
        assert ev["decision"]["outcome"] == "failed"
        assert ev["failure_details"]["error_type"] == "DeliveryError"
        assert ev["context"]["request_id"] == "cid-9"
