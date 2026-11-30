"""API key repository.

Persistent storage for API key records in MongoDB. Replaces the in-memory
store in :class:`q_guardian.security.auth.APIKeyService` with a durable,
restart-surviving implementation.
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import TYPE_CHECKING, Any, Protocol, runtime_checkable

import structlog
from pymongo.errors import DuplicateKeyError, PyMongoError

if TYPE_CHECKING:
    from motor.motor_asyncio import AsyncIOMotorCollection

from q_guardian.config.settings import get_settings
from q_guardian.exceptions.base import DatabaseError
from q_guardian.security.api_keys import APIKeyRecord

logger = structlog.get_logger("database.repositories.api_keys")


# Fields written internally but never returned to callers.
_INTERNAL_FIELDS = ("_id",)


@runtime_checkable
class APIKeyRepository(Protocol):
    """Persistence interface for API key records."""

    async def ensure_indexes(self) -> None:
        """Create supporting indexes (best-effort, idempotent)."""
        ...

    async def add(self, record: APIKeyRecord) -> None:
        """Persist a new API key record."""
        ...

    async def get_by_hash(self, key_hash: str) -> APIKeyRecord | None:
        """Return the record for a key hash, or None."""
        ...

    async def get_by_id(self, key_id: str) -> APIKeyRecord | None:
        """Return the record for a key ID, or None."""
        ...

    async def update(self, record: APIKeyRecord) -> None:
        """Update an existing record (e.g., for revocation or last_used_at)."""
        ...

    async def list_all(self) -> list[APIKeyRecord]:
        """Return all records (for admin listing)."""
        ...

    async def delete(self, key_id: str) -> bool:
        """Delete a key by its ID; return True if deleted."""
        ...


def _record_to_document(record: APIKeyRecord) -> dict[str, Any]:
    """Convert an APIKeyRecord to a MongoDB document."""
    return {
        "key_id": record.key_id,
        "key_hash": record.key_hash,
        "key_prefix": record.key_prefix,
        "name": record.name,
        "owner": record.owner,
        "roles": record.roles,
        "scopes": record.scopes,
        "created_at": record.created_at,
        "expires_at": record.expires_at,
        "revoked": record.revoked,
        "revoked_at": record.revoked_at,
        "last_used_at": record.last_used_at,
    }


def _document_to_record(document: dict[str, Any]) -> APIKeyRecord:
    """Convert a MongoDB document to an APIKeyRecord."""
    return APIKeyRecord(
        key_id=document["key_id"],
        key_hash=document["key_hash"],
        key_prefix=document["key_prefix"],
        name=document["name"],
        owner=document["owner"],
        roles=document.get("roles", []),
        scopes=document.get("scopes"),
        created_at=document.get("created_at", datetime.now(UTC)),
        expires_at=document.get("expires_at"),
        revoked=document.get("revoked", False),
        revoked_at=document.get("revoked_at"),
        last_used_at=document.get("last_used_at"),
    )


class MongoAPIKeyRepository:
    """MongoDB-backed API key repository.

    The collection is resolved lazily through the shared
    :class:`~q_guardian.database.client.MongoDBClient` singleton so this
    object can be constructed before the application lifespan has
    connected to MongoDB.
    """

    def __init__(
        self,
        collection: AsyncIOMotorCollection[Any] | None = None,
        collection_name: str | None = None,
    ) -> None:
        """Initialize the repository.

        Args:
            collection: Explicit Motor collection (mainly tests). When
                omitted, the collection named ``collection_name`` is
                resolved through the shared MongoDB client on every
                operation, keeping the repository valid across client
                reconnects.
            collection_name: Target collection name. Defaults to the
                ``MONGODB_API_KEY_COLLECTION`` setting.
        """
        self._explicit_collection = collection
        if collection is None:
            self._collection_name = (
                collection_name
                if collection_name is not None
                else get_settings().database.api_key_collection
            )

    @property
    def collection(self) -> AsyncIOMotorCollection[Any]:
        """Return the backing Motor collection for the current connection."""
        if self._explicit_collection is not None:
            return self._explicit_collection
        from q_guardian.database.client import get_db_client

        return get_db_client().get_collection(self._collection_name)

    async def ensure_indexes(self) -> None:
        """Create the unique key_hash index and TTL index for expires_at."""
        try:
            await self.collection.create_index(
                [("key_hash", 1)],
                name="key_hash_unique",
                unique=True,
            )
            await self.collection.create_index(
                [("expires_at", 1)],
                name="expires_at_ttl",
                expireAfterSeconds=0,
            )
            await self.collection.create_index(
                [("key_id", 1)],
                name="key_id_unique",
                unique=True,
            )
        except Exception as exc:
            logger.warning("api_key_index_creation_failed", error=str(exc))

    async def add(self, record: APIKeyRecord) -> None:
        """Persist a new API key record.

        Raises:
            DatabaseError: If the write fails (including duplicate key_id or key_hash).
        """
        from pymongo.errors import PyMongoError

        try:
            document = _record_to_document(record)
            await self.collection.insert_one(document)
        except DuplicateKeyError as exc:
            logger.warning("api_key_duplicate", key_id=record.key_id)
            raise DatabaseError(
                message="API key already exists",
                details={"operation": "insert", "reason": "duplicate"},
            ) from exc
        except PyMongoError as exc:
            logger.error("api_key_insert_failed", error=str(exc))
            raise DatabaseError(
                message="Failed to persist API key",
                details={"operation": "insert"},
            ) from exc

    async def get_by_hash(self, key_hash: str) -> APIKeyRecord | None:
        """Return the record for a key hash, or None."""
        from pymongo.errors import PyMongoError

        try:
            document = await self.collection.find_one(
                {"key_hash": key_hash},
                dict.fromkeys(("_id",), False),
            )
        except PyMongoError as exc:
            logger.error("api_key_query_failed", error=str(exc))
            raise DatabaseError(
                message="Failed to load API key",
                details={"operation": "get_by_hash"},
            ) from exc
        return _document_to_record(document) if document is not None else None

    async def get_by_id(self, key_id: str) -> APIKeyRecord | None:
        """Return the record for a key ID, or None."""
        from pymongo.errors import PyMongoError

        try:
            document = await self.collection.find_one(
                {"key_id": key_id},
                dict.fromkeys(("_id",), False),
            )
        except PyMongoError as exc:
            logger.error("api_key_query_failed", error=str(exc))
            raise DatabaseError(
                message="Failed to load API key",
                details={"operation": "get_by_id"},
            ) from exc
        return _document_to_record(document) if document is not None else None

    async def update(self, record: APIKeyRecord) -> None:
        """Update an existing record (e.g., for revocation or last_used_at)."""
        from pymongo.errors import PyMongoError

        document = _record_to_document(record)
        try:
            await self.collection.replace_one(
                {"key_id": record.key_id},
                document,
            )
        except PyMongoError as exc:
            logger.error("api_key_update_failed", error=str(exc))
            raise DatabaseError(
                message="Failed to update API key",
                details={"operation": "update"},
            ) from exc

    async def list_all(self) -> list[APIKeyRecord]:
        """Return all records (for admin listing)."""
        from pymongo.errors import PyMongoError

        try:
            cursor = self.collection.find({}, dict.fromkeys(("_id",), False))
            documents = await cursor.to_list(length=None)
        except PyMongoError as exc:
            logger.error("api_key_list_failed", error=str(exc))
            raise DatabaseError(
                message="Failed to list API keys",
                details={"operation": "list"},
            ) from exc
        return [_document_to_record(doc) for doc in documents]

    async def delete(self, key_id: str) -> bool:
        """Delete a key by its ID; return True if deleted."""
        from pymongo.errors import PyMongoError

        try:
            result = await self.collection.delete_one({"key_id": key_id})
        except PyMongoError as exc:
            logger.error("api_key_delete_failed", error=str(exc))
            raise DatabaseError(
                message="Failed to delete API key",
                details={"operation": "delete"},
            ) from exc
        return result.deleted_count == 1


class InMemoryAPIKeyRepository:
    """In-memory API key repository — TEST DOUBLE ONLY.

    Replicates the in-memory dictionary semantics so
    unit tests can exercise service behavior without MongoDB.
    This class must NEVER be wired into the production application.
    """

    def __init__(self) -> None:
        self._store: dict[str, APIKeyRecord] = {}

    def ensure_indexes(self) -> None:
        pass

    def add(self, record: APIKeyRecord) -> None:
        if record.key_hash in self._store:
            raise DatabaseError(
                message="API key already exists",
                details={"operation": "insert", "reason": "duplicate"},
            )
        self._store[record.key_hash] = record

    def get_by_hash(self, key_hash: str) -> APIKeyRecord | None:
        return self._store.get(key_hash)

    def get_by_id(self, key_id: str) -> APIKeyRecord | None:
        for record in self._store.values():
            if record.key_id == key_id:
                return record
        return None

    def update(self, record: APIKeyRecord) -> None:
        self._store[record.key_hash] = record

    def list_all(self) -> list[APIKeyRecord]:
        return list(self._store.values())

    def delete(self, key_id: str) -> bool:
        for record in self._store.values():
            if record.key_id == key_id:
                del self._store[record.key_hash]
                return True
        return False


class SyncMongoAPIKeyRepository:
    """Synchronous MongoDB-backed API key repository.

    Uses the synchronous PyMongo driver for compatibility with synchronous
    service code and tests.
    """

    def __init__(
        self,
        collection: Any | None = None,
        collection_name: str | None = None,
    ) -> None:
        """Initialize the repository.

        Args:
            collection: Explicit PyMongo collection (mainly tests). When
                omitted, the collection named ``collection_name`` is
                resolved through the shared MongoDB client on every
                operation.
            collection_name: Target collection name. Defaults to the
                ``MONGODB_API_KEY_COLLECTION`` setting.
        """
        self._explicit_collection = collection
        if collection is None:
            self._collection_name = (
                collection_name
                if collection_name is not None
                else get_settings().database.api_key_collection
            )

    @property
    def collection(self) -> Any:
        """Return the backing PyMongo collection for the current connection."""
        if self._explicit_collection is not None:
            return self._explicit_collection
        from q_guardian.database.client import get_db_client

        return get_db_client().database_sync[self._collection_name]

    def ensure_indexes(self) -> None:
        """Create the unique key_hash index and TTL index for expires_at."""
        try:
            self.collection.create_index(
                [("key_hash", 1)],
                name="key_hash_unique",
                unique=True,
            )
            self.collection.create_index(
                [("expires_at", 1)],
                name="expires_at_ttl",
                expireAfterSeconds=0,
            )
            self.collection.create_index(
                [("key_id", 1)],
                name="key_id_unique",
                unique=True,
            )
        except Exception as exc:
            logger.warning("api_key_index_creation_failed", error=str(exc))

    def add(self, record: APIKeyRecord) -> None:
        """Persist a new API key record.

        Raises:
            DatabaseError: If the write fails (including duplicate key_id or key_hash).
        """
        from pymongo.errors import PyMongoError

        try:
            document = _record_to_document(record)
            self.collection.insert_one(document)
        except DuplicateKeyError as exc:
            logger.warning("api_key_duplicate", key_id=record.key_id)
            raise DatabaseError(
                message="API key already exists",
                details={"operation": "insert", "reason": "duplicate"},
            ) from exc
        except PyMongoError as exc:
            logger.error("api_key_insert_failed", error=str(exc))
            raise DatabaseError(
                message="Failed to persist API key",
                details={"operation": "insert"},
            ) from exc

    def get_by_hash(self, key_hash: str) -> APIKeyRecord | None:
        """Return the record for a key hash, or None."""
        from pymongo.errors import PyMongoError

        try:
            document = self.collection.find_one(
                {"key_hash": key_hash},
                dict.fromkeys(("_id",), False),
            )
        except PyMongoError as exc:
            logger.error("api_key_query_failed", error=str(exc))
            raise DatabaseError(
                message="Failed to load API key",
                details={"operation": "get_by_hash"},
            ) from exc
        return _document_to_record(document) if document is not None else None

    def get_by_id(self, key_id: str) -> APIKeyRecord | None:
        """Return the record for a key ID, or None."""
        from pymongo.errors import PyMongoError

        try:
            document = self.collection.find_one(
                {"key_id": key_id},
                dict.fromkeys(("_id",), False),
            )
        except PyMongoError as exc:
            logger.error("api_key_query_failed", error=str(exc))
            raise DatabaseError(
                message="Failed to load API key",
                details={"operation": "get_by_id"},
            ) from exc
        return _document_to_record(document) if document is not None else None

    def update(self, record: APIKeyRecord) -> None:
        """Update an existing record (e.g., for revocation or last_used_at)."""
        from pymongo.errors import PyMongoError

        document = _record_to_document(record)
        try:
            self.collection.replace_one(
                {"key_id": record.key_id},
                document,
            )
        except PyMongoError as exc:
            logger.error("api_key_update_failed", error=str(exc))
            raise DatabaseError(
                message="Failed to update API key",
                details={"operation": "update"},
            ) from exc

    def list_all(self) -> list[APIKeyRecord]:
        """Return all records (for admin listing)."""
        from pymongo.errors import PyMongoError

        try:
            cursor = self.collection.find({}, dict.fromkeys(("_id",), False))
            documents = list(cursor)
        except PyMongoError as exc:
            logger.error("api_key_list_failed", error=str(exc))
            raise DatabaseError(
                message="Failed to list API keys",
                details={"operation": "list"},
            ) from exc
        return [_document_to_record(doc) for doc in documents]

    def delete(self, key_id: str) -> bool:
        """Delete a key by its ID; return True if deleted."""
        from pymongo.errors import PyMongoError

        try:
            result = self.collection.delete_one({"key_id": key_id})
        except PyMongoError as exc:
            logger.error("api_key_delete_failed", error=str(exc))
            raise DatabaseError(
                message="Failed to delete API key",
                details={"operation": "delete"},
            ) from exc
        return result.deleted_count == 1


def build_default_api_key_repository() -> APIKeyRepository:
    """Build the production API key repository (MongoDB-backed).

    Returns:
        A repository persisting to the configured MongoDB collection.
    """
    return SyncMongoAPIKeyRepository()


def build_test_api_key_repository() -> APIKeyRepository:
    """Build a test API key repository (in-memory)."""
    return InMemoryAPIKeyRepository()