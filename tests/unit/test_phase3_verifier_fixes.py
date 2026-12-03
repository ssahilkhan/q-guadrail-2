"""Regressions for defects found by the independent Phase 3 verification."""

from __future__ import annotations

import asyncio
from typing import Any

import httpx
import pytest

from q_guardian.policy.data import AdvancedPolicyDefinition, AdvancedRule, Condition
from q_guardian.policy.engine import AdvancedPolicyEngine, _audit_context
from q_guardian.policy.enums import ComparisonOperator
from q_guardian.response.enums import NotificationChannel, NotificationPriority
from q_guardian.response.notifications.notifier import Notifier
from q_guardian.response.notifications.webhook import WebhookNotifier
from q_guardian.response.transports.http import HttpTransport


def test_default_model_dir_detector_requires_integrity_sidecar(monkeypatch) -> None:
    from q_guardian.evaluation.pipeline import HybridEvaluator
    from q_guardian.ml.detectors.hybrid_evaluator import HybridEvaluatorPromptDetector

    seen: dict[str, Any] = {}

    def fake_load_state(directory: str, **kw: Any) -> Any:
        seen.update(kw)
        raise RuntimeError("stop")

    det = HybridEvaluatorPromptDetector()  # default (product) location
    monkeypatch.setattr(det, "is_available", lambda: True)
    monkeypatch.setattr(HybridEvaluator, "load_state", staticmethod(fake_load_state))
    asyncio.run(det._ensure_loaded())
    assert seen["require_integrity"] is True and seen["trusted_root"] is not None


def _hook() -> WebhookNotifier:
    t = HttpTransport(
        httpx_transport=httpx.MockTransport(lambda r: httpx.Response(200, json={})),
        resolver=lambda h: ["93.184.216.34"],
        sleep=lambda _s: None,
    )
    return WebhookNotifier(url="https://hooks.example.com/T0K3N/secret", transport=t)


def test_webhook_result_never_records_the_url_and_counts_as_delivered() -> None:
    hook = _hook()
    result = hook.send_notification(["a"], "s", "b", NotificationPriority.LOW)
    assert result["status"] == "sent"
    assert "T0K3N" not in str(result) and "T0K3N" not in str(hook.get_sent())
    assert "url" not in result


def test_audit_context_omits_empty_values() -> None:
    assert _audit_context({"request_id": "", "client_ip": ""}) == {}
    assert _audit_context({"request_id": "r1"}) == {"request_id": "r1"}


@pytest.mark.parametrize("action", ["reject", "REJECT", " Deny ", "BLOCK"])
def test_scan_policy_action_vocabulary_is_normalized(action: str) -> None:
    from q_guardian.api.services.analysis import AnalysisService

    svc = AnalysisService()
    engine = AdvancedPolicyEngine()
    policy = AdvancedPolicyDefinition(
        name="always",
        rules=[
            AdvancedRule(
                name="r",
                condition=Condition(field="nope", operator=ComparisonOperator.NEQ, value="x"),
                action=action,
            )
        ],
    )
    engine.register_policy(policy)
    engine.activate_policy(policy.policy_id)
    svc._policy_engine = engine

    class _NoHistory:  # persistence is not under test here
        async def add(self, _result: Any) -> None:
            return None

    svc._history = _NoHistory()  # type: ignore[assignment]
    result = asyncio.run(svc.scan("hello world"))
    assert result["decision"] == "block"
    assert result.get("policy_override") is True


def test_notifier_import_unused_guard() -> None:
    assert Notifier and NotificationChannel
