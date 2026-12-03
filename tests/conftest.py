"""Shared test configuration and fixtures for Q-Guardian.

Root conftest makes fixtures available to all test subdirectories.
"""

from __future__ import annotations

import asyncio
import contextlib
import os
import sys
from pathlib import Path
from typing import TYPE_CHECKING, Any

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient

_DB_GUARD_DIR = str(Path(__file__).resolve().parent / "db_guard")
sys.path.insert(0, _DB_GUARD_DIR)

import qg_test_db_guard  # noqa: E402

from q_guardian.config.settings import get_settings  # noqa: E402

if TYPE_CHECKING:
    from collections.abc import AsyncGenerator

if sys.platform == "win32":
    asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())

# A shell pointed at a real database is a mistake to report, not to override.
_configured_database = os.environ.get("MONGODB_DATABASE")
if _configured_database and not qg_test_db_guard.is_isolated(_configured_database):
    pytest.exit(qg_test_db_guard.refusal(_configured_database), returncode=4)

_TEST_ENVIRONMENT = {
    "ENVIRONMENT": "testing",
    "DEBUG": "true",
    "MONGODB_URL": "mongodb://localhost:27018",
    "MONGODB_DATABASE": "q_guardian_test",
}


def _apply_test_environment() -> None:
    os.environ.update(_TEST_ENVIRONMENT)
    get_settings.cache_clear()


# At import, not in a fixture: session fixtures such as `app`, and module-level
# probes in test files, run before any function-scoped fixture.
qg_test_db_guard.install()
os.environ["PYTHONPATH"] = os.pathsep.join(
    [_DB_GUARD_DIR]
    + [
        entry
        for entry in os.environ.get("PYTHONPATH", "").split(os.pathsep)
        if entry and entry != _DB_GUARD_DIR
    ]
)
_apply_test_environment()


@pytest.fixture(autouse=True)
def _set_test_environment() -> None:
    """Give every test the test environment and an empty settings cache."""
    _apply_test_environment()
    yield
    _apply_test_environment()


def _model_bundle_missing() -> str | None:
    """Why the git-ignored runtime ML bundle is unusable here, or None when it is present."""
    from q_guardian.ml.detectors.hybrid_evaluator import default_model_dir

    model_dir = default_model_dir()
    missing = [
        name
        for name in ("hybrid_evaluator.joblib", "params.json")
        if not (model_dir / name).is_file()
    ]
    return f"{', '.join(missing)} not found in {model_dir}" if missing else None


def pytest_collection_modifyitems(config: pytest.Config, items: list[pytest.Item]) -> None:
    """Skip ``requires_model_bundle`` tests on a checkout without the bundle (P7-T1).

    The bundle is a git-ignored generated artifact, so a fresh clone cannot run these tests. They
    skip with a reason naming the provisioning script. ``QGUARDIAN_REQUIRE_MODEL_BUNDLE=1`` (CI,
    release verification) leaves them in place, so a missing bundle fails loudly.
    """
    marked = [item for item in items if item.get_closest_marker("requires_model_bundle")]
    if not marked or os.environ.get("QGUARDIAN_REQUIRE_MODEL_BUNDLE") == "1":
        return
    problem = _model_bundle_missing()
    if problem is None:
        return
    skip = pytest.mark.skip(
        reason=(
            f"runtime ML bundle not provisioned ({problem}); run "
            "`python -m scripts.ops.provision_model_bundle --source <dir>` or set "
            "QGUARDIAN_REQUIRE_MODEL_BUNDLE=1 to fail instead"
        )
    )
    for item in marked:
        item.add_marker(skip)


@pytest.fixture(scope="session")
def anyio_backend() -> str:
    """Specify the async backend for pytest-asyncio.

    Returns:
        The async backend name.
    """
    return "asyncio"


@pytest.fixture(scope="session")
def app() -> Any:
    """Create a FastAPI application for testing.

    Returns:
        The configured FastAPI application instance.
    """
    from q_guardian.api.app import create_app

    return create_app()


@pytest_asyncio.fixture(scope="function")
async def client(app: Any) -> AsyncGenerator[AsyncClient, None]:
    """Create an async HTTP test client.

    Provides an httpx AsyncClient connected to the FastAPI app
    for making test HTTP requests. The client is unauthenticated;
    use ``authorized_client`` for protected endpoints.

    ASGITransport does not run FastAPI lifespan events, so a MongoDB
    client bound to this test's event loop is connected explicitly.
    Endpoints surface structured 503 errors when no server is reachable.

    Yields:
        AsyncClient instance connected to the test application.
    """
    from q_guardian.database import client as db_client_module

    # Motor clients bind to one event loop; reset the singleton so every
    # test gets a client attached to its own loop.
    await db_client_module.get_db_client().disconnect()
    db_client_module._client_instance = None
    database = db_client_module.get_db_client()
    with contextlib.suppress(Exception):
        await database.connect()

    transport = ASGITransport(app=app)
    try:
        async with AsyncClient(transport=transport, base_url="http://test") as ac:
            yield ac
    finally:
        await database.disconnect()
        db_client_module._client_instance = None


@pytest.fixture
def in_memory_token_blocklist(monkeypatch: pytest.MonkeyPatch) -> None:
    """Back token revocation with the in-memory test double.

    Revocation checks fail closed, so JWT requests need a store that answers.
    Opt in per module; deliberately not autouse, so tests that exercise
    real MongoDB revocation keep the production repository.
    """
    from q_guardian.security import auth
    from q_guardian.security.token_blocklist import (
        InMemoryTokenBlocklistRepository,
        TokenBlocklistService,
    )

    monkeypatch.setattr(
        auth, "_token_blocklist_instance", TokenBlocklistService(InMemoryTokenBlocklistRepository())
    )


@pytest.fixture
def in_memory_api_key_service(monkeypatch: pytest.MonkeyPatch) -> None:
    """Back API keys with the in-memory test double.

    The application singleton persists to MongoDB. Opt in per module, like
    ``in_memory_token_blocklist``.
    """
    from q_guardian.security import auth

    monkeypatch.setattr(
        auth,
        "_api_key_service_instance",
        auth.APIKeyService(repository=auth.build_test_api_key_repository()),
    )


@pytest_asyncio.fixture(scope="function")
async def auth_headers() -> dict[str, str]:
    """Bearer headers carrying a valid JWT access token."""
    from q_guardian.security.auth import get_jwt_service

    token = await get_jwt_service().create_access_token(
        {"sub": "integration-tester", "roles": ["admin"]}
    )
    return {"Authorization": f"Bearer {token}"}


@pytest_asyncio.fixture(scope="function")
async def authorized_client(
    client: AsyncClient, auth_headers: dict[str, str]
) -> AsyncGenerator[AsyncClient, None]:
    """HTTP test client pre-configured with valid JWT credentials."""
    client.headers.update(auth_headers)
    yield client


@pytest.fixture
def api_key_headers(in_memory_api_key_service: None) -> dict[str, str]:
    """Headers carrying a freshly provisioned, valid API key."""
    from q_guardian.config.settings import get_settings
    from q_guardian.security.auth import get_api_key_service

    raw_key, _record = get_api_key_service().generate_api_key(
        name="integration", owner="tests", roles=["service"]
    )
    return {get_settings().security.api_key_header: raw_key}


@pytest.fixture
def settings() -> Any:
    """Get application settings for testing.

    Returns:
        The composite settings object.
    """
    from q_guardian.config.settings import get_settings

    return get_settings()


@pytest.fixture
def sample_uuid() -> str:
    """Generate a sample UUID for testing.

    Returns:
        A UUID v4 string.
    """
    from q_guardian.utils.uuid_utils import generate_uuid

    return generate_uuid()


@pytest.fixture
def sample_correlation_id() -> str:
    """Generate a sample correlation ID for testing.

    Returns:
        A 12-character correlation ID string.
    """
    from q_guardian.utils.uuid_utils import generate_correlation_id

    return generate_correlation_id()


@pytest.fixture(autouse=True)
def _fresh_rate_limit_service(monkeypatch: pytest.MonkeyPatch) -> None:
    """Give each test its own rate-limit counters (registration is limited per IP)."""
    from q_guardian.security import auth

    monkeypatch.setattr(auth, "_rate_limit_service_instance", None)
