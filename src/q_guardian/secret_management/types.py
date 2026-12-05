"""Domain types for secret retrieval."""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from datetime import datetime

    from pydantic import SecretStr


@dataclass(frozen=True)
class Secret:
    """A retrieved secret.

    Unwrap with ``value.get_secret_value()`` at the point of use and do not
    keep copies; ``SecretStr`` redacts ``repr`` and ``str``.
    """

    name: str
    value: SecretStr
    version: str | None = None
    expires_at: datetime | None = None

    def __post_init__(self) -> None:
        if self.expires_at is not None and self.expires_at.utcoffset() is None:
            msg = "Secret.expires_at must be timezone-aware"
            raise ValueError(msg)


@dataclass(frozen=True)
class SecretAuditEvent:
    """One access decision. Deliberately holds no value, length or hash."""

    secret_name: str
    consumer: str
    provider: str
    outcome: str  # granted | denied | not_found | expired | error
    cached: bool
    rotated: bool
    version: str | None
    timestamp: datetime
