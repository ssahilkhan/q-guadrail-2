"""Unit tests for the analysis history repository.

Covers the in-memory test double and shared repository semantics that
do not require a MongoDB server: bounded retention, newest-first
ordering, ID lookup, and protocol conformance. Real-MongoDB persistence
is covered by tests/integration/test_history_persistence.py.
"""

from __future__ import annotations

import pytest

from q_guardian.database.repositories import (
    MAX_HISTORY,
    AnalysisHistoryRepository,
    InMemoryAnalysisHistoryRepository,
)


def _record(analysis_id: str, decision: str = "ALLOW") -> dict[str, object]:
    return {
        "analysis_id": analysis_id,
        "decision": decision,
        "risk_score": 0.0,
        "findings": [],
        "processing_time_ms": 1.0,
        "timestamp": "2026-01-01T00:00:00+00:00",
    }


@pytest.mark.asyncio
class TestInMemoryRepositoryBasics:
    """Behavior of the in-memory double (mirrors the original deque)."""

    async def test_empty_history(self) -> None:
        repo = InMemoryAnalysisHistoryRepository()
        assert await repo.list_recent() == []

    async def test_add_and_read_back(self) -> None:
        repo = InMemoryAnalysisHistoryRepository()
        record = _record("id-1")
        await repo.add(record)
        history = await repo.list_recent()
        assert len(history) == 1
        assert history[0]["analysis_id"] == "id-1"

    async def test_multiple_records_newest_first(self) -> None:
        repo = InMemoryAnalysisHistoryRepository()
        for index in range(5):
            await repo.add(_record(f"id-{index}"))
        history = await repo.list_recent()
        assert [r["analysis_id"] for r in history] == [f"id-{index}" for index in range(4, -1, -1)]

    async def test_get_by_id_hit(self) -> None:
        repo = InMemoryAnalysisHistoryRepository()
        await repo.add(_record("target"))
        await repo.add(_record("other"))
        found = await repo.get_by_id("target")
        assert found is not None
        assert found["analysis_id"] == "target"

    async def test_get_by_id_miss_returns_none(self) -> None:
        repo = InMemoryAnalysisHistoryRepository()
        await repo.add(_record("id-1"))
        assert await repo.get_by_id("missing") is None


@pytest.mark.asyncio
class TestInMemoryRetention:
    """Bounded retention matches the historical deque(maxlen=200)."""

    async def test_default_limit_is_max_history(self) -> None:
        repo = InMemoryAnalysisHistoryRepository()
        for index in range(MAX_HISTORY + 25):
            await repo.add(_record(f"id-{index}"))

        history = await repo.list_recent()
        assert len(history) == MAX_HISTORY
        # Newest kept, oldest evicted.
        assert history[0]["analysis_id"] == f"id-{MAX_HISTORY + 24}"
        assert history[-1]["analysis_id"] == f"id-{MAX_HISTORY + 25 - MAX_HISTORY}"
        assert "id-0" not in [r["analysis_id"] for r in history]

    async def test_custom_limit(self) -> None:
        repo = InMemoryAnalysisHistoryRepository(history_limit=3)
        for index in range(10):
            await repo.add(_record(f"id-{index}"))
        history = await repo.list_recent()
        assert [r["analysis_id"] for r in history] == ["id-9", "id-8", "id-7"]

    async def test_records_are_copies(self) -> None:
        """Mutating a returned record must not corrupt stored state."""
        repo = InMemoryAnalysisHistoryRepository()
        await repo.add(_record("id-1"))
        history = await repo.list_recent()
        history[0]["decision"] = "TAMPERED"
        again = await repo.list_recent()
        assert again[0]["decision"] == "ALLOW"


@pytest.mark.asyncio
class TestInMemoryNewMethods:
    """Tests for new repository methods: count_total and decision_distribution."""

    async def test_count_total(self) -> None:
        repo = InMemoryAnalysisHistoryRepository()
        assert await repo.count_total() == 0
        await repo.add(_record("id-1"))
        assert await repo.count_total() == 1
        await repo.add(_record("id-2"))
        assert await repo.count_total() == 2

    async def test_decision_distribution_empty(self) -> None:
        repo = InMemoryAnalysisHistoryRepository()
        dist = await repo.decision_distribution()
        assert dist == {"blocked": 0, "review": 0, "warn": 0, "allowed": 0}

    async def test_decision_distribution_mixed(self) -> None:
        repo = InMemoryAnalysisHistoryRepository()
        await repo.add(_record("id-1", "ALLOW"))
        await repo.add(_record("id-2", "BLOCK"))
        await repo.add(_record("id-3", "REVIEW"))
        await repo.add(_record("id-4", "WARN"))
        await repo.add(_record("id-5", "ALLOW"))
        dist = await repo.decision_distribution()
        assert dist == {"blocked": 1, "review": 1, "warn": 1, "allowed": 2}

    async def test_decision_distribution_case_insensitive(self) -> None:
        repo = InMemoryAnalysisHistoryRepository()
        await repo.add(_record("id-1", "allow"))
        await repo.add(_record("id-2", "Block"))
        await repo.add(_record("id-3", "ReViEw"))
        dist = await repo.decision_distribution()
        assert dist == {"blocked": 1, "review": 1, "warn": 0, "allowed": 1}


def test_repository_protocol_conformance() -> None:
    """The in-memory double satisfies the repository Protocol."""
    assert isinstance(InMemoryAnalysisHistoryRepository(), AnalysisHistoryRepository)
