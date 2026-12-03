"""Integration Cortex — TheHive/Cortex case and analyzer delivery (fake-transport tested only)."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any
from urllib.parse import quote

from q_guardian.response.enums import IntegrationType
from q_guardian.response.integrations._base import IntegrationBase

if TYPE_CHECKING:
    from q_guardian.response.data import IntegrationResult


class CortexIntegration(IntegrationBase):
    TYPE = IntegrationType.CORTEX_XSOAR
    NAME = "cortex"

    def create_case(
        self,
        title: str,
        severity: int,
        description: str = "",
        correlation_id: str = "",
        **kwargs: Any,
    ) -> IntegrationResult:
        return self._deliver(
            "/api/case",
            {"title": title, "severity": severity, "description": description, **kwargs},
            {"title": title, "severity": severity},
            {"extra_keys": sorted(kwargs)},
            correlation_id,
        )

    def run_analyzer(
        self,
        analyzer_name: str,
        observable_type: str,
        observable_value: str,
        correlation_id: str = "",
    ) -> IntegrationResult:
        return self._deliver(
            f"/api/analyzer/{quote(analyzer_name, safe='')}/run",
            {"dataType": observable_type, "data": observable_value},
            {"analyzer": analyzer_name, "observable_type": observable_type},
            {},
            correlation_id,
        )
