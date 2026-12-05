"""Contract every secret backend implements."""

from __future__ import annotations

from typing import TYPE_CHECKING, Protocol

if TYPE_CHECKING:
    from q_guardian.secret_management.types import Secret


class SecretProvider(Protocol):
    """Read-only secret backend.

    Adapters set their own connect and read timeouts and a bounded retry count.
    """

    name: str

    def fetch(self, name: str) -> Secret:
        """Return the secret or raise SecretNotFoundError / SecretProviderError."""
        ...

    def close(self) -> None:
        """Release connections and credentials held by the provider."""
        ...
