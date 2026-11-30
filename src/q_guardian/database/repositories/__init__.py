"""Persistent repositories for Q-Guardian.

Repositories encapsulate all MongoDB access behind small, testable
interfaces. Production code depends on the protocol; tests may supply
fakes.
"""

from q_guardian.database.repositories.analysis_history import (
    MAX_HISTORY,
    AnalysisHistoryRepository,
    InMemoryAnalysisHistoryRepository,
    MongoAnalysisHistoryRepository,
)
from q_guardian.database.repositories.api_keys import (
    APIKeyRepository,
    InMemoryAPIKeyRepository,
    MongoAPIKeyRepository,
    build_default_api_key_repository,
    build_test_api_key_repository,
)

__all__ = [
    "MAX_HISTORY",
    "AnalysisHistoryRepository",
    "InMemoryAnalysisHistoryRepository",
    "MongoAnalysisHistoryRepository",
    "APIKeyRepository",
    "InMemoryAPIKeyRepository",
    "MongoAPIKeyRepository",
    "build_default_api_key_repository",
    "build_test_api_key_repository",
]
