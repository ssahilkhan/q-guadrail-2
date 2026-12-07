# Phase 4.1 — Previous Findings Corrections and Additions

**Date:** 2026-12-07  
**Purpose:** Document corrections, additional evidence, and unresolved discrepancies discovered during workspace-wide coverage validation of Phase 2 and Phase 3.

---

## 1. Phase 2 Corrections and Additions

### 1.1 Scope Correction: Phase 2 Was Not Workspace-Wide

**Original Claim (Phase 2 Report 09, Line 4):** "Scope: Read-only inventory of `D:\Projects\Quantum\Q_Gaudrail_main_candidate` (files) and MongoDB/data stores."

**Correction:** Phase 2 explicitly scoped to `Q_Gaudrail_main_candidate` only. The workspace contains **15 additional project directories** (see `00C_NEWLY_DISCOVERED_PROJECTS_AND_IMPLEMENTATIONS.csv`) that were not inspected for databases, datasets, or storage.

**Impact:** 
- MongoDB instance inventory (Report 03) only covers the single host-level MongoDB (27017). Other projects may have different `.env` configurations pointing to different ports, but only one MongoDB process exists on the host.
- Dataset inventory (Report 05) only covers `Q_Gaudrail_main_candidate/data`, `experiments`, `artifacts`. Identical `data/` files exist in all phase snapshots (benchmark_prompts.jsonl, prompt_injections.jsonl).
- File inventory (Report 01) 29,140 files / 1.55 GB is **main_candidate only**. Total workspace size is significantly larger.

### 1.2 MongoDB Data Directories: Not Unique to Main_Candidate

**Original Finding (Report 03, Section 4):** Two orphaned WiredTiger directories (`mongodb_data_27017/`, `test_mongodb_data/`) found **inside main_candidate repo**.

**Addition:** These directories are **only in main_candidate**. Other project directories (Q_Gaudrail, Q_Gaudrail_phase2, etc.) do NOT contain embedded MongoDB data directories. The 214 MB + 216 MB are unique to main_candidate.

**Verification:** Checked all 10+ project directories — none have `mongodb_data_27017/` or `test_mongodb_data/` at top level.

### 1.3 Dataset Counts: Replicated Across Phase Snapshots

**Original Finding (Report 05, dataset_counts.json):** Training datasets: deepset 662, JBB 200, arm_d 6,269, benchmark_v1 9,781 (unverified).

**Addition:** The `data/` directory with `benchmark_prompts.jsonl` (7,018 bytes) and `prompt_injections.jsonl` (97,172 bytes) exists **identically** in:
- Q_Gaudrail
- Q_Gaudrail_phase2
- Q_Gaudrail_phase3
- Q_Gaudrail_phase3_qv2
- Q_Gaudrail_phase5
- Q_Gaudrail_phase6
- Q_Gaudrail_phase7
- Q_Gaudrail_unified
- Q_Gaudrail_integration_wt
- Q_Gaudrail_research_qexp_20261204_111357
- Q_Gaudrail_main_candidate

**Correction:** Dataset counts in Report 05 represent the **shared baseline** across all phase snapshots, not unique data per project. The `arm_d` 6,269 and `benchmark_v1` 9,781 manifests are in main_candidate's `experiments/` and `artifacts/` — need verification if they exist in other projects.

### 1.4 MongoDB Backups: Only in Main_Candidate

**Original Finding (Report 03, Section 4):** `mongodb_backups/20261205_232658/` and `20261205_232659/` with JSON exports.

**Addition:** These backup directories are **only in main_candidate**. Other projects do not have `mongodb_backups/` at top level.

---

## 2. Phase 3 Corrections and Additions

### 2.1 Scope Correction: Phase 3 Was Not Workspace-Wide

**Original Claim (Report 14, Line 7):** "Phase 3 audited the entire first-party source tree of `Q_Gaudrail_main_candidate` and all preserved worktrees."

**Correction:** Phase 3 covered `Q_Gaudrail_main_candidate` (release/v2.0.0-publication branch) and its **internal worktrees**. It did **not** cover the other **10+ independent project directories** in the workspace (Q_Gaudrail, Q_Gaudrail_phase2, Q_Gaudrail_phase3, etc.), each of which is a separate git repository with its own source tree.

**Impact:** The reported counts are **main_candidate only**:
- 1,084 first-party source files
- 52 API routes
- 28 frontend route views
- 328 Python test files
- 87 uncommitted changes (19M, 5D, 63 untracked)

These do **not** represent workspace-wide totals.

### 2.2 Source Code Topology: Main_Candidate Has Unique Directories

**Original Finding (Report 01, Section 3):** `src/q_guardian` module topology listed.

**Correction/Addition:** Main_candidate has **4 directories not present in other projects**:
- `src/q_guardian/backends/` (3 modules)
- `src/q_guardian/detectors/` (4 modules)
- `src/q_guardian/fusion/` (3 modules)
- `src/q_guardian/pipelines/` (4 modules)

Other projects (Q_Gaudrail, Q_Gaudrail_phase2, etc.) have `adapters/` (9 modules, 5 stubs) but **lack** these 4 directories. This confirms main_candidate is a **more evolved** version with the 87-change package refactor in progress.

**Evidence:** Directory comparison shows:
- Q_Gaudrail/src/q_guardian: NO backends/, detectors/, fusion/, pipelines/
- Q_Gaudrail_main_candidate/src/q_guardian: HAS backends/, detectors/, fusion/, pipelines/

### 2.3 Test Directory: Main_Candidate Has Additional Test Suite

**Original Finding (Report 01, Section 2):** `tests/` area: 329 files.

**Addition:** Main_candidate has `tests/deployment/` (1 file) which **does not exist** in Q_Gaudrail or other phase snapshots. Other projects have `tests/db_guard/`, `tests/e2e/`, `tests/fixtures/`, `tests/frontend/`, `tests/integration/`, `tests/manual/`, `tests/observability/`, `tests/response/`, `tests/security/`, `tests/unit/` — but not `deployment/`.

### 2.4 IBM Quantum Integration: Untracked Files Are Main_Candidate-Specific

**Original Finding (Report 14, Line 11):** "The most distinctive IBM capability is **untracked/uncommitted** in the working tree."

**Correction:** The untracked IBM files are **only in main_candidate**:
- `src/q_guardian/api/v1/endpoints/ibm_quantum.py`
- `ui/static/js/views/ibm_quantum_dashboard.js`
- `tests/unit/test_ibm_quantum_integration.py`
- `docs/quantum/hardware/` (7 files)
- `docs/release/phase_reports/PHASE5_*.md` (8 files)

Other projects have `api/v1/endpoints/ibm_quantum.py` as **tracked/committed** files (older versions), not untracked. The IBM dashboard JS exists in other projects but may be different versions.

### 2.5 Package Refactor: 87 Changes Are Main_Candidate-Specific

**Original Finding (Report 01, Section 6):** "In-progress package-consolidation refactor" with new `__init__.py` files under `backends/`, `detectors/`, `fusion/`, `pipelines/` while earlier `_init__.py` files deleted.

**Correction:** This refactor is **only in main_candidate**. Other projects still have the old structure with `adapters/` but not the new consolidated packages. The 87 changes (19M, 5D, 63 untracked) are unique to main_candidate's working tree.

### 2.6 Quantum Model Bundles: Phase3_QV2 Bundle Is Main_Candidate-Specific

**Original Finding (Report 01, Section 5):** "Artifact bundles: `quantum_model_v2_phase3` (simulator-trained)..."

**Addition:** The `quantum_model_v2_phase3` bundle (and `phase3_qv2` model) appears to be **unique to main_candidate** and the `Q_Gaudrail_phase3_qv2` project directory. Other phase snapshots have `quantum_model_v2`, `quantum_model_v1`, `training_xgboost_fix`, etc. but not the `phase3_qv2` variant.

---

## 3. Cross-Phase Discrepancies

### 3.1 File Count Discrepancy: Phase 2 vs Phase 3

**Phase 2 (Report 01):** `src/` = 1,344 files / 10.7 MB (includes all files in src/)
**Phase 3 (Report 01):** `src/` = 488 files (first-party source only, excludes .pyc, __pycache__, build/, etc.)

**Resolution:** Not a discrepancy — different counting methodologies. Phase 2 = all files metadata walk. Phase 3 = first-party source files only. Both refer to main_candidate only.

### 3.2 Test Count Discrepancy

**Phase 2 (implied from file_inventory.csv):** 977 files in `tests/` (includes all files)
**Phase 3 (Report 01):** 329 files in `tests/` (328 .py + 1 .js, first-party only)

**Resolution:** Phase 2 counts all files (including __pycache__, .pyc, fixtures data). Phase 3 counts only first-party test source files. Both main_candidate only.

### 3.3 MongoDB Port Configuration: Documentation Conflict Unresolved

**Phase 2 (Report 03, Section 3):** Three conflicting docs on port 27117:
- `FINAL_END_TO_END_INTEGRATION_VALIDATION.md` — Mongo on 27117 (485 records)
- `PHASE4_DEPLOYMENT_READINESS.md` — API server PORT=27117
- `.env` — API PORT=8000, Mongo 27117

**Status:** **UNVERIFIABLE** — These docs are in main_candidate. Other projects have similar `.env.example` files but the conflicting docs may not exist in all projects. Need to check each project for these specific documents.

---

## 4. Unresolved Verification Items

| Item | Phase | Status | Reason |
|---|---|---|---|
| Benchmark_v1 data file (9,781 claimed rows) | 2 | UNVERIFIABLE | Manifest + sha256 exist in main_candidate/artifacts/; data file missing. Not checked in other projects. |
| Orphaned WiredTiger dir live doc counts | 2 | UNVERIFIABLE | Requires starting mongod (forbidden). Only in main_candidate. |
| Docker container inspection | 2 | NOT DONE | Docker daemon not running. Applies to all projects. |
| IBM hardware job execution evidence | 3 | CONFIRMED NEGATIVE | No evidence in any project; docs explicitly negative. |
| qiskit_ibm_runtime installation | 3 | CONFIRMED ABSENT | Not in pyproject.toml / requirements.txt in any project. |
| IBM token presence (gitignored) | 3 | MAIN_CANDIDATE ONLY | Token file only found in main_candidate working tree. |
| Research experiment data (Q_Gaudrail_research) | 2/3 | PARTIAL | Separate research workspace with classical_validation, quantum_advantage, paper drafts — not covered by either phase. |
| QuantumDevTOOL project | 3 | NOT COVERED | Separate git repo, unrelated to Q_Gaudrail. |
| _backups git bundles | 2/3 | NOT INSPECTED | Contains migration bundles and workspace manifest — recovery artifacts. |

---

## 5. Required Additional Actions (Prioritized)

### P0 — Critical (Blockers for Phase 4 Architecture)

1. **Verify benchmark_v1 data file existence** across all projects with `artifacts/` directories
2. **Confirm IBM Quantum hardware status** — already confirmed negative; document as "not validated" in architecture
3. **Resolve 27117 port conflict** with project owner before any deployment architecture decisions

### P1 — High (Needed for Complete Consolidation)

1. **Source code comparison** across all 10+ project directories to identify unique implementations
2. **Git history aggregation** — each project is a separate repo; need unified view for retro
3. **Test coverage aggregation** — 328 tests in main_candidate; unknown in others
4. **Model bundle inventory** across all `artifacts/` directories
5. **Research workspace (Q_Gaudrail_research) integration** — contains validation results, paper drafts, figures

### P2 — Medium (Hygiene)

1. **Document port configurations** per project
2. **Catalog .env files** — main_candidate has actual `.env`; others have `.env.example` only (except phase7 which has `.env`)
3. **Clean up dead scratch scripts** (25 fix_*.py, 13 test_*.js) in main_candidate root

---

## 6. Preservation Confirmation

All original Phase 2 (9 reports + 7 evidence files) and Phase 3 (14 reports + 12 evidence CSVs) remain **unchanged** in their respective directories. This document records corrections and additions only — no historical reports were modified.

**Evidence Files Referenced (unchanged):**
- Phase 2: `file_inventory.csv`, `file_inventory_summary.json`, `mongodb_instances.csv`, `database_collection_inventory.csv`, `training_data_quality_comparison.csv`, `dataset_counts.json`, `duplicate_analysis_summary.json`
- Phase 3: `source_file_inventory.csv`, `api_endpoint_inventory.csv`, `frontend_component_inventory.csv`, `feature_implementation_matrix.csv`, `quantum_backend_inventory.csv`, `ibm_quantum_integration_inventory.csv`, `security_permission_inventory.csv`, `test_inventory.csv`, `dependency_inventory.csv`, `worktree_comparison.csv`, `gap_register.csv`