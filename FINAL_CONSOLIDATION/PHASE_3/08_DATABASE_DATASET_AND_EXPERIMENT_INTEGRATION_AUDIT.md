# Phase 3 — 08 Database, Dataset and Experiment Integration Audit

Status: COMPLETE (read-only). Builds on Phase 2 inventory; verified code wiring without DB writes.

## 1. MongoDB wiring

- `MONGODB_URL` (settings) points at `mongodb://localhost:27117` in `.env` (db `q_guardian`); `.env.example` and `docker-compose` use `27017`.
- Phase 2 verified the only listener is `127.0.0.1:27017` (MongoDB 9.0.8); **27117 is not listening**. With the shipped `.env`, the app cannot reach Mongo unless the port is corrected — a configuration conflict, not resolved here.
- Repositories (`database/repositories/*`): `analysis_history`, `users`, `api_keys`, `token_blocklist`, and scan/report repositories. Connection is via `motor`/`pymongo`; startup does not hard-fail if Mongo is down (plugins degrade).

## 2. What is persisted vs not

| Data | Persistence | Location |
|---|---|---|
| Scan/analysis results | Yes | `analysis_history` (Mongo) via `AnalysisHistoryRepository` |
| Users | Yes | `users` (Mongo), bcrypt |
| API keys | Yes | `api_keys` (Mongo), sha256 |
| Token blocklist | Yes | `token_blocklist` (Mongo, TTL) |
| Scan evaluation jobs | In-service/partial | `ScanService` job runner; not a first-class durable collection |
| Reports | File artifacts | `reporting_service` writes downloadable report files |
| **IBM experiment history** | **No** | in-memory `_store` only; Mongo persistence explicitly deferred |
| ML/quantum training runs | File artifacts | `artifacts/`, `experiments/` |

## 3. Persistence implications

- `analysis_history` is the audit trail for scans (177 live in `q_guardian`, 569 in `q_guardian_test`; 435 in JSON backup with 51 unique prompts).
- **No collection contains ground-truth labels** — Phase 2 established `analysis_history` is inference logging only, all rows `valid`. There is therefore no in-DB supervised dataset; training uses file JSONL sets.
- IBM hardware runs would not survive restart because experiment history is memory-only; this blocks reliable hardware provenance capture even if a job were submitted.

## 4. Dataset authority (from Phase 2, reconciled)

- File-based, no DB authority. Richest assembled labeled set is `arm_d` (6,269 rows). Deepset mirrored as `data/prompt_injections.jsonl`.
- `benchmark_v1` manifest describes 9,781 deduped rows (sha256 `5f5c6ee2...`) but the **data file is missing/unsupported** — unverified content.
- Datasets are surfaced through `dataset_service`/`datasets` endpoints (catalog + prepare), and consumed by `training_service` and `ScanService`.

## 5. Experiment/artifact integration

- Default ML bundle: `artifacts/campaign_model_v2/model` (params.json, `hybrid_evaluator.joblib`, `.sha256`, provenance) — integrity-checked on load.
- Experiment outputs under `artifacts/experiments/*` (qsvm_evaluation, qsvm_multiseed, calibration, fusion_analysis, model/feature ablation, adversarial_robustness, external_generalization, distribution_shift, class_imbalance, jbb_error_analysis, semantic_features, baseline, auto_threshold, training_diversity) are **study outputs**, not live pipeline state.
- `artifacts/quantum_model_v2_phase3/` is a **simulated** quantum training bundle (`is_hardware:false`).

## 6. Integration verdict

- Scan -> `analysis_history` is wired and real.
- Training -> artifacts is wired and real (file-based).
- Datasets -> training/scan is wired (file-based).
- **IBM experiment history -> Mongo is NOT wired** (gap; see reports 07/13).
- DB port conflict (27117 vs 27017) must be resolved in a later (non-Phase-3) task; do not alter config now.
- No labeled dataset exists in any DB; all supervised training depends on files; `benchmark_v1` needs reconstruction/verification in a later phase.

Evidence: Phase 2 `database_collection_inventory.csv`, `training_data_quality_comparison.csv`, `dataset_counts.json`.
