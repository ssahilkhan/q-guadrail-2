"""API key domain models.

Contains the data structures for API key records and related types.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any

from pydantic import ConfigDict


@dataclass
class APIKeyRecord:
    """Metadata for a provisioned API key.

    Attributes:
        key_id: Unique identifier for the key.
        key_hash: SHA-256 hex digest of the raw key material.
        key_prefix: Short plaintext prefix for display/log correlation.
        name: Human-readable key name.
        owner: Owner/principal the key acts as.
        roles: Roles granted to this key's principal.
        scopes: Optional narrowing scopes (narrows what roles grant).
        created_at: Creation timestamp (UTC).
        expires_at: Optional expiry timestamp (UTC).
        revoked: Whether the key has been revoked.
        revoked_at: Timestamp when the key was revoked.
        last_used_at: Timestamp of last successful use.
    """

    model_config = ConfigDict(populate_by_name=True)

    key_id: str
    key_hash: str
    key_prefix: str
    name: str
    owner: str
    roles: list[str] = field(default_factory=list)
    scopes: list[str] | None = None
    created_at: datetime = field(default_factory=lambda: datetime.now(UTC))
    expires_at: datetime | None = None
    revoked: bool = False
    revoked_at: datetime | None = None
    last_used_at: datetime | None = None

    def public_dict(self) -> dict[str, Any]:
        """Serialize safe-for-display metadata (never includes hashes)."""
        return {
            "key_id": self.key_id,
            "key_prefix": self.key_prefix,
            "name": self.name,
            "owner": self.owner,
            "roles": list(self.roles),
            "scopes": self.scopes,
            "created_at": self.created_at.isoformat(),
            "expires_at": self.expires_at.isoformat() if self.expires_at else None,
            "revoked": self.revoked,
            "revoked_at": self.revoked_at.isoformat() if self.revoked_at else None,
            "last_used_at": self.last_used_at.isoformat() if self.last_used_at else None,
        }
