# Phase 3 — 01 Complete Source Code Inventory

Status: COMPLETE (read-only). Target: `D:\Projects\Quantum\Q_Gaudrail_main_candidate`
Branch: `release/v2.0.0-publication` — HEAD `e1c4c8c5a788d9f6e9302e26751104a816852753`
Method: filesystem enumeration plus static reads (no startup scripts run, no tests executed, no DB writes, no IBM jobs submitted).

## 1. Scope and exclusions

First-party source counted **1,084 files** (`.py` 1,027; `.js` 48; `.html` 3; `.sh` 5; `.css` 1), excluding virtualenv, build output, caches, data corpora and model binaries:

- Excluded: `.venv/` (25,169 files / 759.6 MB), `.mypy_cache/`, `.pytest_cache/`, `__pycache__/`, `build/`, `node_modules/`, `*.egg-info` (metadata only), `mongodb_data_*/`, `test_mongodb_data/`, `logs/`, `artifacts/*.joblib` binaries (catalogued by reference).
- Whole-repo size (Phase 2): 29,140 files / 1,548,970,021 bytes (~1.55 GB); non-venv 3,971 files / 789,349,947 bytes.

## 2. Source files by top-level area

| Area | Files | Notes |
|---|---:|---|
| `src/` | 488 | Product code (`src/q_guardian`) |
| `tests/` | 329 | pytest suites (328 `.py` + `analytics.test.js`) |
| `research/` | 111 | Study scripts and evidence |
| `scripts/` | 77 | Ops/QA/benchmark/packaging helpers |
| repository root | 40 | Entry points + **25 dead `fix_*.py` + 13 `test_*.js` scratch scripts** |
| `experiments/` | 25 | Training-diversity experiment drivers |
| `examples/` | 8 | Example integrations |
| `artifacts/` | 2 | Source files only (binaries excluded) |
| `docs/` | 2 | Source files only (docs are `.md`) |
| `api/` | 1 | Vercel entry (`api/index.py`) |
| `deploy/` | 1 | Init/monitoring helpers |

## 3. Product package topology (`src/q_guardian`)

1,344 files / 10,676,185 bytes (Phase 2). `.py` module counts by subtree:

- Root: `__init__.py`, `cli.py` (24 KB), `main.py` (179 B, `app = create_app()`).
- `adapters/` 9 — framework adapters; **5 are stubs** (`autogen`, `semantic_kernel`, `openai_agents`, `google_adk`, `generic`) raising `NotImplementedError`.
- `analytics/` 11; `api/` (app + realtime 2 + services 12 + v1 + v1/endpoints 14); `audit/` 3; `backends/` 3.
- `benchmark/` 8; `config/` 5; `core/` 5; `database/` (3 + repositories 4); `datasets/` 7; `dependencies/` 2; `detectors/` 4.
- `embeddings/` (8 + providers 4); `evaluation/` 7 (incl. `pipeline.py` HybridEvaluator); `events/` 4; `exceptions/` 3; `framework/` 3.
- `fusion/` 3; `hooks/` 2; `logging/` 4; `middleware/` 5.
- `ml/` (9 + datasets 6 + detectors 2 + evaluation 2 + inference 2 + models 5 + training 2); `models/` 4 (incl. legacy `loading.py`).
- `observability/` 8 (+ alerts/dashboard/exporters/health/integrations/metrics/tracing 6 each).
- `pipelines/` 4; `plugins/` 3; `policy/` (8 + adapters 1 + composition 1 + core 8 + rbac 1 + storage 1).
- `quantum/` 10 (+ backends 6 + base + evaluation 2 + execution 2 + feature_maps + fusion/strategies + kernels + models); `security/` 19; `secret_management/`; `schemas/`; `ui/`.
- `ui/static`: 36 files — `index.html`, `css/console.css` (35.5 KB), core JS (`api.js`, `auth.js`, `ui.js` 45 KB, `console.js` 21.4 KB, `analytics.js` 19.8 KB), and 28 `js/views/*.js` (~318.7 KB).

Key large modules (bytes):

| Module | Bytes | Role |
|---|---:|---|
| `security/auth.py` | 51,977 | JWT/API-key/user/RBAC |
| `security/pipeline.py` | 50,112 | Normalize/validate/features/rules |
| `quantum/backends/qiskit_backend.py` | 35,246 | Aer + IBM Runtime backends |
| `api/services/analysis.py` | 34,943 | Scan orchestration/facade |
| `api/v1/endpoints/ibm_quantum.py` | 32,264 | IBM HTTP surface (8 routes) |
| `quantum/models/vqc.py` | 31,157 | Variational quantum classifier |
| `quantum/models/qsvm.py` | 26,121 | Quantum-kernel SVM |
| `ml/detectors/hybrid_evaluator.py` | 25,252 | Trained-model detector adapter |
| `quantum/backends/simulator.py` | 24,312 | NumPy statevector simulator |
| `ml/plugin.py` | 22,400 | Unified scan plugin |
| `security/encoding.py` / `homoglyph.py` | 22,200 / 21,444 | Obfuscation defenses |
| `quantum/fusion/adapters.py` | 20,745 | Provider adapters |
| `security/inference_contract.py` | 20,366 | Canonical inference report |

## 4. Entry points (source location)

- `asgi.py` (root) — inserts `src` on `sys.path`, `app = create_app()`.
- `src/q_guardian/main.py` — 8 lines, `app = create_app()`.
- `run.py` — `uvicorn.run("src.q_guardian.main:app", host="0.0.0.0", port=8080, reload=True)`.
- `api/index.py` (Vercel) — `q_guardian.main:app`.
- `docker/Dockerfile` — `uvicorn q_guardian.main:app --host 0.0.0.0 --port ${PORT:-8000}`.
- `Makefile` / settings default — port **8000**.

## 5. Frontend / tests / scripts / artifacts

- Frontend: vanilla JS SPA (hash router), no bundler; served from `/ui` via `StaticFiles(html=True)`. 28 route views + shared `inference_panels.js`.
- Tests: 328 `.py` under `tests/` (unit 187, integration 55, observability 25, security 16, frontend 14, response 13, e2e 5, manual 4, deployment 1, db_guard 2, fixtures 2, root 4).
- Root scratch: 25 `fix_final*/fix_ibm_dashboard*/fix_paren*` scripts + 13 `test_*.js` — all one-off attempts to repair a JS paren in `ibm_quantum_dashboard.js`; not referenced by packaging/CI. The current on-disk JS is already balanced, so these are dead artifacts.
- Artifact bundles (`artifacts/*/model/`): `campaign_model_v2` (default, `quantum:false` classical), `quantum_model_v2_phase3` (simulator-trained), `quantum_model_v2`, `quantum_model_v1`, `training_xgboost_fix`, `training/deepset-rf-test`, `test_model_quantum`; each ships `hybrid_evaluator.joblib` + `.sha256` + `params.json`.
- Experiment evidence under `artifacts/experiments/`: qsvm_evaluation, qsvm_multiseed, calibration, fusion_analysis, model_ablation, feature_ablation, adversarial_robustness, external_generalization, distribution_shift, class_imbalance, jbb_error_analysis, semantic_features, baseline, auto_threshold, training_diversity.

## 6. Working-tree state (material)

The release branch tree is **dirty**: 87 changes (19 modified, 5 deleted, 63 untracked). Notably untracked and therefore **not committed to the release branch**:

- `src/q_guardian/api/v1/endpoints/ibm_quantum.py`, `ui/static/js/views/ibm_quantum_dashboard.js`, `tests/unit/test_ibm_quantum_integration.py`.
- `docs/quantum/hardware/` (7 files) and `docs/release/phase_reports/PHASE5_*.md` (8 files).
- New package `__init__.py` files under `backends/`, `detectors/`, `fusion/`, `pipelines/` while earlier `_init__.py` files are deleted — an **in-progress package-consolidation refactor**.
- `FINAL_CONSOLIDATION/` (this output), `QUICKSTART.md`, ~40 scratch scripts.

Tracked-but-modified: `api/v1/router.py`, `quantum/backends/{__init__,manager,qiskit_backend}.py`, `secret_management/wiring.py`, `security/auth.py`, `ui/static/index.html`, `ui/static/js/console.js`, `README.md`, `pyproject.toml`, three Phase-5 reports.

## 7. Generated / duplicate code

Phase 2 found 937 exact-duplicate groups (2,519 files, 10.6 MB redundant), mostly under `.venv/`. Material first-party duplicate: `build/lib/q_guardian/security/pipeline.py` == `src/q_guardian/security/pipeline.py` (build output). Training split duplicate: `artifacts/training_xgboost_fix/splits/train.jsonl` == `experiments/training_diversity/train_sets/control.jsonl`.

## 8. Reconciliation vs Phase 2

- 1,084 source files is consistent with Phase 2 `src` 1,344 total files (which includes non-source assets) and 329 test files.
- Test count differs by one between tallies (328 `.py` + `analytics.test.js` = 329). Immaterial; both derive from the same tree.
- No source file was modified during Phase 3.

Evidence: `source_file_inventory.csv` (directory summary + key files). Authoritative full listing can be regenerated from the same enumeration.
