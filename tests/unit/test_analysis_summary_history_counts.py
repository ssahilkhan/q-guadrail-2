"""``AnalysisService.summary()`` reports the persisted total and full distribution, not the window.

The history repository returns at most ``MAX_HISTORY`` (200) records, but the console summary must
report how many scans are really stored and how their decisions split. A stub repository stands in
for MongoDB (485 stored, 200 returned); nothing here touches a real database.
"""

from __future__ import annotations

from typing import Any

import pytest

from q_guardian.api.services.analysis import AnalysisService
from q_guardian.database.repositories.analysis_history import MAX_HISTORY

TOTAL_STORED = 485
DISTRIBUTION = {"blocked": 120, "review": 210, "warn": 45, "allowed": 110}


class _WindowedHistory:
    """Behaves like the Mongo repository: bounded recent list, unbounded count and aggregate."""

    def __init__(self, stored: dict[str, int]) -> None:
        self._stored = stored

    async def add(self, payload: dict[str, Any]) -> None:  # pragma: no cover - unused
        raise NotImplementedError

    async def list_recent(self, user_id: str | None = None, is_admin: bool = False) -> list[dict[str, Any]]:
        total = sum(self._stored.values())
        return [
            {"analysis_id": f"a{i}", "decision": "block"} for i in range(min(total, MAX_HISTORY))
        ]

    async def get_by_id(self, analysis_id: str, user_id: str | None = None, is_admin: bool = False) -> dict[str, Any] | None:  # pragma: no cover
        return None

    async def count_total(self) -> int:
        return sum(self._stored.values())

    async def decision_distribution(self) -> dict[str, int]:
        return dict(self._stored)


@pytest.mark.asyncio
async def test_summary_reports_485_stored_with_only_200_displayed() -> None:
    service = AnalysisService(history_repository=_WindowedHistory(DISTRIBUTION))

    history = (await service.summary())["history"]

    assert history["total_stored"] == TOTAL_STORED
    assert history["displayed"] == MAX_HISTORY == 200
    assert {k: history[k] for k in DISTRIBUTION} == DISTRIBUTION
    assert sum(history[k] for k in DISTRIBUTION) == TOTAL_STORED


@pytest.mark.asyncio
async def test_summary_for_an_empty_store_is_all_zero() -> None:
    service = AnalysisService(
        history_repository=_WindowedHistory({"blocked": 0, "review": 0, "warn": 0, "allowed": 0})
    )

    history = (await service.summary())["history"]

    assert history["total_stored"] == 0
    assert history["displayed"] == 0
    assert all(history[k] == 0 for k in DISTRIBUTION)


@pytest.mark.asyncio
async def test_summary_inference_block_stays_scoped_to_the_window() -> None:
    """``inference`` aggregates the loaded window; the persisted total lives only in ``history``."""
    service = AnalysisService(history_repository=_WindowedHistory(DISTRIBUTION))

    data = await service.summary()

    assert data["inference"]["scans"] == MAX_HISTORY
    assert data["history"]["total_stored"] == TOTAL_STORED
