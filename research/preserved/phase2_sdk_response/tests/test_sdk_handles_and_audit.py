"""Guarded handles for secured Guardians, and the audit sink contract."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any
from unittest.mock import MagicMock

import pytest

from q_guardian.config.settings import get_settings
from q_guardian.exceptions.base import AuthenticationError, AuthorizationError
from q_guardian.sdk import audit
from q_guardian.sdk.auth import SDKAuthenticator
from q_guardian.sdk.guardian import Guardian
from q_guardian.sdk.handles import GuardedHandle
from q_guardian.security import auth

if TYPE_CHECKING:
    from collections.abc import Iterator

pytestmark = pytest.mark.usefixtures("in_memory_api_key_service", "in_memory_token_blocklist")

_HANDLES = (
    "events",
    "plugins",
    "session_manager",
    "request_manager",
    "tool_tracker",
    "memory_tracker",
)


@pytest.fixture(autouse=True)
def _enforce(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    monkeypatch.setenv("AUTHZ_MODE", "enforce")
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


def _guardian(*roles: str) -> tuple[Guardian, str, str]:
    raw, record = auth.get_api_key_service().generate_api_key(owner="u", roles=list(roles))
    return Guardian(authenticator=SDKAuthenticator("api_key", raw)), record.key_id, raw


def _adapter() -> Any:
    adapter = MagicMock()
    adapter.name = "a1"
    return adapter


# --- guarded handles -----------------------------------------------------------


@pytest.mark.parametrize("name", _HANDLES)
def test_secured_guardian_returns_handles_not_live_objects(name: str) -> None:
    guardian, _, _ = _guardian("admin")
    handle = getattr(guardian, name)
    assert isinstance(handle, GuardedHandle)
    with pytest.raises(AuthorizationError):
        handle._anything  # noqa: B018
    with pytest.raises(AuthorizationError):
        handle.public = 1
    with pytest.raises(AuthorizationError):
        del handle.public


def test_handle_exposes_public_members_only() -> None:
    guardian, _, _ = _guardian("admin")
    assert guardian.plugins.list_plugins() == []
    with pytest.raises(AuthorizationError):
        guardian.plugins._plugins  # noqa: B018


def test_handle_rechecks_on_every_access_so_revocation_applies() -> None:
    guardian, key_id, _ = _guardian("admin")
    handle = guardian.plugins
    assert handle.list_plugins() == []
    auth.get_api_key_service().revoke_api_key(key_id)
    with pytest.raises(AuthenticationError):
        handle.list_plugins()


def test_non_admin_cannot_obtain_any_handle() -> None:
    guardian, _, _ = _guardian("operator")
    for name in _HANDLES:
        with pytest.raises(AuthorizationError):
            getattr(guardian, name)
    with pytest.raises(AuthorizationError):
        guardian.get_plugin("x")
    with pytest.raises(AuthorizationError):
        guardian.get_adapter("x")


def test_get_adapter_returns_a_guarded_handle() -> None:
    guardian, key_id, _ = _guardian("admin")
    guardian.register_adapter(_adapter())
    handle = guardian.get_adapter("a1")
    assert isinstance(handle, GuardedHandle)
    assert handle.name == "a1"
    with pytest.raises(AuthorizationError):
        handle.name = "evil"
    auth.get_api_key_service().revoke_api_key(key_id)
    with pytest.raises(AuthenticationError):
        handle.name  # noqa: B018


def test_handle_repr_leaks_nothing() -> None:
    guardian, _, _ = _guardian("admin")
    assert repr(guardian.plugins) == "<GuardedHandle plugins>"


def test_unsecured_guardian_keeps_returning_live_objects() -> None:
    guardian = Guardian()
    assert not isinstance(guardian.events, GuardedHandle)
    guardian.register_adapter(_adapter())
    assert not isinstance(guardian.get_adapter("a1"), GuardedHandle)


# --- audit sink ----------------------------------------------------------------


class _Recorder:
    def __init__(self) -> None:
        self.events: list[tuple[str, dict[str, Any]]] = []

    def emit(self, event: str, **fields: Any) -> None:
        self.events.append((event, fields))


class _Broken:
    def emit(self, event: str, **fields: Any) -> None:
        msg = "audit store down"
        raise OSError(msg)


@pytest.fixture
def _restore_sink() -> Iterator[None]:
    previous = audit._sink
    yield
    audit.set_audit_sink(previous)


@pytest.mark.usefixtures("_restore_sink")
async def test_custom_sink_receives_decisions_without_credentials() -> None:
    sink = _Recorder()
    audit.set_audit_sink(sink)
    guardian, _, raw = _guardian("analyst")
    await guardian.calculate_risk(
        {"predicted_label": "x", "source_type": "rule", "confidence": 0.5, "risk_score": 0.5}
    )
    with pytest.raises(AuthorizationError):
        await guardian.monitor({})
    assert [e for e, _ in sink.events] == ["sdk_auth", "sdk_authz", "sdk_auth", "sdk_authz"]
    assert raw not in repr(sink.events)


@pytest.mark.usefixtures("_restore_sink")
async def test_audit_failure_during_authentication_denies_async_and_sync() -> None:
    guardian, _, _ = _guardian("admin")
    audit.set_audit_sink(_Broken())
    with pytest.raises(AuthenticationError) as caught:
        await guardian.monitor({})
    assert caught.value.details["reason"] == "audit_unavailable"
    with pytest.raises(AuthenticationError):
        guardian.list_plugins()


@pytest.mark.usefixtures("_restore_sink")
async def test_audit_failure_during_authorization_denies() -> None:
    guardian, _, _ = _guardian("admin")

    class _FailOnAuthz(_Recorder):
        def emit(self, event: str, **fields: Any) -> None:
            if event == "sdk_authz":
                msg = "down"
                raise OSError(msg)
            super().emit(event, **fields)

    audit.set_audit_sink(_FailOnAuthz())
    with pytest.raises(AuthorizationError) as caught:
        await guardian.monitor({})
    assert caught.value.details["reason"] == "audit_unavailable"
