"""The secret manager is wired into the application and its consumers."""

from __future__ import annotations

import json
from typing import TYPE_CHECKING, Any

import pytest
from pydantic import ValidationError
from structlog.testing import capture_logs

from q_guardian.config.settings import DatabaseSettings, SecuritySettings, get_settings
from q_guardian.database import client as db_client_module
from q_guardian.database import health as health_module
from q_guardian.ml.datasets.auth import AuthConfig, create_auth_resolver
from q_guardian.ml.datasets.huggingface_loader import HuggingFaceLoader
from q_guardian.secret_management import (
    Secret,
    SecretAccessDeniedError,
    SecretConfigurationError,
    SecretManager,
    SecretNotFoundError,
    SecretProviderError,
    wiring,
)
from q_guardian.security import auth
from q_guardian.security.auth import APIKeyService, AuthenticationService, JWTService

if TYPE_CHECKING:
    from collections.abc import Iterator
    from pathlib import Path

JWT_VALUE = "wired-jwt-secret-0123456789-0123456789"
HF_VALUE = "hf_wiredTokenSentinel0123456789"
URL_VALUE = "mongodb://svc:wired-db-password@127.0.0.1:27099"
PLACEHOLDER = "change-me-to-a-random-secret-key"
SECRET_ENV = ("SECRET_KEY", "MONGODB_URL", "AUTH_USERS", "API_KEYS", "HF_TOKEN")


class FakeProvider:
    name = "fake"

    def __init__(self, **values: str) -> None:
        self.values = values
        self.requested: list[str] = []
        self.closed = False

    def fetch(self, name: str) -> Secret:
        from pydantic import SecretStr

        self.requested.append(name)
        if name not in self.values:
            raise SecretNotFoundError(f"Secret '{name}' is not set")
        return Secret(name=name, value=SecretStr(self.values[name]))

    def close(self) -> None:
        self.closed = True


class BrokenProvider(FakeProvider):
    def fetch(self, name: str) -> Secret:
        raise SecretProviderError("provider unreachable")


def _manager(provider: FakeProvider) -> SecretManager:
    return SecretManager(provider, grants=wiring.GRANTS)


@pytest.fixture(autouse=True)
def _clean_wiring(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Iterator[None]:
    """No inherited secrets, no repository .env, no cached manager or singletons."""
    for name in (*SECRET_ENV, "SECRETS_PROVIDER", "APP_ENVIRONMENT"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.chdir(tmp_path)
    get_settings.cache_clear()
    wiring.set_secret_manager(None)
    auth.reset_auth_singletons()
    yield
    wiring.set_secret_manager(None)
    auth.reset_auth_singletons()


def _production(monkeypatch: pytest.MonkeyPatch, **env: str) -> None:
    monkeypatch.setenv("ENVIRONMENT", "production")
    monkeypatch.setenv("DEBUG", "false")
    monkeypatch.setenv("APP_DEBUG", "false")
    monkeypatch.setenv("ALLOWED_HOSTS", '["app.example.com"]')
    for name, value in env.items():
        monkeypatch.setenv(name, value)
    get_settings.cache_clear()


# -- composition root ---------------------------------------------------------


@pytest.mark.parametrize(
    ("consumer", "name"),
    [
        ("auth.jwt", "SECRET_KEY"),
        ("auth.bootstrap", "AUTH_USERS"),
        ("auth.bootstrap", "API_KEYS"),
        ("database.mongo", "MONGODB_URL"),
        ("ml.datasets", "HF_TOKEN"),
    ],
)
def test_each_consumer_is_granted_its_secret(
    monkeypatch: pytest.MonkeyPatch, consumer: str, name: str
) -> None:
    monkeypatch.setenv(name, "value-for-" + name)
    secret = wiring.build_secret_manager().get(name, consumer=consumer)
    assert secret.value.get_secret_value() == "value-for-" + name


@pytest.mark.parametrize(
    ("consumer", "name"),
    [
        ("ml.datasets", "SECRET_KEY"),
        ("auth.jwt", "MONGODB_URL"),
        ("database.mongo", "AUTH_USERS"),
        ("auth.bootstrap", "HF_TOKEN"),
        ("unknown", "SECRET_KEY"),
    ],
)
def test_other_consumers_are_denied(
    monkeypatch: pytest.MonkeyPatch, consumer: str, name: str
) -> None:
    monkeypatch.setenv(name, "x" * 40)
    with pytest.raises(SecretAccessDeniedError):
        wiring.build_secret_manager().get(name, consumer=consumer)


def test_dotenv_file_works_outside_production(tmp_path: Path) -> None:
    (tmp_path / ".env").write_text(f"SECRET_KEY={JWT_VALUE}\n", encoding="utf-8")
    secret = wiring.get_secret_manager().get("SECRET_KEY", consumer="auth.jwt")
    assert secret.value.get_secret_value() == JWT_VALUE


def test_process_environment_wins_over_dotenv(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    (tmp_path / ".env").write_text("SECRET_KEY=from-file\n", encoding="utf-8")
    monkeypatch.setenv("SECRET_KEY", JWT_VALUE)
    secret = wiring.get_secret_manager().get("SECRET_KEY", consumer="auth.jwt")
    assert secret.value.get_secret_value() == JWT_VALUE


def test_lazy_accessor_has_no_fallback_in_production(monkeypatch: pytest.MonkeyPatch) -> None:
    _production(monkeypatch, SECRET_KEY=JWT_VALUE)
    with pytest.raises(SecretConfigurationError, match="SECRETS_PROVIDER"):
        wiring.get_secret_manager()


def test_close_secret_manager_closes_the_provider() -> None:
    provider = FakeProvider(SECRET_KEY=JWT_VALUE)
    manager = _manager(provider)
    wiring.set_secret_manager(manager)
    manager.get("SECRET_KEY", consumer="auth.jwt")
    wiring.close_secret_manager()
    assert provider.closed
    assert wiring.get_secret_manager() is not manager


def test_closed_environment_provider_serves_nothing(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("SECRET_KEY", JWT_VALUE)
    manager = wiring.build_secret_manager()
    manager.get("SECRET_KEY", consumer="auth.jwt")
    manager.close()
    with pytest.raises(SecretNotFoundError):
        manager.get("SECRET_KEY", consumer="auth.jwt")


# -- auth.jwt -----------------------------------------------------------------


def test_jwt_service_signs_with_the_injected_secret() -> None:
    service = JWTService(secrets=_manager(FakeProvider(SECRET_KEY=JWT_VALUE)))
    assert service._secret_key == JWT_VALUE


def test_jwt_service_uses_the_composition_root_by_default() -> None:
    wiring.set_secret_manager(_manager(FakeProvider(SECRET_KEY=JWT_VALUE)))
    assert auth.get_jwt_service()._secret_key == JWT_VALUE


def test_jwt_development_default_survives_outside_production() -> None:
    service = JWTService(secrets=_manager(FakeProvider()))
    assert service._secret_key == get_settings().security.secret_key


def test_jwt_has_no_settings_fallback_in_production(monkeypatch: pytest.MonkeyPatch) -> None:
    _production(monkeypatch, SECRET_KEY=JWT_VALUE)
    with pytest.raises(SecretNotFoundError):
        JWTService(secrets=_manager(FakeProvider()))


def test_jwt_rejects_the_placeholder_from_a_provider_in_production(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from q_guardian.exceptions.base import SecurityError

    _production(monkeypatch, SECRET_KEY=JWT_VALUE)
    with pytest.raises(SecurityError):
        JWTService(secrets=_manager(FakeProvider(SECRET_KEY=PLACEHOLDER)))


def test_jwt_provider_failure_does_not_fall_back() -> None:
    with pytest.raises(SecretProviderError):
        JWTService(secrets=_manager(BrokenProvider()))


# -- auth.bootstrap -----------------------------------------------------------


def test_users_are_bootstrapped_from_the_injected_manager() -> None:
    users = json.dumps({"wired": {"password_hash": "x", "roles": ["admin"]}})
    service = AuthenticationService(secrets=_manager(FakeProvider(AUTH_USERS=users)))
    assert service.users_configured
    assert list(service._users) == ["wired"]


def test_users_do_not_bypass_the_manager(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("AUTH_USERS", json.dumps({"env": {"password_hash": "x"}}))
    service = AuthenticationService(secrets=_manager(FakeProvider()))
    assert not service.users_configured


async def test_api_keys_are_bootstrapped_from_the_injected_manager() -> None:
    service = APIKeyService(secrets=_manager(FakeProvider(API_KEYS="qg_wired_raw_key")))
    assert APIKeyService._hash_key("qg_wired_raw_key") in service._store


def test_api_keys_do_not_bypass_the_manager(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("API_KEYS", "qg_env_raw_key")
    service = APIKeyService(secrets=_manager(FakeProvider()))
    assert not service._store


# -- database.mongo -----------------------------------------------------------


class _StopBeforeNetworkError(Exception):
    pass


def _capture_mongo_url(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    seen: list[str] = []

    def fake_client(url: str, **_: Any) -> Any:
        seen.append(url)
        raise _StopBeforeNetworkError

    monkeypatch.setattr(db_client_module, "AsyncIOMotorClient", fake_client)
    return seen


async def test_mongo_connects_with_the_managed_url_without_logging_it(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    seen = _capture_mongo_url(monkeypatch)
    manager = _manager(FakeProvider(MONGODB_URL=URL_VALUE))
    with capture_logs() as logs, pytest.raises(_StopBeforeNetworkError):
        await db_client_module.MongoDBClient(secrets=manager).connect()
    assert seen == [URL_VALUE]
    assert "wired-db-password" not in str(logs)


async def test_mongo_has_no_default_url_in_production(monkeypatch: pytest.MonkeyPatch) -> None:
    seen = _capture_mongo_url(monkeypatch)
    _production(monkeypatch, SECRET_KEY=JWT_VALUE)
    with pytest.raises(SecretNotFoundError):
        await db_client_module.MongoDBClient(secrets=_manager(FakeProvider())).connect()
    assert seen == []


# -- ml.datasets --------------------------------------------------------------


def test_hf_token_consumers_read_through_the_manager(monkeypatch: pytest.MonkeyPatch) -> None:
    from q_guardian.api.services import dataset_service
    from q_guardian.benchmark.download import DatasetDownloader

    monkeypatch.setenv("HF_TOKEN", "hf_environment_token_must_not_win")
    wiring.set_secret_manager(_manager(FakeProvider(HF_TOKEN=HF_VALUE)))
    assert AuthConfig.from_env().hf_token == HF_VALUE
    assert AuthConfig.from_config(None).hf_token == HF_VALUE
    assert create_auth_resolver().token == HF_VALUE
    assert DatasetDownloader().token == HF_VALUE
    assert HuggingFaceLoader()._token == HF_VALUE
    assert dataset_service._resolver().token == HF_VALUE


def test_cli_token_resolution_reads_through_the_manager() -> None:
    from q_guardian import cli
    from q_guardian.training.config import TrainingPipelineConfig

    wiring.set_secret_manager(_manager(FakeProvider(HF_TOKEN=HF_VALUE)))
    assert cli._resolve_token(TrainingPipelineConfig()) == HF_VALUE


def test_explicit_hf_token_still_wins_over_the_manager() -> None:
    wiring.set_secret_manager(_manager(FakeProvider(HF_TOKEN=HF_VALUE)))
    assert AuthConfig.from_config("hf_explicit").hf_token == "hf_explicit"


def test_missing_hf_token_is_optional() -> None:
    wiring.set_secret_manager(_manager(FakeProvider()))
    assert AuthConfig.from_env().hf_token is None


def test_custom_token_variable_is_not_read_in_production(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("CUSTOM_HF_TOKEN", HF_VALUE)
    assert AuthConfig.from_env("CUSTOM_HF_TOKEN").hf_token == HF_VALUE
    _production(monkeypatch, SECRET_KEY=JWT_VALUE)
    with pytest.raises(SecretConfigurationError):
        AuthConfig.from_env("CUSTOM_HF_TOKEN")


# -- redaction ----------------------------------------------------------------


def test_reprs_do_not_contain_secret_values() -> None:
    assert HF_VALUE not in repr(AuthConfig(hf_token=HF_VALUE))
    assert JWT_VALUE not in repr(SecuritySettings(SECRET_KEY=JWT_VALUE, secret_key=JWT_VALUE))
    assert "wired-db-password" not in repr(DatabaseSettings(url=URL_VALUE))


async def test_health_result_does_not_echo_exception_text(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def explode() -> Any:
        raise RuntimeError(f"bad connection string {URL_VALUE}")

    monkeypatch.setattr(health_module, "get_db_client", explode)
    health_module.reset_database_health_cache()
    with capture_logs() as logs:
        result = await health_module.check_database_health(force=True)
    health_module.reset_database_health_cache()
    assert result["status"] == "unhealthy"
    assert "wired-db-password" not in str(result) + str(logs)


# -- FastAPI lifespan and CLI -------------------------------------------------


class _FailingDbClient:
    disconnected = False

    async def connect(self) -> None:
        raise RuntimeError(f"cannot reach {URL_VALUE}")

    async def disconnect(self) -> None:
        self.disconnected = True


async def _run_lifespan(monkeypatch: pytest.MonkeyPatch, body: Any = None) -> _FailingDbClient:
    from q_guardian.api import app as app_module

    db = _FailingDbClient()
    monkeypatch.setattr(app_module, "get_db_client", lambda: db)
    monkeypatch.setattr(app_module, "setup_logging", lambda **_: None)
    application = app_module.create_app()
    async with app_module.lifespan(application):
        if body is not None:
            body()
    return db


@pytest.mark.parametrize(
    ("env", "missing"),
    [
        ({"SECRET_KEY": JWT_VALUE, "MONGODB_URL": URL_VALUE}, "SECRETS_PROVIDER"),
        ({"SECRETS_PROVIDER": "env", "SECRET_KEY": JWT_VALUE}, "MONGODB_URL"),
    ],
)
async def test_production_startup_fails_when_configuration_is_incomplete(
    monkeypatch: pytest.MonkeyPatch, env: dict[str, str], missing: str
) -> None:
    monkeypatch.delenv("MONGODB_URL", raising=False)
    _production(monkeypatch, **env)
    with pytest.raises(SecretConfigurationError, match=missing) as caught:
        await _run_lifespan(monkeypatch)
    assert JWT_VALUE not in str(caught.value)
    assert "wired-db-password" not in str(caught.value)


def test_production_app_cannot_be_built_without_a_signing_secret(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The settings guard rejects this first, before the lifespan can run."""
    from q_guardian.api import app as app_module

    monkeypatch.delenv("SECRET_KEY", raising=False)
    _production(monkeypatch, SECRETS_PROVIDER="env", MONGODB_URL=URL_VALUE)
    with pytest.raises(ValidationError, match="SECRET_KEY") as caught:
        app_module.create_app()
    assert "wired-db-password" not in str(caught.value)


async def test_production_startup_fails_when_the_provider_lacks_the_signing_secret(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _production(monkeypatch, SECRETS_PROVIDER="env", MONGODB_URL=URL_VALUE)
    monkeypatch.setenv("SECRET_KEY", JWT_VALUE)
    get_settings.cache_clear()
    get_settings()  # settings are valid; the provider then has no signing secret
    monkeypatch.delenv("SECRET_KEY")
    with pytest.raises(SecretConfigurationError, match="SECRET_KEY") as caught:
        await _run_lifespan(monkeypatch)
    assert "wired-db-password" not in str(caught.value)


async def test_production_startup_rejects_the_placeholder_secret_from_dotenv(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    from q_guardian.exceptions.base import SecurityError

    _production(monkeypatch, SECRETS_PROVIDER="env", MONGODB_URL=URL_VALUE)
    monkeypatch.setenv("SECRET_KEY", JWT_VALUE)
    get_settings.cache_clear()
    get_settings()  # settings are valid; the provider then returns the placeholder
    monkeypatch.setenv("SECRET_KEY", PLACEHOLDER)
    with pytest.raises(SecurityError):
        await _run_lifespan(monkeypatch)


async def test_lifespan_installs_then_clears_the_manager_and_singletons(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("SECRET_KEY", JWT_VALUE)
    captured: list[SecretManager] = []

    def body() -> None:
        captured.append(wiring.get_secret_manager())
        assert auth.get_jwt_service()._secret_key == JWT_VALUE

    with capture_logs() as logs:
        db = await _run_lifespan(monkeypatch, body)

    assert db.disconnected
    with pytest.raises(SecretNotFoundError):  # provider was closed
        captured[0].get("SECRET_KEY", consumer="auth.jwt")
    assert auth._jwt_service_instance is None
    assert "wired-db-password" not in str(logs)
    assert JWT_VALUE not in str(logs)


def test_cli_closes_the_secret_manager() -> None:
    from q_guardian import cli

    provider = FakeProvider(HF_TOKEN=HF_VALUE)
    wiring.set_secret_manager(_manager(provider))
    assert cli.main(["dataset", "authenticate-status"]) == 0
    assert provider.closed
