"""MongoDB client manager for Q-Guardian.

Uses Motor (async MongoDB driver) with connection pooling,
lifecycle management, and health checking.
Also provides a synchronous PyMongo client for sync operations.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

import structlog
import pymongo
from motor.motor_asyncio import AsyncIOMotorClient, AsyncIOMotorDatabase

from q_guardian.config.settings import get_settings, is_production_environment
from q_guardian.secret_management.wiring import get_secret_manager

if TYPE_CHECKING:
    from collections.abc import AsyncGenerator

    from motor.motor_asyncio import AsyncIOMotorCollection
    from pymongo.collection import Collection

    from q_guardian.secret_management.manager import SecretManager

logger = structlog.get_logger("database.client")


def _redact_url(url: str) -> str:
    """Return a URL with any embedded credentials replaced.

    Args:
        url: The raw connection URL.

    Returns:
        A log-safe URL; credentials never reach logs or errors.
    """
    if "://" not in url:
        return "<redacted>"
    scheme, rest = url.split("://", 1)
    if "@" in rest:
        _, host = rest.rsplit("@", 1)
        return f"{scheme}://***@{host}"
    return f"{scheme}://{rest}"


class MongoDBClient:
    """Async MongoDB client wrapper with connection pooling.

    Manages the lifecycle of a Motor async client and provides
    convenient access to databases and collections.
    Also provides a synchronous PyMongo client for sync operations.
    """

    def __init__(self, secrets: SecretManager | None = None) -> None:
        """Initialize the MongoDB client from application settings.

        Args:
            secrets: Source of ``MONGODB_URL``. Defaults to the application
                manager, resolved at connect time.
        """
        self._client: AsyncIOMotorClient[Any] | None = None
        self._database: AsyncIOMotorDatabase[Any] | None = None
        self._sync_client: pymongo.MongoClient[Any] | None = None
        self._sync_database: pymongo.database.Database[Any] | None = None
        self._settings = get_settings()
        self._secrets = secrets

    def _resolve_url(self) -> str:
        """Return the connection URL; production never uses the settings default."""
        manager = self._secrets or get_secret_manager()
        secret = manager.get_optional("MONGODB_URL", consumer="database.mongo")
        if secret is None:
            if is_production_environment():
                manager.get("MONGODB_URL", consumer="database.mongo")  # raises, audited
            return self._settings.database.url
        return secret.value.get_secret_value()

    async def connect(self) -> None:
        """Establish connection to MongoDB (async and sync)."""
        if self._client is not None:
            logger.info("mongodb_already_connected")
            return

        url = self._resolve_url()
        logger.info(
            "mongodb_connecting",
            url=_redact_url(url),
            database=self._settings.database.database,
        )

        self._client = AsyncIOMotorClient(url, **self._settings.database.client_kwargs)
        self._database = self._client[self._settings.database.database]

        # Also create synchronous PyMongo client
        self._sync_client = pymongo.MongoClient(url, **self._settings.database.client_kwargs)
        self._sync_database = self._sync_client[self._settings.database.database]

        await self._client.admin.command("ping")
        logger.info("mongodb_connected", database=self._settings.database.database)

    async def disconnect(self) -> None:
        """Close the MongoDB connections (async and sync)."""
        if self._client is not None:
            self._client.close()
            self._client = None
            self._database = None
        if self._sync_client is not None:
            self._sync_client.close()
            self._sync_client = None
            self._sync_database = None
        logger.info("mongodb_disconnected")

    @property
    def client(self) -> AsyncIOMotorClient[Any]:
        """Return the raw Motor client.

        Raises:
            RuntimeError: If the client is not connected.
        """
        if self._client is None:
            msg = "MongoDB client is not connected. Call connect() first."
            raise RuntimeError(msg)
        return self._client

    @property
    def database(self) -> AsyncIOMotorDatabase[Any]:
        """Return the application database instance (async).

        Raises:
            RuntimeError: If the client is not connected.
        """
        if self._database is None:
            msg = "MongoDB client is not connected. Call connect() first."
            raise RuntimeError(msg)
        return self._database

    @property
    def database_sync(self) -> pymongo.database.Database[Any]:
        """Return the application database instance (sync).

        Raises:
            RuntimeError: If the client is not connected.
        """
        if self._sync_database is None:
            msg = "MongoDB client is not connected. Call connect() first."
            raise RuntimeError(msg)
        return self._sync_database

    def get_collection(self, name: str) -> AsyncIOMotorCollection[Any]:
        """Get a collection by name from the application database (async).

        Args:
            name: The collection name.

        Returns:
            The Motor collection object.
        """
        return self.database[name]

    def get_collection_sync(self, name: str) -> Any:
        """Get a synchronous PyMongo collection by name.

        Args:
            name: The collection name.

        Returns:
            The PyMongo collection object.
        """
        if self._sync_client is None:
            msg = "MongoDB client is not connected. Call connect() first."
            raise RuntimeError(msg)
        return self._sync_database[name]

    async def ping(self) -> bool:
        """Ping the MongoDB server to verify connectivity.

        Returns:
            True if the server responds, False otherwise.
        """
        try:
            await self.client.admin.command("ping")
            return True
        except Exception:
            return False


_client_instance: MongoDBClient | None = None


def get_db_client() -> MongoDBClient:
    """Get or create the singleton MongoDB client instance.

    Returns:
        The singleton MongoDBClient instance.
    """
    global _client_instance
    if _client_instance is None:
        _client_instance = MongoDBClient()
    return _client_instance


async def get_database() -> AsyncGenerator[AsyncIOMotorDatabase[Any], None]:
    """FastAPI dependency that provides the database instance.

    Yields:
        The application database.
    """
    client = get_db_client()
    yield client.database
