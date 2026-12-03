"""Production-only configuration guards added in Phase 6."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from q_guardian.config.settings import (
    AllowedHostsSettings,
    AppSettings,
    CORSSettings,
    SecuritySettings,
    get_settings,
)

_PRODUCTION_ENV = {
    "APP_ENVIRONMENT": "production",
    "ENVIRONMENT": "production",
    "APP_DEBUG": "false",
    "DEBUG": "false",
    "SECRET_KEY": "production-secret-key-0123456789abcdef",
    "JWT_ALGORITHM": "HS256",
    "AUTHZ_MODE": "enforce",
    "ALLOWED_HOSTS": '["app.example.com"]',
    "CORS_ORIGINS": '["https://app.example.com"]',
    "CORS_ALLOW_CREDENTIALS": "true",
}


@pytest.fixture
def production_env(monkeypatch: pytest.MonkeyPatch) -> None:
    for name in _PRODUCTION_ENV:
        monkeypatch.delenv(name, raising=False)
    for name, value in _PRODUCTION_ENV.items():
        monkeypatch.setenv(name, value)
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


def test_production_app_settings_accept_debug_disabled(production_env: None) -> None:
    settings = AppSettings(_env_file=None)
    assert settings.debug is False


def test_production_app_settings_reject_debug_enabled(production_env: None) -> None:
    with pytest.raises(ValidationError, match="DEBUG must be false"):
        AppSettings(_env_file=None, debug=True)


def test_production_security_settings_accept_enforced_authz(production_env: None) -> None:
    settings = SecuritySettings(_env_file=None)
    assert settings.authz_mode == "enforce"
    assert len(settings.secret_key) >= 32


def test_production_security_settings_reject_report_mode(production_env: None) -> None:
    with pytest.raises(ValidationError, match="AUTHZ_MODE must be 'enforce'"):
        SecuritySettings(_env_file=None, authz_mode="report")


def test_production_security_settings_reject_short_secret(production_env: None) -> None:
    with pytest.raises(ValidationError, match="at least 32 characters"):
        SecuritySettings(_env_file=None, secret_key="short-secret")


def test_production_security_settings_reject_unsupported_jwt_algorithm(
    production_env: None,
) -> None:
    with pytest.raises(ValidationError, match="JWT_ALGORITHM must be one of"):
        SecuritySettings(_env_file=None, jwt_algorithm="none")


def test_production_cors_rejects_wildcard_with_credentials(production_env: None) -> None:
    with pytest.raises(ValidationError, match="CORS_ORIGINS must not contain"):
        CORSSettings(_env_file=None, origins=["*"], allow_credentials=True)


def test_production_allowed_hosts_reject_wildcard(production_env: None) -> None:
    with pytest.raises(ValidationError, match="ALLOWED_HOSTS must not contain"):
        AllowedHostsSettings(_env_file=None, hosts=["*"])


def test_development_defaults_remain_permissive(monkeypatch: pytest.MonkeyPatch) -> None:
    for name in _PRODUCTION_ENV:
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("ENVIRONMENT", "testing")
    monkeypatch.setenv("APP_ENVIRONMENT", "testing")
    get_settings.cache_clear()

    assert AppSettings(_env_file=None).debug is True
    assert AllowedHostsSettings(_env_file=None).hosts == ["*"]
    assert CORSSettings(_env_file=None).origins == [
        "http://localhost:3000",
        "http://localhost:8080",
    ]
