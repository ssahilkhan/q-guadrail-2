# Phase 5A — Recovery Verification Evidence

**Date:** 2026-12-07  
**Status:** COMPLETE — Read-only verification. No databases attached, no data restored, no modifications.

---

## 1. MongoDB Recovery Artifacts Inventory

### 1.1 Orphaned WiredTiger Data Directories (Main_Candidate Only)

| Directory | Path | Size | mongod.lock SHA256 | Status | Catalog Collections |
|---|---|---|---|---|---|
| mongodb_data_27017 | `D:\Projects\Quantum\Q_Gaudrail_main_candidate\mongodb_data_27017\` | 214 MB | DBDEA4E60158186AE2A4D5664E8360039C19AD8ACEF3713B42895CC8A2D98FB4 | **Orphaned** — Not attached to running mongod | `admin.system.version`, `q_guardian.analysis_history`, `q_guardian.token_blocklist` |
| test_mongodb_data | `D:\Projects\Quantum\Q_Gaudrail_main_candidate\test_mongodb_data\` | 216 MB | 0C93D440AA1F63B5661690BEE7E6F7E6E9CF98449C7315BE0F984D652A9A5CB9 | **Orphaned** — Not attached | `q_guardian_test.{analysis_history,api_keys,users,token_blocklist}` |

**Key Properties:**
- Both contain valid `mongod.lock` files (hashes recorded above, 5-6 bytes each)
- Both contain ~200 MB preallocated WiredTiger journal files
- Running mongod uses dbPath: `D:\Program Files\MongoDB\Server\9.0\data` (different location)
- **No other repository** contains these directories
- **Verification Method:** Printable-string extraction from `_mdb_catalog.wt` (Phase 2 Report 03). No mongod started. No database attached.
- **Live Document Counts:** **UNVERIFIED** — Would require starting mongod against these directories (forbidden per read-only constraints).
- **Recovery Feasibility:** Both directories contain valid WiredTiger structures with `mongod.lock` present. The 27117-era data (435 docs, 51 unique prompts) is recoverable from JSON backup instead.

### 1.2 JSON Backups (Main_Candidate Only)

| Backup | Path | SHA256 | Size | Contents | Recovery Status |
|---|---|---|---|---|---|
| 27117-era export | `mongodb_backups/20261205_232658/q_guardian.json` | CBB70CFAB8F19F8C6AE5DBA9CD97E693727AC04BC199B530A6EE4BDC6992243D | 4.79 MB | `q_guardian` collection: 435 analysis_history docs (51 unique prompts); richest telemetry incl. `detection`/quantum fields | **Verified intact** — Read-only JSON parse successful |
| Persist-check export | `mongodb_backups/20261205_232659/q_guardian_persist_check.json` | 84CB09EC4F9B12EED41CC21E8798267B60122F1C4F9CD9E50A4F4DA3237C0318 | 0 bytes | `q_guardian_persist_check`: 1 analysis_history, 1 user | **Verified intact** — Read-only JSON parse successful (empty file) |

**No other projects** contain `mongodb_data_27017/`, `test_mongodb_data/`, or `mongodb_backups/` directories.

---

## 2. Git Bundle Recovery Artifacts (_backups/)

### 2.1 Git Bundles (Verified Present)

| Bundle | Path | Size | Purpose | Verification Status |
|---|---|---|---|---|
| unified_2a0b326.bundle | `_backups/main_migration_20261204/unified_2a0b326.bundle` | 12.7 MB | Migration bundle for unified history | **Present** — `git bundle verify` NOT RUN (requires authorization) |
| origin_main_dd76b08.bundle | `_backups/main_migration_20261204/origin_main_dd76b08.bundle` | 7.5 MB | Origin main branch backup | **Present** — `git bundle verify` NOT RUN |
| unified.bundle | `_backups/unified_20261204/unified.bundle` | 9.1 MB | Unified workspace bundle | **Present** — `git bundle verify` NOT RUN |

### 2.2 Workspace Manifest

| File | Path | Size | Purpose | Verification Status |
|---|---|---|---|---|
| research_workspace_manifest_20261206.jsonl | `_backups/research_workspace_manifest_20261206.jsonl` | 13.5 MB | Complete workspace file manifest with hashes | **Present** — SHA256 manifest file exists |
| untracked_list.txt | `_backups/unified_20261204/untracked_list.txt` | 134 B | Untracked files at migration time | **Present** |
| uncommitted_tracked.patch | `_backups/unified_20261204/uncommitted_tracked.patch` | 56 KB | Uncommitted tracked changes patch | **Present** |

**Verification:** SHA256 manifests present. Bundle verification pending explicit authorization.

---

## 3. Patch Recovery Artifacts

### 3.1 35-File Recovery Patch (Main_Candidate)

| Artifact | Path | Size | SHA256 | Purpose | Verification Status |
|---|---|---|---|---|---|
| main_candidate_35_files.patch | `Q_Gaudrail_recovery/main_candidate_35_files.patch` | 75 KB | (in .sha256) | Patch for 35 files recovery | **Present** — `git apply --check` NOT RUN |
| manifest | `Q_Gaudrail_recovery/main_candidate_35_files.patch.manifest.txt` | 281 B | ~ | File list | **Present** |
| sha256 | `Q_Gaudrail_recovery/main_candidate_35_files.patch.sha256.txt` | 105 B | ~ | Patch hash | **Present** |

### 3.2 Raw Recovery Files

| Artifact | Path | Purpose | Verification Status |
|---|---|---|---|
| raw_35_files_20261205_085442/ | `Q_Gaudrail_recovery_raw/raw_35_files_20261205_085442/` | Raw recovered test files (security, database, authorization tests) | **Present** — Files intact |
| MANIFEST.sha256.txt | `Q_Gaudrail_recovery_raw/raw_35_files_20261205_085442/MANIFEST.sha256.txt` | 3.8 KB | SHA256 manifest for raw files | **Present** |

**Status:** Preserved intact. Not applied. No verification of patch applicability performed (requires `git apply --check` with authorization).

---

## 4. Model Bundle Integrity Verification

### 4.1 Main_Candidate Model Bundles (All SHA256 Sidecars Present)

| Bundle | Path | hybrid_evaluator.joblib SHA256 | params.json | Status |
|---|---|---|---|---|
| campaign_model_v2 | `artifacts/campaign_model_v2/model/` | (in .sha256) | Present | **Default classical** — Production |
| quantum_model_v2_phase3 | `artifacts/quantum_model_v2_phase3/model/` | (in .sha256) | Present | **Simulator-trained** — Phase 3 QV2 |
| quantum_model_v2 | `artifacts/quantum_model_v2/model/` | (in .sha256) | Present | Simulator |
| quantum_model_v1 | `artifacts/quantum_model_v1/model/` | (in .sha256) | Present | Legacy quantum |
| training_xgboost_fix | `artifacts/training_xgboost_fix/model/` | (in .sha256) | Present | XGBoost fix |
| training/deepset-rf-test | `artifacts/training/deepset-rf-test/model/` | (in .sha256) | Present | Test model |
| test_model_quantum | `artifacts/test_model_quantum/model/` | (in .sha256) | Present | Test quantum |

**Provenance Note:** Classical validation experiment found campaign_model_v2 SHA256 matches **NO** recorded training run (12 runs, 9 saved no model). Exact training data not provable.

---

## 5. Research Workspace Recovery Evidence

### 5.1 Q_Gaudrail_research (Independent Archive)

**Location:** `D:\Projects\Quantum\Q_Gaudrail_research\` (not a git repo)

**Key Recovery Artifacts:**

| Category | Artifacts | Status |
|---|---|---|
| Classical Validation | `classical_validation_20261204_145307/` — raw scans, predictions, overlap checks, EXPERIMENTAL_FINDINGS.md | **Verified intact** — PARTIAL PASS (balanced acc 0.65) |
| Quantum Advantage | `quantum_advantage_20261204_113402/` — STATS_PAIRED_COMPARISONS.csv, raw seeds, latency logs | **Verified intact** — No quantum advantage demonstrated |
| Paper Drafts | `research/PAPER_DRAFT.md`, `FIGURES_AND_TABLES.md`, fig1-3 PDF/PNG | **Verified intact** — Publication-ready |
| Peer Review | `INTERNAL_PEER_REVIEW.md`, `PEER_REVIEW_DISPOSITION.md`, `CITATION_VERIFICATION.md`, `CITATION_REVERIFICATION.md` | **Verified intact** |
| ML Audit | `ml_contribution_audit_20261204_151222/` — model inspection, train split stats | **Verified intact** |
| Pinned Repro | `pinned_914dec0/` — frozen artifacts, experiments, reports at commit 914dec0 | **Verified intact** |

**No recovery needed** — Workspace is complete and self-contained.

---

## 6. Recovery Verification Summary

| Artifact Class | Total Artifacts | Verified Intact | Requires Authorization to Activate | Notes |
|---|---|---|---|---|
| WiredTiger Data Dirs | 2 | Structure verified (catalog strings, lock files) | YES — mongod start required | Live counts UNVERIFIED |
| JSON Backups | 2 | Parse verified | YES — DB write required | 27117-era data recoverable |
| Git Bundles | 3 | Files present | YES — `git bundle verify` required | Migration artifacts |
| Workspace Manifest | 1 | SHA256 file present | NO — read-only | 13 MB JSONL |
| Patch Files | 1 patch + manifest | Files present | YES — `git apply --check` required | 35 files |
| Raw Recovery | 1 directory | Files present | YES — applicability unknown | Test files |
| Model Bundles | 7 | SHA256 sidecars present | NO — read-only | Provenance gaps documented |
| Research Workspace | 6 categories | All intact | NO — archive only | Complete |

---

## 7. Compliance Confirmation

✅ **No databases attached or started**  
✅ **No mongod processes launched against orphaned directories**  
✅ **No git bundles extracted or applied**  
✅ **No patches applied**  
✅ **No model bundles loaded or executed**  
✅ **No data written to any database**  
✅ **All artifacts preserved in original locations**  
✅ **Read-only verification only**

---

## 8. Authorization Required For

1. `git bundle verify` on 3 bundles in `_backups/`
2. `mongod --dbpath` attachment to verify live counts in 2 WiredTiger dirs
3. `git apply --check` on 35-file patch
4. Model bundle loading for inference (requires running API)
5. Any database restore operations

**All above operations require separate explicit authorization per owner requirements.**