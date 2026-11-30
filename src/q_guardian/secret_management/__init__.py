"""Provider-based secret retrieval.

``wiring`` builds the application manager and holds the consumer grants. The
environment provider is the only adapter. See
docs/architecture/SECRET_MANAGEMENT_ARCHITECTURE.md.
"""

from q_guardian.secret_management.env import EnvironmentSecretProvider
from q_guardian.secret_management.errors import (
    SecretAccessDeniedError,
    SecretAuditError,
    SecretConfigurationError,
    SecretError,
    SecretExpiredError,
    SecretNotFoundError,
    SecretProviderError,
)
from q_guardian.secret_management.factory import build_secret_provider
from q_guardian.secret_management.manager import SecretManager, log_audit_event
from q_guardian.secret_management.provider import SecretProvider
from q_guardian.secret_management.types import Secret, SecretAuditEvent

__all__ = [
    "EnvironmentSecretProvider",
    "Secret",
    "SecretAccessDeniedError",
    "SecretAuditError",
    "SecretAuditEvent",
    "SecretConfigurationError",
    "SecretError",
    "SecretExpiredError",
    "SecretManager",
    "SecretNotFoundError",
    "SecretProvider",
    "SecretProviderError",
    "build_secret_provider",
    "log_audit_event",
]
