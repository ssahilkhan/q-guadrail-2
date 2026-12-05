"""API-key hardening: bootstrap secrets are never displayed, and key actions are audited.

Two properties, each tested through the HTTP API with the in-memory key store (no database):

* A key from the ``API_KEYS`` secret is shown only as a fixed mask. Before this change its
  "prefix" was the first eight characters of the secret, so a key of eight characters or fewer
  was disclosed in full to anyone holding ``apikey:manage``. In production, a plaintext bootstrap
  key that fails the production secret policy is refused rather than accepted.
* Create, revoke, rotate and every refused attempt write an audit event that names the acting
  principal and the key id, and never contains the key, its digest or its prefix.
"""

from __future__ import annotations

import json
from typing import TYPE_CHECKING, Any

import pytest

from q_guardian.api.v1.endpoints import api_keys as api_keys_endpoint
from q_guardian.audit import EventType
from q_guardian.audit.emitter import build_event
from q_guardian.config.settings import get_settings
from q_guardian.database.repositories.api_keys import build_test_api_key_repository
from q_guardian.security import auth

if TYPE_CHECKING:
    from httpx import AsyncClient

pytestmark = pytest.mark.usefixtures("in_memory_token_blocklist", "in_memory_api_key_service")

KEYS = "/api/v1/api-keys"
MASK = "qg_*****"
SHORT_KEY = "abc12345"  # eight characters: the whole key used to be the "prefix"
LONG_KEY = "Zk9fQ2xv-RandomLooking-Bootstrap-Key-0123456789"  # 47 characters, 10+ distinct


class _Secrets:
    """Stands in for the secret manager and serves one ``API_KEYS`` value."""

    def __init__(self, value: str) -> None:
        self._value = value

    def get_optional(self, name: str, *, consumer: str) -> Any:
        value = self._value

        class _Secret:
            class value:  # noqa: N801 - mimics SecretStr's access path
                @staticmethod
                def get_secret_value() -> str:
                    return value

        return _Secret() if name == "API_KEYS" else None


def _service_with_env_keys(value: str) -> auth.APIKeyService:
    return auth.APIKeyService(
        repository=build_test_api_key_repository(),
        load_env_keys=True,
        secrets=_Secrets(value),  # type: ignore[arg-type]
    )


@pytest.fixture
def audit_events(monkeypatch: pytest.MonkeyPatch) -> list[dict[str, Any]]:
    """Collect audit events as the real builder would emit them (redacted and hashed)."""
    events: list[dict[str, Any]] = []

    def capture(**kwargs: Any) -> None:
        events.append(build_event(**kwargs).model_dump())

    monkeypatch.setattr(api_keys_endpoint, "emit_audit_event_nowait", capture)
    return events


def _of_type(events: list[dict[str, Any]], event_type: str) -> list[dict[str, Any]]:
    return [event for event in events if event["event_type"] == event_type]


# ------------------------------------------------------- bootstrap keys are never displayed


@pytest.mark.parametrize("secret", [SHORT_KEY, "zq9wxy7", LONG_KEY])
async def test_a_bootstrap_key_is_never_shown_in_any_form(
    authorized_client: AsyncClient, monkeypatch: pytest.MonkeyPatch, secret: str
) -> None:
    monkeypatch.setattr(auth, "_api_key_service_instance", _service_with_env_keys(secret))

    listing = await authorized_client.get(KEYS)
    env_record = next(k for k in listing.json()["data"] if k["source"] == "environment")
    fetched = await authorized_client.get(f"{KEYS}/{env_record['key_id']}")

    assert env_record["key_prefix"] == MASK
    for body in (listing.text, fetched.text):
        assert secret not in body
        assert secret[:4] not in body  # not even the start of it, in any field
        assert auth.APIKeyService._hash_key(secret) not in body
        assert "key_hash" not in body


async def test_hashed_bootstrap_entries_keep_the_same_mask(
    authorized_client: AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    digest = auth.APIKeyService._hash_key(LONG_KEY)
    monkeypatch.setattr(
        auth, "_api_key_service_instance", _service_with_env_keys(f"sha256:{digest}")
    )

    env_record = next(
        k
        for k in (await authorized_client.get(KEYS)).json()["data"]
        if k["source"] == "environment"
    )

    assert env_record["key_prefix"] == MASK


def test_a_masked_bootstrap_key_still_authenticates() -> None:
    service = _service_with_env_keys(SHORT_KEY)

    assert service.validate_api_key(SHORT_KEY) is True
    assert service.validate_api_key("abc1234") is False


async def test_managed_keys_keep_their_random_prefix(authorized_client: AsyncClient) -> None:
    created = (
        await authorized_client.post(KEYS, json={"name": "m", "owner": "t", "roles": ["service"]})
    ).json()["data"]

    assert created["key_prefix"] == created["api_key"][:8]
    assert created["key_prefix"].startswith("qg_")
    assert created["key_prefix"] != MASK


# ---------------------------------------------------- production refuses weak bootstrap keys


def test_production_refuses_a_short_or_placeholder_bootstrap_key(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("APP_ENVIRONMENT", "production")
    strong = "q7Lm2Vx9Rt4Wb8Nc3Hd6Ks1Pf5Zj0Ya-Gu"  # 35 chars, many distinct characters
    service = _service_with_env_keys(f"{SHORT_KEY},replace-with-a-long-random-token,{strong}")

    assert service.validate_api_key(SHORT_KEY) is False
    assert service.validate_api_key("replace-with-a-long-random-token") is False
    assert service.validate_api_key(strong) is True
    # The refused entries are not listed either, so nothing half-configured is displayed.
    assert [k["key_id"] for k in service.list_api_keys()] == ["env-2"]


def test_development_still_accepts_a_short_bootstrap_key(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("APP_ENVIRONMENT", "development")
    monkeypatch.delenv("ENVIRONMENT", raising=False)

    assert _service_with_env_keys(SHORT_KEY).validate_api_key(SHORT_KEY) is True


def test_a_refused_bootstrap_key_is_logged_without_its_value(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("APP_ENVIRONMENT", "production")

    _service_with_env_keys(SHORT_KEY)

    output = capsys.readouterr()
    text = output.out + output.err
    assert "api_key_env_rejected" in text
    assert SHORT_KEY not in text


# ------------------------------------------------------------------------- audit records


async def test_create_revoke_and_rotate_are_audited_without_the_key(
    authorized_client: AsyncClient, audit_events: list[dict[str, Any]]
) -> None:
    created = (
        await authorized_client.post(
            KEYS,
            json={"name": "k", "owner": "ops", "roles": ["service"], "scopes": ["analysis:read"]},
        )
    ).json()["data"]
    rotated = (await authorized_client.post(f"{KEYS}/{created['key_id']}/rotate", json={})).json()[
        "data"
    ]
    revoked = await authorized_client.post(f"{KEYS}/{rotated['key_id']}/revoke")
    assert revoked.status_code == 200

    [create_event] = _of_type(audit_events, EventType.API_KEY_CREATED)
    assert create_event["resource"] == {
        "type": "api_key",
        "identifier": created["key_id"],
        "action": "create",
    }
    assert create_event["decision"]["outcome"] == "allowed"
    assert "owner=ops" in create_event["decision"]["reason"]
    assert "scopes=analysis:read" in create_event["decision"]["reason"]
    assert create_event["actor"]["subject"]  # the acting administrator is named
    assert create_event["actor"]["type"] == "jwt"

    [rotate_event] = _of_type(audit_events, EventType.API_KEY_ROTATED)
    assert rotate_event["resource"]["identifier"] == created["key_id"]
    assert rotated["key_id"] in rotate_event["decision"]["reason"]

    [revoke_event] = _of_type(audit_events, EventType.API_KEY_REVOKED)
    assert revoke_event["resource"]["identifier"] == rotated["key_id"]

    everything = json.dumps(audit_events)
    for secret in (created["api_key"], rotated["api_key"]):
        assert secret not in everything
        assert secret[:8] not in everything
        assert auth.APIKeyService._hash_key(secret) not in everything
    assert all(event["integrity"]["hash"].startswith("sha256:") for event in audit_events)


async def test_refused_actions_are_audited_as_denied(
    authorized_client: AsyncClient,
    monkeypatch: pytest.MonkeyPatch,
    audit_events: list[dict[str, Any]],
) -> None:
    monkeypatch.setattr(auth, "_api_key_service_instance", _service_with_env_keys(LONG_KEY))
    env_id = next(
        k["key_id"]
        for k in (await authorized_client.get(KEYS)).json()["data"]
        if k["source"] == "environment"
    )
    managed = (
        await authorized_client.post(KEYS, json={"name": "m", "owner": "t", "roles": ["service"]})
    ).json()["data"]
    audit_events.clear()

    assert (await authorized_client.post(f"{KEYS}/{env_id}/revoke")).status_code == 400
    assert (await authorized_client.post(f"{KEYS}/{env_id}/rotate", json={})).status_code == 400
    assert (await authorized_client.post(f"{KEYS}/{managed['key_id']}/revoke")).status_code == 200
    assert (await authorized_client.post(f"{KEYS}/{managed['key_id']}/revoke")).status_code == 404
    assert (
        await authorized_client.post(f"{KEYS}/{managed['key_id']}/rotate", json={})
    ).status_code == 400

    refused = _of_type(audit_events, EventType.API_KEY_ACTION_REFUSED)
    reasons = [(e["resource"]["action"], e["decision"]["reason"]) for e in refused]
    assert reasons == [
        ("revoke", "environment_key_is_read_only"),
        ("rotate", "environment_key_is_read_only"),
        ("revoke", "not_found_or_already_revoked"),
        ("rotate", "key_is_revoked"),
    ]
    assert all(e["decision"]["outcome"] == "denied" for e in refused)
    assert [e["resource"]["identifier"] for e in refused[:2]] == [env_id, env_id]
    assert len(_of_type(audit_events, EventType.API_KEY_REVOKED)) == 1
    assert LONG_KEY not in json.dumps(audit_events)


async def test_a_scope_escalation_attempt_is_audited(
    authorized_client: AsyncClient,
    client: AsyncClient,
    audit_events: list[dict[str, Any]],
) -> None:
    narrow = (
        await authorized_client.post(
            KEYS,
            json={"name": "n", "owner": "t", "roles": ["admin"], "scopes": ["apikey:manage"]},
        )
    ).json()["data"]
    header = {get_settings().security.api_key_header: narrow["api_key"]}
    client.headers.pop("Authorization", None)
    audit_events.clear()

    denied = await client.post(
        KEYS,
        headers=header,
        json={"name": "wide", "owner": "t", "roles": ["admin"], "scopes": ["analysis:read"]},
    )

    assert denied.status_code == 403
    [refusal] = _of_type(audit_events, EventType.API_KEY_ACTION_REFUSED)
    assert refusal["decision"]["reason"] == "scope_escalation"
    assert refusal["resource"]["action"] == "create"
    assert refusal["actor"]["type"] == "api_key"
    assert not _of_type(audit_events, EventType.API_KEY_CREATED)
