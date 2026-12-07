"""Guarded handles: restricted views of Guardian internals for secured callers.

A secured ``Guardian`` (one built with an ``authenticator``) never returns its
live registry, bus, managers, plugins or adapters. It returns a ``GuardedHandle``
that, on every attribute access, re-runs the Guardian's authorization check
(so a revoked API key loses the handle immediately), exposes public members only
and refuses assignment and deletion.

This is a speed bump for honest and accidental callers, **not a sandbox**. A bound
method fetched from a handle is the real method and stays callable afterwards;
Python offers no way to hide the target from code in the same process (closure
cells, ``gc``, ``object.__getattribute__`` and the like).
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from q_guardian.exceptions.base import AuthorizationError

if TYPE_CHECKING:
    from collections.abc import Callable


class GuardedHandle:
    """Read-through proxy that authorizes every access."""

    __slots__ = ("_check", "_label", "_target")

    def __init__(self, target: object, check: Callable[[], None], label: str) -> None:
        object.__setattr__(self, "_target", target)
        object.__setattr__(self, "_check", check)
        object.__setattr__(self, "_label", label)

    def __getattr__(self, name: str) -> Any:
        label = object.__getattribute__(self, "_label")
        if name.startswith("_"):
            raise AuthorizationError(details={"operation": label, "reason": "private_member"})
        object.__getattribute__(self, "_check")()
        return getattr(object.__getattribute__(self, "_target"), name)

    def __setattr__(self, name: str, value: object) -> None:
        raise AuthorizationError(details={"operation": self._label, "reason": "read_only_handle"})

    def __delattr__(self, name: str) -> None:
        raise AuthorizationError(details={"operation": self._label, "reason": "read_only_handle"})

    def __repr__(self) -> str:
        return f"<GuardedHandle {object.__getattribute__(self, '_label')}>"
