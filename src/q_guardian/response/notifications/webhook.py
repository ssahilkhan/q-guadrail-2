"""Webhook notification handler."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

import structlog

from q_guardian.response.enums import NotificationPriority
from q_guardian.response.integrations._base import minimize_payload

if TYPE_CHECKING:
    from q_guardian.response.transports.http import HttpTransport

logger = structlog.get_logger(__name__)


class WebhookNotifier:
    """Delivers webhook notifications through an ``HttpTransport``.

    Without a transport nothing is sent and the record says ``not_delivered``.
    """

    def __init__(
        self,
        url: str = "",
        headers: dict[str, str] | None = None,
        transport: HttpTransport | None = None,
    ) -> None:
        self._url = url
        self._headers = headers or {}
        self._transport = transport
        self._sent: list[dict[str, Any]] = []

    def send_notification(
        self,
        recipients: list[str],
        subject: str,
        body: str,
        priority: NotificationPriority = NotificationPriority.MEDIUM,
    ) -> dict[str, Any]:
        result = {
            "channel": "webhook",
            "destination": "webhook",  # the URL is never recorded: it often embeds a token
            "recipients": recipients,
            "subject": subject,
            "body_length": len(body),
            "priority": priority.value,
            "status": "not_delivered",
            "error": "no transport configured",
        }
        if self._transport is not None and self._url:
            r = self._transport.post(
                self._url,
                minimize_payload(
                    {
                        "recipients": recipients,
                        "subject": subject,
                        "body": body,
                        "priority": priority.value,
                    }
                ),
                self._headers,
            )
            result["attempts"] = r.attempts
            if r.ok:
                result["status"], result["error"] = "sent", ""
            else:
                result["error"] = r.error
        self._sent.append(result)
        # The URL is not logged: webhook URLs often embed tokens.
        logger.info("webhook_notified", subject=subject, status=result["status"])
        return result

    def get_sent(self) -> list[dict[str, Any]]:
        return list(self._sent)
