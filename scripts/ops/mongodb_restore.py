"""Restore a backup created by ``scripts.ops.mongodb_backup``.

Usage:
    python -m scripts.ops.mongodb_restore \
        --backup backups/q_guardian_20261203 \
        --database q_guardian_restore_test \
        --drop
"""

from __future__ import annotations

import argparse
import os
from pathlib import Path
from typing import Any

from bson import json_util
from pymongo import MongoClient

from scripts.ops.mongodb_backup import verify_backup

_BATCH_SIZE = 1000


def _load_collection(path: Path, collection: Any) -> int:
    batch: list[dict[str, Any]] = []
    count = 0
    with path.open("r", encoding="utf-8") as handle:
        for line in handle:
            if not line.strip():
                continue
            batch.append(json_util.loads(line))
            if len(batch) >= _BATCH_SIZE:
                collection.insert_many(batch, ordered=False)
                count += len(batch)
                batch = []
    if batch:
        collection.insert_many(batch, ordered=False)
        count += len(batch)
    return count


def restore_database(
    backup_dir: Path,
    uri: str,
    target_database: str,
    *,
    drop: bool = False,
    allow_same_database: bool = False,
) -> dict[str, int]:
    """Restore ``backup_dir`` into ``target_database`` and verify counts."""
    manifest = verify_backup(backup_dir)
    source_database = str(manifest["database"])
    if target_database == source_database and not allow_same_database:
        msg = (
            "refusing to restore over the source database; "
            "use --allow-same-database only for a deliberate in-place restore"
        )
        raise ValueError(msg)

    client = MongoClient(uri, serverSelectionTimeoutMS=5000)
    counts: dict[str, int] = {}
    try:
        db = client[target_database]
        for entry in manifest["collections"]:
            name = str(entry["collection"])
            collection = db[name]
            if drop:
                collection.drop()
            elif collection.count_documents({}, limit=1) > 0:
                msg = (
                    f"target collection is not empty: {target_database}.{name}; "
                    "use --drop to replace it"
                )
                raise ValueError(msg)

            restored = _load_collection(backup_dir / str(entry["file"]), collection)
            expected = int(entry["count"])
            if restored != expected:
                msg = (
                    f"restore count mismatch for {target_database}.{name}: "
                    f"expected {expected}, restored {restored}"
                )
                raise ValueError(msg)
            counts[name] = restored
    finally:
        client.close()
    return counts


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--backup", required=True, type=Path, help="Backup directory")
    parser.add_argument(
        "--uri",
        default=os.getenv("MONGODB_URL", "mongodb://localhost:27017"),
        help="MongoDB connection URI (default: MONGODB_URL)",
    )
    parser.add_argument("--database", required=True, help="Target database")
    parser.add_argument(
        "--drop",
        action="store_true",
        help="Drop each target collection before restoring it",
    )
    parser.add_argument(
        "--allow-same-database",
        action="store_true",
        help="Allow an in-place restore over the source database",
    )
    args = parser.parse_args(argv)

    counts = restore_database(
        args.backup,
        args.uri,
        args.database,
        drop=args.drop,
        allow_same_database=args.allow_same_database,
    )
    total = sum(counts.values())
    print(f"restore complete: {args.database} ({total} documents, {len(counts)} collections)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
