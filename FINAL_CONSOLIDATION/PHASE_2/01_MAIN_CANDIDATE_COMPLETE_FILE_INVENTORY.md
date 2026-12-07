# Phase 2 — Report 01: Main Candidate Complete File Inventory

**Scope:** `D:\Projects\Quantum\Q_Gaudrail_main_candidate`
**Mode:** Read-only metadata walk (no file modified, moved, or deleted)
**Date:** 2026-12-07
**Evidence:** `file_inventory.csv` (29,140 rows), `file_inventory_summary.json`, `duplicate_analysis_summary.json`

---

## 1. Totals

| Metric | Value |
|---|---|
| Files (all, incl. `.venv`) | **29,140** |
| Total bytes | **1,548,970,021** (~1.55 GB) |
| Non-`.venv` files | 3,971 |
| Non-`.venv` bytes | 789,349,947 (~789 MB) |
| Directories created by Phase 1/2 | `FINAL_CONSOLIDATION/PHASE_1` (7 files), `FINAL_CONSOLIDATION/PHASE_2` |

> ~49% of bytes and 86% of file count are the local virtualenv (`.venv`). The "real" project surface is ~789 MB / 3,971 files.

## 2. Top-level breakdown (by bytes)

| Top-level | Files | Bytes | % of total |
|---|---:|---:|---:|
| `.venv` | 25,169 | 759,620,074 | 49.0% |
| `test_mongodb_data` | 37 | 216,147,825 | 14.0% |
| `mongodb_data_27017` | 52 | 213,942,331 | 13.8% |
| `.mypy_cache` | 18 | 160,018,661 | 10.3% |
| `artifacts` | 136 | 59,847,822 | 3.9% |
| `experiments` | 35 | 37,476,509 | 2.4% |
| `research` | 418 | 35,696,215 | 2.3% |
| `tests` | 977 | 24,253,856 | 1.6% |
| `logs` | 2 | 11,405,465 | 0.7% |
| `src` | 1,344 | 10,676,185 | 0.7% |
| `docs` | 177 | 5,684,020 | 0.4% |
| `mongodb_backups` | 3 | 4,798,816 | 0.3% |
| `build` | 487 | 3,222,064 | 0.2% |
| `dist` | 2 | 1,714,786 | 0.1% |
| `reports` | 41 | 1,311,487 | 0.1% |
| `examples` | 16 | 1,057,341 | 0.1% |
| `scripts` | 113 | 798,962 | 0.1% |
| `(root)` | 71 | 360,644 | 0.02% |
| `FINAL_CONSOLIDATION` | 7 | 94,345 | 0.006% |
| others | — | — | <0.05% each |

**Notable:** `test_mongodb_data/` (216 MB) and `mongodb_data_27017/` (214 MB) are full MongoDB WiredTiger data directories committed **inside the repository**, including 200 MB journal preallocations each. `.mypy_cache` alone is 160 MB.

## 3. Extension breakdown (top)

| Ext | Files | Bytes |
|---|---:|---:|
| `.pyc` | 11,359 | 216,623,587 |
| `.py` | 11,265 | 162,252,203 |
| `(none)` | 1,856 | 5,963,042 |
| `.pyi` | 1,148 | 5,506,820 |
| `.pyd` | 498 | 154,095,616 |
| `.md` | 320 | 3,942,772 |
| `.txt` | 271 | 3,531,283 |
| `.json` | 246 | 35,479,072 |
| `.cpp` | 177 | 2,698,870 |
| `.hpp` | 157 | 2,347,658 |
| `.lib` | 136 | 2,754,680 |
| `.mat` | 111 | 70,756 |
| `.a` | 106 | 188,864 |
| `.c` | 103 | 964,370 |
| `.typed` | 102 | 1,671 |
| `.gz` | 102 | 1,096,494 |
| `.h` | 91 | 3,115,751 |
| `.csv` | 87 | 4,338,726 |
| `.js` | 84 | 883,585 |
| `.wt` | 64 | 3,788,800 |

Doc-type counts (`.md` 320, `.json` 246, `.csv` 87, `.txt` 271, plus `.pdf/.yml/.yaml/.docx/.pptx/.tex/.bib/.svg`) are consistent with Phase 1's 619 doc-type files (Phase 1 scoped to non-venv doc extensions; this walk includes build/test copies).

## 4. Duplicate detection (size-grouped SHA-256)

Full hashing of 1.55 GB exceeded the 120 s command limit, so hashing was done only on size-collision candidates (correct method for *exact* duplicate detection: equal files must have equal size).

| Metric | Value |
|---|---|
| Files hashed | 17,554 |
| Skipped (>25 MB, in dup size groups) | 4 (all the four 100 MB objects; 5 other >25 MB files are unique-size and were not hashed) |
| Unique-size files not hashed (cannot be exact dups) | 11,080 |
| Exact duplicate hash groups | **937** |
| Files in duplicate groups | 2,519 |
| Redundant copies | **1,582** |
| Wasted bytes | **10,672,967** (~10.2 MB) |

Largest / most material duplicate groups:

- `artifacts/training_xgboost_fix/splits/train.jsonl` == `experiments/training_diversity/train_sets/control.jsonl` (2,315,268 B) — **same training data in two trees**.
- `reports/research_results/pip_audit_2026-11-30.json` == `reports/security/pip_audit_2026-11-30.json` (375,487 B).
- `research/experiments/quantum_integration_phase3/.../publication_inventory.json` == `.../remediation/inventory_final.json` (128,988 B).
- `build/lib/q_guardian/security/pipeline.py` == `src/q_guardian/security/pipeline.py` (50,112 B) — stale build copy of source.
- Remaining groups are dominated by `.venv` site-packages executables/vendored libs (expected, not project-owned).

## 5. Limitations / honesty notes

- SHA-256 was **not** computed for unique-size files and for 4 files >25 MB; inventory rows carry `SKIPPED_LARGE` or empty `sha256` and are labelled accordingly. No 100% content hash claim is made.
- File *content* was not read for binaries, `.pyc`, `.pyd`, WiredTiger `.wt`, journals, or large archives. Existence, size, mtime, and extension only.
- Two repo-embedded Mongo data dirs are described in Reports 03/04; their live doc counts are **unverified** because attaching them requires starting a mongod instance (forbidden read-only).
