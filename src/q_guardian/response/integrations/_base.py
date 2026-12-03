"""Shared delivery path for SIEM/SOAR integrations (E-D1, E-D5, E-D6).

Delivery is reported only when the transport confirms a 2xx. With no transport, a
disabled config, no endpoint or an unavailable credential, nothing is sent and the
result is ``not_delivered``. Credentials are resolved at send time and never stored
on the result.
"""

from __future__ import annotations

import hashlib
import json
import re
import time
from collections import OrderedDict
from typing import TYPE_CHECKING, Any

import structlog

from q_guardian.audit import EventType, Outcome, emit_audit_event_nowait, redact
from q_guardian.response.data import IntegrationConfig, IntegrationResult
from q_guardian.response.enums import IntegrationType
from q_guardian.secret_management.errors import SecretError

if TYPE_CHECKING:
    from q_guardian.response.transports.http import HttpTransport
    from q_guardian.secret_management.manager import SecretManager

logger = structlog.get_logger(__name__)
_MAX_DATA_KEYS = 20
_MAX_PAYLOAD_BYTES = 64 * 1024
_MAX_STRING = 2000
_MAX_ITEMS = 100
_MAX_DEPTH = 6
_MAX_REMEMBERED = 1000
_SENSITIVE_KEY = re.compile(
    r"pass(word|wd)?|secret|token|api[_-]?key|authorization|credential|cookie|private[_-]?key",
    re.IGNORECASE,
)


def minimize_payload(value: Any, _depth: int = 0) -> Any:
    """Bound and scrub an outbound payload: redact secrets, cap size, depth and string length."""
    if _depth >= _MAX_DEPTH:
        return "[TRUNCATED]"
    if isinstance(value, dict):
        out: dict[str, Any] = {}
        for k in list(value)[:_MAX_ITEMS]:
            key = str(k)
            out[key] = (
                "[REDACTED]"
                if _SENSITIVE_KEY.search(key)
                else minimize_payload(value[k], _depth + 1)
            )
        return out
    if isinstance(value, (list, tuple, set, frozenset)):
        return [minimize_payload(v, _depth + 1) for v in list(value)[:_MAX_ITEMS]]
    if isinstance(value, str):
        return redact(value) if len(value) <= _MAX_STRING else redact(value[:_MAX_STRING]) + "…"
    if isinstance(value, (int, float, bool)) or value is None:
        return value
    return redact(str(value))[:_MAX_STRING]


class IntegrationBase:
    TYPE: IntegrationType = IntegrationType.CUSTOM
    NAME = "custom"

    def __init__(
        self,
        config: IntegrationConfig | None = None,
        transport: HttpTransport | None = None,
        secrets: SecretManager | None = None,
    ) -> None:
        self._config = config or IntegrationConfig(
            integration_type=self.TYPE, name=self.NAME, enabled=True
        )
        self._transport = transport
        self._secrets = secrets
        self._results: list[IntegrationResult] = []
        self._delivered: OrderedDict[str, IntegrationResult] = OrderedDict()

    @property
    def config(self) -> IntegrationConfig:
        return self._config

    def get_results(self) -> list[IntegrationResult]:
        return list(self._results)

    def _auth_headers(self, token: str) -> dict[str, str]:
        return {"Authorization": f"Bearer {token}"} if token else {}

    def _token(self) -> str | None:
        """The credential, or None when one is configured but cannot be resolved."""
        key = self._config.api_key.get_secret_value()
        if key:
            return key
        if self._secrets is None:
            return ""
        name = f"RESPONSE_SIEM_{self._config.name.upper()}_TOKEN"
        try:
            return self._secrets.get(
                name, consumer=f"response.siem.{self._config.name}"
            ).value.get_secret_value()
        except SecretError as e:
            logger.warning("integration_credential_unavailable", error_type=type(e).__name__)
            return None

    def _deliver(
        self,
        path: str,
        payload: dict[str, Any],
        response: dict[str, Any],
        metadata: dict[str, Any] | None = None,
        correlation_id: str = "",
    ) -> IntegrationResult:
        start = time.monotonic()
        payload = minimize_payload(payload)
        if len(json.dumps(payload, default=str)) > _MAX_PAYLOAD_BYTES:
            payload = {"truncated": True, "keys": sorted(payload)[:_MAX_ITEMS]}
        # Idempotency: one successful delivery per (integration, correlation id, content).
        idem = ""
        if correlation_id:
            raw = f"{self.NAME}|{correlation_id}|{json.dumps(payload, sort_keys=True, default=str)}"
            idem = hashlib.sha256(raw.encode()).hexdigest()
            prior = self._delivered.get(idem)
            if prior is not None:
                dup = prior.model_copy(deep=True)
                dup.metadata["duplicate_suppressed"] = True
                self._results.append(dup)
                return dup
        result = IntegrationResult(
            integration_id=self._config.integration_id,
            integration_type=self.TYPE,
            status="not_delivered",
            correlation_id=correlation_id,
            request_id=correlation_id,
            response=minimize_payload(response),
            metadata=minimize_payload(metadata or {}),
        )
        headers_extra = {"X-Correlation-ID": correlation_id} if correlation_id else {}
        if idem:
            headers_extra["Idempotency-Key"] = idem[:32]
        if not self._config.enabled:
            result.error = "integration disabled"
        elif self._transport is None or not self._config.endpoint:
            result.error = "no transport configured"
        else:
            token = self._token()
            if token is None:
                result.error = "credential unavailable"
            else:
                r = self._transport.post(
                    self._config.endpoint.rstrip("/") + path,
                    payload,
                    {**self._auth_headers(token), **headers_extra},
                )
                result.metadata["attempts"] = r.attempts
                if r.ok:
                    result.status, result.success = "delivered", True
                    result.response_data = _parse(r.body)
                    if idem:
                        self._delivered[idem] = result
                        while len(self._delivered) > _MAX_REMEMBERED:
                            self._delivered.popitem(last=False)
                else:
                    result.error = r.error
        result.execution_time_ms = (time.monotonic() - start) * 1000
        self._results.append(result)
        logger.info(
            "integration_result",
            integration=self.NAME,
            status=result.status,
            correlation_id=correlation_id,
        )

        # Audit (F-08): fail-open, synchronous-safe.
        emit_audit_event_nowait(
            source_module=f"response.integrations.{self.NAME}",
            event_type=(
                EventType.RESPONSE_DELIVERED if result.success else EventType.RESPONSE_FAILED
            ),
            actor={"type": "system", "subject": "response-engine"},
            resource={"type": "integration", "identifier": self._config.name, "action": "deliver"},
            decision={
                "outcome": Outcome.DELIVERED if result.success else Outcome.FAILED,
                "reason": result.error or "delivered",
            },
            context={"request_id": correlation_id},
            failure_details=(
                None
                if result.success
                else {
                    "error_type": "DeliveryError",
                    "message": result.error or result.status,
                    "retryable": False,
                }
            ),
        )

        return result


def _parse(body: bytes) -> dict[str, Any]:
    try:
        data = json.loads(body)
    except ValueError:
        return {}
    if isinstance(data, dict):
        return {k: data[k] for k in list(data)[:_MAX_DATA_KEYS]}
    return {}
