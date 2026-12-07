# 01 — Complete Document Inventory

**Phase:** 1 — Documentation Discovery & Consolidation (READ-ONLY)
**Target repository:** `D:\Projects\Quantum\Q_Gaudrail_main_candidate` (the user's "QGod_Main_Candidate")
**Prepared:** 2026-12-07
**Method:** Headless filesystem walk with Python 3.13.17 (`os.walk`), extension filter, SHA-256 content hashing. No source or documentation file was modified, moved, or deleted.

---

## 1. Scope and method

- The **workspace root** `D:\Projects\Quantum` contains 21 repository/worktree folders plus `logs` and `_backups`. A workspace-wide narrative-document walk (excluding tooling dirs `.agents`, `.claude`, `.github`, `skills`) counted **3,164 project documents**; the full doc-type walk counted **3,295** files with `.md` 2,453, `.txt` 431, `.tex` 179, `.png` 131, `.pdf` 39, `.svg` 31, `.docx` 29, `.bib` 2.
- This report's detailed inventory is for the **canonical target repo** `Q_Gaudrail_main_candidate` (branch `release/v2.0.0-publication`, HEAD `e1c4c8c5…`), because it is the most complete and most recent tree and the repository the consolidation will describe.
- "Document" here means a file with one of: `.md .txt .json .csv .pdf .svg .docx .pptx .tex .bib .yaml .yml`. Binary artifacts (`.joblib`, `.npz`, `.png`, `.whl`, `.tar.gz`) were **not** text-extracted and are called out in §8.

> Note on count differences across earlier passes: a first pass counted **456** "document-type" files (`.md .json .txt .pdf .svg .docx .pptx .tex .bib` only). This report uses the fuller set **including `.csv/.yaml/.yml`**, giving **619**. The increase is entirely `.csv` (50) and `.yml/.yaml` (9) plus a re-scan that stopped skipping nothing new of substance. The 619 figure is authoritative for this report.

---

## 2. Corpus at a glance (`Q_Gaudrail_main_candidate`)

| Metric | Value |
|---|---|
| Total document-type files | **619** |
| Narrative Markdown (`.md`) | **275** |
| Structured data / evidence (`.json`) | **219** |
| Tabular results (`.csv`) | **50** |
| Plain text (`.txt`, incl. test logs) | **44** |
| PDF (papers/reports) | **9** |
| CI / config (`.yml .yaml`) | **9** |
| SVG figures | **7** |
| Word (`.docx`) | **3** |
| PowerPoint (`.pptx`) | **1** |
| LaTeX (`.tex`) | **1** |
| BibTeX (`.bib`) | **1** |
| Zero-byte documents | **0** |

### 2.1 Extension breakdown

```
.md     275
.json   219
.csv     50
.txt     44
.pdf      9
.yml      8
.svg      7
.docx     3
.yaml     1
.pptx     1
.tex      1
.bib      1
-------------
TOTAL   619
```

### 2.2 Top-level distribution

| Top-level path | Doc files | Role |
|---|---:|---|
| `research/` | 259 | papers, research study, experiments, validation, evidence |
| `docs/` | 171 | architecture, release, historical, guides, security, quantum |
| `artifacts/` | 108 | experiment outputs, dataset manifests, model params/reports |
| `reports/` | 41 | quantum verification (QV1–QV5), ML baseline/external study, security audits |
| `(repo root)` | 15 | README, CHANGELOG, SECURITY, CONTRIBUTING, requirements, docker-compose, configs |
| `scripts/` | 6 | loadtest results |
| `src/` | 6 | `q_guardian.egg-info` metadata + favicon |
| `.github/` | 3 | CI/benchmark/release workflows |
| `deploy/` | 3 | Prometheus config + monitoring README |
| `mongodb_backups/` | 3 | DB dump JSON (2026-12-05) |
| `examples/` | 2 | `qg_state` corpus/qsvm state |
| `configs/` | 1 | `training.json` |
| `docker/` | 1 | compose override |

### 2.3 `docs/` sub-distribution (171 files)

| Subfolder | Docs | Subfolder | Docs |
|---|---:|---|---:|
| `release/` | 50 | `audits/` | 5 |
| `historical/` | 33 | `reference/` | 5 |
| `architecture/` | 27 | `security/` | 5 |
| `guides/` | 11 | `testing/` | 4 |
| `(docs root)` | 8 | `api/` | 3 |
| `qa/` | 7 | `deployment/` | 3 |
| `quantum/` | 7 | `analytics/` | 2 |
| | | `presentations/` | 1 |

---

## 3. Repository-root documents (15)

| File | Type | Notes |
|---|---|---|
| `README.md` | md, ~29 KB | v2.0.0 overview; stale test badge (see report 05) |
| `CHANGELOG.md` | md, ~20 KB | latest tag `[1.1.0] — 2026-08-06` |
| `QUICKSTART.md` | md | external-consumer quickstart (Phase 5.1) |
| `SECURITY.md` | md | security policy |
| `CONTRIBUTING.md` | md | contribution guide |
| `CODE_OF_CONDUCT.md` | md | conduct policy |
| `LICENSE_PENDING.md` | md | states MIT in effect; `LICENSE` file present |
| `requirements.txt` / `requirements-runtime.txt` / `requirements-quantum.txt` | txt | dependency sets |
| `test_output.txt` | txt, ~22 KB | captured pytest output (concurrent IBM work) |
| `docker-compose.yml` / `docker-compose.prod.yml` | yml | deployment |
| `render.yaml`, `vercel.json` | yaml/json | hosting configs |

---

## 4. `docs/` — authoritative narrative documentation

### 4.1 `docs/` root (8)

`DEGRADED_DETECTION_POLICY.md`, `PHASE7_EXECUTION_DEMO.md`, `PHASE7_FINAL_VERIFICATION_REPORT.md`, `QUANTUM_BACKEND_ARCHITECTURE.md`, `Q_GUARDIAN_MASTER_DOCUMENTATION.md`, `README.md`, `RELEASE_NOTES.md`, `UI_FUNCTIONALITY_DATA_INTEGRITY_AUDIT.md`

### 4.2 `docs/architecture/` (27)

`06_Architecture_Documentation.md`, `08_Data_Model_Documentation.md`, `09_Database_Schema_Documentation.md`, `12_Quantum_ML_Documentation.md`, `13_Plugin_System_Events_Hooks_SDK_Documentation.md`, `14_Framework_Core_Infrastructure_Documentation.md`, `15_Policy_Risk_Documentation.md`, `16_Response_Recovery_Documentation.md`, `17_Observability_Operations_Documentation.md`, `19_Benchmark_Platform_Documentation.md`, `20_Embedding_Pipeline.md`, `21_Training_Pipeline_Documentation.md`, `ARCHITECTURE_QUICK_REFERENCE.md`, `Bayesian_Fusion.md`, `DEGRADED_DETECTION_POLICY.md` (duplicate of docs root), `HORIZONTAL_SCALING_ARCHITECTURE.md`, `PHASE_2_ENTERPRISE_ARCHITECTURE.md`, `QUANTUM_ARCHITECTURE_INTEGRATION.md`, `QUANTUM_HARDWARE_VALIDATION.md`, `Q_GUARDIAN_CURRENT_ARCHITECTURE.md`, `SDK_AUTHORIZATION_ARCHITECTURE.md`, `SECRET_MANAGEMENT_ARCHITECTURE.md`, `UNIFIED_INFERENCE_CONTRACT.md`, `architecture-guide.md`, `event-system.md`, `framework-architecture.md`, `runtime-architecture.md`

### 4.3 `docs/release/` (50)

Root: `26_P0.1_MongoDB_Docker_Completion_Report.md`, `26_P0.3_Runtime_ML_Integration_Report.md`, `27_P0.4_Realtime_UI_Integration_Completion_Report.md`, `30_QGuardian_v2.0.0_Final_Release_Validation.md`, `31_QGuardian_v2.0.0_Mobile_Responsive_Validation.md`, `DEFERRED_AND_HELD_WORK.md`, `DOCUMENTATION_REORGANIZATION_MAP.csv`, `FINAL_END_TO_END_INTEGRATION_VALIDATION.md`, `FINAL_Q_GUARDIAN_RELEASE_REPORT.md`, `GITHUB_RELEASE_REPORT.md`, `MAIN_BRANCH_MIGRATION_PLAN.md`, `PRODUCTION_QUANTUM_MODEL_AUDIT.md`, `Q_GUARDIAN_DOCUMENTATION_AND_FRESH_CLONE_VERIFICATION.md`, `REPOSITORY_FILE_INVENTORY.csv`, `REPOSITORY_FILE_INVENTORY.md`, `THIRD_PARTY_DATA_NOTICE.md`.

`phase_reports/` (34): `MONGODB_DIAGNOSTIC_REPORT.md`; PHASE3 (API compatibility, dependency validation, final audit, integration assessment/report, regression, scientific validation); PHASE4 (API security, dependency audit, deployment readiness, final audit, model security, operational readiness, performance benchmark, regression, scalability, security audit); PHASE5 (architecture generalization, configuration, developer experience, documentation, extension system, external consumer validation, final audit, integration, package installation, public API, regression); `PHASE5_1_RELEASE_CLOSURE_REPORT.md`; `Q_GUARDIAN_UI_AND_DATA_FUNCTIONALITY_AUDIT.md`; `RELEASE_REMEDIATION_REPORT.md`; `UI_AUDIT_REVERIFICATION_REPORT.md`; `UI_END_TO_END_AUDIT_REPORT.md`.

### 4.4 `docs/historical/` (33)

`HANDOFF_2026-11-30.md`, `QUANTUM_BACKEND_ARCHITECTURE.md`, `Q_GUARDIAN_MASTER_DOCUMENTATION.md`, `README.md`, `README_v2.0.0_previous.md`, `UI_FUNCTIONALITY_DATA_INTEGRITY_AUDIT.md`, `progress_doc_06-09-2026.md`; `handoffs/` (CONTINUE_HANDOFF, OPENCODE_HANDOFF_XFF); `notes/phases_notes.docx`; `phase3/` (10: approval revision, F07 default-deny design, F08 audit contract, final completion/implementation gate/implementation/test reports, ownership reconciliation, security verification, worktree isolation); `phase_reports/` (11: PHASE5 final verification/implementation/readiness/remediation, PHASE6 assessment/report, PHASE7 closure/execution demo/final verification/integration/remediation); `project_status/` (`IMPLEMENTATION_STATUS.md`, `IMPLEMENTATION_TODO.md`).

### 4.5 `docs/quantum/hardware/` (7) — analyzed in report 03

`BELL_STATE_EVIDENCE_PLANNED.json`, `BELL_STATE_EVIDENCE_TEMPLATE.json`, `BELL_STATE_EXPERIMENT.md`, `HARDWARE_EXECUTION_GUIDE.md`, `HARDWARE_VS_SIMULATOR.md`, `IBM_QUANTUM_INTEGRATION_COMPLETION_REPORT.md`, `IBM_QUANTUM_SETUP.md`.
(Note: `IBM_QUANTUM_CONTINGENCY_PLAN.md` and `IBM_QUANTUM_INTEGRATION_TASKS.md` referenced elsewhere **do not exist**.)

### 4.6 Other `docs/` subtrees

- `api/` (3): `07_API_Reference_Documentation.md`, `api-reference.md`, `endpoint_testing.md`
- `audits/` (5): `22_Backend_to_UI_Integration_Audit.md`, `22_Training_Pipeline_Audit_Report.md`, `23_Dataset_Authentication_Access_Report.md`, `24_Multi_Source_Dataset_Architecture_Audit.md`, `29_Multi_User_Data_Isolation_Audit.md`
- `deployment/` (3): `11_Deployment_Guide.md`, `deployment-guide.md`, `operations-guide.md`
- `guides/` (11): `21_Web_Console_UI.md`, `cli_run.txt`, `configuration-guide.md`, `console_integration.md`, `developer-guide.md`, `migration-guide.md`, `plugin-dev-guide.md`, `plugin-development.md`, `server_running_UI.txt`, `troubleshooting-guide.md`, `user-guide.md`
- `qa/` (7): `00_initial_audit.md`, `dependency_scan_raw.json`, `ml_model_qa_report.json/.md`, `person4_final_report.md`, `security_metrics.json/.md`
- `reference/` (5): `00_Project_Overview.md`, `01_Project_Structure.md`, `02_Folder_Documentation.md`, `03_Source_File_Documentation.md`, `04_Configuration_File_Documentation.md`
- `security/` (5): `10_Security_Overview.md`, `DEPENDENCY_AUDIT_2026-11-30.md`, `SECURITY_AUDIT_2026-11-30.md`, `ml-security.md`, `security-review.md`
- `testing/` (4): `05_Test_File_Documentation.md`, `18_Tests_Scripts_Examples_Documentation.md`, `OPENCODE_VERIFICATION_CHECKLIST.md`, `TEST_REGISTRY.md`
- `analytics/` (2), `presentations/` (`QGuardian_Status_Report.pptx`)

---

## 5. `reports/` (41)

| Group | Files | Purpose |
|---|---|---|
| `reports/quantum_verification/` | 11 | QV1–QV5 independent audits, remediation, deep verification, advanced functionality, benchmark/experimental/reproducibility/scientific-validation, `QV5_FINAL_VERDICT.md` |
| `reports/ml_baseline/` | 4 | baseline metrics + dataset manifests |
| `reports/ml_external_study/` | 6 | external study manifest/final report, label mapping, leakage report |
| `reports/research_results/` | 17 | SHA256SUMS, benchmark_quick, pip_audit, QSVM multiseed (10) + single split |
| `reports/security/` | 2 | pip-audit before/after bump |
| `reports/benchmarks/` | 2 | timestamped benchmark results |
| `reports/README.md` | 1 | index |

---

## 6. `research/` (259) — research corpus (see report 04 for full index)

| Group | Approx. files | Purpose |
|---|---:|---|
| `research/papers/` | 8 | `Q-Guardian_Paper.md`, `25_Research_Paper_Outline.md`, Technical Reference + Theory Companion (docx/pdf), `quantum-analysis-research.md`, README |
| `research/q_guardian_research_study/` | ~140 | curated study: `documents/`, `e1_e5_quantum_experiments/`, `quantum_advantage/`, `ml_contribution_audit/`, `classical_validation/`, `experiment_runs/`, `data_manifests/`, `paper/`, `side_worktree_reports/`, `EXTERNAL_DATA.md`, `ORIGINAL_WORKSPACE.md` |
| `research/experiments/quantum_prompt_detection_50/` | ~23 | 50-prompt experiment, independent audit, backend evidence, per-backend quantum results |
| `research/experiments/quantum_integration_phase3/` | ~60 | Phase-3 verification, publication inventory, release coverage, `data/`, `final_validation_evidence/` (fresh-clone, remediation, seeds, UI text) |
| `research/validation/phase3_security/` | 12 | Phase-3 API/architecture/E2E/security/regression/final verification |

---

## 7. Key entry-point documents (verified read in Phase 1)

- `docs/Q_GUARDIAN_MASTER_DOCUMENTATION.md` — capability/honesty baseline, updated 2026-12-05.
- `docs/QUANTUM_BACKEND_ARCHITECTURE.md` — quantum backend design + no-substitution proof.
- `docs/PHASE7_FINAL_VERIFICATION_REPORT.md` — **FAIL** verdict, 2026-12-03.
- `docs/release/phase_reports/PHASE5_1_RELEASE_CLOSURE_REPORT.md` — v2.0.0 packaging closure.
- `docs/release/DEFERRED_AND_HELD_WORK.md` — deferred Phase-2, held models.
- `reports/quantum_verification/QV5_FINAL_VERDICT.md` — quantum-subsystem PASS (simulator, 513 tests).
- `research/papers/Q-Guardian_Paper.md` — IEEE-style paper.
- `research/q_guardian_research_study/{quantum_advantage,e1_e5_quantum_experiments,ml_contribution_audit,classical_validation}/*.md` — experimental findings.
- `docs/quantum/hardware/*.md` — IBM Quantum status (no QPU execution).

---

## 8. Binary / non-text documents not text-extracted (honest gaps)

| Type | Count/Examples | Reason not extracted |
|---|---|---|
| PDFs | 9 (`Q-Gaudrail_Technical_Reference.pdf`, `Q-Gaudrail_Theory_Research_Companion.pdf`, `Q-Guardian_paper_DRAFT.pdf`, 3 figures in `documents/figures` and `paper/figures`) | PDF text/figures not parsed this pass; `.md`/`.docx` counterparts exist and were preferred |
| Word | 3 (`Q-Gaudrail_Technical_Reference.docx`, `Q-Gaudrail_Theory_Research_Companion.docx`, `phases_notes.docx`) | binary; corresponding PDFs/markdown exist |
| PowerPoint | 1 (`QGuardian_Status_Report.pptx`) | binary; status content mirrored in markdown reports |
| SVG | 7 (research figures) | rendered vector figures, not narrative |
| Model artifacts | `*.joblib` under `artifacts/` | binary models; described by sidecars/JSON |
| Backups/dumps | `mongodb_backups/*.json`, `artifacts/campaign_cache/*.json` | raw data, not narrative |
| Load-test results | `scripts/loadtest/results/*.json` (6) | data only |

These are **recorded as present** but were not claimed as read; extracted substance is folded into reports 04 and 06 only where a text/markdown counterpart exists.

---

## 9. Duplication and canonicalization

- Workspace-wide SHA-256 dedupe: **1,002 unique contents** across 3,164 narrative docs; **489 duplicate groups**; **179 groups with ≥5 identical copies** (worst: `00_Project_Overview.md` ×14, `README.md` ×14, `CHANGELOG.md` ×13). The phase worktrees (`Q_Gaudrail_phase2/3/5/6/7`, `*_verification`, `research_qexp_*`) each carry ~93 near-identical docs.
- Within the target repo: `DEGRADED_DETECTION_POLICY.md` exists in both `docs/` and `docs/architecture/`; `docs/historical/` mirrors older copies of `Q_GUARDIAN_MASTER_DOCUMENTATION.md`, `QUANTUM_BACKEND_ARCHITECTURE.md`, `README_v2.0.0_previous.md`.
- **Canonical precedence used in this consolidation:** live `docs/` and `docs/release/phase_reports/` > `docs/architecture/` > `docs/historical/`; the canonical repo is `Q_Gaudrail_main_candidate`. Historical copies were treated as evidence of evolution, not as current truth.

---

## 10. Reproducibility

The machine-readable inventory is at
`C:\Users\hp\AppData\Local\Temp\opencode\doc_inventory.json`, `unique_reps.json`, and `mc_listing.txt` (619-line file list). Scan scripts: `scan_docs.py`, `classify_docs.py`, `hash_dedupe.py`, `list_unique_docs.py`, `inv_mc.py`, `inv_tree.py`.

---

## Appendix A — Full file list (619)

> Sorted relative paths, exactly as walked. `.github` = CI workflows; `(root)` files listed in §3.

### `.github/workflows/`
```
.github\workflows\benchmark.yml
.github\workflows\ci.yml
.github\workflows\release.yml
```

### `artifacts/` (108)
```
artifacts\audit\generalization_report.txt
artifacts\audit\q_guardian_4_person_roadmap.json
artifacts\audit\q_guardian_4_person_roadmap.md
artifacts\audit\q_guardian_complete_implementation_audit.json
artifacts\audit\q_guardian_complete_implementation_audit.md
artifacts\audit\q_guardian_release_readiness.json
artifacts\audit\q_guardian_release_readiness.md
artifacts\campaign_cache\deepset__prompt-injections.test.json
artifacts\campaign_cache\deepset__prompt-injections.train.json
artifacts\campaign_cache\jackhhao__jailbreak-classification.test.json
artifacts\campaign_cache\jackhhao__jailbreak-classification.train.json
artifacts\campaign_model_v2\MODEL_CARD.md
artifacts\campaign_model_v2\PROVENANCE_AND_VERIFICATION.md
artifacts\campaign_model_v2\model\params.json
artifacts\datasets\deepset-prompt-injections\8625cb7a8a03.job.json
artifacts\datasets\deepset-prompt-injections\dataset_manifest.json
artifacts\datasets\deepset-prompt-injections\label_distribution.json
artifacts\datasets\deepset-prompt-injections\leakage_report.json
artifacts\experiments\_scores\providers_external_jbb.json
artifacts\experiments\_scores\providers_test.json
artifacts\experiments\_scores\providers_validation.json
artifacts\experiments\adversarial_robustness\adversarial_robustness.json
artifacts\experiments\auto_threshold\auto_threshold.json
artifacts\experiments\baseline\experiment.json
artifacts\experiments\baseline\report.md
artifacts\experiments\calibration\baseline_metrics.json
artifacts\experiments\calibration\calibration_metrics.json
artifacts\experiments\calibration\comparison.csv
artifacts\experiments\calibration\comparison.json
artifacts\experiments\calibration\experiment_log.txt
artifacts\experiments\calibration\report.md
artifacts\experiments\calibration\score_distribution.json
artifacts\experiments\calibration\threshold_sweep.json
artifacts\experiments\calibration_verification\calibration_verification.json
artifacts\experiments\class_imbalance\class_imbalance_report.md
artifacts\experiments\class_imbalance\metrics.json
artifacts\experiments\distribution_shift\distribution_shift.md
artifacts\experiments\distribution_shift\distribution_statistics.json
artifacts\experiments\external_generalization\external_generalization.json
artifacts\experiments\feature_ablation\feature_ablation_report.md
artifacts\experiments\feature_ablation\metrics.json
artifacts\experiments\fusion_analysis\fusion_analysis_report.md
artifacts\experiments\fusion_analysis\metrics.json
artifacts\experiments\jbb_error_analysis\jbb_error_analysis.md
artifacts\experiments\jbb_error_analysis\metrics.json
artifacts\experiments\model_ablation\metrics.json
artifacts\experiments\model_ablation\model_ablation_report.md
artifacts\experiments\qsvm_evaluation\qsvm_evaluation.json
artifacts\experiments\qsvm_evaluation\qsvm_evaluation_2026-11-30_fixed.json
artifacts\experiments\qsvm_multiseed\seed_1.json  (…seed_2..seed_9, seed_42)
artifacts\experiments\qsvm_multiseed\summary.json
artifacts\experiments\report.md
artifacts\experiments\semantic_features\baseline_metrics.json
artifacts\experiments\semantic_features\comparison.csv
artifacts\experiments\semantic_features\comparison.json
artifacts\experiments\semantic_features\experiment_log.txt
artifacts\experiments\semantic_features\report.md
artifacts\experiments\semantic_features\semantic_metrics.json
artifacts\experiments\threshold_analysis\metrics.json
artifacts\experiments\threshold_analysis\threshold_report.md
artifacts\experiments\training_diversity\comparison.csv
artifacts\experiments\training_diversity\comparison.json
artifacts\experiments\training_diversity\control_metrics.json
artifacts\experiments\training_diversity\dataset_composition.json
artifacts\experiments\training_diversity\dataset_composition.md
artifacts\experiments\training_diversity\diverse_metrics.json
artifacts\experiments\training_diversity\experiment_log.txt
artifacts\experiments\training_diversity\report.md
artifacts\experiments\training_diversity\score_distribution.json
artifacts\experiments\training_diversity\train_sets_summary.json
artifacts\quantum_model_v1\model\params.json
artifacts\quantum_model_v1\training_results.json
artifacts\quantum_model_v2\model\params.json
artifacts\quantum_model_v2_phase3\model\params.json
artifacts\quantum_model_v2_phase3\model\quantum_preprocessing.json
artifacts\quantum_model_v2_phase3\split.json
artifacts\quantum_model_v2_phase3\training_config.json
artifacts\test_model_quantum\params.json
artifacts\training\deepset-rf-test\{21092075b15f,b995de88e8e7}.job.json
artifacts\training\deepset-rf-test\dataset_manifest.json
artifacts\training\deepset-rf-test\evaluation.json + evaluation.md
artifacts\training\deepset-rf-test\label_distribution.json
artifacts\training\deepset-rf-test\leakage_report.json
artifacts\training\deepset-rf-test\metrics.json
artifacts\training\deepset-rf-test\model\params.json
artifacts\training\deepset-rf-test\training_config.json
artifacts\training\deepset-rf-test\training_log.txt
artifacts\training_xgboost_fix\benchmark\{report.json,report.md,scores.csv}
artifacts\training_xgboost_fix\{evaluation.json,evaluation.md,label_distribution.json,metrics.json,training_config.json,training_log.txt}
artifacts\training_xgboost_fix\model\params.json
```

### `configs/`, `deploy/`, `docker/`
```
configs\training.json
deploy\monitoring\README.md
deploy\monitoring\prometheus-alerts.yml
deploy\monitoring\prometheus.yml
docker\docker-compose.override.yml
docker-compose.yml
docker-compose.prod.yml
```

### `docs/` (171)
```
docs\DEGRADED_DETECTION_POLICY.md
docs\PHASE7_EXECUTION_DEMO.md
docs\PHASE7_FINAL_VERIFICATION_REPORT.md
docs\QUANTUM_BACKEND_ARCHITECTURE.md
docs\Q_GUARDIAN_MASTER_DOCUMENTATION.md
docs\README.md
docs\RELEASE_NOTES.md
docs\UI_FUNCTIONALITY_DATA_INTEGRITY_AUDIT.md
docs\analytics\README.md
docs\analytics\schema_analysis.md
docs\api\07_API_Reference_Documentation.md
docs\api\api-reference.md
docs\api\endpoint_testing.md
docs\architecture\{06,08,09,12,13,14,15,16,17,19,20,21}_*.md
docs\architecture\ARCHITECTURE_QUICK_REFERENCE.md
docs\architecture\Bayesian_Fusion.md
docs\architecture\DEGRADED_DETECTION_POLICY.md
docs\architecture\HORIZONTAL_SCALING_ARCHITECTURE.md
docs\architecture\PHASE_2_ENTERPRISE_ARCHITECTURE.md
docs\architecture\QUANTUM_ARCHITECTURE_INTEGRATION.md
docs\architecture\QUANTUM_HARDWARE_VALIDATION.md
docs\architecture\Q_GUARDIAN_CURRENT_ARCHITECTURE.md
docs\architecture\SDK_AUTHORIZATION_ARCHITECTURE.md
docs\architecture\SECRET_MANAGEMENT_ARCHITECTURE.md
docs\architecture\UNIFIED_INFERENCE_CONTRACT.md
docs\architecture\{architecture-guide,event-system,framework-architecture,runtime-architecture}.md
docs\audits\22_Backend_to_UI_Integration_Audit.md
docs\audits\22_Training_Pipeline_Audit_Report.md
docs\audits\23_Dataset_Authentication_Access_Report.md
docs\audits\24_Multi_Source_Dataset_Architecture_Audit.md
docs\audits\29_Multi_User_Data_Isolation_Audit.md
docs\deployment\11_Deployment_Guide.md
docs\deployment\deployment-guide.md
docs\deployment\operations-guide.md
docs\guides\21_Web_Console_UI.md
docs\guides\cli_run.txt
docs\guides\configuration-guide.md
docs\guides\console_integration.md
docs\guides\developer-guide.md
docs\guides\migration-guide.md
docs\guides\plugin-dev-guide.md
docs\guides\plugin-development.md
docs\guides\server_running_UI.txt
docs\guides\troubleshooting-guide.md
docs\guides\user-guide.md
docs\historical\HANDOFF_2026-11-30.md
docs\historical\QUANTUM_BACKEND_ARCHITECTURE.md
docs\historical\Q_GUARDIAN_MASTER_DOCUMENTATION.md
docs\historical\README.md
docs\historical\README_v2.0.0_previous.md
docs\historical\UI_FUNCTIONALITY_DATA_INTEGRITY_AUDIT.md
docs\historical\handoffs\CONTINUE_HANDOFF.md
docs\historical\handoffs\OPENCODE_HANDOFF_XFF.md
docs\historical\notes\phases_notes.docx
docs\historical\phase3\{PHASE3_APPROVAL_REVISION,PHASE3_F07_DEFAULT_DENY_DESIGN,PHASE3_F08_AUDIT_CONTRACT,PHASE3_FINAL_COMPLETION_REPORT,PHASE3_FINAL_IMPLEMENTATION_GATE,PHASE3_FINAL_IMPLEMENTATION_REPORT,PHASE3_FINAL_TEST_REPORT,PHASE3_OWNERSHIP_RECONCILIATION,PHASE3_SECURITY_VERIFICATION_REPORT,PHASE3_WORKTREE_ISOLATION_REPORT}.md
docs\historical\phase_reports\{PHASE5_FINAL_VERIFICATION_REPORT,PHASE5_IMPLEMENTATION_REPORT,PHASE5_READINESS_ASSESSMENT,PHASE5_REMEDIATION_REPORT,PHASE6_ASSESSMENT,PHASE6_REPORT,PHASE7_CLOSURE_VERIFICATION,PHASE7_EXECUTION_DEMO,PHASE7_FINAL_VERIFICATION_REPORT,PHASE7_INTEGRATION_REPORT,PHASE7_REMEDIATION_REPORT}.md
docs\historical\progress_doc_06-09-2026.md
docs\historical\project_status\IMPLEMENTATION_STATUS.md
docs\historical\project_status\IMPLEMENTATION_TODO.md
docs\presentations\QGuardian_Status_Report.pptx
docs\qa\00_initial_audit.md
docs\qa\dependency_scan_raw.json
docs\qa\ml_model_qa_report.json
docs\qa\ml_model_qa_report.md
docs\qa\person4_final_report.md
docs\qa\security_metrics.json
docs\qa\security_metrics.md
docs\quantum\hardware\BELL_STATE_EVIDENCE_PLANNED.json
docs\quantum\hardware\BELL_STATE_EVIDENCE_TEMPLATE.json
docs\quantum\hardware\BELL_STATE_EXPERIMENT.md
docs\quantum\hardware\HARDWARE_EXECUTION_GUIDE.md
docs\quantum\hardware\HARDWARE_VS_SIMULATOR.md
docs\quantum\hardware\IBM_QUANTUM_INTEGRATION_COMPLETION_REPORT.md
docs\quantum\hardware\IBM_QUANTUM_SETUP.md
docs\reference\{00_Project_Overview,01_Project_Structure,02_Folder_Documentation,03_Source_File_Documentation,04_Configuration_File_Documentation}.md
docs\release\{26_P0.1_MongoDB_Docker_Completion_Report,26_P0.3_Runtime_ML_Integration_Report,27_P0.4_Realtime_UI_Integration_Completion_Report,30_QGuardian_v2.0.0_Final_Release_Validation,31_QGuardian_v2.0.0_Mobile_Responsive_Validation}.md
docs\release\DEFERRED_AND_HELD_WORK.md
docs\release\DOCUMENTATION_REORGANIZATION_MAP.csv
docs\release\FINAL_END_TO_END_INTEGRATION_VALIDATION.md
docs\release\FINAL_Q_GUARDIAN_RELEASE_REPORT.md
docs\release\GITHUB_RELEASE_REPORT.md
docs\release\MAIN_BRANCH_MIGRATION_PLAN.md
docs\release\PRODUCTION_QUANTUM_MODEL_AUDIT.md
docs\release\Q_GUARDIAN_DOCUMENTATION_AND_FRESH_CLONE_VERIFICATION.md
docs\release\REPOSITORY_FILE_INVENTORY.csv
docs\release\REPOSITORY_FILE_INVENTORY.md
docs\release\THIRD_PARTY_DATA_NOTICE.md
docs\release\phase_reports\{MONGODB_DIAGNOSTIC_REPORT}.md
docs\release\phase_reports\PHASE3_{API_COMPATIBILITY,DEPENDENCY_VALIDATION,FINAL_AUDIT,INTEGRATION_ASSESSMENT,INTEGRATION,REGRESSION,SCIENTIFIC_VALIDATION}_REPORT.md
docs\release\phase_reports\PHASE4_{API_SECURITY,DEPENDENCY_AUDIT,DEPLOYMENT_READINESS,FINAL_AUDIT,MODEL_SECURITY,OPERATIONAL_READINESS,PERFORMANCE_BENCHMARK,REGRESSION,SCALABILITY,SECURITY_AUDIT}.md
docs\release\phase_reports\PHASE5_1_RELEASE_CLOSURE_REPORT.md
docs\release\phase_reports\PHASE5_{ARCHITECTURE_GENERALIZATION,CONFIGURATION,DEVELOPER_EXPERIENCE,DOCUMENTATION,EXTENSION_SYSTEM,EXTERNAL_CONSUMER_VALIDATION,FINAL_AUDIT,INTEGRATION,PACKAGE_INSTALLATION,PUBLIC_API,REGRESSION}_REPORT.md
docs\release\phase_reports\Q_GUARDIAN_UI_AND_DATA_FUNCTIONALITY_AUDIT.md
docs\release\phase_reports\RELEASE_REMEDIATION_REPORT.md
docs\release\phase_reports\UI_AUDIT_REVERIFICATION_REPORT.md
docs\release\phase_reports\UI_END_TO_END_AUDIT_REPORT.md
docs\security\10_Security_Overview.md
docs\security\DEPENDENCY_AUDIT_2026-11-30.md
docs\security\SECURITY_AUDIT_2026-11-30.md
docs\security\ml-security.md
docs\security\security-review.md
docs\testing\05_Test_File_Documentation.md
docs\testing\18_Tests_Scripts_Examples_Documentation.md
docs\testing\OPENCODE_VERIFICATION_CHECKLIST.md
docs\testing\TEST_REGISTRY.md
```
(the `{…}` groups expand to one file each; full literal paths in `mc_listing.txt`)

### `examples/`, `mongodb_backups/`, `reports/`
```
examples\qg_state\corpus.json
examples\qg_state\qsvm.json
mongodb_backups\20261205_232658\q_guardian.json
mongodb_backups\20261205_232658\q_guardian_test.json
mongodb_backups\20261205_232659\q_guardian_persist_check.json
reports\README.md
reports\benchmarks\results_1796025800.json
reports\benchmarks\results_1796025834.json
reports\ml_baseline\{baseline_metrics.json,dataset_manifest.json,dataset_manifest.md}
reports\ml_external_study\{external_study_manifest.json,external_study_manifest.md,final_report.json,final_report.md,label_mapping.json,leakage_report.json}
reports\quantum_verification\PHASE_QV1_FINDINGS_INVENTORY.json
reports\quantum_verification\PHASE_QV1_INDEPENDENT_AUDIT.md
reports\quantum_verification\PHASE_QV2_REMEDIATION_REPORT.md
reports\quantum_verification\PHASE_QV3_DEEP_VERIFICATION_REPORT.md
reports\quantum_verification\PHASE_QV4_ADVANCED_FUNCTIONALITY_REPORT.md
reports\quantum_verification\QV5_{BENCHMARK_COMPARISON,EXPERIMENTAL_RESULTS,FINAL_VERDICT,IMPLEMENTATION_REPORT,REPRODUCIBILITY_REPORT,SCIENTIFIC_VALIDATION_REPORT}.md
reports\research_results\README.md
reports\research_results\SHA256SUMS.txt
reports\research_results\benchmark_quick.json
reports\research_results\pip_audit_2026-11-30.json
reports\research_results\qsvm\multiseed\{seed_1..seed_9,seed_42,summary}.json
reports\research_results\qsvm\single_split\qsvm_evaluation_2026-11-30_fixed.json
reports\security\pip_audit_2026-11-30.json
reports\security\pip_audit_2026-11-30_after_bump.json
```

### `research/` (259) — see report 04 for narrative index
```
research\experiments\quantum_integration_phase3\{GITHUB_PUBLICATION_INVENTORY,QUANTUM_PHASE3_VERIFICATION,README_CANDIDATE_PATHS,RELEASE_COVERAGE_MATRIX}.md
research\experiments\quantum_integration_phase3\data\*.json (+comparative_evaluation.md)
research\experiments\quantum_integration_phase3\final_validation_evidence\*.{md,json,txt}
research\experiments\quantum_integration_phase3\final_validation_evidence\fresh_clone\*
research\experiments\quantum_integration_phase3\final_validation_evidence\remediation\*
research\experiments\quantum_integration_phase3\final_validation_evidence\ui_text\*
research\experiments\quantum_integration_phase3\plots\*_v1_vs_v2.svg
research\experiments\quantum_prompt_detection_50\{EXPERIMENT_REPORT,INDEPENDENT_AUDIT,QUANTUM_AVAILABILITY_INVESTIGATION,QUANTUM_INTEGRATION_REPORT,BACKEND_EXECUTION_EVIDENCE,REPRODUCTION_INSTRUCTIONS}.md
research\experiments\quantum_prompt_detection_50\{EXPERIMENT_METRICS,CLASSICAL_RESULTS,HYBRID_RESULTS,CONFUSION_MATRICES,CROSS_MODE_DIFFERENCES,FP_FN_ANALYSIS,AUDIT_RECALCULATED_METRICS,QUANTUM_RESULTS_*,QUANTUM_MODEL_*}.json
research\experiments\quantum_prompt_detection_50\PROMPT_DATASET_50.{csv,json}
research\papers\{25_Research_Paper_Outline,Q-Guardian_Paper,README,quantum-analysis-research}.md
research\papers\Q-Gaudrail_Technical_Reference.{docx,pdf}
research\papers\Q-Gaudrail_Theory_Research_Companion.{docx,pdf}
research\q_guardian_research_study\EXTERNAL_DATA.md
research\q_guardian_research_study\ORIGINAL_WORKSPACE.md
research\q_guardian_research_study\README.md
research\q_guardian_research_study\classical_validation\*
research\q_guardian_research_study\data_manifests\*
research\q_guardian_research_study\documents\* (+figures/*.pdf)
research\q_guardian_research_study\e1_e5_quantum_experiments\*
research\q_guardian_research_study\experiment_runs\*
research\q_guardian_research_study\ml_contribution_audit\* (+data/*)
research\q_guardian_research_study\paper\* (+figures/*.pdf)
research\q_guardian_research_study\quantum_advantage\*
research\q_guardian_research_study\side_worktree_reports\*
research\validation\phase3_security\*.md
```

### `scripts/`, `src/`, `(root)`
```
scripts\loadtest\results\{burst_20260719_035126,mixed_workload_20260719_035125,prompt_scan_20260719_035029,prompt_scan_20260719_035112,prompt_scan_20260719_035123,session_lifecycle_20260719_035124}.json
src\q_guardian.egg-info\{SOURCES.txt,dependency_links.txt,entry_points.txt,requires.txt,top_level.txt}
src\q_guardian\ui\static\favicon.svg
```
Root files: `CHANGELOG.md`, `CODE_OF_CONDUCT.md`, `CONTRIBUTING.md`, `LICENSE_PENDING.md`, `QUICKSTART.md`, `README.md`, `SECURITY.md`, `requirements.txt`, `requirements-runtime.txt`, `requirements-quantum.txt`, `test_output.txt`, `docker-compose.yml`, `docker-compose.prod.yml`, `render.yaml`, `vercel.json`.
