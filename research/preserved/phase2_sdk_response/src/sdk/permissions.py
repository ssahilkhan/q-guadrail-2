"""SDK permission model: which role may call which ``Guardian`` operation.

Evaluation is the platform's own ``AuthorizationService.is_allowed`` (role map,
``*`` wildcard, scope narrowing, bare-string guard), fed an SDK-specific role
map. The API's permission vocabulary (``http_auth.PERMISSIONS``) is untouched.

Deny by default: an operation missing from ``OPERATION_PERMISSIONS`` and a
permission missing from ``SDK_PERMISSIONS`` are denied, including for ``admin``
(whose ``*`` would otherwise match any string).
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING, Final

from q_guardian.security.auth import AuthorizationService

if TYPE_CHECKING:
    from collections.abc import Collection

SCAN: Final = "sdk:scan"
RISK: Final = "sdk:risk"
POLICY: Final = "sdk:policy"
MONITOR: Final = "sdk:monitor"
SESSION: Final = "sdk:session"
INSPECT: Final = "sdk:inspect"
#: Changes what the framework runs (plugins, hooks, adapters, events, lifecycle)
#: or returns a live handle to it. Admin only, and never relaxed by report mode.
ADMIN: Final = "sdk:admin"

SDK_PERMISSIONS: Final = frozenset({SCAN, RISK, POLICY, MONITOR, SESSION, INSPECT, ADMIN})
ALWAYS_ENFORCED: Final = frozenset({ADMIN})

SDK_ROLE_PERMISSIONS: Final[dict[str, list[str]]] = {
    "admin": ["*"],
    "operator": [SCAN, RISK, POLICY, MONITOR, SESSION, INSPECT],
    "analyst": [SCAN, RISK, SESSION],
    "service": [SCAN],
}

OPERATION_PERMISSIONS: Final[dict[str, str]] = {
    # Dispatch
    "scan_prompt": SCAN,
    "calculate_risk": RISK,
    "enforce_policy": POLICY,
    "monitor": MONITOR,
    # Side-effecting (notifications, SIEM/SOAR calls): admin only, never relaxed.
    "execute_response": ADMIN,
    # Runtime sessions
    "create_session": SESSION,
    "close_session": SESSION,
    "set_agent": SESSION,
    # Read-only inspection
    "list_plugins": INSPECT,
    "get_context": INSPECT,
    "get_runtime_context": INSPECT,
    "config": INSPECT,
    "runtime": INSPECT,
    "current_agent": INSPECT,
    "current_session": INSPECT,
    # Control plane, and live handles to it
    "start": ADMIN,
    "shutdown": ADMIN,
    "register_plugin": ADMIN,
    "unregister_plugin": ADMIN,
    "enable_plugin": ADMIN,
    "disable_plugin": ADMIN,
    "get_plugin": ADMIN,
    "register_adapter": ADMIN,
    "get_adapter": ADMIN,
    "register_hook": ADMIN,
    "execute_hook": ADMIN,
    "publish": ADMIN,
    "subscribe": ADMIN,
    "unsubscribe": ADMIN,
    "events": ADMIN,
    "plugins": ADMIN,
    "session_manager": ADMIN,
    "request_manager": ADMIN,
    "tool_tracker": ADMIN,
    "memory_tracker": ADMIN,
}

#: Public ``Guardian`` members that are deliberately not permission-gated. Every
#: public member must be in ``OPERATION_PERMISSIONS`` or here, with the reason
#: (enforced by ``tests/unit/test_sdk_operation_coverage.py``).
EXEMPT_OPERATIONS: Final[dict[str, str]] = {
    "identity": "returns the caller's own frozen, credential-free SDKIdentity",
    "state": "returns a lifecycle enum (created/running/...); no handle, no side effect",
}


@dataclass(frozen=True)
class Decision:
    """Outcome of one permission check."""

    allowed: bool
    permission: str
    reason: str
    #: A denial that must block even in ``report`` mode.
    always_enforced: bool = False


_service = AuthorizationService(SDK_ROLE_PERMISSIONS)


def decide(
    operation: str, roles: Collection[str], scopes: Collection[str] | None = None
) -> Decision:
    """Decide whether ``roles`` (narrowed by ``scopes``) may run ``operation``."""
    permission = OPERATION_PERMISSIONS.get(operation)
    if permission is None or permission not in SDK_PERMISSIONS:
        return Decision(False, permission or "", "unknown_operation", always_enforced=True)
    if _service.is_allowed(roles, permission, scopes=scopes):
        return Decision(True, permission, "granted")
    # Scopes only narrow: a denial caused by them is a hard denial in any mode.
    narrowed = scopes is not None and permission not in scopes
    return Decision(
        False,
        permission,
        "outside_scopes" if narrowed else "missing_permission",
        always_enforced=narrowed or permission in ALWAYS_ENFORCED,
    )
