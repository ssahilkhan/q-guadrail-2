"""Integration QRadar — offense/event delivery (fake-transport tested only)."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from q_guardian.response.enums import IntegrationType
from q_guardian.response.integrations._base import IntegrationBase

if TYPE_CHECKING:
    from q_guardian.response.data import IntegrationResult


class QRadarIntegration(IntegrationBase):
    TYPE = IntegrationType.QRADAR
    NAME = "qradar"

    def _auth_headers(self, token: str) -> dict[str, str]:
        return {"SEC": token} if token else {}

    def send_offense(
        self,
        description: str,
        severity: int,
        correlation_id: str = "",
        **kwargs: Any,
    ) -> IntegrationResult:
        return self._deliver(
            "/api/siem/offenses",
            {"description": description, "severity": severity, **kwargs},
            {"description": description, "severity": severity},
            {"extra_keys": sorted(kwargs)},
            correlation_id,
        )

    def send_event(
        self,
        event_name: str,
        payload: dict[str, Any],
        correlation_id: str = "",
    ) -> IntegrationResult:
        return self._deliver(
            "/api/siem/events",
            {"event_name": event_name, "payload": payload},
            {"event_name": event_name},
            {"payload_keys": list(payload.keys())},
            correlation_id,
        )
