"""A direct client must not escape rate limits by forging ``X-Forwarded-For``."""

from __future__ import annotations

from typing import TYPE_CHECKING

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient

if TYPE_CHECKING:
    from collections.abc import AsyncGenerator

LIMIT = 3
LOGIN_LIMIT = 5


@pytest_asyncio.fixture
async def limited_app(monkeypatch: pytest.MonkeyPatch) -> AsyncGenerator[object, None]:
    from q_guardian.api.app import create_app
    from q_guardian.config.settings import get_settings

    monkeypatch.setenv("RATE_LIMIT_ENABLED", "true")
    monkeypatch.setenv("RATE_LIMIT_REQUESTS", str(LIMIT))
    monkeypatch.setenv("RATE_LIMIT_WINDOW_SECONDS", "60")
    get_settings.cache_clear()
    try:
        yield create_app()
    finally:
        get_settings.cache_clear()


def _direct_client(app: object, peer_ip: str) -> AsyncClient:
    transport = ASGITransport(app=app, client=(peer_ip, 40000))
    return AsyncClient(transport=transport, base_url="http://test")


@pytest.mark.asyncio
async def test_rotating_forwarded_for_does_not_reset_api_limit(limited_app) -> None:
    async with _direct_client(limited_app, "203.0.113.50") as client:
        statuses = [
            (
                await client.get("/api/v1/health", headers={"X-Forwarded-For": f"198.51.100.{i}"})
            ).status_code
            for i in range(LIMIT + 2)
        ]

    assert statuses[LIMIT:] == [429, 429], statuses


@pytest.mark.asyncio
async def test_rotating_forwarded_for_does_not_reset_login_limit(limited_app, monkeypatch) -> None:
    from q_guardian.config.settings import get_settings

    # Keep the global middleware out of the way: only the login limiter is under test.
    monkeypatch.setenv("RATE_LIMIT_ENABLED", "false")
    get_settings.cache_clear()

    async with _direct_client(limited_app, "203.0.113.51") as client:
        statuses = [
            (
                await client.post(
                    "/api/v1/auth/login",
                    json={"username": "bypass-probe", "password": "wrong-password"},
                    headers={"X-Forwarded-For": f"198.51.100.{i}"},
                )
            ).status_code
            for i in range(LOGIN_LIMIT + 2)
        ]

    assert statuses[LOGIN_LIMIT:] == [429, 429], statuses
