"""Secret management errors. Messages carry secret names, never values."""

from __future__ import annotations

from typing import ClassVar

from q_guardian.exceptions.base import ApplicationError


class SecretError(ApplicationError):
    """Base class for secret management errors."""

    error_code: ClassVar[str] = "SECRET_ERROR"
    http_status: ClassVar[int] = 500

    def __init__(self, message: str) -> None:
        super().__init__(message=message, code=self.error_code, status_code=self.http_status)


class SecretNotFoundError(SecretError):
    """The provider has no value for the name (empty counts as missing)."""

    error_code = "SECRET_NOT_FOUND"
    http_status = 503


class SecretAccessDeniedError(SecretError):
    """The consumer has no grant for the secret."""

    error_code = "SECRET_ACCESS_DENIED"
    http_status = 403


class SecretExpiredError(SecretError):
    """The provider returned an expired secret."""

    error_code = "SECRET_EXPIRED"
    http_status = 503


class SecretProviderError(SecretError):
    """The secret backend failed."""

    error_code = "SECRET_PROVIDER_ERROR"
    http_status = 503


class SecretAuditError(SecretError):
    """Access could not be audited, so the secret was withheld."""

    error_code = "SECRET_AUDIT_ERROR"
    http_status = 503


class SecretConfigurationError(SecretError):
    """Provider selection or the startup secret check failed."""

    error_code = "SECRET_CONFIGURATION_ERROR"
