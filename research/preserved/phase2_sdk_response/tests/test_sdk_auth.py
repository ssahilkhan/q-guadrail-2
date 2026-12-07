"""SDK authentication: credentials are verified on every Guardian call."""

from __future__ import annotations

import pytest
import structlog

from q_guardian.exceptions.base import AuthenticationError
from q_guardian.sdk.auth import SDKAuthenticator
from q_guardian.sdk.guardian import Guardian
from q_guardian.security import auth

pytestmark = pytest.mark.usefixtures("in_memory_api_key_service", "in_memory_token_blocklist")

_DATA = {"predicted_label": "x", "source_type": "rule", "confidence": 0.5, "risk_score": 0.5}


def _api_key(**kwargs: object) -> str:
    service = auth.get_api_key_service()
    raw, _ = service.generate_api_key(owner="sdk-user", roles=["analyst"], **kwargs)
    return raw


async def _bearer() -> str:
    claims = {"sub": "sdk-user", "roles": ["analyst"]}
    return await auth.get_jwt_service().create_access_token(claims)


async def test_valid_api_key_authenticates_and_exposes_identity() -> None:
    guardian = Guardian(authenticator=SDKAuthenticator("api_key", _api_key()))
    await guardian.calculate_risk(_DATA)
    assert guardian.identity is not None
    assert (guardian.identity.subject, guardian.identity.roles) == ("sdk-user", ("analyst",))


async def test_valid_bearer_token_authenticates() -> None:
    guardian = Guardian(authenticator=SDKAuthenticator("bearer", await _bearer()))
    await guardian.monitor({})
    assert guardian.identity is not None
    assert guardian.identity.auth_type == "jwt"


@pytest.mark.parametrize("kind", ["api_key", "bearer"])
async def test_bad_credential_is_rejected_on_every_operation(kind: str) -> None:
    guardian = Guardian(authenticator=SDKAuthenticator(kind, "not-a-real-credential"))  # type: ignore[arg-type]
    for call in (
        guardian.scan_prompt("hi"),
        guardian.monitor({}),
        guardian.calculate_risk(_DATA),
        guardian.enforce_policy({}),
        guardian.create_session(),
    ):
        with pytest.raises(AuthenticationError):
            await call
    assert guardian.identity is None


async def test_api_key_revoked_after_construction_is_rejected() -> None:
    raw, record = auth.get_api_key_service().generate_api_key(owner="sdk-user", roles=["analyst"])
    guardian = Guardian(authenticator=SDKAuthenticator("api_key", raw))
    await guardian.monitor({})
    auth.get_api_key_service().revoke_api_key(record.key_id)
    with pytest.raises(AuthenticationError):
        await guardian.monitor({})
    assert guardian.identity is None  # stale identity is cleared, not kept


async def test_bearer_revoked_after_construction_is_rejected() -> None:
    token = await _bearer()
    guardian = Guardian(authenticator=SDKAuthenticator("bearer", token))
    await guardian.monitor({})
    await auth.get_authentication_service().revoke_tokens(token)
    with pytest.raises(AuthenticationError):
        await guardian.monitor({})


async def test_expired_api_key_is_rejected() -> None:
    raw = _api_key(ttl_days=-1)
    with pytest.raises(AuthenticationError):
        await Guardian(authenticator=SDKAuthenticator("api_key", raw)).monitor({})


async def test_revocation_store_failure_fails_closed(monkeypatch: pytest.MonkeyPatch) -> None:
    async def boom(*_: object) -> bool:
        msg = "store down"
        raise RuntimeError(msg)

    monkeypatch.setattr(auth.get_token_blocklist(), "is_token_blocked", boom)
    guardian = Guardian(authenticator=SDKAuthenticator("bearer", await _bearer()))
    with pytest.raises(AuthenticationError) as caught:
        await guardian.monitor({})
    assert caught.value.details["reason"] == "verification_unavailable"


async def test_audit_events_never_contain_the_credential() -> None:
    raw = _api_key()
    with structlog.testing.capture_logs() as logs:
        await Guardian(authenticator=SDKAuthenticator("api_key", raw)).monitor({})
        with pytest.raises(AuthenticationError):
            await Guardian(authenticator=SDKAuthenticator("api_key", raw + "x")).monitor({})
    events = [e for e in logs if e["event"] == "sdk_auth"]
    assert [e["outcome"] for e in events] == ["allowed", "denied"]
    assert events[0]["operation"] == "monitor" and events[0]["subject"] == "sdk-user"
    assert raw not in repr(logs)
    assert raw not in repr(SDKAuthenticator("api_key", raw))


async def test_no_authenticator_keeps_existing_behaviour() -> None:
    guardian = Guardian()
    assert await guardian.monitor({}) == {}
    assert guardian.identity is None
