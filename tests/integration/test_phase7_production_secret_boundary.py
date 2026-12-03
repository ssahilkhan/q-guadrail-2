"""Phase 7 P0, end to end: the exact production configuration path of the original reproduction.

Reproduction (P7-D2): ENVIRONMENT=production, APP_DEBUG=false, ALLOWED_HOSTS/CORS set,
SECRETS_PROVIDER=env and SECRET_KEY / QGUARDIAN_METRICS_TOKEN copied from
``.env.production.example``. Before the fix the server started, a JWT forged with the example key
was accepted as admin (``POST /api/v1/api-keys`` -> 201) and ``/metrics`` answered the example
token.

These tests run the real FastAPI lifespan and the real HTTP stack against the local MongoDB test
database (``q_guardian_test``), as the production path needs a reachable store.
"""

from __future__ import annotations

import re
import secrets
import time
import uuid
from pathlib import Path

import jwt
import pytest
from httpx import ASGITransport, AsyncClient
from pydantic import ValidationError

from q_guardian.config.settings import get_settings
from q_guardian.exceptions.base import SecurityError
from q_guardian.secret_management import wiring
from q_guardian.security import auth

REPO_ROOT = Path(__file__).resolve().parents[2]
MONGO_URL = "mongodb://localhost:27017"
HOST = "app.example.com"


def _example(variable: str) -> str:
    text = (REPO_ROOT / ".env.production.example").read_text(encoding="utf-8")
    match = re.search(rf"^{variable}=(.+)$", text, re.MULTILINE)
    assert match
    return match.group(1).strip()


EXAMPLE_SECRET = _example("SECRET_KEY")
EXAMPLE_METRICS = _example("QGUARDIAN_METRICS_TOKEN")
REAL_SECRET = "Pk9-" + secrets.token_urlsafe(40)
REAL_METRICS = "Mt3-" + secrets.token_urlsafe(40)


def _mongo_available() -> bool:
    try:
        import pymongo

        pymongo.MongoClient(MONGO_URL, serverSelectionTimeoutMS=1500).admin.command("ping")
    except Exception:
        return False
    return True


requires_mongo = pytest.mark.skipif(not _mongo_available(), reason="MongoDB not reachable")


@pytest.fixture
def production(monkeypatch: pytest.MonkeyPatch, tmp_path: Path):
    monkeypatch.chdir(tmp_path)
    env = {
        "ENVIRONMENT": "production",
        "APP_ENVIRONMENT": "production",
        "DEBUG": "false",
        "APP_DEBUG": "false",
        "ALLOWED_HOSTS": f'["{HOST}"]',
        "CORS_ORIGINS": f'["https://{HOST}"]',
        "SECRETS_PROVIDER": "env",
        "MONGODB_URL": MONGO_URL,
        "MONGODB_DATABASE": "q_guardian_test",
        "SECRET_KEY": REAL_SECRET,
        "QGUARDIAN_METRICS_TOKEN": REAL_METRICS,
    }
    for name, value in env.items():
        monkeypatch.setenv(name, value)
    for name in ("AUTH_USERS", "API_KEYS"):
        monkeypatch.delenv(name, raising=False)
    get_settings.cache_clear()
    wiring.set_secret_manager(None)
    auth.reset_auth_singletons()
    yield monkeypatch
    wiring.set_secret_manager(None)
    auth.reset_auth_singletons()
    get_settings.cache_clear()


async def _lifespan(monkeypatch: pytest.MonkeyPatch):
    from q_guardian.api import app as app_module

    monkeypatch.setattr(app_module, "setup_logging", lambda **_: None)
    application = app_module.create_app()
    return application, app_module.lifespan(application)


def _token(key: str, roles: list[str]) -> str:
    now = int(time.time())
    claims = {
        "sub": "p7-" + roles[0],
        "roles": roles,
        "type": "access",
        "iat": now,
        "exp": now + 600,
        "jti": uuid.uuid4().hex,
    }
    return jwt.encode(claims, key, algorithm="HS256")


def test_original_reproduction_config_is_refused(production: pytest.MonkeyPatch) -> None:
    """The exact values copied from .env.production.example cannot build the app."""
    from q_guardian.api import app as app_module

    production.setenv("SECRET_KEY", EXAMPLE_SECRET)
    production.setenv("QGUARDIAN_METRICS_TOKEN", EXAMPLE_METRICS)
    get_settings.cache_clear()
    with pytest.raises(ValidationError, match="SECRET_KEY") as caught:
        app_module.create_app()
    assert EXAMPLE_SECRET not in str(caught.value)


async def test_startup_refuses_example_secret_served_by_the_provider(
    production: pytest.MonkeyPatch,
) -> None:
    """Settings validated a real key, but the secret provider hands back the example key."""
    _, lifespan = await _lifespan(production)
    production.setenv("SECRET_KEY", EXAMPLE_SECRET)
    with pytest.raises(SecurityError):
        async with lifespan:
            pass


async def test_startup_refuses_example_metrics_token(production: pytest.MonkeyPatch) -> None:
    production.setenv("QGUARDIAN_METRICS_TOKEN", EXAMPLE_METRICS)
    get_settings.cache_clear()
    _, lifespan = await _lifespan(production)
    with pytest.raises(SecurityError, match="QGUARDIAN_METRICS_TOKEN"):
        async with lifespan:
            pass


@requires_mongo
async def test_forged_tokens_rejected_and_real_tokens_work(production: pytest.MonkeyPatch) -> None:
    application, lifespan = await _lifespan(production)
    async with lifespan:
        transport = ASGITransport(app=application)
        async with AsyncClient(transport=transport, base_url=f"https://{HOST}") as client:
            forged = {"Authorization": "Bearer " + _token(EXAMPLE_SECRET, ["admin"])}
            assert (await client.get("/api/v1/api-keys", headers=forged)).status_code == 401
            created = await client.post(
                "/api/v1/api-keys", headers=forged, json={"name": "forged", "roles": ["admin"]}
            )
            assert created.status_code == 401

            admin = {"Authorization": "Bearer " + _token(REAL_SECRET, ["admin"])}
            assert (await client.get("/api/v1/api-keys", headers=admin)).status_code == 200
            made = await client.post(
                "/api/v1/api-keys",
                headers=admin,
                json={"name": "p7-boundary", "roles": ["analyst"]},
            )
            assert made.status_code == 201, made.text
            key_id = made.json()["data"]["key_id"]
            revoked = await client.post(f"/api/v1/api-keys/{key_id}/revoke", headers=admin)
            assert revoked.status_code == 200

            viewer = {"Authorization": "Bearer " + _token(REAL_SECRET, ["viewer"])}
            denied = await client.post(
                "/api/v1/api-keys", headers=viewer, json={"name": "x", "roles": ["analyst"]}
            )
            assert denied.status_code == 403

            assert (await client.get("/metrics")).status_code == 401
            bad = {"Authorization": f"Bearer {EXAMPLE_METRICS}"}
            assert (await client.get("/metrics", headers=bad)).status_code == 401
            good = {"Authorization": f"Bearer {REAL_METRICS}"}
            assert (await client.get("/metrics", headers=good)).status_code == 200

            # A token swapped to the example value after startup disables the endpoint.
            production.setenv("QGUARDIAN_METRICS_TOKEN", EXAMPLE_METRICS)
            assert (await client.get("/metrics", headers=bad)).status_code == 403
