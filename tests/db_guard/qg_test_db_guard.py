"""Driver-level allowlist: test processes can only open test databases.

Every route to a database in pymongo and motor (``client[name]``, attribute
access, ``get_database``, ``get_default_database``, ``drop_database``) builds a
``Database`` object, so the check sits on its constructor and fires before any
network traffic.
"""

from __future__ import annotations

import functools
import re
from typing import Any

_ISOLATED = re.compile(r"q_guardian_test|q_guardian_p3_(?:restart_)?[0-9a-f]+")
_SERVER_INTERNAL = frozenset({"admin", "config", "local", "$external"})


class ProductionDatabaseBlocked(BaseException):
    """Not an ``Exception``: ``except Exception`` must not swallow a refusal."""


def refusal(name: object) -> str:
    return (
        f"test database guard: {name!r} is not an isolated test database; "
        "refusing to touch it"
    )


def is_isolated(name: str) -> bool:
    """Whether ``name`` may be configured as the application database in tests."""
    return _ISOLATED.fullmatch(name) is not None


def install() -> None:
    """Idempotently wrap the sync and async ``Database`` constructors."""
    # ponytail: MongoClient.bulk_write (raw namespace strings, unused here),
    # `python -I/-S` children and non-Python tools are not covered; a MongoDB
    # user restricted to the test databases is the server-side upgrade.
    from pymongo.asynchronous.database import AsyncDatabase
    from pymongo.synchronous.database import Database

    for cls in (Database, AsyncDatabase):
        if getattr(cls.__init__, "_qg_guarded", False):
            continue
        cls.__init__ = _guarded(cls.__init__)


def _guarded(original: Any) -> Any:
    @functools.wraps(original)
    def init(self: Any, client: Any, name: Any, *args: Any, **kwargs: Any) -> None:
        if isinstance(name, str) and name not in _SERVER_INTERNAL and not is_isolated(name):
            raise ProductionDatabaseBlocked(refusal(name))
        original(self, client, name, *args, **kwargs)

    init._qg_guarded = True  # type: ignore[attr-defined]
    return init
