"""Persistence tests for the MongoDB-backed API key repository."""

from __future__ import annotations

from uuid import uuid4

import pytest

pymongo = pytest.importorskip("pymongo")

from q_guardian.database.repositories.api_keys import (  # noqa: E402
    SyncMongoAPIKeyRepository,
)
from q_guardian.security.auth import APIKeyService  # noqa: E402

MONGO_URL = "mongodb://localhost:27017"
TEST_DATABASE = "q_guardian_test"


def test_mongo_round_trip_preserves_scopes_revocation_and_last_used() -> None:
    client = pymongo.MongoClient(MONGO_URL, serverSelectionTimeoutMS=2000)
    try:
        client.admin.command("ping")
    except pymongo.errors.PyMongoError:
        pytest.skip("MongoDB is unavailable")

    collection = client[TEST_DATABASE][f"api_keys_round_trip_{uuid4().hex}"]
    try:
        repository = SyncMongoAPIKeyRepository(collection=collection)
        repository.ensure_indexes()
        service = APIKeyService(repository=repository, load_env_keys=False)

        raw_key, record = service.generate_api_key(
            name="mongo-round-trip",
            owner="tests",
            roles=["service"],
            scopes=["analysis:read"],
        )
        assert service.validate_api_key(raw_key) is True

        reloaded_service = APIKeyService(repository=repository, load_env_keys=False)
        loaded = reloaded_service.get_api_key_by_id(record.key_id)
        assert loaded is not None
        assert loaded.scopes == ["analysis:read"]
        assert loaded.last_used_at is not None
        assert loaded.revoked is False

        assert reloaded_service.revoke_api_key(record.key_id) is True
        revoked = APIKeyService(repository=repository, load_env_keys=False).get_api_key_by_id(
            record.key_id
        )
        assert revoked is not None
        assert revoked.revoked is True
        assert revoked.revoked_at is not None
    finally:
        collection.drop()
        client.close()
