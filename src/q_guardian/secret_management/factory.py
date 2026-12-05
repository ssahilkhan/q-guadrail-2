"""Explicit provider selection. There is no fallback between providers."""

from __future__ import annotations

from typing import TYPE_CHECKING

from q_guardian.config.settings import SecretSettings, is_production_environment
from q_guardian.secret_management.env import EnvironmentSecretProvider
from q_guardian.secret_management.errors import SecretConfigurationError

if TYPE_CHECKING:
    from collections.abc import Mapping

    from q_guardian.secret_management.provider import SecretProvider

PLANNED_PROVIDERS = frozenset(
    {"vault", "aws-secrets-manager", "azure-key-vault", "gcp-secret-manager"}
)


def build_secret_provider(
    settings: SecretSettings, environ: Mapping[str, str | None]
) -> SecretProvider:
    """Build the provider named by ``settings``, or raise SecretConfigurationError."""
    name = settings.provider
    if name is None:
        if is_production_environment():
            msg = "SECRETS_PROVIDER must be set explicitly in production"
            raise SecretConfigurationError(msg)
        name = "env"
    if name == "env":
        return EnvironmentSecretProvider(environ)
    if name in PLANNED_PROVIDERS:
        msg = f"Secret provider '{name}' is planned but not implemented"
        raise SecretConfigurationError(msg)
    msg = f"Unknown secret provider '{name}'"
    raise SecretConfigurationError(msg)
