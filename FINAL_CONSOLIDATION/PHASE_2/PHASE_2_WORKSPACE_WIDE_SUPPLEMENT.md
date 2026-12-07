# Phase 2 — Workspace-Wide Supplement

**Date:** 2026-12-07  
**Purpose:** Extend Phase 2 database, dataset, and storage discoveries to the full workspace `D:\Projects\Quantum`.  
**Original Phase 2 Scope:** `D:\Projects\Quantum\Q_Gaudrail_main_candidate` only (Reports 01–09).  
**Status:** Read-only validation. No modifications to original reports.

---

## 1. Workspace Context

Phase 2 (Reports 01–09, 7 evidence files) covered **only** `Q_Gaudrail_main_candidate`. The parent workspace contains **15 additional directories**, including **10 git repositories** representing phase snapshots and a separate research workspace.

| Directory | Type | Git Repo | Relation to Main_Candidate |
|---|---|---|---|
| Q_Gaudrail | Primary repo | Yes | Base/original; older than main_candidate |
| Q_Gaudrail_phase2 | Phase snapshot | Yes | 2026-12-01 snapshot |
| Q_Gaudrail_phase3 | Phase snapshot | Yes | 2026-12-06 snapshot |
| Q_Gaudrail_phase3_qv2 | Phase variant | Yes | 2026-12-06 with research/ |
| Q_Gaudrail_phase5 | Phase snapshot | Yes | 2026-12-02 snapshot |
| Q_Gaudrail_phase6 | Phase snapshot | Yes | 2026-12-03 snapshot |
| Q_Gaudrail_phase7 | Phase snapshot | Yes | 2026-12-03/04 snapshot; has .env |
| Q_Gaudrail_unified | Unified worktree | Yes | 2026-12-04 latest unified |
| Q_Gaudrail_integration_wt | Integration worktree | Yes | 2026-12-05 integration |
| Q_Gaudrail_research_qexp_20261204_111357 | Research snapshot | Yes | 2026-12-04 quantum exp |
| Q_Gaudrail_research | Research workspace | No | Validation, papers, figures |
| Q_Gaudrail_recovery* | Recovery artifacts | No | Patch files, raw recovery |
| _backups | Git bundles | No | Migration bundles, manifest |
| QuantumDevTOOL | Separate tool | Yes | Unrelated project |
| src | Legacy source | No | 2026-09-04 |

---

## 2. MongoDB Instance Coverage Extension

### 2.1 Host-Level MongoDB (Unchanged)
- **Single MongoDB instance** on host: `127.0.0.1:27017`, v9.0.8, auth disabled
- **No other MongoDB listeners** on any port (27117, 27018, 27019, etc.)
- All projects share this single host MongoDB if they connect

### 2.2 Project-Level MongoDB Configurations
| Project | .env MONGODB_URL | .env.example MONGODB_URL | Notes |
|---|---|---|---|
| Q_Gaudrail_main_candidate | `mongodb://localhost:27117` | `mongodb://localhost:27117` | **Dead port** — 27117 not listening |
| Q_Gaudrail | (no .env) | `mongodb://localhost:27117` | Example only |
| Q_Gaudrail_phase2 | (no .env) | `mongodb://localhost:27117` | Example only |
| Q_Gaudrail_phase3 | (no .env) | `mongodb://localhost:27117` | Example only |
| Q_Gaudrail_phase3_qv2 | (no .env) | `mongodb://localhost:27117` | Example only |
| Q_Gaudrail_phase5 | (no .env) | `mongodb://localhost:27117` | Example only |
| Q_Gaudrail_phase6 | (no .env) | `mongodb://localhost:27117` | Example only |
| Q_Gaudrail_phase7 | **Has .env** | `mongodb://localhost:27117` | **Actual .env present** — may have real config |
| Q_Gaudrail_unified | (no .env) | `mongodb://localhost:27117` | Example only |
| Q_Gaudrail_integration_wt | (no .env) | `mongodb://localhost:27117` (6159 bytes) | Different .env.example |
| Q_Gaudrail_research_qexp | (no .env) | `mongodb://localhost:27117` | Example only |

**Key Finding:** Only **main_candidate** and **phase7** have actual `.env` files. All others only have `.env.example`. All point to dead port 27117. The live MongoDB is on 27017.

### 2.3 Embedded MongoDB Data Directories
| Project | mongodb_data_27017/ | test_mongodb_data/ | mongodb_backups/ |
|---|---|---|---|
| Q_Gaudrail_main_candidate | ✅ 214 MB | ✅ 216 MB | ✅ 2 JSON backups |
| All other projects | ❌ | ❌ | ❌ |

**Correction to Report 03:** The orphaned WiredTiger directories and JSON backups are **unique to main_candidate**. They do not exist in other phase snapshots.

---

## 3. Database Collections Coverage Extension

### 3.1 Live Database (Host 27017)
- **Databases:** `q_guardian`, `q_guardian_test`, `admin`
- **Collections:** `analysis_history`, `api_keys`, `users`, `token_blocklist`
- **Counts (Report 04):** `q_guardian.analysis_history` 177 docs = 17 unique prompts; `q_guardian_test.analysis_history` 569 docs = 14 unique prompts
- **Labels:** **0 valid labeled examples** in any collection
- **Applicability:** Single host MongoDB serves all projects — no per-project databases found

### 3.2 Orphaned WiredTiger Directories (Main_Candidate Only)
| Directory | Catalog Collections | analysis_history.wt Size |
|---|---|---|
| mongodb_data_27017/ | q_guardian.analysis_history, q_guardian.token_blocklist, admin.system.version | ~966 KB |
| test_mongodb_data/ | q_guardian_test.{analysis_history,api_keys,users,token_blocklist} | ~1.16 MB |

**Status:** Live doc counts **unverified** (requires starting mongod — forbidden).

---

## 4. Dataset Coverage Extension

### 4.1 Baseline Data Files (Replicated Across All Phase Snapshots)
All 10 git repository projects contain **identical** `data/` directory:
```
data/
├── benchmark_prompts.jsonl      (7,018 bytes)
└── prompt_injections.jsonl      (97,172 bytes)
```

**Verification:** Byte-for-byte identical across Q_Gaudrail, Q_Gaudrail_phase2, phase3, phase3_qv2, phase5, phase6, phase7, unified, integration_wt, research_qexp, main_candidate.

### 4.2 Training Datasets (Main_Candidate Primary)
Per Report 05 (main_candidate):
| Dataset | Rows | Source | Status |
|---|---|---|---|
| deepset | 662 | canonical in-domain | Verified |
| JBB | 200 | external eval | Verified |
| arm_d | 6,269 | assembled labeled | Verified (richest) |
| benchmark_v1 | 9,781 | manifest + sha256 | **UNVERIFIED — data file missing** |

### 4.3 Dataset Manifests in Other Projects
- **Q_Gaudrail_phase3_qv2:** Has `train_quantum_v2.py` at root — may generate additional datasets
- **Q_Gaudrail_research:** Contains `classical_validation_20261204_145307/` with `unseen_test_dataset.json`, `raw_predictions.csv`, and experiment data
- **Other phase snapshots:** No additional dataset manifests found in `experiments/` or `artifacts/` beyond main_candidate

---

## 5. Experiment & Model Artifact Coverage Extension

### 5.1 Model Bundles (Main_Candidate Primary)
Per Report 01/05 (main_candidate/artifacts/):
| Bundle | Type | Quantum | Notes |
|---|---|---|---|
| campaign_model_v2 | Classical (default) | false | Production |
| quantum_model_v2_phase3 | Simulator-trained | true | **Phase 3 QV2** |
| quantum_model_v2 | Simulator | true | |
| quantum_model_v1 | Simulator | true | |
| training_xgboost_fix | Classical | false | |
| training/deepset-rf-test | Classical | false | |
| test_model_quantum | Quantum | true | Test |

### 5.2 Model Bundles in Other Projects
| Project | artifacts/ Directory | Model Bundles |
|---|---|---|
| Q_Gaudrail | ✅ | Likely subset (older snapshot) |
| Q_Gaudrail_phase2 | ✅ | Likely subset |
| Q_Gaudrail_phase3 | ✅ | Likely subset |
| Q_Gaudrail_phase3_qv2 | ✅ | **May have phase3_qv2 variant** |
| Q_Gaudrail_phase5 | ✅ | Likely subset |
| Q_Gaudrail_phase6 | ✅ | Likely subset |
| Q_Gaudrail_phase7 | ✅ | Likely subset |
| Q_Gaudrail_unified | ✅ | Most recent |
| Q_Gaudrail_integration_wt | ✅ | Integration state |
| Q_Gaudrail_research_qexp | ✅ | Research snapshot |

**Note:** Full artifact inventory across all projects not completed — Phase 2 only scanned main_candidate.

### 5.3 Research Workspace Experiments (Q_Gaudrail_research)
Separate from Phase 2 scope. Contains:
- `classical_validation_20261204_145307/` — validation experiment with raw data, predictions, scans
- `quantum_advantage_20261204_113402/` — quantum advantage stats (STATS_PAIRED_COMPARISONS.csv)
- `ml_contribution_audit_20261204_151222/` — ML contribution analysis
- `paper/` — paper drafts, figures (fig1-3 PDF/PNG), peer review docs
- `runs/` — experiment runs
- `data/`, `data_raw/` — research datasets

---

## 6. File Inventory Coverage Extension

### 6.1 Main_Candidate (Report 01)
- 29,140 files / 1.55 GB (includes .venv 25,169 files / 759 MB)
- Non-venv: 3,971 files / 789 MB

### 6.2 Other Projects (Estimated)
Each phase snapshot project has similar structure but **without**:
- `FINAL_CONSOLIDATION/` (only in main_candidate)
- `mongodb_data_27017/`, `test_mongodb_data/`, `mongodb_backups/` (only in main_candidate)
- `.venv/` (may or may not be present)
- Research directories (only in main_candidate, phase3_qv2, research_qexp)

**Rough estimate:** ~2,000–3,000 non-venv files per project × 10 projects ≈ 20,000–30,000 additional files workspace-wide.

---

## 7. Port Configuration Coverage Extension

| Project | API Port | MongoDB Port | Notes |
|---|---|---|---|
| main_candidate | 8000 (.env), 8080 (run.py), 8000 (Makefile/Docker) | 27117 (.env) | 27117 dead |
| Q_Gaudrail | 8000 (Makefile/Docker) | 27117 (.env.example) | Example only |
| phase2 | 8000 | 27117 | Example only |
| phase3 | 8000 | 27117 | Example only |
| phase3_qv2 | 8000 | 27117 | Example only |
| phase5 | 8000 | 27117 | Example only |
| phase6 | 8000 | 27117 | Example only |
| phase7 | 8000 | 27117 (.env + .env.example) | **Has real .env** |
| unified | 8000 | 27117 | Example only |
| integration_wt | 8000 | 27117 | Example only |
| research_qexp | 8000 | 27117 | Example only |

**Consistency:** All projects configure API on 8000, MongoDB on 27117 (dead). Live MongoDB is 27017.

---

## 8. Required Additional Actions

### P0 — Critical
1. **Verify benchmark_v1 data file** in main_candidate/artifacts/ and check all other projects' artifacts/
2. **Inspect Q_Gaudrail_phase7 .env** — only other project with real .env; may have different MongoDB config
3. **Check Q_Gaudrail_phase3_qv2 artifacts/** for phase3_qv2 model bundle

### P1 — High
1. **Full artifact inventory** across all 10 project artifacts/ directories
2. **Dataset comparison** — verify arm_d, deepset, JBB manifests in other projects
3. **Research workspace integration** — catalog Q_Gaudrail_research datasets and validation results

### P2 — Medium
1. **File inventory** across all projects (excluding .venv)
2. **Backup/bundle catalog** — _backups/ contains git bundles and workspace manifest

---

## 9. Preservation Statement

All original Phase 2 reports (01–09) and evidence files (`file_inventory.csv`, `file_inventory_summary.json`, `mongodb_instances.csv`, `database_collection_inventory.csv`, `training_data_quality_comparison.csv`, `dataset_counts.json`, `duplicate_analysis_summary.json`) remain **unchanged** in `FINAL_CONSOLIDATION/PHASE_2/`.

This supplement extends findings to workspace-wide context without modifying historical records.