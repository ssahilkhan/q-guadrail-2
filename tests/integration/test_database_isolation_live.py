"""Every application client and repository resolves to the isolated database."""

from __future__ import annotations

import pytest

from q_guardian.config.settings import get_settings
from q_guardian.database import client as db_client_module


async def test_repositories_resolve_to_the_test_database(client: object) -> None:
    from q_guardian.database.repositories.analysis_history import (
        MongoAnalysisHistoryRepository,
    )
    from q_guardian.database.repositories.user_repository import MongoUserRepository
    from q_guardian.security.token_blocklist import MongoTokenBlocklistRepository

    db_client = db_client_module.get_db_client()
    try:
        database = db_client.database
    except Exception:
        pytest.skip("MongoDB is not reachable")

    assert database.name == "q_guardian_test"
    assert get_settings().database.database == "q_guardian_test"
    for repository in (
        MongoAnalysisHistoryRepository(),
        MongoUserRepository(),
        MongoTokenBlocklistRepository(),
    ):
        assert repository.collection.database.name == "q_guardian_test"
