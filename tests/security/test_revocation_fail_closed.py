"""An unverifiable token revocation state must never authorize a request.

No MongoDB is needed: each test injects a blocklist repository that is
healthy, unreachable or hung, and drives the real application over HTTP.
"""

from __future__ import annotations

import asyncio
from datetime import UTC, datetime, timedelta
from typing import TYPE_CHECKING, Any

import jwt
import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from pymongo.errors import ServerSelectionTimeoutError

import q_guardian.security.auth as auth_module
from q_guardian.config.settings import get_settings
from q_guardian.security.token_blocklist import (
    InMemoryTokenBlocklistRepository,
    MongoTokenBlocklistRepository,
    TokenBlocklistService,
)

if TYPE_CHECKING:
    from collections.abc import AsyncGenerator

PROTECTED = "/api/v1/system/version"
UNAVAILABLE = "revocation_check_unavailable"
#: Hard ceiling per request, so an unbounded revocation query fails the test
#: instead of hanging the suite.
REQUEST_DEADLINE = 5.0


class SwitchableRepository(InMemoryTokenBlocklistRepository):
    """In-memory blocklist whose reads and writes can be made to fail."""

    def __init__(self) -> None:
        super().__init__()
        self.read_error: Exception | None = None
        self.write_errors: list[Exception | None] = []
        self.hang_reads = False
        self.hang_writes = False
        self.reads = 0

    async def add(self, jti: str, kind: str, expires_at: datetime) -> None:
        if self.hang_writes:
            await asyncio.sleep(60)
        error = self.write_errors.pop(0) if self.write_errors else None
        if error is not None:
            raise error
        await super().add(jti, kind, expires_at)

    async def is_blocked(self, jti: str) -> bool:
        self.reads += 1
        if self.hang_reads:
            await asyncio.sleep(60)
        if self.read_error is not None:
            raise self.read_error
        return await super().is_blocked(jti)


class _UnreachableCollection:
    """Motor-collection stand-in that fails the way pymongo does in an outage."""

    async def find_one(self, *_args: Any, **_kwargs: Any) -> None:
        raise ServerSelectionTimeoutError("no primary available")


@pytest.fixture(autouse=True)
def _isolated_auth(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.delenv("AUTH_USERS", raising=False)
    monkeypatch.setenv("MONGODB_TIMEOUT_MS", "200")
    monkeypatch.setenv("RATE_LIMIT_ENABLED", "false")
    get_settings.cache_clear()
    auth_module.reset_auth_singletons()
    yield
    auth_module.reset_auth_singletons()
    get_settings.cache_clear()


@pytest.fixture
def repository() -> SwitchableRepository:
    return SwitchableRepository()


def _install(monkeypatch: pytest.MonkeyPatch, service: TokenBlocklistService) -> None:
    monkeypatch.setattr(auth_module, "_token_blocklist_instance", service)


@pytest_asyncio.fixture
async def client(
    monkeypatch: pytest.MonkeyPatch, repository: SwitchableRepository
) -> AsyncGenerator[AsyncClient, None]:
    from q_guardian.api.app import create_app

    # Built lazily by the app, after this, so every consumer shares it.
    _install(monkeypatch, TokenBlocklistService(repository=repository))
    transport = ASGITransport(app=create_app())
    async with AsyncClient(transport=transport, base_url="http://test") as http:
        yield http


async def _tokens() -> tuple[str, str]:
    service = auth_module.get_jwt_service()
    claims = {"sub": "alice", "roles": ["analyst"]}
    access = await service.create_access_token(claims)
    refresh = await service.create_refresh_token(claims)
    return access, refresh


def _bearer(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


async def _get(client: AsyncClient, token: str):
    return await asyncio.wait_for(client.get(PROTECTED, headers=_bearer(token)), REQUEST_DEADLINE)


async def _refresh(client: AsyncClient, token: str):
    return await asyncio.wait_for(
        client.post("/api/v1/auth/refresh", json={"refresh_token": token}), REQUEST_DEADLINE
    )


async def _logout(client: AsyncClient, access: str, refresh: str):
    return await asyncio.wait_for(
        client.post(
            "/api/v1/auth/logout", json={"refresh_token": refresh}, headers=_bearer(access)
        ),
        REQUEST_DEADLINE,
    )


def _forge(claims: dict[str, Any], lifetime: timedelta = timedelta(minutes=5)) -> str:
    """Sign a token with the application key but arbitrary claims."""
    service = auth_module.get_jwt_service()
    payload = {
        "sub": "alice",
        "roles": ["analyst"],
        "type": "access",
        "exp": int((datetime.now(UTC) + lifetime).timestamp()),
        **claims,
    }
    return jwt.encode(payload, service._secret_key, algorithm=service._algorithm)


# --- valid / revoked / expired ------------------------------------------------


@pytest.mark.asyncio
async def test_valid_token_is_accepted_when_revocation_is_verifiable(client) -> None:
    access, _ = await _tokens()

    assert (await _get(client, access)).status_code == 200


@pytest.mark.asyncio
async def test_revoked_tokens_are_rejected(client) -> None:
    access, refresh = await _tokens()

    assert (await _logout(client, access, refresh)).status_code == 200
    rejected = await _get(client, access)
    refused = await _refresh(client, refresh)

    assert rejected.status_code == 401
    assert "token_revoked" in rejected.text
    assert refused.status_code == 401
    assert "invalid_refresh_token" in refused.text


@pytest.mark.asyncio
async def test_expired_token_is_401_without_a_revocation_lookup(client, repository) -> None:
    repository.read_error = ConnectionError("store down")
    expired = _forge({"jti": "expired-jti"}, lifetime=timedelta(seconds=-30))

    response = await _get(client, expired)

    assert response.status_code == 401
    assert "token_expired" in response.text
    assert repository.reads == 0


# --- unverifiable -------------------------------------------------------------


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "error",
    [
        ServerSelectionTimeoutError("no primary available"),
        RuntimeError("MongoDB client is not connected. Call connect() first."),
        TimeoutError("query timed out"),
        ValueError("unexpected driver failure"),
    ],
    ids=["pymongo", "not-connected", "timeout", "unexpected"],
)
async def test_access_token_is_refused_when_revocation_is_unverifiable(
    client, repository, error: Exception
) -> None:
    access, _ = await _tokens()
    repository.read_error = error

    response = await _get(client, access)

    assert response.status_code == 503, response.text
    assert UNAVAILABLE in response.text
    assert str(error) not in response.text


@pytest.mark.asyncio
async def test_hung_revocation_query_is_bounded_and_refused(client, repository) -> None:
    access, _ = await _tokens()
    repository.hang_reads = True

    response = await _get(client, access)

    assert response.status_code == 503
    assert UNAVAILABLE in response.text


@pytest.mark.asyncio
@pytest.mark.parametrize("backend", ["never-connected", "server-unreachable"])
async def test_production_mongo_repository_fails_closed(
    client, monkeypatch: pytest.MonkeyPatch, backend: str
) -> None:
    collection = _UnreachableCollection() if backend == "server-unreachable" else None
    repo = MongoTokenBlocklistRepository(collection=collection)
    _install(monkeypatch, TokenBlocklistService(repository=repo))
    access, _ = await _tokens()

    response = await _get(client, access)

    assert response.status_code == 503, response.text
    assert UNAVAILABLE in response.text


@pytest.mark.asyncio
async def test_revoked_token_stays_refused_through_an_outage_and_recovery(
    client, repository
) -> None:
    access, refresh = await _tokens()
    assert (await _logout(client, access, refresh)).status_code == 200

    repository.read_error = ConnectionError("store down")
    during = await _get(client, access)
    repository.read_error = None
    after = await _get(client, access)

    assert during.status_code == 503
    assert after.status_code == 401


@pytest.mark.asyncio
@pytest.mark.parametrize("revoked_first", [False, True], ids=["valid", "revoked"])
async def test_refresh_mints_nothing_when_revocation_is_unverifiable(
    client, repository, revoked_first: bool
) -> None:
    access, refresh = await _tokens()
    if revoked_first:
        assert (await _logout(client, access, refresh)).status_code == 200
    repository.read_error = ConnectionError("store down")

    response = await _refresh(client, refresh)

    assert response.status_code == 503, response.text
    assert UNAVAILABLE in response.text
    assert '"access"' not in response.text


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "claims",
    [{}, {"jti": ""}, {"jti": None}, {"jti": "   "}, {"jti": 123}, {"jti": ["a"]}],
    ids=["no", "empty", "null", "blank", "number", "list"],
)
@pytest.mark.parametrize("token_type", ["access", "refresh"])
async def test_token_without_an_identifier_cannot_skip_revocation(
    client, claims: dict[str, Any], token_type: str
) -> None:
    token = _forge({**claims, "type": token_type})

    response = await (_get if token_type == "access" else _refresh)(client, token)

    assert response.status_code == 401, response.text


# --- logout must not claim success it cannot back -----------------------------


@pytest.mark.asyncio
async def test_logout_reports_failure_when_revocation_is_not_persisted(client, repository) -> None:
    access, refresh = await _tokens()
    repository.write_errors = [ConnectionError("store down")] * 2

    response = await _logout(client, access, refresh)

    assert response.status_code == 503, response.text
    assert "Logged out successfully" not in response.text


@pytest.mark.asyncio
async def test_hung_revocation_write_is_bounded_and_reported(client, repository) -> None:
    access, refresh = await _tokens()
    repository.hang_writes = True

    assert (await _logout(client, access, refresh)).status_code == 503


@pytest.mark.asyncio
async def test_partially_failed_logout_can_be_retried_to_completion(client, repository) -> None:
    access, refresh = await _tokens()
    repository.write_errors = [None, ConnectionError("store down")]

    first = await _logout(client, access, refresh)
    retry = await _logout(client, access, refresh)

    assert first.status_code == 503, first.text
    assert retry.status_code == 200, retry.text
    assert (await _get(client, access)).status_code == 401
    assert (await _refresh(client, refresh)).status_code == 401


# --- paths without a database dependency --------------------------------------


@pytest.mark.asyncio
async def test_api_key_checks_do_not_depend_on_the_blocklist(
    client, repository, in_memory_api_key_service
) -> None:
    repository.read_error = ConnectionError("store down")
    raw_key, _ = auth_module.get_api_key_service().generate_api_key(roles=["analyst"])

    good = await client.get(PROTECTED, headers={"X-API-Key": raw_key})
    bad = await client.get(PROTECTED, headers={"X-API-Key": "qg_" + "0" * 64})

    assert good.status_code == 200
    assert bad.status_code == 401
    assert repository.reads == 0
