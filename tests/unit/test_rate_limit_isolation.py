"""The autouse per-test rate-limit reset must isolate tests without hiding real defects."""

from __future__ import annotations

import asyncio

import pytest

from q_guardian.security.auth import get_rate_limit_service


@pytest.mark.asyncio
async def test_limit_enforced_and_state_persists_within_a_test() -> None:
    svc = get_rate_limit_service()
    assert get_rate_limit_service() is svc  # singleton within a test
    results = [await svc.check_rate_limit("ip-a", limit=3, window=60) for _ in range(5)]
    assert results == [True, True, True, False, False]
    assert await svc.check_rate_limit("ip-b", limit=3, window=60)  # keys are independent


@pytest.mark.asyncio
async def test_concurrent_checks_never_exceed_limit() -> None:
    svc = get_rate_limit_service()
    out = await asyncio.gather(
        *(svc.check_rate_limit("ip-c", limit=10, window=60) for _ in range(100))
    )
    assert sum(out) == 10


@pytest.mark.asyncio
@pytest.mark.parametrize("round_", [1, 2])
async def test_fixture_isolates_consecutive_tests(round_: int) -> None:
    svc = get_rate_limit_service()
    assert not svc._requests, "state leaked from a previous test: reset fixture is not working"
    assert all([await svc.check_rate_limit("shared", limit=2, window=60) for _ in range(2)])
    assert not await svc.check_rate_limit("shared", limit=2, window=60)
