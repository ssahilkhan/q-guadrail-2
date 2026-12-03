"""Retention cleanup for MongoDB backup directories."""

from __future__ import annotations

import os
import time
from typing import TYPE_CHECKING

from scripts.ops.mongodb_backup import MANIFEST_NAME, prune_old_backups

if TYPE_CHECKING:
    from pathlib import Path


def _backup_dir(root: Path, name: str, age_days: int) -> Path:
    path = root / name
    path.mkdir()
    (path / MANIFEST_NAME).write_text("{}", encoding="utf-8")
    timestamp = time.time() - (age_days * 86400)
    os.utime(path, (timestamp, timestamp))
    return path


def test_prune_old_backups_keeps_current_and_other_databases(tmp_path: Path) -> None:
    old = _backup_dir(tmp_path, "q_guardian_20260101", 40)
    current = _backup_dir(tmp_path, "q_guardian_20261203", 0)
    other = _backup_dir(tmp_path, "other_db_20260101", 40)

    removed = prune_old_backups(tmp_path, "q_guardian", 30, keep=current)

    assert removed == [old]
    assert not old.exists()
    assert current.exists()
    assert other.exists()
