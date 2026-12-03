"""No component may report delivery when nothing leaves the process."""

import pytest

from q_guardian.observability.alerts.notifier import WebhookNotifier as AlertWebhook
from q_guardian.observability.data import Alert
from q_guardian.observability.enums import AlertSeverity, AlertState
from q_guardian.response.enums import NotificationChannel
from q_guardian.response.integrations.cortex import CortexIntegration
from q_guardian.response.integrations.qradar import QRadarIntegration
from q_guardian.response.integrations.sentinel import SentinelIntegration
from q_guardian.response.integrations.servicenow import ServiceNowIntegration
from q_guardian.response.integrations.splunk import SplunkIntegration
from q_guardian.response.notifications import (
    EmailNotifier,
    Notifier,
    SlackNotifier,
    TeamsNotifier,
    WebhookNotifier,
)
from q_guardian.risk.actions.notifier import Notifier as RiskNotifier
from q_guardian.risk.actions.responders import (
    AlertResponder,
    NotifyAdminResponder,
    WebhookResponder,
)
from q_guardian.risk.data import PolicyDecision


@pytest.mark.parametrize(
    "call",
    [
        lambda: CortexIntegration().create_case("t", 1),
        lambda: CortexIntegration().run_analyzer("a", "ip", "192.0.2.1"),
        lambda: QRadarIntegration().send_offense("d", 5),
        lambda: QRadarIntegration().send_event("e", {}),
        lambda: SentinelIntegration().send_incident("t", "High"),
        lambda: SentinelIntegration().send_alert("a", "High"),
        lambda: ServiceNowIntegration().create_incident("d"),
        lambda: ServiceNowIntegration().create_change_request("d"),
        lambda: SplunkIntegration().send_event("s", "t", {}),
        lambda: SplunkIntegration().send_alert("a", "High"),
    ],
)
def test_siem_integration_without_transport_is_not_delivered(call) -> None:
    result = call()
    assert (result.status, result.success) == ("not_delivered", False)
    assert result.error == "no transport configured"


@pytest.mark.parametrize(
    "handler", [EmailNotifier, SlackNotifier, TeamsNotifier, WebhookNotifier]
)
def test_notification_channel_without_transport_is_not_delivered(handler) -> None:
    notifier = Notifier()
    notifier.register_handler(NotificationChannel.EMAIL, handler())
    record = notifier.send(NotificationChannel.EMAIL, ["a@example.com"], "s", "b")
    assert (record.status, record.delivered, record.sent_at) == ("not_delivered", False, None)
    assert record.error == "no transport configured"


@pytest.mark.parametrize("returned", [None, {}, {"status": "failed"}])
def test_notifier_does_not_assume_delivery(returned) -> None:
    class Handler:
        def send_notification(self, *args):
            return returned

    notifier = Notifier()
    notifier.register_handler(NotificationChannel.EMAIL, Handler())
    record = notifier.send(NotificationChannel.EMAIL, ["a@example.com"], "s", "b")
    assert record.status != "sent"
    assert record.delivered is False


def test_notifier_records_delivery_reported_by_handler() -> None:
    class Handler:
        def send_notification(self, *args):
            return {"status": "sent"}

    notifier = Notifier()
    notifier.register_handler(NotificationChannel.EMAIL, Handler())
    record = notifier.send(NotificationChannel.EMAIL, ["a@example.com"], "s", "b")
    assert (record.status, record.delivered) == ("sent", True)
    assert record.sent_at is not None


def test_webhook_url_is_not_logged() -> None:
    from structlog.testing import capture_logs

    url = "https://hooks.example.com/services/SECRET-TOKEN"
    alert = Alert(alert_id="a", rule_id="r", state=AlertState.FIRING, severity=AlertSeverity.HIGH)
    with capture_logs() as logs:
        WebhookNotifier(url=url).send_notification([], "s", "b")
        AlertWebhook(url=url).notify(alert)
    assert len(logs) == 2
    assert "SECRET-TOKEN" not in str(logs)


def test_alert_webhook_reports_not_delivered() -> None:
    notifier = AlertWebhook(url="https://example.com")
    alert = Alert(alert_id="a", rule_id="r", state=AlertState.FIRING, severity=AlertSeverity.HIGH)
    assert notifier.notify(alert) is False
    assert len(notifier.payloads) == 1


def test_risk_notifier_records_without_claiming_delivery() -> None:
    notifier = RiskNotifier()
    notification = notifier.send_alert("t", "m")
    assert notification.sent is False
    assert notifier.send(notification) is False
    assert notifier.notification_count == 2


@pytest.mark.parametrize("responder", [AlertResponder, NotifyAdminResponder, WebhookResponder])
def test_risk_responder_does_not_claim_delivery(responder) -> None:
    decision = PolicyDecision(decision_id="d", risk_score=0.9)
    result = responder().execute(decision)
    assert result.success is False
    assert result.details["delivered"] is False


def test_console_does_not_advertise_unwired_response_orchestration() -> None:
    from q_guardian.api.services import analysis

    component = next(c for c in analysis._COMPONENTS if c["id"] == "response")
    assert component["status"] == "inactive"
    assert "not connected to the scan path" in component["detail"]
