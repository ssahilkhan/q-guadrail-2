"""Security regressions for API-key management (``/api/v1/api-keys``)."""

from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING
from uuid import uuid4

import pytest

from q_guardian.exceptions.base import DatabaseError
from q_guardian.security.auth import APIKeyService, get_api_key_service, get_jwt_service

if TYPE_CHECKING:
    from httpx import AsyncClient

pytestmark = pytest.mark.usefixtures("in_memory_token_blocklist", "in_memory_api_key_service")

BASE = "/api/v1/api-keys"


async def _bearer(*roles: str) -> dict[str, str]:
    token = await get_jwt_service().create_access_token({"sub": "tester", "roles": list(roles)})
    return {"Authorization": f"Bearer {token}"}


def _service_key(roles: list[str], **kwargs: object) -> tuple[dict[str, str], str]:
    raw, record = get_api_key_service().generate_api_key(roles=roles, **kwargs)
    return {"X-API-Key": raw}, record.key_id


@pytest.mark.parametrize("role", ["analyst", "operator", "service"])
async def test_report_mode_never_lets_a_non_admin_manage_keys(
    client: AsyncClient, role: str
) -> None:
    _, victim = _service_key(["service"])
    headers = await _bearer(role)
    attempts = [
        await client.post(BASE, json={"name": "x", "roles": ["admin"]}, headers=headers),
        await client.get(BASE, headers=headers),
        await client.get(f"{BASE}/{victim}", headers=headers),
        await client.post(f"{BASE}/{victim}/revoke", headers=headers),
        await client.post(f"{BASE}/{victim}/rotate", json={}, headers=headers),
    ]

    assert [r.status_code for r in attempts] == [403] * 5
    assert get_api_key_service().key_count == 1
    assert get_api_key_service().get_api_key_by_id(victim).revoked is False


async def test_created_key_is_shown_once_and_authenticates(client: AsyncClient) -> None:
    admin = await _bearer("admin")
    created = (await client.post(BASE, json={"name": "ci"}, headers=admin)).json()["data"]
    raw = created["api_key"]

    assert raw.startswith(APIKeyService.KEY_PREFIX)
    assert get_api_key_service().authenticate_api_key(raw).key_id == created["key_id"]
    for url in (BASE, f"{BASE}/{created['key_id']}"):
        assert raw not in (await client.get(url, headers=admin)).text


async def test_rotate_returns_a_working_key_and_keeps_expiry_and_scopes(
    client: AsyncClient,
) -> None:
    admin = await _bearer("admin")
    body = {"name": "ci", "ttl_days": 7, "scopes": ["scan:create"]}
    old = (await client.post(BASE, json=body, headers=admin)).json()["data"]

    new = (await client.post(f"{BASE}/{old['key_id']}/rotate", json={}, headers=admin)).json()[
        "data"
    ]

    service = get_api_key_service()
    assert service.authenticate_api_key(old["api_key"]) is None
    assert service.authenticate_api_key(new["api_key"]).key_id == new["key_id"]
    assert new["expires_at"] == old["expires_at"]
    assert new["scopes"] == ["scan:create"]


async def test_failed_rotation_leaves_the_old_key_working(
    client: AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    raw, record = get_api_key_service().generate_api_key(roles=["service"])

    def broken_add(_record: object) -> None:
        raise DatabaseError(message="store down")

    monkeypatch.setattr(get_api_key_service()._repository, "add", broken_add)
    response = await client.post(
        f"{BASE}/{record.key_id}/rotate", json={}, headers=await _bearer("admin")
    )

    assert response.status_code >= 500
    assert get_api_key_service().authenticate_api_key(raw) is not None


async def test_revoke_records_when_it_happened(client: AsyncClient) -> None:
    _, key_id = _service_key(["service"])
    admin = await _bearer("admin")

    await client.post(f"{BASE}/{key_id}/revoke", headers=admin)
    data = (await client.get(f"{BASE}/{key_id}", headers=admin)).json()["data"]

    assert data["revoked_at"] is not None


async def test_scopes_narrow_the_key_even_in_report_mode(client: AsyncClient) -> None:
    headers, _ = _service_key(["admin"], scopes=["analysis:read"])

    assert (await client.get("/api/v1/system/version", headers=headers)).status_code == 403
    assert (await client.get(BASE, headers=headers)).status_code == 403


async def test_scoped_manager_cannot_mint_or_rotate_a_broader_key(client: AsyncClient) -> None:
    headers, _ = _service_key(["admin"], scopes=["apikey:manage"])
    _, broad = _service_key(["admin"])

    unscoped = await client.post(BASE, json={"name": "x", "roles": ["admin"]}, headers=headers)
    wider = await client.post(BASE, json={"name": "x", "scopes": ["scan:create"]}, headers=headers)
    rotated = await client.post(f"{BASE}/{broad}/rotate", json={}, headers=headers)
    same = await client.post(BASE, json={"name": "x", "scopes": ["apikey:manage"]}, headers=headers)

    assert [unscoped.status_code, wider.status_code, rotated.status_code] == [403] * 3
    assert same.status_code == 201


async def test_unknown_scope_is_rejected(client: AsyncClient) -> None:
    response = await client.post(
        BASE, json={"name": "x", "scopes": ["everything:ever"]}, headers=await _bearer("admin")
    )

    assert response.status_code == 422


async def test_env_bootstrap_keys_cannot_be_revoked_through_the_api(
    client: AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    from q_guardian.security import auth

    monkeypatch.setenv("API_KEYS", "qg_" + "ab" * 32)
    monkeypatch.setattr(
        auth,
        "_api_key_service_instance",
        APIKeyService(repository=auth.build_test_api_key_repository()),
    )

    response = await client.post(f"{BASE}/env-0/revoke", headers=await _bearer("admin"))

    assert response.status_code == 400


def test_env_bootstrap_keys_are_never_written_to_the_repository(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from q_guardian.database.repositories.api_keys import InMemoryAPIKeyRepository

    monkeypatch.setenv("API_KEYS", "qg_" + "cd" * 32)
    repository = InMemoryAPIKeyRepository()

    service = APIKeyService(repository=repository)

    assert repository.list_all() == []
    assert service.validate_api_key("qg_" + "cd" * 32)
    assert service.key_count == 1


def test_application_singleton_persists_to_mongodb(monkeypatch: pytest.MonkeyPatch) -> None:
    from q_guardian.database.repositories.api_keys import SyncMongoAPIKeyRepository
    from q_guardian.security import auth

    monkeypatch.setattr(auth, "_api_key_service_instance", None)

    assert isinstance(get_api_key_service()._repository, SyncMongoAPIKeyRepository)


@pytest.fixture
def mongo_collection():
    """A throwaway collection in the isolated test database, dropped afterwards."""
    import pymongo
    from pymongo.errors import PyMongoError

    from q_guardian.config.settings import get_settings

    settings = get_settings().database
    mongo = pymongo.MongoClient(settings.url, serverSelectionTimeoutMS=1500)
    try:
        mongo.admin.command("ping")
    except PyMongoError:
        pytest.skip("no MongoDB server reachable")
    collection = mongo[settings.database][f"api_keys_pytest_{uuid4().hex}"]
    try:
        yield collection
    finally:
        collection.drop()
        mongo.close()


def test_keys_survive_a_restart_with_expiry_and_revocation(mongo_collection) -> None:
    from q_guardian.database.repositories.api_keys import SyncMongoAPIKeyRepository

    def service() -> APIKeyService:
        repository = SyncMongoAPIKeyRepository(collection=mongo_collection)
        repository.ensure_indexes()
        return APIKeyService(repository=repository, load_env_keys=False)

    raw, record = service().generate_api_key(roles=["service"], ttl_days=1, scopes=["scan:create"])
    loaded = service().authenticate_api_key(raw)

    assert loaded.scopes == ["scan:create"]
    assert isinstance(loaded.expires_at, datetime) and loaded.expires_at.tzinfo
    assert raw not in str(mongo_collection.find_one({"key_id": record.key_id}))
    assert not any(
        "expireAfterSeconds" in index for index in mongo_collection.index_information().values()
    ), "a TTL index would delete the audit trail of expired keys"

    expired_raw, _ = service().generate_api_key(ttl_days=-1)
    assert service().authenticate_api_key(expired_raw) is None

    assert service().revoke_api_key(record.key_id)
    assert service().authenticate_api_key(raw) is None


def test_unavailable_store_fails_closed(monkeypatch: pytest.MonkeyPatch) -> None:
    from q_guardian.database import client as db_client_module
    from q_guardian.database.repositories.api_keys import SyncMongoAPIKeyRepository

    monkeypatch.setattr(db_client_module, "_client_instance", db_client_module.MongoDBClient())
    service = APIKeyService(repository=SyncMongoAPIKeyRepository(), load_env_keys=False)

    with pytest.raises(DatabaseError):
        service.authenticate_api_key("qg_whatever")
