"""Integration Sentinel — incident/alert delivery (fake-transport tested only)."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from q_guardian.response.enums import IntegrationType
from q_guardian.response.integrations._base import IntegrationBase

if TYPE_CHECKING:
    from q_guardian.response.data import IntegrationResult


class SentinelIntegration(IntegrationBase):
    TYPE = IntegrationType.SENTINEL
    NAME = "sentinel"

    def send_incident(
        self,
        title: str,
        severity: str,
        description: str = "",
        correlation_id: str = "",
        **kwargs: Any,
    ) -> IntegrationResult:
        return self._deliver(
            "/incidents",
            {"title": title, "severity": severity, "description": description, **kwargs},
            {"title": title, "severity": severity},
            {"description": description, "extra_keys": sorted(kwargs)},
            correlation_id,
        )

    def send_alert(
        self,
        alert_name: str,
        severity: str,
        correlation_id: str = "",
        **kwargs: Any,
    ) -> IntegrationResult:
        return self._deliver(
            "/alerts",
            {"alert_name": alert_name, "severity": severity, **kwargs},
            {"alert_name": alert_name, "severity": severity},
            {"extra_keys": sorted(kwargs)},
            correlation_id,
        )
