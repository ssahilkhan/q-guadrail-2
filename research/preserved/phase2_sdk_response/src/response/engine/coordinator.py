"""Response coordinator (E4): turns the engine's decision into delivered side effects.

Off by default (``enable_execution=False``): then it only returns the engine's decision.
When on, a step counts as executed only if its handler/transport confirms it.
"""

from __future__ import annotations

import threading
from concurrent.futures import ThreadPoolExecutor
from concurrent.futures import TimeoutError as FutureTimeout
from typing import TYPE_CHECKING, Any

import structlog

from q_guardian.response.engine.approval_engine import ApprovalEngine
from q_guardian.response.enums import (
    ApprovalStatus,
    ApprovalType,
    NotificationChannel,
    NotificationPriority,
    ResponseAction,
    ResponseStatus,
)

if TYPE_CHECKING:
    from collections.abc import Callable

    from q_guardian.response.data import ResponseRequest, ResponseResult
    from q_guardian.response.engine.response_engine import ResponseEngine
    from q_guardian.response.notifications.notifier import Notifier
    from q_guardian.response.plugin import PluginRegistry
    from q_guardian.response.storage import ResponseStorage

logger = structlog.get_logger(__name__)

_NOTIFY = {ResponseAction.NOTIFY, ResponseAction.ESCALATE}
_QUIET = {ResponseAction.ALLOW, ResponseAction.LOG_ONLY, ResponseAction.MONITOR}

# integration name -> (method, kwargs builder); one call shape per integration.
_DISPATCH: dict[str, Callable[[Any, str, str, str], Any]] = {
    "splunk": lambda i, a, t, c: i.send_alert(t, a, correlation_id=c),
    "qradar": lambda i, a, t, c: i.send_offense(t, 5, correlation_id=c),
    "sentinel": lambda i, a, t, c: i.send_incident(t, a, correlation_id=c),
    "servicenow": lambda i, a, t, c: i.create_incident(t, correlation_id=c),
    "cortex": lambda i, a, t, c: i.create_case(t, 2, correlation_id=c),
}


class ResponseCoordinator:
    def __init__(
        self,
        engine: ResponseEngine,
        *,
        plugins: PluginRegistry | None = None,
        notifier: Notifier | None = None,
        integrations: dict[str, Any] | None = None,
        approvals: ApprovalEngine | None = None,
        storage: ResponseStorage | None = None,
    ) -> None:
        self._engine = engine
        self._cfg = engine.config
        self._plugins = plugins
        self._notifier = notifier
        self._integrations = integrations or {}
        self._approvals = approvals or ApprovalEngine(self._cfg.approval_timeout_seconds)
        self._storage = storage
        self._slots = threading.BoundedSemaphore(max(1, self._cfg.max_concurrent_responses))
        self._pending: dict[str, tuple[ResponseRequest, ResponseResult]] = {}

    @property
    def enabled(self) -> bool:
        return self._cfg.enable_execution

    @property
    def approvals(self) -> ApprovalEngine:
        return self._approvals

    def execute(self, request: ResponseRequest) -> ResponseResult:
        cached = self._engine.cached(request.request_id)
        if cached is not None:
            return cached  # idempotent: a repeat never re-notifies or re-approves
        result = self._engine.process(request)
        if not self._cfg.enable_execution:
            return result
        if result.action.value in self._cfg.require_approval_for:
            req = self._approvals.request_approval(
                result.action.value,
                approval_type=ApprovalType.MANUAL,
                timeout_seconds=self._cfg.approval_timeout_seconds,
                correlation_id=request.correlation_id,
            )
            result.status = ResponseStatus.WAITING_APPROVAL
            result.metadata["approval_id"] = req.request_id
            self._pending[req.request_id] = (request, result)
            return self._persist(result)
        return self._run(request, result)

    def resume(self, approval_id: str) -> ResponseResult:
        """Act on an approval decision. Pending stays waiting; rejected/expired never executes."""
        request, result = self._pending[approval_id]
        self._approvals.check_timeouts()
        req = self._approvals.get_request(approval_id)
        status = req.status if req else ApprovalStatus.CANCELLED
        if status == ApprovalStatus.PENDING:
            return result
        del self._pending[approval_id]
        if status == ApprovalStatus.APPROVED:
            return self._run(request, result)
        result.status = (
            ResponseStatus.TIMED_OUT
            if status == ApprovalStatus.EXPIRED
            else ResponseStatus.CANCELLED
        )
        result.reasoning.append(f"Approval {status.value}: action not executed")
        return self._persist(result)

    # -- internals --------------------------------------------------------
    def _run(self, request: ResponseRequest, result: ResponseResult) -> ResponseResult:
        if not self._slots.acquire(blocking=False):
            result.status = ResponseStatus.FAILED
            result.steps_failed.append("capacity")
            return self._persist(result)
        try:
            result.status = ResponseStatus.IN_PROGRESS
            self._plugin_step(result)
            timed_out = result.status == ResponseStatus.TIMED_OUT
            if result.action in _NOTIFY:
                self._notify_step(request, result)
            if result.action not in _QUIET:
                self._integration_steps(request, result)
            ok, bad = bool(result.steps_executed), bool(result.steps_failed)
            result.status = (
                ResponseStatus.TIMED_OUT
                if timed_out
                else ResponseStatus.PARTIAL
                if ok and bad
                else ResponseStatus.FAILED
                if bad
                else ResponseStatus.COMPLETED
            )
        finally:
            self._slots.release()
        return self._persist(result)

    def _plugin_step(self, result: ResponseResult) -> None:
        handler = self._plugins.get_handler(result.action) if self._plugins else None
        if handler is None:
            return
        step = f"plugin:{handler.name}"
        # ponytail: a timed-out handler thread keeps running (threads can't be killed);
        # handlers must be idempotent. Upgrade to process isolation if that matters.
        pool = ThreadPoolExecutor(max_workers=1)
        try:
            out = pool.submit(handler.execute, result.action, dict(result.metadata)).result(
                timeout=self._cfg.default_timeout_seconds
            )
            (result.steps_executed if out.get("success", True) else result.steps_failed).append(
                step
            )
        except FutureTimeout:
            result.steps_failed.append(step)
            result.status = ResponseStatus.TIMED_OUT
            result.reasoning.append(f"{step} timed out")
        except Exception as e:
            result.steps_failed.append(step)
            logger.warning("plugin_step_failed", step=step, error_type=type(e).__name__)
        finally:
            pool.shutdown(wait=False)

    def _notify_step(self, request: ResponseRequest, result: ResponseResult) -> None:
        if self._notifier is None:
            return
        for ch in self._cfg.enabled_channels:
            if ch == NotificationChannel.LOG:
                continue
            rec = self._notifier.send(
                ch,
                self._cfg.notify_recipients,
                f"Q-Guardian response: {result.action.value}",
                "; ".join(result.reasoning),
                NotificationPriority.HIGH
                if result.action == ResponseAction.ESCALATE
                else NotificationPriority.MEDIUM,
            )
            if rec.delivered:
                result.steps_executed.append(f"notify:{ch.value}")
                result.notification_ids.append(rec.notification_id)
            else:
                result.steps_failed.append(f"notify:{ch.value}")

    def _integration_steps(self, request: ResponseRequest, result: ResponseResult) -> None:
        for name in self._cfg.enabled_integrations:
            integ, call = self._integrations.get(name), _DISPATCH.get(name)
            if integ is None or call is None:
                continue
            title = f"Q-Guardian: {result.action.value}"
            r = call(integ, result.action.value, title, request.correlation_id)
            (result.steps_executed if r.success else result.steps_failed).append(
                f"integration:{name}"
            )

    def _persist(self, result: ResponseResult) -> ResponseResult:
        if self._cfg.persist_responses and self._storage is not None:
            self._storage.save_response(result)
        return result
