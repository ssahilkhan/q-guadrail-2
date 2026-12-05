"""API-key endpoints as the Console uses them: the options it offers and the key source it shows.

``GET /api/v1/api-keys/options`` tells the Console which roles and permissions a new key may
carry, so the form can only offer what ``POST /api/v1/api-keys`` accepts. Each key also reports
its ``source`` so the Console does not offer Revoke/Rotate for keys that come from the
``API_KEYS`` secret (the API refuses those with 400). These tests use the in-memory key store, so
they need no database.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

import pytest

from q_guardian.api.v1.endpoints.api_keys import ASSIGNABLE_ROLES, MAX_TTL_DAYS
from q_guardian.config.settings import get_settings
from q_guardian.database.repositories.api_keys import build_test_api_key_repository
from q_guardian.security import auth
from q_guardian.security.http_auth import PERMISSIONS

if TYPE_CHECKING:
    from httpx import AsyncClient

pytestmark = pytest.mark.usefixtures("in_memory_token_blocklist", "in_memory_api_key_service")

OPTIONS = "/api/v1/api-keys/options"
KEYS = "/api/v1/api-keys"


class _Secret:
    class value:  # noqa: N801 - mimics SecretStr's access path
        @staticmethod
        def get_secret_value() -> str:
            return "bootstrap-key-for-tests"


class _Secrets:
    def get_optional(self, name: str, *, consumer: str) -> Any:
        return _Secret() if name == "API_KEYS" else None


async def _bearer(roles: list[str]) -> dict[str, str]:
    token = await auth.get_jwt_service().create_access_token({"sub": "tester", "roles": roles})
    return {"Authorization": f"Bearer {token}"}


# ------------------------------------------------------------------ options


async def test_options_list_exactly_what_the_api_accepts(authorized_client: AsyncClient) -> None:
    response = await authorized_client.get(OPTIONS)

    assert response.status_code == 200  # "options" is not read as a key id (404)
    data = response.json()["data"]
    assert data["roles"] == sorted(ASSIGNABLE_ROLES)
    assert data["permissions"] == sorted(PERMISSIONS)
    assert "apikey:manage" in data["permissions"]
    assert "*" not in data["permissions"]
    assert data["max_ttl_days"] == MAX_TTL_DAYS
    assert set(data["role_permissions"]) == set(ASSIGNABLE_ROLES)
    assert data["role_permissions"]["admin"] == ["*"]
    assert "apikey:manage" not in data["role_permissions"]["service"]


async def test_every_offered_role_and_permission_is_accepted_by_create(
    authorized_client: AsyncClient,
) -> None:
    options = (await authorized_client.get(OPTIONS)).json()["data"]

    for role in options["roles"]:
        created = await authorized_client.post(
            KEYS, json={"name": f"k-{role}", "owner": "tests", "roles": [role]}
        )
        assert created.status_code == 201, (role, created.text)
    scoped = await authorized_client.post(
        KEYS,
        json={
            "name": "all-scopes",
            "owner": "tests",
            "roles": ["service"],
            "scopes": options["permissions"],
            "ttl_days": options["max_ttl_days"],
        },
    )
    assert scoped.status_code == 201, scoped.text


async def test_options_require_the_key_management_permission(
    client: AsyncClient,
) -> None:
    analyst = await client.get(OPTIONS, headers=await _bearer(["analyst"]))
    assert analyst.status_code == 403
    assert analyst.json()["error"]["code"] == "AUTHORIZATION_ERROR"

    assert (await client.get(OPTIONS)).status_code == 401


async def test_a_key_scoped_away_from_key_management_cannot_read_the_options(
    authorized_client: AsyncClient, client: AsyncClient
) -> None:
    created = await authorized_client.post(
        KEYS,
        json={"name": "narrow", "owner": "t", "roles": ["admin"], "scopes": ["analysis:read"]},
    )
    raw = created.json()["data"]["api_key"]
    header = {get_settings().security.api_key_header: raw}

    client.headers.pop("Authorization", None)  # the shared client may carry admin bearer auth
    denied = await client.get(OPTIONS, headers=header)

    assert denied.status_code == 403  # admin role, but outside the key's scopes


# ------------------------------------------------------------------ key source


async def test_managed_keys_report_their_source(authorized_client: AsyncClient) -> None:
    created = (
        await authorized_client.post(KEYS, json={"name": "a", "owner": "t", "roles": ["service"]})
    ).json()["data"]
    listed = (await authorized_client.get(KEYS)).json()["data"]
    fetched = (await authorized_client.get(f"{KEYS}/{created['key_id']}")).json()["data"]

    assert created["source"] == "managed"
    assert fetched["source"] == "managed"
    assert {k["key_id"]: k["source"] for k in listed}[created["key_id"]] == "managed"


async def test_environment_keys_are_marked_and_cannot_be_changed_here(
    authorized_client: AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(
        auth,
        "_api_key_service_instance",
        auth.APIKeyService(
            repository=build_test_api_key_repository(),
            load_env_keys=True,
            secrets=_Secrets(),  # type: ignore[arg-type]
        ),
    )
    managed = (
        await authorized_client.post(KEYS, json={"name": "m", "owner": "t", "roles": ["service"]})
    ).json()["data"]

    listed = (await authorized_client.get(KEYS)).json()["data"]
    sources = {k["name"]: k["source"] for k in listed}

    assert sources["env-key-0"] == "environment"
    assert sources["m"] == "managed"
    env_id = next(k["key_id"] for k in listed if k["source"] == "environment")
    revoke = await authorized_client.post(f"{KEYS}/{env_id}/revoke")
    assert revoke.status_code == 400  # the reason the Console must not offer the button
    rotate = await authorized_client.post(f"{KEYS}/{env_id}/rotate", json={})
    assert rotate.status_code == 400
    assert (await authorized_client.post(f"{KEYS}/{managed['key_id']}/revoke")).status_code == 200


async def test_the_list_never_contains_a_secret_or_hash(authorized_client: AsyncClient) -> None:
    created = (
        await authorized_client.post(KEYS, json={"name": "s", "owner": "t", "roles": ["service"]})
    ).json()["data"]
    listing = await authorized_client.get(KEYS)

    assert created["api_key"] not in listing.text
    assert "key_hash" not in listing.text
    assert "api_key" not in listing.json()["data"][0]
