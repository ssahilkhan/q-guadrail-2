"""Pure role/scope evaluation (SDK_AUTHORIZATION_ARCHITECTURE.md section 6)."""

from __future__ import annotations

import pytest

from q_guardian.security.auth import AuthorizationService


@pytest.fixture
def authz() -> AuthorizationService:
    return AuthorizationService()


@pytest.mark.parametrize(
    ("roles", "permission", "allowed"),
    [
        (["admin"], "anything:at_all", True),
        (["service"], "scan:create", True),
        (["analyst"], "analysis:read", True),
        (["service"], "models:manage", False),
        (["nobody", "service"], "scan:create", True),
        (["nobody"], "scan:create", False),
        ([], "scan:create", False),
    ],
)
def test_roles_decide_without_scopes(
    authz: AuthorizationService, roles: list[str], permission: str, allowed: bool
) -> None:
    assert authz.is_allowed(roles, permission) is allowed


def test_scopes_narrow_a_role(authz: AuthorizationService) -> None:
    assert authz.is_allowed(["service"], "scan:create", scopes=["scan:create"]) is True
    assert authz.is_allowed(["service"], "analysis:read", scopes=["scan:create"]) is False


def test_scopes_narrow_the_admin_wildcard(authz: AuthorizationService) -> None:
    assert authz.is_allowed(["admin"], "models:manage", scopes=["scan:create"]) is False


def test_scopes_never_add_a_permission(authz: AuthorizationService) -> None:
    assert authz.is_allowed(["service"], "models:manage", scopes=["models:manage"]) is False
    assert authz.is_allowed([], "scan:create", scopes=["scan:create"]) is False


def test_empty_scopes_deny_everything(authz: AuthorizationService) -> None:
    assert authz.is_allowed(["admin"], "scan:create", scopes=[]) is False


def test_wildcard_is_not_a_valid_scope(authz: AuthorizationService) -> None:
    assert authz.is_allowed(["admin"], "scan:create", scopes=["*"]) is False


def test_custom_role_mapping_is_used() -> None:
    authz = AuthorizationService({"scanner": ["scan:create"]})

    assert authz.is_allowed(["scanner"], "scan:create") is True
    assert authz.is_allowed(["admin"], "scan:create") is False


@pytest.mark.parametrize(("argument", "value"), [("roles", "admin"), ("scopes", "scan:create")])
def test_a_bare_string_is_rejected(
    authz: AuthorizationService, argument: str, value: str
) -> None:
    """``"x:y" in "x:yz"`` is a substring match; never evaluate it."""
    arguments: dict[str, object] = {"roles": ["admin"], "scopes": None, argument: value}

    with pytest.raises(TypeError):
        authz.is_allowed(arguments["roles"], "scan:create", scopes=arguments["scopes"])


async def test_check_permission_is_unchanged(authz: AuthorizationService) -> None:
    authz.assign_role("u1", "analyst")

    assert await authz.check_permission("u1", "analysis", "read") is True
    assert await authz.check_permission("u1", "models", "manage") is False
    assert await authz.check_permission("unknown", "analysis", "read") is False
