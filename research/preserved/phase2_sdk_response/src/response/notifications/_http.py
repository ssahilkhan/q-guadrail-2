"""Shared HTTP notifier (E-D2): "sent" only after the transport confirms a 2xx.

The destination URL is a credential (Slack/Teams/webhook URLs embed tokens). It is
taken from the constructor or resolved from the SecretManager at send time, and it
is never logged or put in a result.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

import structlog

from q_guardian.response.enums import NotificationPriority
from q_guardian.secret_management.errors import SecretError

if TYPE_CHECKING:
    from q_guardian.response.transports.http import HttpTransport
    from q_guardian.secret_management.manager import SecretManager

logger = structlog.get_logger(__name__)


class HttpNotifier:
    CHANNEL = "http"
    SECRET = ""

    def __init__(
        self,
        url: str = "",
        *,
        transport: HttpTransport | None = None,
        secrets: SecretManager | None = None,
        headers: dict[str, str] | None = None,
    ) -> None:
        self._url = url
        self._transport = transport
        self._secrets = secrets
        self._headers = headers or {}
        self._sent: list[dict[str, Any]] = []

    def _payload(
        self, recipients: list[str], subject: str, body: str, priority: NotificationPriority
    ) -> dict[str, Any]:
        return {
            "subject": subject,
            "body": body,
            "priority": priority.value,
            "recipients": recipients,
        }

    def _destination(self) -> str | None:
        if self._url or self._secrets is None or not self.SECRET:
            return self._url
        try:
            secret = self._secrets.get(self.SECRET, consumer=f"response.notify.{self.CHANNEL}")
        except SecretError as e:
            logger.warning("notifier_credential_unavailable", error_type=type(e).__name__)
            return None
        return secret.value.get_secret_value()

    def _extra(self) -> dict[str, Any]:
        return {}

    def send_notification(
        self,
        recipients: list[str],
        subject: str,
        body: str,
        priority: NotificationPriority = NotificationPriority.MEDIUM,
    ) -> dict[str, Any]:
        result: dict[str, Any] = {
            "channel": self.CHANNEL,
            **self._extra(),
            "recipients": recipients,
            "subject": subject,
            "body_length": len(body),
            "priority": priority.value,
            "status": "not_delivered",
            "error": "no transport configured",
        }
        dest = self._destination()
        if dest is None:
            result["error"] = "credential unavailable"
        elif self._transport is not None and dest:
            r = self._transport.post(
                dest, self._payload(recipients, subject, body, priority), self._headers
            )
            result["attempts"] = r.attempts
            if r.ok:
                result.update(status="sent", error="")
            else:
                result["error"] = r.error
        self._sent.append(result)
        logger.info(f"{self.CHANNEL}_notification", status=result["status"], subject=subject)
        return result

    def get_sent(self) -> list[dict[str, Any]]:
        return list(self._sent)
