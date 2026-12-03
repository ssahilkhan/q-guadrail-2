"""Auth hardening: reserved env usernames and constant-work unknown-user login."""

from __future__ import annotations

import json

import pytest

from q_guardian.database.repositories.user_repository import InMemoryUserRepository
from q_guardian.exceptions.base import ValidationError
from q_guardian.security import auth
from q_guardian.security.auth import (
    AuthenticationService,
    JWTService,
    hash_password,
    reset_auth_singletons,
)
from q_guardian.security.token_blocklist import (
    InMemoryTokenBlocklistRepository,
    TokenBlocklistService,
)


@pytest.fixture
def service(monkeypatch: pytest.MonkeyPatch) -> AuthenticationService:
    monkeypatch.setenv(
        "AUTH_USERS",
        json.dumps({"admin": {"password_hash": hash_password("x" * 12), "roles": ["admin"]}}),
    )
    monkeypatch.delenv("ENVIRONMENT", raising=False)
    reset_auth_singletons()
    yield AuthenticationService(
        jwt_service=JWTService(),
        user_repository=InMemoryUserRepository(),
        token_blocklist=TokenBlocklistService(InMemoryTokenBlocklistRepository()),
    )
    reset_auth_singletons()


@pytest.mark.asyncio
async def test_cannot_register_env_provisioned_username(service) -> None:
    with pytest.raises(ValidationError):
        await service.register_user("admin", "correct-horse-battery")


@pytest.mark.asyncio
async def test_unknown_user_login_still_runs_bcrypt(service, monkeypatch) -> None:
    calls: list[str] = []
    real = auth.verify_password
    monkeypatch.setattr(auth, "verify_password", lambda p, h: calls.append(h) or real(p, h))
    assert await service.authenticate("nobody-here", "whatever-password") is None
    assert calls, "unknown user must still burn a bcrypt verification"
