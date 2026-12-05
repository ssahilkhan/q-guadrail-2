"""Tests for the provider-based secret management package."""

from __future__ import annotations

import traceback
from datetime import UTC, datetime, timedelta
from typing import TYPE_CHECKING

import pytest
from pydantic import SecretStr, ValidationError

from q_guardian.config.settings import SecretSettings
from q_guardian.exceptions.base import ApplicationError
from q_guardian.secret_management import (
    EnvironmentSecretProvider,
    Secret,
    SecretAccessDeniedError,
    SecretAuditError,
    SecretAuditEvent,
    SecretConfigurationError,
    SecretExpiredError,
    SecretManager,
    SecretNotFoundError,
    SecretProviderError,
    build_secret_provider,
)

if TYPE_CHECKING:
    from collections.abc import Mapping

# Fabricated test values, never real credentials.
VALUE = "test-value-7f3a"
ROTATED = "test-value-rotated-91c2"
GRANTS = {"ml.datasets": ["HF_TOKEN"], "auth.jwt": ["SECRET_KEY"]}
NOW = datetime(2026, 1, 1, tzinfo=UTC)


class Clock:
    def __init__(self) -> None:
        self.now = NOW

    def __call__(self) -> datetime:
        return self.now

    def advance(self, seconds: float) -> None:
        self.now += timedelta(seconds=seconds)


class ScriptedProvider:
    """In-memory provider whose value and failure the test controls."""

    name = "scripted"

    def __init__(self) -> None:
        self.value = VALUE
        self.version: str | None = None
        self.expires_at: datetime | None = None
        self.error: Exception | None = None
        self.calls = 0
        self.closed = False

    def fetch(self, name: str) -> Secret:
        self.calls += 1
        if self.error is not None:
            raise self.error
        return Secret(name, SecretStr(self.value), self.version, self.expires_at)

    def close(self) -> None:
        self.closed = True


def make_manager(
    provider: ScriptedProvider, **kwargs: object
) -> tuple[SecretManager, list[SecretAuditEvent], Clock]:
    events: list[SecretAuditEvent] = []
    clock = Clock()
    kwargs.setdefault("audit_sink", events.append)
    manager = SecretManager(provider, grants=GRANTS, clock=clock, **kwargs)
    return manager, events, clock


def rendered(error: BaseException) -> str:
    """Everything a log of this exception could contain, including its chain."""
    parts = ["".join(traceback.format_exception(error)), repr(error)]
    if isinstance(error, ApplicationError):
        parts.append(str(error.to_dict()))
    link = error.__cause__ or error.__context__
    if link is not None:
        parts.append(rendered(link))
    return "\n".join(parts)


# -- environment provider ---------------------------------------------------


def test_environment_provider_reads_only_the_given_mapping(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("HF_TOKEN", "from-process-environment")
    environ: Mapping[str, str] = {"SECRET_KEY": VALUE}
    provider = EnvironmentSecretProvider(environ)

    assert provider.fetch("SECRET_KEY").value.get_secret_value() == VALUE
    with pytest.raises(SecretNotFoundError):
        provider.fetch("HF_TOKEN")


@pytest.mark.parametrize("empty", ["", "   "])
def test_empty_value_counts_as_missing(empty: str) -> None:
    with pytest.raises(SecretNotFoundError):
        EnvironmentSecretProvider({"HF_TOKEN": empty}).fetch("HF_TOKEN")


# -- access control ---------------------------------------------------------


def test_granted_consumer_gets_the_secret_and_is_audited() -> None:
    manager, events, _ = make_manager(ScriptedProvider())

    secret = manager.get("HF_TOKEN", consumer="ml.datasets")

    assert secret.value.get_secret_value() == VALUE
    assert [(e.secret_name, e.consumer, e.provider, e.outcome, e.cached) for e in events] == [
        ("HF_TOKEN", "ml.datasets", "scripted", "granted", False)
    ]
    assert events[0].timestamp == NOW


@pytest.mark.parametrize(
    ("name", "consumer"),
    [("SECRET_KEY", "ml.datasets"), ("HF_TOKEN", "unknown.consumer")],
)
def test_ungranted_access_is_denied_audited_and_never_fetched(name: str, consumer: str) -> None:
    provider = ScriptedProvider()
    manager, events, _ = make_manager(provider)

    with pytest.raises(SecretAccessDeniedError) as caught:
        manager.get(name, consumer=consumer)

    assert caught.value.status_code == 403
    assert provider.calls == 0
    assert [e.outcome for e in events] == ["denied"]


def test_cached_secret_is_still_access_checked() -> None:
    manager, _, _ = make_manager(ScriptedProvider())
    manager.get("HF_TOKEN", consumer="ml.datasets")

    with pytest.raises(SecretAccessDeniedError):
        manager.get("HF_TOKEN", consumer="auth.jwt")


def test_grants_are_copied_at_construction() -> None:
    grants = {"ml.datasets": ["HF_TOKEN"]}
    manager = SecretManager(ScriptedProvider(), grants=grants, audit_sink=lambda _: None)
    grants["ml.datasets"].append("SECRET_KEY")

    with pytest.raises(SecretAccessDeniedError):
        manager.get("SECRET_KEY", consumer="ml.datasets")


# -- cache, expiry, rotation ------------------------------------------------


def test_cache_is_served_within_ttl_then_refetched() -> None:
    provider = ScriptedProvider()
    manager, events, clock = make_manager(provider, cache_ttl_seconds=60)

    manager.get("HF_TOKEN", consumer="ml.datasets")
    clock.advance(59)
    manager.get("HF_TOKEN", consumer="ml.datasets")
    assert provider.calls == 1
    clock.advance(2)
    manager.get("HF_TOKEN", consumer="ml.datasets")

    assert provider.calls == 2
    assert [e.cached for e in events] == [False, True, False]


def test_zero_ttl_disables_caching() -> None:
    provider = ScriptedProvider()
    manager, _, _ = make_manager(provider, cache_ttl_seconds=0)

    manager.get("HF_TOKEN", consumer="ml.datasets")
    manager.get("HF_TOKEN", consumer="ml.datasets")

    assert provider.calls == 2


def test_cache_is_not_served_after_the_secret_expires() -> None:
    provider = ScriptedProvider()
    provider.expires_at = NOW + timedelta(seconds=10)
    manager, _, clock = make_manager(provider, cache_ttl_seconds=300)
    manager.get("HF_TOKEN", consumer="ml.datasets")

    clock.advance(10)
    with pytest.raises(SecretExpiredError):
        manager.get("HF_TOKEN", consumer="ml.datasets")

    assert provider.calls == 2


def test_already_expired_response_is_rejected_and_audited() -> None:
    provider = ScriptedProvider()
    provider.expires_at = NOW - timedelta(seconds=1)
    manager, events, _ = make_manager(provider)

    with pytest.raises(SecretExpiredError):
        manager.get("HF_TOKEN", consumer="ml.datasets")

    assert [e.outcome for e in events] == ["expired"]


def test_naive_expiry_is_rejected() -> None:
    with pytest.raises(ValueError, match="timezone"):
        Secret("HF_TOKEN", SecretStr(VALUE), expires_at=datetime(2026, 1, 1))


def test_provider_failure_after_ttl_does_not_serve_the_stale_value() -> None:
    provider = ScriptedProvider()
    manager, events, clock = make_manager(provider, cache_ttl_seconds=60)
    manager.get("HF_TOKEN", consumer="ml.datasets")
    provider.error = SecretProviderError("backend down")
    clock.advance(61)

    with pytest.raises(SecretProviderError):
        manager.get("HF_TOKEN", consumer="ml.datasets")

    assert events[-1].outcome == "error"


@pytest.mark.parametrize("invalidate_name", ["HF_TOKEN", None])
def test_invalidate_forces_a_refetch_and_reports_rotation(invalidate_name: str | None) -> None:
    provider = ScriptedProvider()
    manager, events, _ = make_manager(provider)
    manager.get("HF_TOKEN", consumer="ml.datasets")
    provider.value = ROTATED

    manager.invalidate(invalidate_name)
    secret = manager.get("HF_TOKEN", consumer="ml.datasets")

    assert secret.value.get_secret_value() == ROTATED
    assert [e.rotated for e in events] == [False, True]


def test_version_change_is_reported_as_rotation() -> None:
    provider = ScriptedProvider()
    provider.version = "1"
    manager, events, _ = make_manager(provider, cache_ttl_seconds=0)
    manager.get("HF_TOKEN", consumer="ml.datasets")
    manager.get("HF_TOKEN", consumer="ml.datasets")
    provider.version = "2"
    manager.get("HF_TOKEN", consumer="ml.datasets")

    assert [(e.rotated, e.version) for e in events] == [(False, "1"), (False, "1"), (True, "2")]


# -- errors -----------------------------------------------------------------


@pytest.mark.parametrize(
    "failure",
    [
        RuntimeError(f"vendor 500: request body was {VALUE}"),
        SecretProviderError(f"adapter quoted {VALUE}"),
    ],
)
def test_vendor_error_text_never_reaches_the_caller(failure: Exception) -> None:
    provider = ScriptedProvider()
    provider.error = failure
    manager, events, _ = make_manager(provider)

    with pytest.raises(SecretProviderError) as caught:
        manager.get("HF_TOKEN", consumer="ml.datasets")

    assert caught.value.status_code == 503
    assert VALUE not in rendered(caught.value)
    assert VALUE not in repr(events)
    assert caught.value.__context__ is None


def test_get_optional_returns_none_only_when_not_found() -> None:
    provider = ScriptedProvider()
    provider.error = SecretNotFoundError("missing")
    manager, events, _ = make_manager(provider)

    assert manager.get_optional("HF_TOKEN", consumer="ml.datasets") is None
    assert [e.outcome for e in events] == ["not_found"]

    provider.error = SecretProviderError("outage")
    with pytest.raises(SecretProviderError):
        manager.get_optional("HF_TOKEN", consumer="ml.datasets")
    with pytest.raises(SecretAccessDeniedError):
        manager.get_optional("SECRET_KEY", consumer="ml.datasets")
    provider.error = None
    provider.expires_at = NOW
    with pytest.raises(SecretExpiredError):
        manager.get_optional("HF_TOKEN", consumer="ml.datasets")


@pytest.mark.parametrize("cached", [False, True])
def test_audit_sink_failure_withholds_the_secret(cached: bool) -> None:
    sink_broken = False

    def sink(_: SecretAuditEvent) -> None:
        if sink_broken:
            raise OSError("audit store unavailable")

    manager, _, _ = make_manager(ScriptedProvider(), audit_sink=sink)
    if cached:
        manager.get("HF_TOKEN", consumer="ml.datasets")
    sink_broken = True

    with pytest.raises(SecretAuditError) as caught:
        manager.get("HF_TOKEN", consumer="ml.datasets")

    assert VALUE not in rendered(caught.value)


def test_value_is_absent_from_repr_str_and_default_audit_log(
    capsys: pytest.CaptureFixture[str], caplog: pytest.LogCaptureFixture
) -> None:
    import structlog

    manager = SecretManager(ScriptedProvider(), grants=GRANTS)

    with structlog.testing.capture_logs() as logs:
        secret = manager.get("HF_TOKEN", consumer="ml.datasets")

    assert VALUE not in repr(secret) + str(secret)
    assert VALUE not in str(logs)
    assert [(log["event"], log["outcome"], log["secret_name"]) for log in logs] == [
        ("secret_access", "granted", "HF_TOKEN")
    ]


# -- startup check and lifecycle -------------------------------------------


def test_require_reports_every_missing_secret_in_one_error() -> None:
    manager = SecretManager(EnvironmentSecretProvider({}), grants=GRANTS, audit_sink=lambda _: None)

    with pytest.raises(SecretConfigurationError) as caught:
        manager.require([("HF_TOKEN", "ml.datasets"), ("SECRET_KEY", "auth.jwt")])

    assert "HF_TOKEN" in caught.value.message
    assert "SECRET_KEY" in caught.value.message


def test_require_passes_and_audits_when_everything_is_present() -> None:
    manager, events, _ = make_manager(ScriptedProvider())

    manager.require([("HF_TOKEN", "ml.datasets"), ("SECRET_KEY", "auth.jwt")])

    assert [e.outcome for e in events] == ["granted", "granted"]


def test_close_closes_the_provider_and_drops_the_cache() -> None:
    provider = ScriptedProvider()
    manager, _, _ = make_manager(provider)
    manager.get("HF_TOKEN", consumer="ml.datasets")

    manager.close()
    manager.get("HF_TOKEN", consumer="ml.datasets")

    assert provider.closed
    assert provider.calls == 2


# -- configuration and provider selection ----------------------------------


@pytest.fixture
def clean_environment(monkeypatch: pytest.MonkeyPatch, tmp_path: pytest.TempPathFactory) -> None:
    for name in (
        "SECRETS_PROVIDER",
        "SECRETS_CACHE_TTL_SECONDS",
        "APP_ENVIRONMENT",
        "ENVIRONMENT",
    ):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.chdir(tmp_path)


@pytest.mark.usefixtures("clean_environment")
def test_settings_defaults() -> None:
    settings = SecretSettings()

    assert (settings.provider, settings.cache_ttl_seconds) == (None, 300)


@pytest.mark.usefixtures("clean_environment")
def test_settings_read_the_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("SECRETS_PROVIDER", "env")
    monkeypatch.setenv("SECRETS_CACHE_TTL_SECONDS", "0")

    settings = SecretSettings()

    assert (settings.provider, settings.cache_ttl_seconds) == ("env", 0)


@pytest.mark.usefixtures("clean_environment")
def test_negative_ttl_is_rejected(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("SECRETS_CACHE_TTL_SECONDS", "-1")

    with pytest.raises(ValidationError):
        SecretSettings()


@pytest.mark.usefixtures("clean_environment")
@pytest.mark.parametrize("provider", [None, "env"])
def test_environment_provider_is_selected_outside_production(provider: str | None) -> None:
    built = build_secret_provider(SecretSettings(provider=provider), {"HF_TOKEN": VALUE})

    assert isinstance(built, EnvironmentSecretProvider)
    assert built.fetch("HF_TOKEN").value.get_secret_value() == VALUE


@pytest.mark.usefixtures("clean_environment")
@pytest.mark.parametrize("variable", ["APP_ENVIRONMENT", "ENVIRONMENT"])
def test_production_requires_an_explicit_provider(
    monkeypatch: pytest.MonkeyPatch, variable: str
) -> None:
    monkeypatch.setenv(variable, "production")

    with pytest.raises(SecretConfigurationError, match="SECRETS_PROVIDER"):
        build_secret_provider(SecretSettings(), {})

    assert isinstance(
        build_secret_provider(SecretSettings(provider="env"), {}), EnvironmentSecretProvider
    )


@pytest.mark.usefixtures("clean_environment")
@pytest.mark.parametrize(
    "name", ["vault", "aws-secrets-manager", "azure-key-vault", "gcp-secret-manager"]
)
def test_planned_providers_fail_as_not_implemented(name: str) -> None:
    with pytest.raises(SecretConfigurationError, match="not implemented"):
        build_secret_provider(SecretSettings(provider=name), {})


@pytest.mark.usefixtures("clean_environment")
@pytest.mark.parametrize("name", ["valut", "", "ENVV"])
def test_unknown_providers_fail_without_fallback(name: str) -> None:
    with pytest.raises(SecretConfigurationError, match="Unknown"):
        build_secret_provider(SecretSettings(provider=name), {})
