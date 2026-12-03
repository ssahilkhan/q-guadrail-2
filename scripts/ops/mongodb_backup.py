"""Create a verified, restorable MongoDB backup without external tools.

The backup format is a directory containing one JSONL file per collection plus a
``manifest.json`` with collection counts and SHA-256 checksums. Documents use
MongoDB Extended JSON so ObjectId, dates and other BSON types survive a restore.

Usage:
    python -m scripts.ops.mongodb_backup --database q_guardian --out backups/q_guardian_20261203
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import time
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from bson import json_util
from pymongo import MongoClient

BACKUP_FORMAT = "qguardian-mongodb-backup-v1"
MANIFEST_NAME = "manifest.json"
_SAFE_NAME = re.compile(r"[^A-Za-z0-9_.-]+")


def _utc_now() -> str:
    return datetime.now(UTC).isoformat()


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _serialize_document(document: dict[str, Any]) -> str:
    extended = json.loads(json_util.dumps(document))
    return json.dumps(extended, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def _write_collection(collection: Any, path: Path) -> tuple[int, str]:
    count = 0
    digest = hashlib.sha256()
    with path.open("w", encoding="utf-8", newline="\n") as handle:
        for document in collection.find({}):
            line = _serialize_document(document) + "\n"
            handle.write(line)
            digest.update(line.encode("utf-8"))
            count += 1
    return count, digest.hexdigest()


def prune_old_backups(
    backup_root: Path,
    database: str,
    retain_days: int,
    *,
    keep: Path,
) -> list[Path]:
    """Remove old backup directories for ``database`` older than ``retain_days``."""
    cutoff = time.time() - (retain_days * 86400)
    removed: list[Path] = []
    prefix = f"{database}_"
    for candidate in backup_root.iterdir():
        if not candidate.is_dir() or candidate.resolve() == keep.resolve():
            continue
        if not candidate.name.startswith(prefix):
            continue
        if not (candidate / MANIFEST_NAME).is_file():
            continue
        if candidate.stat().st_mtime >= cutoff:
            continue
        shutil.rmtree(candidate)
        removed.append(candidate)
    return removed


def backup_database(
    uri: str,
    database: str,
    out_dir: Path,
    *,
    retain_days: int | None = None,
    backup_root: Path | None = None,
) -> Path:
    """Write a backup of ``database`` into ``out_dir`` and return the directory."""
    if out_dir.exists() and any(out_dir.iterdir()):
        msg = f"backup destination is not empty: {out_dir}"
        raise ValueError(msg)
    out_dir.mkdir(parents=True, exist_ok=True)
    collections_dir = out_dir / "collections"
    collections_dir.mkdir()

    client = MongoClient(uri, serverSelectionTimeoutMS=5000)
    try:
        db = client[database]
        entries: list[dict[str, Any]] = []
        total = 0
        for index, name in enumerate(sorted(db.list_collection_names())):
            safe = _SAFE_NAME.sub("_", name)
            relative = Path("collections") / f"{index:03d}_{safe}.jsonl"
            path = out_dir / relative
            count, checksum = _write_collection(db[name], path)
            entries.append(
                {
                    "collection": name,
                    "file": relative.as_posix(),
                    "count": count,
                    "sha256": checksum,
                }
            )
            total += count

        manifest = {
            "format": BACKUP_FORMAT,
            "created_at": _utc_now(),
            "database": database,
            "total_documents": total,
            "collections": entries,
        }
        (out_dir / MANIFEST_NAME).write_text(
            json.dumps(manifest, indent=2, sort_keys=True), encoding="utf-8"
        )
    finally:
        client.close()

    if retain_days is not None:
        root = backup_root or out_dir.parent
        prune_old_backups(root, database, retain_days, keep=out_dir)
    return out_dir


def verify_backup(backup_dir: Path) -> dict[str, Any]:
    """Validate a backup manifest and every collection checksum."""
    manifest_path = backup_dir / MANIFEST_NAME
    if not manifest_path.is_file():
        msg = f"manifest not found: {manifest_path}"
        raise ValueError(msg)
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    if manifest.get("format") != BACKUP_FORMAT:
        msg = f"unsupported backup format: {manifest.get('format')!r}"
        raise ValueError(msg)
    for entry in manifest.get("collections", []):
        path = backup_dir / str(entry["file"])
        if not path.is_file():
            msg = f"backup collection file missing: {path}"
            raise ValueError(msg)
        if _sha256_file(path) != entry["sha256"]:
            msg = f"checksum mismatch: {path}"
            raise ValueError(msg)
    return manifest


def _default_out(database: str) -> Path:
    stamp = datetime.now(UTC).strftime("%Y%m%d_%H%M%S")
    return Path("backups") / f"{database}_{stamp}"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--uri",
        default=os.getenv("MONGODB_URL", "mongodb://localhost:27017"),
        help="MongoDB connection URI (default: MONGODB_URL)",
    )
    parser.add_argument(
        "--database",
        default=os.getenv("MONGODB_DATABASE", "q_guardian"),
        help="Database to back up (default: MONGODB_DATABASE)",
    )
    parser.add_argument("--out", type=Path, help="Backup destination directory")
    parser.add_argument(
        "--retain-days",
        type=int,
        help="Delete older backup directories for this database after the backup",
    )
    parser.add_argument(
        "--backup-root",
        type=Path,
        help="Directory containing retained backups (default: parent of --out)",
    )
    args = parser.parse_args(argv)

    out_dir = args.out or _default_out(args.database)
    backup_database(
        args.uri,
        args.database,
        out_dir,
        retain_days=args.retain_days,
        backup_root=args.backup_root,
    )
    manifest = verify_backup(out_dir)
    print(
        f"backup complete: {out_dir} "
        f"({manifest['total_documents']} documents, "
        f"{len(manifest['collections'])} collections)"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
