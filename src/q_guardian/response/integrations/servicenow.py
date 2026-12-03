"""Integration ServiceNow — incident/change delivery (fake-transport tested only)."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from q_guardian.response.enums import IntegrationType
from q_guardian.response.integrations._base import IntegrationBase

if TYPE_CHECKING:
    from q_guardian.response.data import IntegrationResult


class ServiceNowIntegration(IntegrationBase):
    TYPE = IntegrationType.SERVICENOW
    NAME = "servicenow"

    def create_incident(
        self,
        short_description: str,
        urgency: str = "medium",
        impact: str = "medium",
        correlation_id: str = "",
        **kwargs: Any,
    ) -> IntegrationResult:
        return self._deliver(
            "/api/now/table/incident",
            {
                "short_description": short_description,
                "urgency": urgency,
                "impact": impact,
                "correlation_id": correlation_id,
                **kwargs,
            },
            {"short_description": short_description, "urgency": urgency, "impact": impact},
            {"extra_keys": sorted(kwargs)},
            correlation_id,
        )

    def create_change_request(
        self,
        short_description: str,
        risk: str = "low",
        correlation_id: str = "",
        **kwargs: Any,
    ) -> IntegrationResult:
        return self._deliver(
            "/api/now/table/change_request",
            {"short_description": short_description, "risk": risk, **kwargs},
            {"short_description": short_description, "risk": risk},
            {"extra_keys": sorted(kwargs)},
            correlation_id,
        )
