"""Backup -> restore -> verify round trip against an isolated MongoDB database."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from typing import TYPE_CHECKING

import pytest
from bson import ObjectId
from pymongo import MongoClient
from scripts.ops.mongodb_backup import backup_database, verify_backup
from scripts.ops.mongodb_restore import restore_database

from q_guardian.config.settings import get_settings

if TYPE_CHECKING:
    from pathlib import Path


def _live_client() -> MongoClient:
    uri = get_settings().database.url
    client: MongoClient = MongoClient(uri, serverSelectionTimeoutMS=2000)
    try:
        client.admin.command("ping")
    except Exception as exc:  # pragma: no cover - environment-dependent
        client.close()
        pytest.skip(f"MongoDB unavailable: {exc}")
    return client


@pytest.mark.integration
def test_backup_restore_round_trip(tmp_path: Path) -> None:
    client = _live_client()
    uri = get_settings().database.url
    source = "q_guardian_p3_" + uuid.uuid4().hex[:12]
    target = "q_guardian_p3_" + uuid.uuid4().hex[:12]
    created = datetime.now(UTC)
    try:
        db = client[source]
        db["documents"].insert_many(
            [
                {"_id": ObjectId(), "value": value, "nested": {"created": created}}
                for value in range(5)
            ]
        )
        db.create_collection("empty")

        backup_dir = backup_database(uri, source, tmp_path / "backup")
        manifest = verify_backup(backup_dir)
        assert manifest["database"] == source
        assert manifest["total_documents"] == 5
        assert {entry["collection"] for entry in manifest["collections"]} == {
            "documents",
            "empty",
        }

        counts = restore_database(backup_dir, uri, target)
        assert counts == {"documents": 5, "empty": 0}

        restored = client[target]["documents"].find_one({"value": 3})
        assert restored is not None
        assert isinstance(restored["_id"], ObjectId)
        assert restored["nested"]["created"].year == created.year

        with pytest.raises(ValueError, match="not empty"):
            restore_database(backup_dir, uri, target)
        with pytest.raises(ValueError, match="refusing to restore over the source"):
            restore_database(backup_dir, uri, source)

        collection_file = next((backup_dir / "collections").glob("*.jsonl"))
        collection_file.write_text("{}\n", encoding="utf-8")
        with pytest.raises(ValueError, match="checksum mismatch"):
            verify_backup(backup_dir)
    finally:
        client.drop_database(source)
        client.drop_database(target)
        client.close()
