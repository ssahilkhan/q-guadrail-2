"""Integration Splunk — Splunk HEC event/alert delivery (fake-transport tested only)."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from q_guardian.response.enums import IntegrationType
from q_guardian.response.integrations._base import IntegrationBase

if TYPE_CHECKING:
    from q_guardian.response.data import IntegrationResult


class SplunkIntegration(IntegrationBase):
    TYPE = IntegrationType.SPLUNK
    NAME = "splunk"

    def _auth_headers(self, token: str) -> dict[str, str]:
        return {"Authorization": f"Splunk {token}"} if token else {}

    def send_event(
        self,
        source: str,
        sourcetype: str,
        event_data: dict[str, Any],
        correlation_id: str = "",
    ) -> IntegrationResult:
        return self._deliver(
            "/services/collector/event",
            {"source": source, "sourcetype": sourcetype, "event": event_data},
            {"source": source, "sourcetype": sourcetype},
            {"event_data_keys": list(event_data.keys())},
            correlation_id,
        )

    def send_alert(
        self,
        alert_name: str,
        severity: str,
        search_query: str = "",
        correlation_id: str = "",
    ) -> IntegrationResult:
        return self._deliver(
            "/services/collector/event",
            {
                "sourcetype": "q_guardian:alert",
                "event": {"alert": alert_name, "severity": severity, "search": search_query},
            },
            {"alert_name": alert_name, "severity": severity},
            {"search_query": search_query},
            correlation_id,
        )
