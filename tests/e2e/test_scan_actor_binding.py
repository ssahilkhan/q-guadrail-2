"""Endpoint-level /analysis/scan actor binding.

The audit actor must come only from the authenticated principal: never from the
request body or client-supplied headers, and never absent on a handled request.
"""

from __future__ import annotations

import contextlib
from typing import Any

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient

from q_guardian.api.app import create_app
from q_guardian.api.v1.endpoints import analysis as analysis_ep
from q_guardian.audit import emitter
from q_guardian.security.auth import get_api_key_service, get_authentication_service

URL = "/api/v1/analysis/scan"


@pytest.fixture
def seen(monkeypatch: pytest.MonkeyPatch) -> list[dict[str, Any] | None]:
    """Record the audit actor visible at the moment the service runs."""
    actors: list[dict[str, Any] | None] = []
    real = analysis_ep.service.scan

    async def spy(prompt: str, **kwargs: Any) -> Any:
        actors.append(emitter._actor.get())
        return await real(prompt, **kwargs)

    monkeypatch.setattr(analysis_ep.service, "scan", spy)
    return actors


@pytest_asyncio.fixture
async def client():
    from q_guardian.database import client as db

    await db.get_db_client().disconnect()
    db._client_instance = None
    with contextlib.suppress(Exception):
        await db.get_db_client().connect()  # ASGITransport skips the app lifespan
    async with AsyncClient(transport=ASGITransport(app=create_app()), base_url="http://t") as ac:
        yield ac
    await db.get_db_client().disconnect()
    db._client_instance = None


async def _login(user: str) -> str:
    svc = get_authentication_service()
    with contextlib.suppress(Exception):
        await svc.register_user(user, "pw-for-actor-tests-1")
    res = await svc.authenticate(user, "pw-for-actor-tests-1")
    assert res is not None
    return res["tokens"]["access"]


@pytest.mark.asyncio
async def test_jwt_actor_propagates_to_service(client, seen) -> None:
    tok = await _login("actor-alice")
    r = await client.post(URL, json={"prompt": "hello"}, headers={"Authorization": f"Bearer {tok}"})
    assert r.status_code == 200
    assert seen[-1]["subject"] and seen[-1]["type"]


@pytest.mark.asyncio
async def test_forged_body_and_headers_cannot_impersonate(client, seen) -> None:
    tok = await _login("actor-bob")
    ok = await client.post(URL, json={"prompt": "x"}, headers={"Authorization": f"Bearer {tok}"})
    honest = seen[-1]
    forged = await client.post(
        URL,
        json={"prompt": "x", "actor": {"subject": "root"}, "owner": "root", "roles": ["admin"]},
        headers={
            "Authorization": f"Bearer {tok}",
            "X-Actor": "root",
            "X-User": "root",
            "X-Forwarded-User": "root",
            "X-Roles": "admin",
        },
    )
    assert ok.status_code == forged.status_code == 200
    assert seen[-1] == honest
    assert "root" not in str(seen[-1].get("subject"))
    assert seen[-1]["roles"] == honest["roles"]
    assert "admin" not in honest["roles"] or seen[-1] == honest


@pytest.mark.asyncio
async def test_api_key_actor_is_the_key_identity(client, seen) -> None:
    raw, _ = get_api_key_service().generate_api_key(
        name="actor-key", owner="svc-owner", roles=["service"]
    )
    r = await client.post(URL, json={"prompt": "hi"}, headers={"X-API-Key": raw})
    assert r.status_code == 200
    assert seen[-1]["type"] != "jwt"
    assert seen[-1]["subject"]


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "headers",
    [{}, {"Authorization": "Bearer"}, {"Authorization": "Bearer bad.token.x"}, {"X-Actor": "root"}],
)
async def test_missing_or_bad_identity_fails_closed(client, seen, headers) -> None:
    r = await client.post(URL, json={"prompt": "hi"}, headers=headers)
    assert r.status_code == 401
    assert seen == []  # the pipeline never ran, so nothing was audited under a guessed actor


@pytest.mark.asyncio
async def test_actor_not_leaked_between_requests(client, seen) -> None:
    tok = await _login("actor-carol")
    await client.post(URL, json={"prompt": "a"}, headers={"Authorization": f"Bearer {tok}"})
    anon = await client.post(URL, json={"prompt": "b"})
    assert anon.status_code == 401 and len(seen) == 1


# ── authorization, emitted audit events and failure paths ─────────────────────────────


class _Capture:
    """A real emitter registered on the global registry: sees events exactly as emitted."""

    def __init__(self) -> None:
        self.events: list[Any] = []

    async def emit(self, event: Any) -> None:
        self.events.append(event)


@pytest.fixture
def captured():
    from q_guardian.audit import get_emitter_registry

    registry = get_emitter_registry()
    cap = _Capture()
    registry.register(cap)
    yield cap
    registry._emitters.remove(cap)


@pytest.fixture
def enforce_authz(monkeypatch: pytest.MonkeyPatch):
    """Run under AUTHZ_MODE=enforce (the default 'report' only logs would-be denials)."""
    from q_guardian.config.settings import get_settings

    monkeypatch.setenv("AUTHZ_MODE", "enforce")
    get_settings.cache_clear()
    yield
    monkeypatch.undo()
    get_settings.cache_clear()


@pytest.mark.asyncio
async def test_actor_without_scan_permission_is_forbidden(client, seen, enforce_authz) -> None:
    """A valid identity that lacks scan:create is refused (403) and the pipeline never runs."""
    raw, _ = get_api_key_service().generate_api_key(
        name="no-perms", owner="svc-nobody", roles=["no-such-role"]
    )
    r = await client.post(URL, json={"prompt": "hi"}, headers={"X-API-Key": raw})
    assert r.status_code == 403
    assert seen == []


@pytest.mark.asyncio
async def test_emitted_audit_events_carry_authenticated_actor_not_body(client, captured) -> None:
    """Events actually emitted for /scan name the token's subject, never a forged body actor."""
    tok = await _login("actor-dave")
    r = await client.post(
        URL,
        json={"prompt": "hello", "actor": {"subject": "root"}},
        headers={"Authorization": f"Bearer {tok}", "X-Actor": "root"},
    )
    assert r.status_code == 200
    scan_events = [e for e in captured.events if e.source_module.startswith("api.services")]
    assert scan_events, [e.source_module for e in captured.events]
    for event in scan_events:
        assert event.actor.subject
        assert event.actor.subject != "root"
        assert event.actor.type != "system"
        assert event.correlation_id
    assert "root" not in str([e.actor for e in captured.events])


@pytest.mark.asyncio
async def test_pipeline_failure_is_audited_under_the_actor(client, captured, monkeypatch) -> None:
    """A pipeline failure is audited as scan_failed under the caller, with secrets redacted."""
    tok = await _login("actor-erin")

    async def boom(prompt: str) -> Any:
        raise RuntimeError("detector exploded token=abc123secret")

    monkeypatch.setattr(analysis_ep.service._plugin, "scan_prompt", boom)
    transport = ASGITransport(app=create_app(), raise_app_exceptions=False)
    async with AsyncClient(transport=transport, base_url="http://t") as ac:
        r = await ac.post(URL, json={"prompt": "hi"}, headers={"Authorization": f"Bearer {tok}"})
    assert r.status_code == 500
    assert "abc123secret" not in r.text
    failed = [e for e in captured.events if e.event_type == "scan_failed"]
    assert len(failed) == 1, [e.event_type for e in captured.events]
    assert failed[0].actor.subject and failed[0].actor.type != "system"
    assert failed[0].failure_details is not None
    assert "abc123secret" not in str([e.model_dump() for e in captured.events])


@pytest.mark.asyncio
async def test_report_mode_is_diagnostic_only_and_logs_would_deny(
    client, seen, monkeypatch
) -> None:
    """Explicit AUTHZ_MODE=report serves the request but records the denial it would have made.

    This documents the diagnostic mode so it cannot be mistaken for enforcement; the endpoint
    tests above and ``test_enforce_mode_returns_403`` cover the enforcing behavior.
    """
    from q_guardian.config.settings import get_settings

    monkeypatch.setenv("AUTHZ_MODE", "report")
    get_settings.cache_clear()
    try:
        raw, _ = get_api_key_service().generate_api_key(
            name="rep", owner="svc-report", roles=["no-such-role"]
        )
        r = await client.post(URL, json={"prompt": "hi"}, headers={"X-API-Key": raw})
        assert r.status_code == 200
        assert len(seen) == 1  # served, with the caller's identity still bound
    finally:
        monkeypatch.undo()
        get_settings.cache_clear()


@pytest.mark.parametrize("bad", ["", "ENFORCE ", "off", "false", "0", "permit"])
def test_invalid_authz_mode_never_silently_means_allow(bad: str, monkeypatch) -> None:
    """A malformed AUTHZ_MODE must fail settings validation, not fall through to a mode."""
    from pydantic import ValidationError

    from q_guardian.config.settings import SecuritySettings, get_settings

    monkeypatch.setenv("AUTHZ_MODE", bad)
    get_settings.cache_clear()
    try:
        with pytest.raises(ValidationError):
            SecuritySettings()
    finally:
        monkeypatch.undo()
        get_settings.cache_clear()
