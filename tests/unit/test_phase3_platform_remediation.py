"""Regression tests for Phase 3 platform findings F-14, F-22, F-26, F-27, F-28."""

from __future__ import annotations

import re
from pathlib import Path

import pytest
import yaml
from httpx import ASGITransport, AsyncClient

from q_guardian.api.app import create_app
from q_guardian.api.v1.endpoints import health

ROOT = Path(__file__).resolve().parents[2]


def _client() -> AsyncClient:
    return AsyncClient(transport=ASGITransport(app=create_app()), base_url="http://test")


class TestReadiness:
    """F-14/F-23: one readiness route whose status code reflects readiness."""

    def test_single_ready_route(self) -> None:
        # OpenAPI keys are unique per path, so also confirm the GET is declared once.
        paths = [p for p in create_app().openapi()["paths"] if p.endswith("/ready")]
        assert paths == ["/api/v1/health/ready"]

    @pytest.mark.asyncio
    @pytest.mark.parametrize(
        ("status", "code", "ready"), [("healthy", 200, True), ("unhealthy", 503, False)]
    )
    async def test_status_code_follows_database(
        self, monkeypatch: pytest.MonkeyPatch, status: str, code: int, ready: bool
    ) -> None:
        async def fake() -> dict[str, str]:
            return {"status": status}

        monkeypatch.setattr(health, "check_database_health", fake)
        async with _client() as ac:
            resp = await ac.get("/api/v1/health/ready")
        assert resp.status_code == code
        assert resp.json()["ready"] is ready


class TestRegistrationRateLimit:
    """F-22: registration is limited per IP, regardless of the username used."""

    @pytest.mark.asyncio
    async def test_rotating_usernames_does_not_bypass(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        from q_guardian.api.v1.endpoints import auth as auth_ep
        from q_guardian.database.repositories.user_repository import InMemoryUserRepository
        from q_guardian.security import auth

        monkeypatch.setattr(auth, "_rate_limit_service_instance", auth.RateLimitService())
        monkeypatch.setattr(
            auth,
            "_authentication_service_instance",
            auth.AuthenticationService(user_repository=InMemoryUserRepository()),
        )
        statuses = []
        async with _client() as ac:
            for i in range(auth_ep._REGISTER_RATE_LIMIT + 2):
                resp = await ac.post(
                    "/api/v1/auth/register",
                    json={"username": f"user{i:03d}", "password": "Str0ng-Passw0rd!x"},
                )
                statuses.append(resp.status_code)
        assert 429 in statuses
        assert statuses[: auth_ep._REGISTER_RATE_LIMIT] == [201] * auth_ep._REGISTER_RATE_LIMIT
        assert statuses[-1] == 429


class TestPlatformConfig:
    def _compose(self) -> dict:
        return yaml.safe_load((ROOT / "docker-compose.yml").read_text(encoding="utf-8"))

    def test_debug_disabled_in_compose(self) -> None:
        """F-26: the API container never runs with DEBUG enabled."""
        flat: list[str] = []
        for svc in self._compose()["services"].values():
            env = svc.get("environment", [])
            flat += env if isinstance(env, list) else [f"{k}={v}" for k, v in env.items()]
        assert "DEBUG=false" in flat
        assert not any(re.fullmatch(r"DEBUG=(true|1)", e, re.I) for e in flat)

    def test_mongo_not_exposed_beyond_loopback(self) -> None:
        """F-27: MongoDB is published to localhost only."""
        for name, svc in self._compose()["services"].items():
            if "mongo" in str(svc.get("image", "")):
                for port in svc.get("ports", []):
                    assert str(port).startswith("127.0.0.1:"), f"{name} exposes {port}"

    def test_ci_mongo_env_matches_settings(self) -> None:
        """F-28: CI sets the variable names the settings actually read, once."""
        ci = yaml.safe_load((ROOT / ".github/workflows/ci.yml").read_text(encoding="utf-8"))
        assert ci["env"]["MONGODB_URL"].startswith("mongodb://localhost:27017")
        assert ci["env"]["MONGODB_DATABASE"] == "q_guardian_test"
        text = (ROOT / ".github/workflows/ci.yml").read_text(encoding="utf-8")
        assert "MONGO_URL" not in text.replace("MONGODB_URL", "")
