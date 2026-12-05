"""Environment-variable secret provider for local development."""

from __future__ import annotations

from typing import TYPE_CHECKING

from pydantic import SecretStr

from q_guardian.secret_management.errors import SecretNotFoundError
from q_guardian.secret_management.types import Secret

if TYPE_CHECKING:
    from collections.abc import Mapping


class EnvironmentSecretProvider:
    """Reads only the mapping it is given, never ``os.environ`` implicitly.

    A process environment is fixed once started, so external rotation is not
    observed without a restart.
    """

    name = "env"

    def __init__(self, environ: Mapping[str, str | None]) -> None:
        # None values are what dotenv_values() yields for a bare "NAME" line.
        self._environ = environ

    def fetch(self, name: str) -> Secret:
        value = self._environ.get(name)
        if value is None or not value.strip():
            msg = f"Secret '{name}' is not set"
            raise SecretNotFoundError(msg)
        return Secret(name=name, value=SecretStr(value))

    def close(self) -> None:
        """Drop the mapping, so a closed provider serves nothing."""
        self._environ = {}
