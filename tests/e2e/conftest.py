"""E2E fixtures: back the auth singletons with in-memory doubles.

ASGITransport does not run the app lifespan and the real stores need a MongoDB
client bound to the test's event loop. The shared ``tests/conftest.py`` already
provides in-memory doubles for the blocklist and API keys; this applies them (plus
a user repository) for a whole module so module-scoped clients can log in once.
Revocation, role and policy logic still run for real.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

import pytest

if TYPE_CHECKING:
    from collections.abc import Iterator


@pytest.fixture(scope="module", autouse=True)
def e2e_in_memory_auth() -> Iterator[None]:
    from q_guardian.database.repositories.user_repository import InMemoryUserRepository
    from q_guardian.security import auth
    from q_guardian.security.token_blocklist import (
        InMemoryTokenBlocklistRepository,
        TokenBlocklistService,
    )

    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(
            auth,
            "_token_blocklist_instance",
            TokenBlocklistService(InMemoryTokenBlocklistRepository()),
        )
        mp.setattr(
            auth,
            "_api_key_service_instance",
            auth.APIKeyService(repository=auth.build_test_api_key_repository()),
        )
        mp.setattr(
            auth,
            "_authentication_service_instance",
            auth.AuthenticationService(user_repository=InMemoryUserRepository()),
        )
        yield
