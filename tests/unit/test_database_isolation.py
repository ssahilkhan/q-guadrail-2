"""Regression tests: the suite can never reach a non-test database (audit C1)."""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import pytest

from q_guardian.config.settings import get_settings

ROOT = Path(__file__).resolve().parents[2]
BLOCKED = "test database guard"
# Nothing listens here: a refusal must happen before any network traffic.
UNREACHABLE = "mongodb://127.0.0.1:27099"


def _python(code: str, **env: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, "-c", code],
        capture_output=True,
        text=True,
        cwd=ROOT,
        env={**os.environ, **env},
        timeout=180,
        check=False,
    )


@pytest.fixture(scope="session")
def database_seen_at_app_construction(app: object) -> str:
    """Session scope: resolved before any function-scoped fixture can run."""
    return get_settings().database.database


@pytest.fixture(scope="module")
def poisoned_settings_cache() -> None:
    """Leave production settings cached before the per-test fixtures run."""
    with pytest.MonkeyPatch.context() as patch:
        patch.setenv("MONGODB_DATABASE", "q_guardian")
        get_settings.cache_clear()
        assert get_settings().database.database == "q_guardian"


def test_app_is_built_against_the_test_database(
    database_seen_at_app_construction: str,
) -> None:
    assert database_seen_at_app_construction == "q_guardian_test"


def test_stale_cached_settings_are_discarded(poisoned_settings_cache: None) -> None:
    assert get_settings().database.database == "q_guardian_test"


def test_environment_is_set_by_importing_conftest_alone() -> None:
    """No fixture has run in the child: import order is all that protects it."""
    child_env = {k: v for k, v in os.environ.items() if not k.startswith("MONGODB_")}
    completed = subprocess.run(
        [
            sys.executable,
            "-c",
            "import tests.conftest\n"
            "from q_guardian.config.settings import get_settings\n"
            "print(get_settings().database.database)",
        ],
        capture_output=True,
        text=True,
        cwd=ROOT,
        env=child_env,
        timeout=180,
        check=False,
    )
    assert completed.returncode == 0, completed.stderr[-2000:]
    assert completed.stdout.strip().splitlines()[-1] == "q_guardian_test"


def test_pytest_refuses_a_production_database_configuration() -> None:
    completed = subprocess.run(
        [
            sys.executable,
            "-m",
            "pytest",
            "tests/unit/test_config.py",
            "-q",
            "-p",
            "no:cacheprovider",
        ],
        capture_output=True,
        text=True,
        cwd=ROOT,
        env={**os.environ, "MONGODB_DATABASE": "q_guardian"},
        timeout=180,
        check=False,
    )
    output = completed.stdout + completed.stderr
    assert completed.returncode != 0, output[-2000:]
    assert BLOCKED in output
    assert " passed" not in output


async def test_application_client_refuses_production_settings(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from q_guardian.database.client import MongoDBClient

    monkeypatch.setenv("MONGODB_DATABASE", "q_guardian")
    monkeypatch.setenv("MONGODB_URL", UNREACHABLE)
    monkeypatch.setenv("MONGODB_SERVER_SELECTION_TIMEOUT_MS", "200")
    get_settings.cache_clear()

    # BaseException on purpose: the app and fixtures wrap connect() in
    # `except Exception`, which must not be able to swallow the refusal.
    with pytest.raises(BaseException, match=BLOCKED) as caught:
        await MongoDBClient().connect()
    assert not isinstance(caught.value, Exception)


@pytest.mark.parametrize("name", ["q_guardian", "q_guardian_prod", "q_guardian_test_2", "db"])
def test_independent_pymongo_client_is_guarded(name: str) -> None:
    from pymongo import MongoClient

    client: MongoClient = MongoClient(UNREACHABLE, connect=False)
    try:
        for reach in (
            lambda: client[name],
            lambda: client.get_database(name),
            lambda: client.drop_database(name),
        ):
            with pytest.raises(BaseException, match=BLOCKED):
                reach()
    finally:
        client.close()


async def test_independent_motor_and_async_clients_are_guarded() -> None:
    from motor.motor_asyncio import AsyncIOMotorClient
    from pymongo import AsyncMongoClient

    motor = AsyncIOMotorClient(UNREACHABLE, connect=False)
    native: AsyncMongoClient = AsyncMongoClient(UNREACHABLE, connect=False)
    try:
        with pytest.raises(BaseException, match=BLOCKED):
            motor["q_guardian"]
        with pytest.raises(BaseException, match=BLOCKED):
            native["q_guardian"]
    finally:
        motor.close()
        await native.close()


def test_url_default_database_is_guarded() -> None:
    from pymongo import MongoClient

    client: MongoClient = MongoClient(f"{UNREACHABLE}/q_guardian", connect=False)
    try:
        with pytest.raises(BaseException, match=BLOCKED):
            client.get_default_database()
    finally:
        client.close()


@pytest.mark.parametrize(
    "name",
    ["q_guardian_test", "q_guardian_p3_0123456789ab", "q_guardian_p3_restart_0123456789", "admin"],
)
def test_isolated_databases_stay_usable(name: str) -> None:
    from pymongo import MongoClient

    client: MongoClient = MongoClient(UNREACHABLE, connect=False)
    try:
        assert client[name].name == name
    finally:
        client.close()


def test_subprocess_with_its_own_client_is_guarded() -> None:
    completed = _python(
        "from pymongo import MongoClient\n"
        f"MongoClient('{UNREACHABLE}', connect=False)['q_guardian']\n"
        "print('REACHED')"
    )
    assert completed.returncode != 0
    assert BLOCKED in completed.stderr
    assert "REACHED" not in completed.stdout


def test_subprocess_running_the_app_with_production_settings_is_guarded() -> None:
    completed = _python(
        "import asyncio\n"
        "from q_guardian.database.client import get_db_client\n"
        "asyncio.run(get_db_client().connect())\n"
        "print('REACHED')",
        MONGODB_DATABASE="q_guardian",
        MONGODB_URL=UNREACHABLE,
    )
    assert completed.returncode != 0
    assert BLOCKED in completed.stderr
    assert "REACHED" not in completed.stdout
