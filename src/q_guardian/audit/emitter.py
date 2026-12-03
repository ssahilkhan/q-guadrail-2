"""Audit event emitter for Q-Guardian (F-08).

Emission is fail-open: an audit failure is logged and never breaks the request.
Free-text fields are redacted before an event leaves this module.
"""

from __future__ import annotations

import asyncio
import contextvars
import re
import uuid
from typing import Any, Protocol, runtime_checkable

import structlog

from q_guardian.audit.contract import AuditEvent

logger = structlog.get_logger("audit")

_correlation_id: contextvars.ContextVar[str | None] = contextvars.ContextVar(
    "audit_correlation_id", default=None
)
_actor: contextvars.ContextVar[dict[str, Any] | None] = contextvars.ContextVar(
    "audit_actor", default=None
)
_request_ctx: contextvars.ContextVar[dict[str, Any] | None] = contextvars.ContextVar(
    "audit_request_context", default=None
)

SYSTEM_ACTOR: dict[str, Any] = {"type": "system", "subject": "q-guardian"}
_MAX_TEXT = 500

_REDACTIONS = (
    re.compile(r"eyJ[\w-]+\.[\w-]+\.[\w-]+"),  # JWT
    re.compile(r"(?i)\bbearer\s+[\w.~+/=-]+"),
    re.compile(r"\bqg_[A-Za-z0-9_-]{8,}"),  # API key
    re.compile(
        r"(?i)\b(password|passwd|secret|token|api[_-]?key|authorization)\b\s*[=:]\s*[^\s,;&\"']+"
    ),
)


def redact(text: str) -> str:
    """Strip credentials from free text and bound its length."""
    for pattern in _REDACTIONS:
        text = pattern.sub("[REDACTED]", text)
    return text[:_MAX_TEXT]


@runtime_checkable
class AuditEmitter(Protocol):
    """Protocol for audit event emitters."""

    async def emit(self, event: AuditEvent) -> None: ...


class StructuredLogEmitter:
    """Default emitter: the whole event as one structured log record."""

    async def emit(self, event: AuditEvent) -> None:
        logger.info("audit_event", **event.model_dump())


class AuditEmitterRegistry:
    """Fan-out to several emitters; one failing emitter never affects the others."""

    def __init__(self) -> None:
        self._emitters: list[AuditEmitter] = []
        self._pending: set[asyncio.Task[None]] = set()

    def register(self, emitter: AuditEmitter) -> None:
        self._emitters.append(emitter)

    async def emit(self, event: AuditEvent) -> None:
        for emitter in self._emitters:
            try:
                await emitter.emit(event)
            except Exception:
                logger.warning(
                    "audit_emitter_failed", emitter=type(emitter).__name__, exc_info=True
                )

    def emit_nowait(self, event: AuditEvent) -> None:
        """Deliver from synchronous code.

        Inside a running loop the delivery is scheduled (and strongly referenced until it
        finishes); otherwise it runs to completion here.
        """
        try:
            loop = asyncio.get_running_loop()
        except RuntimeError:
            asyncio.run(self.emit(event))
            return
        task = loop.create_task(self.emit(event))
        self._pending.add(task)
        task.add_done_callback(self._pending.discard)


_emitter_registry: AuditEmitterRegistry | None = None


def get_emitter_registry() -> AuditEmitterRegistry:
    """Get the global audit emitter registry."""
    global _emitter_registry
    if _emitter_registry is None:
        _emitter_registry = AuditEmitterRegistry()
        _emitter_registry.register(StructuredLogEmitter())
    return _emitter_registry


def set_correlation_id(correlation_id: str | None) -> None:
    _correlation_id.set(correlation_id)


def get_correlation_id() -> str | None:
    return _correlation_id.get()


def set_audit_actor(actor: dict[str, Any] | None) -> None:
    """Bind the authenticated actor for the current request context."""
    _actor.set(actor)


def set_audit_request_context(context: dict[str, Any] | None) -> None:
    """Bind request_id / client_ip / user_agent for the current request context."""
    _request_ctx.set(context)


def build_event(
    source_module: str,
    event_type: str,
    actor: dict[str, Any] | None = None,
    resource: dict[str, Any] | None = None,
    decision: dict[str, Any] | None = None,
    context: dict[str, Any] | None = None,
    failure_details: dict[str, Any] | None = None,
    correlation_id: str | None = None,
) -> AuditEvent:
    """Build a redacted, hashed event. Never raises: a malformed payload yields a minimal event."""
    cid = correlation_id or get_correlation_id() or uuid.uuid4().hex
    decision = dict(decision or {})
    if "reason" in decision:
        decision["reason"] = redact(str(decision["reason"]))
    failure = dict(failure_details) if failure_details else None
    if failure and "message" in failure:
        failure["message"] = redact(str(failure["message"]))
    try:
        event = AuditEvent(
            correlation_id=cid,
            source_module=source_module,
            event_type=event_type,
            actor=actor or _actor.get() or SYSTEM_ACTOR,
            resource=resource or {},
            decision=decision,
            context={**(_request_ctx.get() or {}), **(context or {})},
            failure_details=failure,
        )
    except Exception as exc:
        logger.error("audit_event_malformed", error_type=type(exc).__name__)
        event = AuditEvent(
            correlation_id=cid,
            source_module=source_module,
            event_type=event_type,
            decision={"outcome": "error", "reason": "malformed_audit_event"},
            failure_details={"error_type": type(exc).__name__, "message": "malformed event"},
        )
    return event.with_integrity()


async def emit_audit_event(**kwargs: Any) -> None:
    """Emit an audit event (async call sites). See :func:`build_event` for arguments."""
    try:
        await get_emitter_registry().emit(build_event(**kwargs))
    except Exception:
        logger.warning("audit_emit_failed", exc_info=True)


def emit_audit_event_nowait(**kwargs: Any) -> None:
    """Emit an audit event from synchronous code (policy engine, integrations)."""
    try:
        get_emitter_registry().emit_nowait(build_event(**kwargs))
    except Exception:
        logger.warning("audit_emit_failed", exc_info=True)
