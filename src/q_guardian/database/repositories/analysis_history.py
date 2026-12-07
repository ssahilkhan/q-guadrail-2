"""Analysis scan history repository.

Replaces the previous in-memory ``deque`` history with a persistent
MongoDB-backed store. Records are the JSON-safe analysis payloads
produced by :class:`q_guardian.ml.plugin.ThreatAnalysisPlugin`.

Ordering contract (preserved from the deque implementation): the most
recent record comes first, and at most :data:`MAX_HISTORY` records are
retained/returned.

An internal ``created_at`` timestamp is stored alongside each record to
provide stable sort order across process restarts; it is projected out
of every read so documents round-trip exactly as they were handed in.
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import TYPE_CHECKING, Any, Protocol, runtime_checkable

import structlog

if TYPE_CHECKING:
    from motor.motor_asyncio import AsyncIOMotorCollection

logger = structlog.get_logger("database.repositories.analysis_history")

#: Maximum number of history entries retained and returned (mirrors the
#: previous ``deque(maxlen=...)`` bound).
MAX_HISTORY = 200

#: Fields written internally for ordering/metadata but never returned.
_INTERNAL_FIELDS = ("_id", "created_at")


@runtime_checkable
class AnalysisHistoryRepository(Protocol):
    """Persistence interface for the bounded analysis scan history."""

    async def ensure_indexes(self) -> None:
        """Create supporting indexes (best-effort, idempotent)."""
        ...

    async def add(self, record: dict[str, Any]) -> None:
        """Persist a single analysis result (newest entry)."""
        ...

    async def list_recent(self, user_id: str | None = None, is_admin: bool = False) -> list[dict[str, Any]]:
        """Return up to MAX_HISTORY records, most recent first.

        Args:
            user_id: If provided and not admin, only return records owned by this user.
            is_admin: If True, return all records regardless of ownership.
        """
        ...

    async def get_by_id(self, analysis_id: str, user_id: str | None = None, is_admin: bool = False) -> dict[str, Any] | None:
        """Return a single record by its analysis ID, or None.

        Args:
            analysis_id: The analysis ID to retrieve.
            user_id: If provided and not admin, only return the record if owned by this user.
            is_admin: If True, return the record regardless of ownership.
        """
        ...

    async def count_total(self) -> int:
        """Return the total number of records in the store (unbounded)."""
        ...

    async def decision_distribution(self) -> dict[str, int]:
        """Return decision counts across all stored records."""
        ...


def _as_utc(value: Any) -> Any:
    """Re-attach UTC to the naive datetimes PyMongo returns, at any depth.

    Records are written with aware UTC timestamps, but BSON dates carry no zone and the shared
    client is not ``tz_aware``, so they came back naive and were serialised without a UTC
    marker; the console then shifted them by the browser's offset (P7-D4).
    """
    if isinstance(value, datetime):
        return value.replace(tzinfo=UTC) if value.tzinfo is None else value
    if isinstance(value, dict):
        return {key: _as_utc(item) for key, item in value.items()}
    if isinstance(value, list):
        return [_as_utc(item) for item in value]
    return value


def _strip_internal(document: dict[str, Any]) -> dict[str, Any]:
    """Return a copy of the document without internal fields, with UTC-aware datetimes."""
    return {key: _as_utc(value) for key, value in document.items() if key not in _INTERNAL_FIELDS}


class MongoAnalysisHistoryRepository:
    """MongoDB-backed analysis history repository.

    The collection is resolved lazily through the shared
    :class:`~q_guardian.database.client.MongoDBClient` singleton so this
    object can be constructed before the application lifespan has
    connected to MongoDB (e.g., at module import time).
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
                ``MONGODB_HISTORY_COLLECTION`` setting.
        """
        self._explicit_collection = collection
        if collection is None:
            from q_guardian.config.settings import get_settings

            self._collection_name = (
                collection_name
                if collection_name is not None
                else get_settings().database.history_collection
            )

    @property
    def collection(self) -> AsyncIOMotorCollection[Any]:
        """Return the backing Motor collection for the current connection."""
        if self._explicit_collection is not None:
            return self._explicit_collection
        from q_guardian.database.client import get_db_client

        return get_db_client().get_collection(self._collection_name)

    async def ensure_indexes(self) -> None:
        """Create supporting indexes (best-effort, idempotent).

        Called during application startup; failures are logged and do
        not prevent startup because queries remain correct without the
        index, just slower.
        """
        try:
            await self.collection.create_index(
                [("created_at", -1), ("_id", -1)], name="created_at_desc"
            )
            # User-scoped query index for G-04 cross-user data exposure fix
            await self.collection.create_index(
                [("user_id", 1), ("created_at", -1)], name="user_id_created_at_desc"
            )
        except Exception as exc:
            logger.warning("history_index_creation_failed", error=str(exc))

    async def add(self, record: dict[str, Any]) -> None:
        """Persist one analysis result.

        Args:
            record: The JSON-safe analysis payload produced by the scan
                pipeline.

        Raises:
            DatabaseError: If the write fails. Callers decide how to
                surface the failure — production never falls back to an
                in-memory store.
        """
        from pymongo.errors import PyMongoError

        from q_guardian.exceptions.base import DatabaseError

        document = {**record, "created_at": datetime.now(UTC)}
        try:
            await self.collection.insert_one(document)
        except PyMongoError as exc:
            logger.error("history_insert_failed", error=str(exc))
            raise DatabaseError(
                message="Failed to persist analysis history",
                details={"operation": "insert"},
            ) from exc

    async def list_recent(self, user_id: str | None = None, is_admin: bool = False) -> list[dict[str, Any]]:
        """Return up to MAX_HISTORY records, most recent first.

        Ordering uses ``created_at`` descending with ``_id`` descending
        as tiebreaker, which reproduces the previous newest-first deque
        behavior across restarts.

        Args:
            user_id: If provided and not admin, only return records owned by this user.
            is_admin: If True, return all records regardless of ownership.

        Raises:
            DatabaseError: If the query fails.
        """
        from pymongo.errors import PyMongoError

        from q_guardian.exceptions.base import DatabaseError

        try:
            # Build query filter
            query: dict[str, Any] = {}
            if user_id is not None and not is_admin:
                # Only return records owned by this user, or records with no user_id (legacy)
                # are excluded from user-scoped queries
                query["user_id"] = user_id

            cursor = (
                self.collection.find(query, dict.fromkeys(_INTERNAL_FIELDS, False))
                .sort([("created_at", -1), ("_id", -1)])
                .limit(MAX_HISTORY)
            )
            documents = await cursor.to_list(length=MAX_HISTORY)
        except PyMongoError as exc:
            logger.error("history_query_failed", error=str(exc))
            raise DatabaseError(
                message="Failed to load analysis history",
                details={"operation": "list"},
            ) from exc
        return [_strip_internal(doc) for doc in documents]

    async def get_by_id(self, analysis_id: str, user_id: str | None = None, is_admin: bool = False) -> dict[str, Any] | None:
        """Return one record by analysis ID, or None when unknown.

        Args:
            analysis_id: The analysis ID to retrieve.
            user_id: If provided and not admin, only return the record if owned by this user.
            is_admin: If True, return the record regardless of ownership.

        Raises:
            DatabaseError: If the query fails.
        """
        from pymongo.errors import PyMongoError

        from q_guardian.exceptions.base import DatabaseError

        try:
            # Build query filter
            query: dict[str, Any] = {"analysis_id": analysis_id}
            if user_id is not None and not is_admin:
                query["user_id"] = user_id

            document = await self.collection.find_one(
                query,
                dict.fromkeys(_INTERNAL_FIELDS, False),
            )
        except PyMongoError as exc:
            logger.error("history_get_failed", error=str(exc))
            raise DatabaseError(
                message="Failed to load analysis record",
                details={"operation": "get"},
            ) from exc
        return _strip_internal(document) if document is not None else None

    async def count_total(self) -> int:
        """Return the total number of records in the store (unbounded)."""
        from pymongo.errors import PyMongoError

        from q_guardian.exceptions.base import DatabaseError

        try:
            return await self.collection.count_documents({})
        except PyMongoError as exc:
            logger.error("history_count_failed", error=str(exc))
            raise DatabaseError(
                message="Failed to count analysis history",
                details={"operation": "count"},
            ) from exc

    async def decision_distribution(self) -> dict[str, int]:
        """Return decision counts across all stored records."""
        from pymongo.errors import PyMongoError

        from q_guardian.exceptions.base import DatabaseError

        try:
            pipeline = [
                {"$group": {"_id": "$decision", "count": {"$sum": 1}}},
            ]
            cursor = self.collection.aggregate(pipeline)
            result = {}
            async for doc in cursor:
                decision = (doc.get("_id") or "unknown").lower()
                result[decision] = doc["count"]
            return {
                "blocked": result.get("block", 0),
                "review": result.get("review", 0),
                "warn": result.get("warn", 0),
                "allowed": result.get("allow", 0),
            }
        except PyMongoError as exc:
            logger.error("history_decision_dist_failed", error=str(exc))
            raise DatabaseError(
                message="Failed to compute decision distribution",
                details={"operation": "decision_distribution"},
            ) from exc


class InMemoryAnalysisHistoryRepository:
    """Bounded in-memory history — TEST DOUBLE ONLY.

    Replicates the original ``deque(maxlen=MAX_HISTORY)`` semantics so
    unit tests can exercise service behavior without MongoDB. This class
    must NEVER be wired into the production application: Phase 3's goal
    is durable history.
    """

    def __init__(self, history_limit: int = MAX_HISTORY) -> None:
        """Initialize an empty bounded store.

        Args:
            history_limit: Maximum number of retained records.
        """
        self._records: list[dict[str, Any]] = []
        self._history_limit = history_limit

    async def ensure_indexes(self) -> None:
        """No-op: an in-memory store needs no indexes."""
        return None

    async def add(self, record: dict[str, Any]) -> None:
        """Store a record, evicting the oldest beyond the limit."""
        self._records.insert(0, dict(record))
        del self._records[self._history_limit :]

    async def list_recent(self, user_id: str | None = None, is_admin: bool = False) -> list[dict[str, Any]]:
        """Return the bounded history, most recent first."""
        records = self._records
        if user_id is not None and not is_admin:
            records = [r for r in records if r.get("user_id") == user_id]
        return [dict(record) for record in records]

    async def get_by_id(self, analysis_id: str, user_id: str | None = None, is_admin: bool = False) -> dict[str, Any] | None:
        """Return one record by analysis ID, or None."""
        for r in self._records:
            if r.get("analysis_id") == analysis_id:
                if user_id is not None and not is_admin:
                    if r.get("user_id") != user_id:
                        return None
                return dict(r)
        return None

    async def count_total(self) -> int:
        """Return the total number of records in the store (unbounded)."""
        return len(self._records)

    async def decision_distribution(self) -> dict[str, int]:
        """Return decision counts across all stored records."""
        result = {"blocked": 0, "review": 0, "warn": 0, "allowed": 0}
        for record in self._records:
            decision = (record.get("decision") or "unknown").lower()
            if decision == "block":
                result["blocked"] += 1
            elif decision == "review":
                result["review"] += 1
            elif decision == "warn":
                result["warn"] += 1
            elif decision == "allow":
                result["allowed"] += 1
        return result


def build_default_history_repository() -> AnalysisHistoryRepository:
    """Build the production history repository (MongoDB-backed).

    Returns:
        A repository persisting to the configured MongoDB collection.
    """
    return MongoAnalysisHistoryRepository()
