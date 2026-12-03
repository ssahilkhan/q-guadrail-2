"""Webhook integration for generic HTTP callback delivery."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from q_guardian.response.enums import IntegrationType
from q_guardian.response.integrations._base import IntegrationBase

if TYPE_CHECKING:
    from q_guardian.response.data import IntegrationResult


class WebhookIntegration(IntegrationBase):
    TYPE = IntegrationType.CUSTOM
    NAME = "webhook"

    def deliver(
        self,
        payload: dict[str, Any],
        correlation_id: str = "",
        **kwargs: Any,
    ) -> IntegrationResult:
        """Deliver a generic webhook payload."""
        return self._deliver(
            path="",
            payload=payload,
            response={"webhook": "delivered"},
            metadata={"extra_keys": sorted(kwargs)},
            correlation_id=correlation_id,
        )
