"""Composition root: the application's single SecretManager.

The FastAPI lifespan and the CLI own its lifecycle. Components take a manager
by injection and otherwise ask ``get_secret_manager()``, which builds from the
same explicit provider selection, so there is no second way to read a secret.
"""

from __future__ import annotations

import os
import threading
from collections import ChainMap
from typing import TYPE_CHECKING, cast

from dotenv import dotenv_values

from q_guardian.config.settings import SecretSettings
from q_guardian.secret_management.factory import build_secret_provider
from q_guardian.secret_management.manager import SecretManager

if TYPE_CHECKING:
    from collections.abc import Mapping, MutableMapping

# Deny by default: a consumer reads only what is listed here.
GRANTS: Mapping[str, frozenset[str]] = {
    "auth.jwt": frozenset({"SECRET_KEY"}),
    "auth.bootstrap": frozenset({"AUTH_USERS", "API_KEYS"}),
    "database.mongo": frozenset({"MONGODB_URL"}),
    "ml.datasets": frozenset({"HF_TOKEN"}),
    "quantum.runtime": frozenset({"IBM_QUANTUM_TOKEN"}),
}

_manager: SecretManager | None = None
_lock = threading.Lock()


def build_secret_manager(
    settings: SecretSettings | None = None,
    environ: Mapping[str, str | None] | None = None,
) -> SecretManager:
    """Build a manager for the configured provider, or raise SecretConfigurationError."""
    if settings is None:
        settings = SecretSettings()
    if environ is None:
        # The process environment wins over .env, as it does for the settings.
        # os.environ is only ever read here (ChainMap writes would go to its first map), so
        # presenting it as a map of optional values, which is what .env entries can be, is sound.
        process_env = cast("MutableMapping[str, str | None]", os.environ)
        environ = ChainMap(process_env, dotenv_values(".env"))
    provider = build_secret_provider(settings, environ)
    # An environment read is free, so caching it would only add staleness.
    ttl = 0 if provider.name == "env" else settings.cache_ttl_seconds
    return SecretManager(provider, grants=GRANTS, cache_ttl_seconds=ttl)


def get_secret_manager() -> SecretManager:
    """Return the application manager, building it on first use."""
    global _manager
    with _lock:
        if _manager is None:
            _manager = build_secret_manager()
        return _manager


def set_secret_manager(manager: SecretManager | None) -> None:
    """Install the manager the application should use."""
    global _manager
    with _lock:
        _manager = manager


def close_secret_manager() -> None:
    """Close the provider, drop cached secrets and forget the manager."""
    global _manager
    with _lock:
        manager, _manager = _manager, None
    if manager is not None:
        manager.close()
