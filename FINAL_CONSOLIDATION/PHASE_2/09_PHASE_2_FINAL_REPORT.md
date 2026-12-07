# Phase 2 — Final Report: File & Database Discovery

**Date:** 2026-12-07
**Scope:** Read-only inventory of `D:\Projects\Quantum\Q_Gaudrail_main_candidate` (files) and MongoDB/data stores.
**Result:** Discovery complete. **Stopping for owner approval before Phase 3.** No files or databases were modified.

---

## 1. What was done (read-only)

- Full metadata walk of the repo: 29,140 files / 1.55 GB; extension and top-level breakdown.
- Exact-duplicate detection via size-grouped SHA-256 (17,554 files hashed; 937 dup groups).
- Live MongoDB enumeration via `pymongo` (server 9.0.8 on 127.0.0.1:27017): all DBs/collections, schemas, indexes, counts; users/roles (no secrets).
- Deep statistics of every `analysis_history` (unique prompts, decision distributions, label presence).
- JSON-backup inspection (`mongodb_backups/20261205_232658|232659`).
- Orphaned WiredTiger dir catalog extraction (`_mdb_catalog.wt` strings) — counts not opened.
- File-based dataset/manifest parse (deepset, jackhhao, dolly, JBB, trustair, jailbreakv, harmful-behaviors, arms A–D, benchmark_v1 manifest, hold-outs).
- Repo-wide DB/dataset reference scan (5,635 matches / 455 files).

## 2. Headline findings

1. **Only one live MongoDB:** `127.0.0.1:27017`, v9.0.8, auth disabled, dbPath outside the repo. **Port 27117 is not listening** despite `.env` pointing to it; docs conflict on whether 27117 is Mongo or the API port. 27117 is preserved as reserved/legacy.
2. **No database contains training labels.** `analysis_history` holds only decisions/scores. Raw doc counts are inflated: `q_guardian` 177 docs = **17 unique prompts**; `q_guardian_test` 569 = **14**; backup 435 = **51**. **0 valid labeled examples** in any DB.
3. **Training data is file-based:** deepset 662 (canonical in-domain); JBB 200 (external eval); assembled **arm_d = 6,269** labeled rows (richest); `benchmark_v1` claims **9,781** but its **data file is missing** (manifest + sha256 only, unverified).
4. **Two full MongoDB data dirs are committed inside the repo** (`mongodb_data_27017/` 214 MB, `test_mongodb_data/` 216 MB), orphaned (not attached). Their live counts are **unverified** (attaching requires starting an instance — forbidden). They are recovery candidates for a sandboxed Phase 3.
5. **27117-era data is recoverable** from `mongodb_backups/20261205_232658/q_guardian.json` (435 docs, 51 unique prompts, richest telemetry incl. `detection`/quantum).
6. **Duplication:** 937 exact hash groups, 1,582 redundant copies, ~10.2 MB wasted (mostly `.venv`). Material project dup: `train.jsonl` == `control.jsonl`; stale `build/` copy of `src/` pipeline.
7. **Length confound verified:** malicious prompts are much longer across families (e.g., jackhhao benign med 230 vs malicious 1,458 chars) — matches Phase-1 erratum and undermines in-domain metrics.

## 3. Deliverables produced (this directory)

| File | Content |
|---|---|
| `01_MAIN_CANDIDATE_COMPLETE_FILE_INVENTORY.md` | file totals, dirs, extensions, duplicates |
| `02_MAIN_CANDIDATE_DATABASE_AND_DATA_REFERENCE_DISCOVERY.md` | config/port/dataset references |
| `03_MONGODB_INSTANCE_AND_PORT_INVENTORY.md` | live instance, ports, orphan dirs, Docker |
| `04_DATABASE_AND_COLLECTION_INVENTORY.md` | DBs, schemas, indexes, counts, labels |
| `05_TRAINING_DATASET_AND_EXPERIMENT_INVENTORY.md` | all datasets/splits/manifests |
| `06_DATA_QUALITY_DUPLICATION_AND_PROVENANCE_AUDIT.md` | validity definition, dedup, provenance |
| `07_DATABASE_COMPARISON_AND_AUTHORITY_RECOMMENDATION.md` | ranking + recommended authority |
| `08_BACKUP_AND_MIGRATION_PLAN.md` | proposal only (not executed) |
| `09_PHASE_2_FINAL_REPORT.md` | this summary |
| `file_inventory.csv` | 29,140-row file list (path,size,mtime,sha256,notes) |
| `file_inventory_summary.json` | aggregated totals |
| `mongodb_instances.csv` | instance/port/status table |
| `database_collection_inventory.csv` | per-collection counts/index/labels |
| `training_data_quality_comparison.csv` | dataset comparison |
| `dataset_counts.json` | consolidated dataset counts |
| `duplicate_analysis_summary.json` | exact-dup summary |

## 4. Recommended action (needs approval)

**Recommended:** Make the **file corpus the training-data authority** (arm_d 6,269 / deepset 662 / JBB 200), and treat **MongoDB as operational state only**. Resolve the 27117-vs-27017 config mismatch with the owner; keep 27117 reserved. Optionally recover 27117-era history into a staging DB (de-duped to 51 unique prompts) for ops — **never** as training labels. Investigate the orphaned WiredTiger dirs only via sandbox copies.

## 5. Limitations / honesty statement

- SHA-256 not computed for unique-size files and 4 files >25 MB (`SKIPPED_LARGE`), so no 100% content-hash claim.
- Binary/`.pyc`/`.wt`/archive contents not read; `.wt` catalog read via printable-string extraction only.
- Orphaned Mongo dirs' live doc counts unverified (would require starting mongod — forbidden).
- `benchmark_v1` (9,781) unverified — data file missing.
- Docker daemon not running; containers unverifiable (not started).
- No external hosts contacted; only loopback 27017 probed, read-only.
- All numbers are from direct parsing/measurement; estimates/non-verified items are labelled as such.

## 6. STOP

Phase 2 is complete. Per instruction, **no Phase 3 work has begun and none will begin without explicit approval.**
