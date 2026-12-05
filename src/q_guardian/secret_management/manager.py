"""Access rules, caching, expiry and auditing around a secret provider."""

from __future__ import annotations

import threading
from collections.abc import Callable, Collection, Mapping
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from typing import TYPE_CHECKING

import structlog

from q_guardian.secret_management.errors import (
    SecretAccessDeniedError,
    SecretAuditError,
    SecretConfigurationError,
    SecretError,
    SecretExpiredError,
    SecretNotFoundError,
    SecretProviderError,
)
from q_guardian.secret_management.types import Secret, SecretAuditEvent

if TYPE_CHECKING:
    from q_guardian.secret_management.provider import SecretProvider

AuditSink = Callable[[SecretAuditEvent], None]


def log_audit_event(event: SecretAuditEvent) -> None:
    """Default audit sink: structured log. Not tamper-evident storage."""
    structlog.get_logger(__name__).info("secret_access", **asdict(event))


def utcnow() -> datetime:
    return datetime.now(UTC)


@dataclass
class _CacheEntry:
    secret: Secret
    fetched_at: datetime | None  # None: invalidated, kept only to detect rotation


class SecretManager:
    """The only way application components should read secrets.

    ``grants`` limits mistakes and makes audit records attributable. It is not
    a security boundary between pieces of code in the same process.

    The interface is synchronous; async callers use ``asyncio.to_thread``.
    """

    def __init__(
        self,
        provider: SecretProvider,
        *,
        grants: Mapping[str, Collection[str]],
        cache_ttl_seconds: float = 300,
        audit_sink: AuditSink = log_audit_event,
        clock: Callable[[], datetime] = utcnow,
    ) -> None:
        self._provider = provider
        self._grants = {consumer: frozenset(names) for consumer, names in grants.items()}
        self._ttl = cache_ttl_seconds
        self._audit_sink = audit_sink
        self._clock = clock
        self._cache: dict[str, _CacheEntry] = {}
        # ponytail: one lock held across provider calls; per-name locks if a
        # provider is ever read on a request path.
        self._lock = threading.RLock()

    def get(self, name: str, *, consumer: str) -> Secret:
        """Return a secret this consumer is granted, or raise a SecretError."""
        if name not in self._grants.get(consumer, frozenset()):
            self._audit(name, consumer, "denied")
            msg = f"Consumer '{consumer}' is not granted secret '{name}'"
            raise SecretAccessDeniedError(msg)
        with self._lock:
            entry = self._cache.get(name)
            if entry is not None and self._is_fresh(entry):
                self._audit(name, consumer, "granted", cached=True, version=entry.secret.version)
                return entry.secret
            return self._refresh(name, consumer, entry)

    def get_optional(self, name: str, *, consumer: str) -> Secret | None:
        """Like ``get``, but return None when, and only when, the secret is not set."""
        try:
            return self.get(name, consumer=consumer)
        except SecretNotFoundError:
            return None

    def require(self, requirements: Collection[tuple[str, str]]) -> None:
        """Startup check over ``(name, consumer)`` pairs; report all failures at once."""
        failures: list[str] = []
        for name, consumer in requirements:
            try:
                self.get(name, consumer=consumer)
            except SecretError as error:
                failures.append(f"{name} for {consumer} ({error.code})")
        if failures:
            msg = "Required secrets are unavailable: " + ", ".join(failures)
            raise SecretConfigurationError(msg)

    def invalidate(self, name: str | None = None) -> None:
        """Force the next read of one secret, or all of them, to refetch."""
        with self._lock:
            for key, entry in self._cache.items():
                if name is None or key == name:
                    entry.fetched_at = None

    def close(self) -> None:
        with self._lock:
            self._cache.clear()
            self._provider.close()

    def _is_fresh(self, entry: _CacheEntry) -> bool:
        if entry.fetched_at is None:
            return False
        age = (self._clock() - entry.fetched_at).total_seconds()
        return 0 <= age < self._ttl and not self._is_expired(entry.secret)

    def _is_expired(self, secret: Secret) -> bool:
        return secret.expires_at is not None and secret.expires_at <= self._clock()

    def _refresh(self, name: str, consumer: str, previous: _CacheEntry | None) -> Secret:
        secret: Secret | None = None
        outcome = "granted"
        # Errors are raised after this block so that the provider's exception,
        # which may quote request bodies, is not attached to ours as context.
        try:
            secret = self._provider.fetch(name)
        except SecretNotFoundError:
            outcome = "not_found"
        except SecretExpiredError:
            outcome = "expired"
        except Exception:  # any adapter failure must be contained
            outcome = "error"
        if secret is not None and self._is_expired(secret):
            outcome = "expired"

        if secret is None or outcome != "granted":
            self._audit(name, consumer, outcome)
            error_type, reason = {
                "not_found": (SecretNotFoundError, "is not set"),
                "expired": (SecretExpiredError, "has expired"),
                "error": (SecretProviderError, "could not be read from the provider"),
            }[outcome]
            msg = f"Secret '{name}' {reason}"
            raise error_type(msg)

        rotated = previous is not None and (
            previous.secret.version != secret.version
            or previous.secret.value.get_secret_value() != secret.value.get_secret_value()
        )
        self._audit(name, consumer, outcome, rotated=rotated, version=secret.version)
        self._cache[name] = _CacheEntry(secret, self._clock())
        return secret

    def _audit(
        self,
        name: str,
        consumer: str,
        outcome: str,
        *,
        cached: bool = False,
        rotated: bool = False,
        version: str | None = None,
    ) -> None:
        event = SecretAuditEvent(
            secret_name=name,
            consumer=consumer,
            provider=self._provider.name,
            outcome=outcome,
            cached=cached,
            rotated=rotated,
            version=version,
            timestamp=self._clock(),
        )
        recorded = True
        try:
            self._audit_sink(event)
        except Exception:  # unrecorded access must not succeed
            recorded = False
        if not recorded:
            msg = f"Access to secret '{name}' could not be audited"
            raise SecretAuditError(msg)
