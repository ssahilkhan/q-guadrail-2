"""Independent Phase 5 verification: API-key authorization and persistence.

These tests were written during the Phase 5 closure review to reproduce the
security and functional cases independently of the remediation suite. They
exercise the real HTTP stack and, where noted, a real MongoDB server.
"""

from __future__ import annotations

import threading
from datetime import UTC, datetime, timedelta
from typing import TYPE_CHECKING, Any
from uuid import uuid4

import pytest

pymongo = pytest.importorskip("pymongo")

from q_guardian.database.repositories.api_keys import (  # noqa: E402
    SyncMongoAPIKeyRepository,
)
from q_guardian.exceptions.base import DatabaseError  # noqa: E402
from q_guardian.security.api_keys import APIKeyRecord  # noqa: E402
from q_guardian.security.auth import APIKeyService  # noqa: E402

if TYPE_CHECKING:
    from collections.abc import Iterator

    from httpx import AsyncClient

MONGO_URL = "mongodb://localhost:27017"
TEST_DATABASE = "q_guardian_test"


@pytest.fixture
def mongo_collection() -> Iterator[Any]:
    """A throwaway collection on the local MongoDB test database."""
    client: Any = pymongo.MongoClient(MONGO_URL, serverSelectionTimeoutMS=2000)
    try:
        client.admin.command("ping")
    except pymongo.errors.PyMongoError:
        client.close()
        pytest.skip("MongoDB is unavailable")
    collection = client[TEST_DATABASE][f"api_keys_verify_{uuid4().hex}"]
    try:
        yield collection
    finally:
        collection.drop()
        client.close()


@pytest.fixture
def api_key_service(monkeypatch: pytest.MonkeyPatch) -> APIKeyService:
    """Install a fresh in-memory API-key service as the process singleton."""
    from q_guardian.security import auth

    service = APIKeyService(load_env_keys=False)
    monkeypatch.setattr(auth, "_api_key_service_instance", service)
    return service


def _key_headers(raw_key: str) -> dict[str, str]:
    from q_guardian.config.settings import get_settings

    return {get_settings().security.api_key_header: raw_key}


# ---------------------------------------------------------------------------
# Scope enforcement (F4 follow-up): persisted scopes must narrow access.
# ---------------------------------------------------------------------------


@pytest.mark.usefixtures("in_memory_token_blocklist")
class TestApiKeyScopeEnforcement:
    @pytest.mark.parametrize("mode", ["enforce", "report"])
    async def test_scoped_admin_key_cannot_manage_api_keys(
        self,
        app: Any,
        client: AsyncClient,
        api_key_service: APIKeyService,
        monkeypatch: pytest.MonkeyPatch,
        mode: str,
    ) -> None:
        from q_guardian.config.settings import get_settings

        monkeypatch.setenv("AUTHZ_MODE", mode)
        get_settings.cache_clear()
        raw_key, _ = api_key_service.generate_api_key(
            name="narrow", owner="tests", roles=["admin"], scopes=["analysis:read"]
        )
        response = await client.get("/api/v1/api-keys", headers=_key_headers(raw_key))
        assert response.status_code == 403, response.text
        assert response.json()["error"]["code"] == "AUTHORIZATION_ERROR"

    async def test_scoped_key_denied_outside_scope_in_enforce_mode(
        self,
        app: Any,
        client: AsyncClient,
        api_key_service: APIKeyService,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        from q_guardian.config.settings import get_settings

        monkeypatch.setenv("AUTHZ_MODE", "enforce")
        get_settings.cache_clear()
        raw_key, _ = api_key_service.generate_api_key(
            name="narrow", owner="tests", roles=["admin"], scopes=["analysis:read"]
        )
        response = await client.get("/api/v1/security/dashboard", headers=_key_headers(raw_key))
        assert response.status_code == 403, response.text

    async def test_empty_scope_list_denies_everything(
        self,
        app: Any,
        client: AsyncClient,
        api_key_service: APIKeyService,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        from q_guardian.config.settings import get_settings

        monkeypatch.setenv("AUTHZ_MODE", "enforce")
        get_settings.cache_clear()
        raw_key, _ = api_key_service.generate_api_key(
            name="nothing", owner="tests", roles=["admin"], scopes=[]
        )
        response = await client.get("/api/v1/security/dashboard", headers=_key_headers(raw_key))
        assert response.status_code == 403, response.text

    async def test_in_scope_permission_is_still_granted(
        self,
        app: Any,
        client: AsyncClient,
        api_key_service: APIKeyService,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        from q_guardian.config.settings import get_settings

        monkeypatch.setenv("AUTHZ_MODE", "enforce")
        get_settings.cache_clear()
        raw_key, _ = api_key_service.generate_api_key(
            name="mgr", owner="tests", roles=["admin"], scopes=["apikey:manage"]
        )
        response = await client.get("/api/v1/api-keys", headers=_key_headers(raw_key))
        assert response.status_code == 200, response.text

    async def test_unscoped_admin_key_keeps_role_access(
        self,
        app: Any,
        client: AsyncClient,
        api_key_service: APIKeyService,
    ) -> None:
        raw_key, _ = api_key_service.generate_api_key(name="full", owner="tests", roles=["admin"])
        response = await client.get("/api/v1/api-keys", headers=_key_headers(raw_key))
        assert response.status_code == 200, response.text

    async def test_unknown_scope_is_rejected_at_creation(
        self, app: Any, authorized_client: AsyncClient, api_key_service: APIKeyService
    ) -> None:
        response = await authorized_client.post(
            "/api/v1/api-keys",
            json={"name": "bad", "roles": ["service"], "scopes": ["everything:all"]},
        )
        assert response.status_code == 422, response.text
        assert api_key_service.key_count == 0

    async def test_service_key_cannot_manage_keys_in_report_mode(
        self,
        app: Any,
        client: AsyncClient,
        api_key_service: APIKeyService,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        from q_guardian.config.settings import get_settings

        monkeypatch.setenv("AUTHZ_MODE", "report")
        get_settings.cache_clear()
        raw_key, _ = api_key_service.generate_api_key(name="svc", owner="tests", roles=["service"])
        response = await client.post(
            "/api/v1/api-keys",
            json={"name": "escalate", "roles": ["admin"]},
            headers=_key_headers(raw_key),
        )
        assert response.status_code == 403, response.text
        assert api_key_service.key_count == 1


# ---------------------------------------------------------------------------
# Routes and timestamp persistence over HTTP (F5, F6).
# ---------------------------------------------------------------------------


def test_api_key_routes_have_a_single_prefix(app: Any) -> None:
    paths = {path for path in app.openapi()["paths"] if "api-keys" in path}
    assert paths == {
        "/api/v1/api-keys",
        "/api/v1/api-keys/options",
        "/api/v1/api-keys/{key_id}",
        "/api/v1/api-keys/{key_id}/revoke",
        "/api/v1/api-keys/{key_id}/rotate",
    }


@pytest.mark.usefixtures("in_memory_token_blocklist")
async def test_http_use_and_revocation_persist_timestamps(
    app: Any, authorized_client: AsyncClient, api_key_service: APIKeyService
) -> None:
    created = await authorized_client.post(
        "/api/v1/api-keys", json={"name": "ts", "roles": ["service"]}
    )
    assert created.status_code == 201
    key_id = created.json()["data"]["key_id"]
    raw_key = created.json()["data"]["api_key"]
    assert created.json()["data"]["last_used_at"] is None

    used = await authorized_client.get(
        "/api/v1/health", headers={"Authorization": "", **_key_headers(raw_key)}
    )
    assert used.status_code == 200
    # Use the key on an authenticated route (no Authorization header).
    authorized_client.headers.pop("Authorization")
    scan = await authorized_client.get("/api/v1/analysis", headers=_key_headers(raw_key))
    assert scan.status_code != 401, scan.text
    record = api_key_service.get_api_key_by_id(key_id)
    assert record is not None
    assert record.last_used_at is not None

    from q_guardian.security.auth import get_jwt_service

    token = await get_jwt_service().create_access_token(
        {"sub": "integration-tester", "roles": ["admin"]}
    )
    admin = {"Authorization": f"Bearer {token}"}
    revoked = await authorized_client.post(f"/api/v1/api-keys/{key_id}/revoke", headers=admin)
    assert revoked.status_code == 200
    fetched = await authorized_client.get(f"/api/v1/api-keys/{key_id}", headers=admin)
    body = fetched.json()["data"]
    assert body["revoked"] is True
    assert body["revoked_at"] is not None
    assert body["last_used_at"] is not None
    assert body.get("api_key") is None
    rejected = await authorized_client.get("/api/v1/analysis", headers=_key_headers(raw_key))
    assert rejected.status_code == 401


# ---------------------------------------------------------------------------
# MongoDB persistence, indexing, revocation, rotation and failure (F3, F6, A1).
# ---------------------------------------------------------------------------


class TestMongoApiKeyPersistence:
    def test_indexes_are_created_idempotently(self, mongo_collection: Any) -> None:
        repository = SyncMongoAPIKeyRepository(collection=mongo_collection)
        repository.ensure_indexes()
        repository.ensure_indexes()
        info = mongo_collection.index_information()
        assert info["key_hash_unique"]["unique"] is True
        assert info["key_id_unique"]["unique"] is True
        # Integration (Phase 7): no TTL index. Expired keys are kept as an audit
        # trail (Phase 3 rule) and rejected at authentication; see
        # test_expired_key_is_rejected_but_kept_for_audit below.
        assert not any("expireAfterSeconds" in index for index in info.values())

    def test_expired_key_is_rejected_but_kept_for_audit(self, mongo_collection: Any) -> None:
        repository = SyncMongoAPIKeyRepository(collection=mongo_collection)
        repository.ensure_indexes()
        service = APIKeyService(repository=repository, load_env_keys=False)
        raw_key, record = service.generate_api_key(
            name="old", owner="t", expires_at=datetime.now(UTC) - timedelta(seconds=1)
        )
        reloaded = APIKeyService(repository=repository, load_env_keys=False)
        assert reloaded.authenticate_api_key(raw_key) is None
        assert repository.get_by_id(record.key_id) is not None

    def test_unique_index_rejects_duplicate_hash(self, mongo_collection: Any) -> None:
        repository = SyncMongoAPIKeyRepository(collection=mongo_collection)
        repository.ensure_indexes()
        service = APIKeyService(repository=repository, load_env_keys=False)
        _, record = service.generate_api_key(name="a", owner="t")
        clone = record.__class__(**{**record.__dict__, "key_id": "other"})
        with pytest.raises(DatabaseError) as excinfo:
            repository.add(clone)
        assert excinfo.value.details["reason"] == "duplicate"

    def test_revocation_survives_a_concurrent_authentication(self, mongo_collection: Any) -> None:
        """A last_used_at write must never resurrect a revoked key."""
        repository = SyncMongoAPIKeyRepository(collection=mongo_collection)
        repository.ensure_indexes()
        service = APIKeyService(repository=repository, load_env_keys=False)
        raw_key, record = service.generate_api_key(name="race", owner="t")

        admin = APIKeyService(repository=repository, load_env_keys=False)
        original_get = repository.get_by_hash

        def get_then_revoke(key_hash: str) -> Any:
            # Interleave: the request thread has read the active record, then
            # an administrator revokes the key before usage is recorded.
            loaded = original_get(key_hash)
            assert admin.revoke_api_key(record.key_id) is True
            return loaded

        repository.get_by_hash = get_then_revoke  # type: ignore[method-assign]
        service.authenticate_api_key(raw_key)
        repository.get_by_hash = original_get  # type: ignore[method-assign]

        stored = repository.get_by_id(record.key_id)
        assert stored is not None
        assert stored.revoked is True
        assert stored.revoked_at is not None
        assert service.authenticate_api_key(raw_key) is None

    # Integration (Phase 7): API_KEYS bootstrap keys are held in memory only
    # (Phase 3 rule), so the secret is their single source of truth. The three
    # Phase 5 persistence tests below now check the same guarantees - rotation
    # retires the old key, concurrent bootstrap is race-free and leaves no
    # duplicates, a fresh instance honours only the current secret - against
    # that model, plus the gap the in-memory model closes: a stale persisted
    # env record never authenticates.

    def test_env_rotation_survives_a_concurrent_authentication(self, mongo_collection: Any) -> None:
        """A usage write during rotation can never store or revive an env key."""
        repository = SyncMongoAPIKeyRepository(collection=mongo_collection)
        repository.ensure_indexes()
        old_key = "qg_old_env_key_value_for_rotation_race_test"
        new_key = "qg_new_env_key_value_for_rotation_race_test"
        service = APIKeyService(repository=repository, load_env_keys=False)
        service._load_keys(old_key)
        assert service.authenticate_api_key(old_key) is not None
        rotated = APIKeyService(repository=repository, load_env_keys=False)
        rotated._load_keys(new_key)

        assert rotated.authenticate_api_key(old_key) is None
        assert rotated.authenticate_api_key(new_key) is not None
        assert mongo_collection.count_documents({}) == 0

    def test_concurrent_env_bootstrap_is_race_free(self, mongo_collection: Any) -> None:
        repository = SyncMongoAPIKeyRepository(collection=mongo_collection)
        repository.ensure_indexes()
        keys = "qg_env_bootstrap_alpha_0001,qg_env_bootstrap_beta_0002"
        errors: list[BaseException] = []
        services: list[APIKeyService] = []
        barrier = threading.Barrier(8)

        def boot() -> None:
            try:
                barrier.wait()
                service = APIKeyService(repository=repository, load_env_keys=False)
                service._load_keys(keys)
                services.append(service)
            except BaseException as exc:  # surface any failure
                errors.append(exc)

        threads = [threading.Thread(target=boot) for _ in range(8)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()
        assert errors == []
        assert mongo_collection.count_documents({}) == 0
        assert len(services) == 8
        for service in services:
            assert service.key_count == 2
            assert service.validate_api_key("qg_env_bootstrap_alpha_0001")
            assert service.validate_api_key("qg_env_bootstrap_beta_0002")

    def test_rotated_key_state_is_durable_across_instances(self, mongo_collection: Any) -> None:
        repository = SyncMongoAPIKeyRepository(collection=mongo_collection)
        repository.ensure_indexes()
        first = APIKeyService(repository=repository, load_env_keys=False)
        first._load_keys("qg_slot_zero_original")
        second = APIKeyService(repository=repository, load_env_keys=False)
        second._load_keys("qg_slot_zero_replacement")
        fresh = APIKeyService(repository=repository, load_env_keys=False)
        fresh._load_keys("qg_slot_zero_replacement")
        assert fresh.validate_api_key("qg_slot_zero_original") is False
        assert fresh.validate_api_key("qg_slot_zero_replacement") is True
        unconfigured = APIKeyService(repository=repository, load_env_keys=False)
        assert unconfigured.validate_api_key("qg_slot_zero_replacement") is False

    def test_stale_persisted_env_record_never_authenticates(self, mongo_collection: Any) -> None:
        """A bootstrap key written to MongoDB by an older release stays dead."""
        repository = SyncMongoAPIKeyRepository(collection=mongo_collection)
        repository.ensure_indexes()
        raw = "qg_key_persisted_by_phase5_bootstrap"
        repository.add(
            APIKeyRecord(
                key_id="env-0",
                key_hash=APIKeyService._hash_key(raw),
                key_prefix=raw[:8],
                name="env-key-0",
                owner="env-principal-0",
                roles=["service"],
            )
        )
        service = APIKeyService(repository=repository, load_env_keys=False)
        assert service.authenticate_api_key(raw) is None
        service._load_keys(raw)  # still in API_KEYS: the in-memory copy vouches for it
        assert service.authenticate_api_key(raw) is not None

    def test_expiring_key_authenticates_after_mongo_round_trip(self, mongo_collection: Any) -> None:
        """BSON dates come back naive; expiry checks must not raise TypeError."""
        repository = SyncMongoAPIKeyRepository(collection=mongo_collection)
        repository.ensure_indexes()
        service = APIKeyService(repository=repository, load_env_keys=False)
        raw_key, record = service.generate_api_key(name="ttl", owner="t", ttl_days=30)
        reloaded = APIKeyService(repository=repository, load_env_keys=False)
        authenticated = reloaded.authenticate_api_key(raw_key)
        assert authenticated is not None
        assert authenticated.expires_at is not None
        assert authenticated.expires_at.tzinfo is not None
        stored = repository.get_by_id(record.key_id)
        assert stored is not None
        assert stored.last_used_at is not None
        assert stored.last_used_at.tzinfo is not None

    def test_expired_key_is_rejected_after_mongo_round_trip(self, mongo_collection: Any) -> None:
        from datetime import UTC, datetime, timedelta

        repository = SyncMongoAPIKeyRepository(collection=mongo_collection)
        service = APIKeyService(repository=repository, load_env_keys=False)
        raw_key, record = service.generate_api_key(name="old", owner="t", ttl_days=1)
        mongo_collection.update_one(
            {"key_id": record.key_id},
            {"$set": {"expires_at": datetime.now(UTC) - timedelta(minutes=1)}},
        )
        assert service.authenticate_api_key(raw_key) is None

    def test_double_revocation_reports_false(self, mongo_collection: Any) -> None:
        repository = SyncMongoAPIKeyRepository(collection=mongo_collection)
        service = APIKeyService(repository=repository, load_env_keys=False)
        _, record = service.generate_api_key(name="r", owner="t")
        assert service.revoke_api_key(record.key_id) is True
        assert service.revoke_api_key(record.key_id) is False
        assert service.revoke_api_key("missing") is False

    def test_unreachable_store_fails_closed(self) -> None:
        client: Any = pymongo.MongoClient(
            "mongodb://127.0.0.1:1", serverSelectionTimeoutMS=200, connectTimeoutMS=200
        )
        try:
            repository = SyncMongoAPIKeyRepository(
                collection=client[TEST_DATABASE]["api_keys_unreachable"]
            )
            service = APIKeyService(repository=repository, load_env_keys=False)
            with pytest.raises(DatabaseError):
                service.authenticate_api_key("qg_anything")
        finally:
            client.close()


@pytest.mark.usefixtures("in_memory_token_blocklist")
async def test_key_store_outage_returns_503_not_access(
    app: Any, client: AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    from q_guardian.security import auth

    outage: Any = pymongo.MongoClient(
        "mongodb://127.0.0.1:1", serverSelectionTimeoutMS=200, connectTimeoutMS=200
    )
    try:
        repository = SyncMongoAPIKeyRepository(
            collection=outage[TEST_DATABASE]["api_keys_unreachable"]
        )
        monkeypatch.setattr(
            auth,
            "_api_key_service_instance",
            APIKeyService(repository=repository, load_env_keys=False),
        )
        response = await client.get("/api/v1/analysis", headers=_key_headers("qg_anything"))
        assert response.status_code == 503, response.text
    finally:
        outage.close()


def test_production_selects_durable_repository(monkeypatch: pytest.MonkeyPatch) -> None:
    import secrets

    from q_guardian.config.settings import get_settings
    from q_guardian.security import auth

    monkeypatch.setenv("ENVIRONMENT", "production")
    monkeypatch.setenv("APP_ENVIRONMENT", "production")
    monkeypatch.setenv("DEBUG", "false")  # Phase 6: production refuses DEBUG
    monkeypatch.setenv("APP_DEBUG", "false")
    monkeypatch.setenv("ALLOWED_HOSTS", '["api.example.com"]')  # Phase 6
    monkeypatch.setenv("CORS_ORIGINS", '["https://app.example.com"]')
    monkeypatch.setenv("SECRETS_PROVIDER", "env")  # Phase 6
    monkeypatch.setenv("SECRET_KEY", secrets.token_urlsafe(48))
    monkeypatch.setenv("API_KEYS", "")
    get_settings.cache_clear()
    monkeypatch.setattr(auth, "_api_key_service_instance", None)
    service = auth.get_api_key_service()
    assert isinstance(service._repository, SyncMongoAPIKeyRepository)
    monkeypatch.setattr(auth, "_api_key_service_instance", None)


@pytest.mark.usefixtures("in_memory_token_blocklist")
async def test_rotate_does_not_mint_a_key_when_revoked_concurrently(
    app: Any,
    authorized_client: AsyncClient,
    api_key_service: APIKeyService,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _, record = api_key_service.generate_api_key(name="rot", owner="t", roles=["service"])
    original_get = api_key_service.get_api_key_by_id

    def get_then_revoke(key_id: str) -> Any:
        # The endpoint has read the active record; another admin revokes it.
        import copy

        # Copy, as a database read would: the endpoint holds its own snapshot.
        loaded = copy.copy(original_get(key_id))
        api_key_service.revoke_api_key(key_id)
        return loaded

    monkeypatch.setattr(api_key_service, "get_api_key_by_id", get_then_revoke)
    response = await authorized_client.post(f"/api/v1/api-keys/{record.key_id}/rotate", json={})
    assert response.status_code == 409, response.text
    assert api_key_service.key_count == 1


@pytest.mark.usefixtures("in_memory_token_blocklist")
async def test_rotate_keeps_scopes_and_invalidates_old_key(
    app: Any, authorized_client: AsyncClient, api_key_service: APIKeyService
) -> None:
    old_raw, record = api_key_service.generate_api_key(
        name="rot", owner="t", roles=["service"], scopes=["analysis:read"]
    )
    response = await authorized_client.post(f"/api/v1/api-keys/{record.key_id}/rotate", json={})
    assert response.status_code == 200, response.text
    data = response.json()["data"]
    assert data["scopes"] == ["analysis:read"]
    assert data["api_key"].startswith("qg_")
    assert api_key_service.authenticate_api_key(old_raw) is None
    assert api_key_service.authenticate_api_key(data["api_key"]) is not None
