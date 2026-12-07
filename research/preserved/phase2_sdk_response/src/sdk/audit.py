"""SDK audit sink interface.

The default sink writes structlog events. **structlog is not a durable audit
sink**: records go to whatever log pipeline is configured, can be dropped,
reordered or edited, and a failed write is invisible to the caller.

A durable sink (append-only store, signed log, SIEM forwarder) implements
``AuditSink`` and is installed with ``set_audit_sink``. Contract:

* ``emit`` is called once per authentication and authorization decision, with
  the event name (``sdk_auth`` / ``sdk_authz``) and flat string-safe fields. It
  never receives a credential.
* ``emit`` must raise if the record could not be stored. The SDK then denies
  the operation (fail closed) rather than act without an audit record.
* ``emit`` is synchronous because sync SDK operations audit too; an async
  backend should enqueue to a local durable buffer.

No durable sink ships yet; none is required for the SDK to run.
"""

from __future__ import annotations

from typing import Any, Protocol

import structlog


class AuditSink(Protocol):
    """Destination for SDK authentication and authorization decisions."""

    def emit(self, event: str, **fields: Any) -> None:
        """Record one decision; raise if it cannot be stored."""


class StructlogAuditSink:
    """Default, non-durable sink: structlog ``info`` events."""

    def __init__(self) -> None:
        self._logger = structlog.get_logger("sdk.auth")

    def emit(self, event: str, **fields: Any) -> None:
        self._logger.info(event, **fields)


_sink: AuditSink = StructlogAuditSink()


def set_audit_sink(sink: AuditSink) -> None:
    """Install the process-wide sink (call once at startup)."""
    global _sink
    _sink = sink


def emit(event: str, **fields: Any) -> None:
    """Send a decision to the installed sink."""
    _sink.emit(event, **fields)
