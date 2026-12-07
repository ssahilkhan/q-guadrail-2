"""SDK authorization: permissions are checked after authentication, before any effect."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any
from unittest.mock import AsyncMock, MagicMock

import pytest
import structlog
from pydantic import ValidationError as PydanticValidationError

from q_guardian.config.settings import SecuritySettings, get_settings
from q_guardian.exceptions.base import AuthenticationError, AuthorizationError
from q_guardian.sdk import permissions
from q_guardian.sdk.auth import SDKAuthenticator
from q_guardian.sdk.guardian import Guardian
from q_guardian.security import auth

pytestmark = pytest.mark.usefixtures("in_memory_api_key_service", "in_memory_token_blocklist")

if TYPE_CHECKING:
    from collections.abc import Iterator

_DATA = {"predicted_label": "x", "source_type": "rule", "confidence": 0.5, "risk_score": 0.5}
_ROLES = ("admin", "operator", "analyst", "service")


@pytest.fixture(autouse=True)
def _fresh_settings(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    monkeypatch.setenv("AUTHZ_MODE", "enforce")
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


def _guardian(*roles: str, scopes: list[str] | None = None) -> Guardian:
    raw, _ = auth.get_api_key_service().generate_api_key(
        owner="sdk-user", roles=list(roles), scopes=scopes
    )
    return Guardian(authenticator=SDKAuthenticator("api_key", raw))


def _spy(guardian: Guardian) -> dict[str, Any]:
    """Replace every service a protected call could reach with a spy."""
    spies = {
        "_plugin_registry": MagicMock(),
        "_event_bus": MagicMock(publish=AsyncMock(), subscribe=AsyncMock()),
        "_hook_manager": MagicMock(execute_hook=AsyncMock(), register_hook=AsyncMock()),
        "_session_manager": MagicMock(),
    }
    for name, spy in spies.items():
        setattr(guardian, name, spy)
    return spies


def _untouched(spies: dict[str, Any]) -> bool:
    return not any(s.method_calls or s.called for s in spies.values())


# --- permission model -------------------------------------------------------

_MATRIX = {
    "scan_prompt": {"admin", "operator", "analyst", "service"},
    "calculate_risk": {"admin", "operator", "analyst"},
    "create_session": {"admin", "operator", "analyst"},
    "monitor": {"admin", "operator"},
    "enforce_policy": {"admin", "operator"},
    "list_plugins": {"admin", "operator"},
    "register_plugin": {"admin"},
    "get_plugin": {"admin"},
    "shutdown": {"admin"},
}


@pytest.mark.parametrize(("operation", "allowed"), _MATRIX.items())
@pytest.mark.parametrize("role", _ROLES)
def test_role_permission_matrix(operation: str, allowed: set[str], role: str) -> None:
    assert permissions.decide(operation, [role]).allowed is (role in allowed)


def test_every_operation_maps_to_a_declared_permission() -> None:
    assert set(permissions.OPERATION_PERMISSIONS.values()) <= permissions.SDK_PERMISSIONS


@pytest.mark.parametrize("roles", [[], ["unknown-role"], ["", " "]])
def test_unknown_or_missing_role_is_denied_everything(roles: list[str]) -> None:
    ops = permissions.OPERATION_PERMISSIONS
    assert not any(permissions.decide(op, roles).allowed for op in ops)


def test_unknown_operation_is_denied_even_for_admin() -> None:
    decision = permissions.decide("drop_everything", ["admin"])
    assert (decision.allowed, decision.reason, decision.always_enforced) == (
        False,
        "unknown_operation",
        True,
    )


def test_permission_outside_the_allow_list_is_denied_even_for_admin(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setitem(permissions.OPERATION_PERMISSIONS, "new_op", "sdk:undeclared")
    assert permissions.decide("new_op", ["admin"]).reason == "unknown_operation"


# --- enforcement: rejected calls never reach services -----------------------


@pytest.mark.parametrize(
    ("role", "call"),
    [
        ("service", lambda g: g.calculate_risk(_DATA)),
        ("service", lambda g: g.monitor({})),
        ("analyst", lambda g: g.enforce_policy({})),
        ("operator", lambda g: g.start()),
        ("analyst", lambda g: g.publish(object())),
        ("analyst", lambda g: g.execute_hook("before_prompt")),
        ("analyst", lambda g: g.shutdown()),
    ],
)
async def test_unauthorized_async_calls_have_no_side_effects(role: str, call: Any) -> None:
    guardian = _guardian(role)
    spies = _spy(guardian)
    before = guardian.state
    with pytest.raises(AuthorizationError):
        await call(guardian)
    assert _untouched(spies)
    assert guardian.state == before


async def test_unauthorized_sync_calls_have_no_side_effects() -> None:
    guardian = _guardian("analyst")
    await guardian.scan_prompt("hi")  # verified identity for sync operations
    spies = _spy(guardian)
    for call in (
        lambda: guardian.register_plugin(object()),
        lambda: guardian.unregister_plugin("x"),
        lambda: guardian.enable_plugin("x"),
        lambda: guardian.disable_plugin("x"),
        lambda: guardian.get_plugin("x"),
        lambda: guardian.register_adapter(object()),
        lambda: guardian.get_adapter("x"),
        lambda: guardian.list_plugins(),
        lambda: guardian.events,
        lambda: guardian.plugins,
        lambda: guardian.session_manager,
        lambda: guardian.request_manager,
        lambda: guardian.tool_tracker,
        lambda: guardian.memory_tracker,
    ):
        with pytest.raises(AuthorizationError):
            call()
    assert _untouched(spies)


async def test_allowed_call_proceeds() -> None:
    guardian = _guardian("operator")
    assert await guardian.monitor({}) == {}
    assert guardian.list_plugins() == []


async def test_sync_api_key_operations_reverify_on_every_call() -> None:
    raw, record = auth.get_api_key_service().generate_api_key(owner="u", roles=["admin"])
    guardian = Guardian(authenticator=SDKAuthenticator("api_key", raw))
    assert guardian.list_plugins() == []  # no prior async call needed
    await guardian.monitor({})  # an earlier verified async call must not extend validity
    auth.get_api_key_service().revoke_api_key(record.key_id)
    spies = _spy(guardian)
    for call in (
        lambda: guardian.list_plugins(),
        lambda: guardian.register_plugin(object()),  # type: ignore[arg-type]
        lambda: guardian.unregister_plugin("x"),
        lambda: guardian.get_adapter("x"),
        lambda: guardian.events,
        lambda: guardian.plugins,
    ):
        with pytest.raises(AuthenticationError):
            call()
    assert _untouched(spies)
    assert guardian.identity is None


def test_sync_operation_with_expired_api_key_is_denied() -> None:
    raw, _ = auth.get_api_key_service().generate_api_key(owner="u", roles=["admin"], ttl_days=-1)
    with pytest.raises(AuthenticationError):
        Guardian(authenticator=SDKAuthenticator("api_key", raw)).list_plugins()


async def test_sync_operations_are_denied_for_bearer_tokens() -> None:
    token = await auth.get_jwt_service().create_access_token({"sub": "u", "roles": ["admin"]})
    guardian = Guardian(authenticator=SDKAuthenticator("bearer", token))
    await guardian.monitor({})  # async path still verifies revocation and works
    spies = _spy(guardian)
    for call in (lambda: guardian.list_plugins(), lambda: guardian.plugins):
        with pytest.raises(AuthenticationError) as caught:
            call()
        assert caught.value.details["reason"] == "sync_verification_unsupported"
    assert _untouched(spies)


async def test_sync_api_key_failure_clears_identity_and_audits_denial() -> None:
    guardian = Guardian(authenticator=SDKAuthenticator("api_key", "nope"))
    with structlog.testing.capture_logs() as logs, pytest.raises(AuthenticationError):
        guardian.list_plugins()
    events = [e for e in logs if e["event"].startswith("sdk_")]
    assert [(e["event"], e["outcome"]) for e in events] == [("sdk_auth", "denied")]


# --- privilege escalation ----------------------------------------------------


async def test_role_cannot_reach_admin_operations_through_live_handles() -> None:
    guardian = _guardian("operator")
    await guardian.monitor({})
    for handle in ("get_plugin", "get_adapter"):
        with pytest.raises(AuthorizationError):
            getattr(guardian, handle)("anything")
    for prop in ("events", "plugins", "session_manager"):
        with pytest.raises(AuthorizationError):
            getattr(guardian, prop)


async def test_scopes_narrow_an_admin_key() -> None:
    guardian = _guardian("admin", scopes=["sdk:scan"])
    await guardian.scan_prompt("hi")
    with pytest.raises(AuthorizationError):
        await guardian.monitor({})
    with pytest.raises(AuthorizationError):
        await guardian.shutdown()


async def test_empty_scopes_deny_everything() -> None:
    with pytest.raises(AuthorizationError):
        await _guardian("admin", scopes=[]).scan_prompt("hi")


async def test_scopes_cannot_grant_what_the_role_lacks() -> None:
    with pytest.raises(AuthorizationError):
        await _guardian("service", scopes=["sdk:admin", "sdk:monitor"]).monitor({})


async def test_swapping_in_a_new_identity_does_not_leak_old_permissions() -> None:
    guardian = _guardian("admin")
    await guardian.start()
    weaker = _guardian("service")._authenticator
    guardian._authenticator = weaker
    with pytest.raises(AuthorizationError):
        await guardian.shutdown()


# --- report mode vs production -----------------------------------------------


def _mode(monkeypatch: pytest.MonkeyPatch, mode: str, environment: str = "testing") -> None:
    monkeypatch.setenv("AUTHZ_MODE", mode)
    monkeypatch.setenv("APP_ENVIRONMENT", environment)
    monkeypatch.setenv("ENVIRONMENT", environment)
    get_settings.cache_clear()


async def test_report_mode_in_development_logs_and_allows_role_denials(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _mode(monkeypatch, "report")
    with structlog.testing.capture_logs() as logs:
        assert await _guardian("analyst").monitor({}) == {}
    event = next(e for e in logs if e["event"] == "sdk_authz")
    assert (event["outcome"], event["reason"], event["mode"]) == (
        "would_deny",
        "missing_permission",
        "report",
    )


async def test_report_mode_never_relaxes_admin_operations_or_scopes(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _mode(monkeypatch, "report")
    with pytest.raises(AuthorizationError):
        await _guardian("operator").shutdown()
    with pytest.raises(AuthorizationError):
        await _guardian("admin", scopes=["sdk:scan"]).monitor({})


async def test_production_enforces_even_if_report_mode_is_configured(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _mode(monkeypatch, "report", "production")
    with pytest.raises(AuthorizationError):
        await _guardian("analyst").monitor({})


async def test_unreadable_configuration_fails_closed(monkeypatch: pytest.MonkeyPatch) -> None:
    _mode(monkeypatch, "not-a-mode")
    with pytest.raises(AuthorizationError):
        await _guardian("analyst").monitor({})


async def test_anonymous_guardian_is_denied_in_production_only(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _mode(monkeypatch, "enforce", "testing")
    assert await Guardian().monitor({}) == {}  # unchanged outside production
    _mode(monkeypatch, "enforce", "production")
    guardian = Guardian()
    spies = _spy(guardian)
    with pytest.raises(AuthenticationError) as caught:
        await guardian.monitor({})
    assert caught.value.details["reason"] == "authentication_required"
    with pytest.raises(AuthenticationError):
        guardian.list_plugins()
    assert _untouched(spies)


@pytest.mark.parametrize("value", ["report", None])
def test_production_settings_reject_report_or_unset_mode(
    monkeypatch: pytest.MonkeyPatch, value: str | None
) -> None:
    monkeypatch.setenv("APP_ENVIRONMENT", "production")
    monkeypatch.setenv("SECRET_KEY", "x" * 40)
    monkeypatch.delenv("AUTHZ_MODE", raising=False)
    if value:
        monkeypatch.setenv("AUTHZ_MODE", value)
    with pytest.raises(PydanticValidationError, match="AUTHZ_MODE"):
        SecuritySettings(_env_file=None)


def test_production_settings_accept_enforce_and_development_keeps_report(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("SECRET_KEY", "x" * 40)
    monkeypatch.setenv("APP_ENVIRONMENT", "production")
    monkeypatch.setenv("AUTHZ_MODE", "enforce")
    assert SecuritySettings(_env_file=None).authz_mode == "enforce"
    monkeypatch.setenv("APP_ENVIRONMENT", "development")
    monkeypatch.setenv("ENVIRONMENT", "development")
    monkeypatch.setenv("AUTHZ_MODE", "report")
    assert SecuritySettings(_env_file=None).authz_mode == "report"


# --- authentication + authorization combined ---------------------------------


async def test_bad_credential_is_an_authentication_failure_not_authorization() -> None:
    guardian = Guardian(authenticator=SDKAuthenticator("api_key", "nope"))
    spies = _spy(guardian)
    with pytest.raises(AuthenticationError):
        await guardian.monitor({})
    assert _untouched(spies)


async def test_valid_credential_without_permission_is_authorization_failure() -> None:
    with pytest.raises(AuthorizationError) as caught:
        await _guardian("service").monitor({})
    assert caught.value.details == {"operation": "monitor", "permission": "sdk:monitor"}


async def test_revoked_credential_loses_access_before_authorization() -> None:
    raw, record = auth.get_api_key_service().generate_api_key(owner="u", roles=["admin"])
    guardian = Guardian(authenticator=SDKAuthenticator("api_key", raw))
    await guardian.monitor({})
    auth.get_api_key_service().revoke_api_key(record.key_id)
    with pytest.raises(AuthenticationError):
        await guardian.monitor({})


async def test_authorization_audit_records_both_outcomes_without_credentials() -> None:
    raw, _ = auth.get_api_key_service().generate_api_key(owner="sdk-user", roles=["analyst"])
    guardian = Guardian(authenticator=SDKAuthenticator("api_key", raw))
    with structlog.testing.capture_logs() as logs:
        await guardian.calculate_risk(_DATA)
        with pytest.raises(AuthorizationError):
            await guardian.monitor({})
    events = [e for e in logs if e["event"] == "sdk_authz"]
    assert [(e["operation"], e["outcome"]) for e in events] == [
        ("calculate_risk", "allowed"),
        ("monitor", "denied"),
    ]
    assert events[0]["principal_id"] == "api_key:sdk-user"
    assert raw not in repr(logs)
