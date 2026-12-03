"""Phase 7 P0: production must refuse example, placeholder and insecure secrets.

Original defect (PHASE7_FINAL_VERIFICATION_REPORT.md, P7-D2): a production server started with
the values shipped in ``.env.production.example`` accepted a JWT forged with the public example
``SECRET_KEY`` (admin access, admin API-key creation) and served ``/metrics`` to the public
example ``QGUARDIAN_METRICS_TOKEN``. Only the settings default placeholder was refused.
"""

from __future__ import annotations

import re
import secrets
from pathlib import Path

import pytest
from pydantic import ValidationError

from q_guardian.config.settings import SecuritySettings, get_settings
from q_guardian.exceptions.base import SecurityError
from q_guardian.secret_management import wiring
from q_guardian.security import auth
from q_guardian.security.auth import ensure_production_secret
from q_guardian.security.secret_policy import (
    KNOWN_EXAMPLE_SECRETS,
    production_secret_problem,
)

REPO_ROOT = Path(__file__).resolve().parents[2]
STRONG = "Zq7-" + secrets.token_urlsafe(40)


def _example_value(file_name: str, variable: str) -> str:
    """Read the value a shipped example file assigns to ``variable``."""
    text = (REPO_ROOT / file_name).read_text(encoding="utf-8")
    match = re.search(rf"^#?\s*{variable}=(.+)$", text, re.MULTILINE)
    assert match, f"{variable} not found in {file_name}"
    return match.group(1).strip()


SHIPPED_EXAMPLES = [
    _example_value(".env.production.example", "SECRET_KEY"),
    _example_value(".env.production.example", "QGUARDIAN_METRICS_TOKEN"),
    _example_value(".env.example", "SECRET_KEY"),
    _example_value(".env.example", "QGUARDIAN_METRICS_TOKEN"),
]

INSECURE = [
    *SHIPPED_EXAMPLES,
    "change-me-to-a-random-secret-key",
    "replace-with-a-long-random-secret",
    "test-secret-key-for-ci-only",
    "your-production-secret-key-0123456789abcdef",
    "<generate-with-openssl-rand-hex-32>-padding-padding",
    "${SECRET_KEY}-not-substituted-by-the-shell-xxxx",
    "",
    "   ",
    "short",
    "a" * 64,
    "abcabcabcabcabcabcabcabcabcabcabcabc",
    "  " + STRONG,  # surrounding whitespace is a copy/paste error, not a key
]


@pytest.fixture(autouse=True)
def _clean(monkeypatch: pytest.MonkeyPatch, tmp_path: Path):
    for name in ("SECRET_KEY", "QGUARDIAN_METRICS_TOKEN", "SECRETS_PROVIDER", "APP_ENVIRONMENT"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.chdir(tmp_path)  # no repository .env
    get_settings.cache_clear()
    wiring.set_secret_manager(None)
    auth.reset_auth_singletons()
    yield
    wiring.set_secret_manager(None)
    auth.reset_auth_singletons()
    get_settings.cache_clear()


def _production(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ENVIRONMENT", "production")
    monkeypatch.setenv("APP_ENVIRONMENT", "production")
    monkeypatch.setenv("DEBUG", "false")
    monkeypatch.setenv("APP_DEBUG", "false")
    get_settings.cache_clear()


def test_every_shipped_example_value_is_a_known_example() -> None:
    for value in SHIPPED_EXAMPLES:
        assert value in KNOWN_EXAMPLE_SECRETS


@pytest.mark.parametrize("value", INSECURE)
def test_policy_rejects_insecure_values(value: str) -> None:
    problem = production_secret_problem(value, name="SECRET_KEY")
    assert problem is not None
    assert value.strip() == "" or value.strip() not in problem  # never echo the value


@pytest.mark.parametrize(
    "value", [STRONG, secrets.token_hex(32), "production-secret-key-0123456789abcdef"]
)
def test_policy_accepts_real_secrets(value: str) -> None:
    assert production_secret_problem(value, name="SECRET_KEY") is None


@pytest.mark.parametrize("value", INSECURE)
def test_production_settings_reject_insecure_secret(
    monkeypatch: pytest.MonkeyPatch, value: str
) -> None:
    _production(monkeypatch)
    monkeypatch.setenv("SECRET_KEY", value)
    with pytest.raises(ValidationError) as caught:
        SecuritySettings()
    if value.strip():
        assert value.strip() not in str(caught.value)


@pytest.mark.parametrize("value", INSECURE)
def test_runtime_guard_rejects_insecure_secret_in_production(
    monkeypatch: pytest.MonkeyPatch, value: str
) -> None:
    """The guard used by startup and by every signing-secret resolution."""
    _production(monkeypatch)
    with pytest.raises(SecurityError):
        ensure_production_secret(value)


@pytest.mark.parametrize("value", [SHIPPED_EXAMPLES[0], "change-me-to-a-random-secret-key"])
def test_development_and_testing_keep_working_with_example_values(
    monkeypatch: pytest.MonkeyPatch, value: str
) -> None:
    for env in ("development", "testing"):
        monkeypatch.setenv("ENVIRONMENT", env)
        monkeypatch.setenv("APP_ENVIRONMENT", env)
        monkeypatch.setenv("SECRET_KEY", value)
        get_settings.cache_clear()
        assert SecuritySettings().secret_key == value
        ensure_production_secret(value)  # no error outside production


def test_jwt_service_refuses_example_secret_from_provider_in_production(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A provider (env, file, vault) handing back an example secret is refused at resolution."""
    _production(monkeypatch)
    monkeypatch.setenv("SECRETS_PROVIDER", "env")
    monkeypatch.setenv("SECRET_KEY", SHIPPED_EXAMPLES[0])
    with pytest.raises(SecurityError):
        auth.JWTService()
