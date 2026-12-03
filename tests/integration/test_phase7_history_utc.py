"""Phase 7 P7-D4: persisted analysis timestamps came back without a UTC marker.

Reproduction (PHASE7_FINAL_VERIFICATION_REPORT.md): ``POST /api/v1/analysis/scan`` returned
``...Z`` but ``GET /api/v1/analysis[/{id}]`` returned naive ``...T11:15:50.150000``; the console
showed history and report times shifted by the browser's UTC offset (5 h 30 min in IST). Root
cause: BSON dates carry no zone and the shared client is not ``tz_aware``, so PyMongo returns
naive datetimes - the same cause as Phase 5 D4, fixed then only for API keys.
"""

from __future__ import annotations

import os
import uuid
from datetime import UTC, datetime

import pytest
from fastapi.encoders import jsonable_encoder
from pymongo import MongoClient

from q_guardian.database.repositories.analysis_history import (
    MongoAnalysisHistoryRepository,
    _as_utc,
)

MONGODB_URL = os.getenv("MONGODB_URL", "mongodb://localhost:27017")
if "27018" in MONGODB_URL:  # tests/conftest.py default; the local server listens on 27017
    MONGODB_URL = "mongodb://localhost:27017"
TEST_DATABASE = "q_guardian_test"


def _reachable() -> bool:
    try:
        client = MongoClient(MONGODB_URL, serverSelectionTimeoutMS=2000)
        client.admin.command("ping")
        client.close()
        return True
    except Exception:
        return False


def test_as_utc_reattaches_zone_at_any_depth() -> None:
    naive = datetime(2026, 12, 3, 11, 15, 50, 150000)
    aware = datetime(2026, 12, 3, 11, 15, 50, tzinfo=UTC)
    converted = _as_utc({"t": naive, "findings": [{"timestamp": naive}], "ok": aware, "n": 1})
    assert converted["t"].tzinfo is UTC
    assert converted["findings"][0]["timestamp"] == naive.replace(tzinfo=UTC)
    assert converted["ok"] is aware
    assert converted["n"] == 1


@pytest.mark.skipif(not _reachable(), reason="requires a running MongoDB server")
async def test_mongo_round_trip_keeps_the_instant_and_the_utc_marker() -> None:
    from motor.motor_asyncio import AsyncIOMotorClient

    client = AsyncIOMotorClient(MONGODB_URL, serverSelectionTimeoutMS=2000)
    collection = client[TEST_DATABASE][f"history_utc_{uuid.uuid4().hex}"]
    try:
        repository = MongoAnalysisHistoryRepository(collection=collection)
        written = datetime(2026, 12, 3, 11, 15, 50, 150000, tzinfo=UTC)
        await repository.add(
            {
                "analysis_id": "a1",
                "timestamp": written,
                "findings": [{"rule_id": "pi-001", "timestamp": written}],
            }
        )
        record = await repository.get_by_id("a1")
        listed = await repository.list_recent()
        assert record is not None
        assert record["timestamp"] == written
        assert record["timestamp"].tzinfo is not None
        assert record["findings"][0]["timestamp"] == written
        assert listed[0]["timestamp"] == written
        encoded = jsonable_encoder(record)
        assert encoded["timestamp"].endswith("+00:00")
        assert "created_at" not in record
    finally:
        await collection.drop()
        client.close()
