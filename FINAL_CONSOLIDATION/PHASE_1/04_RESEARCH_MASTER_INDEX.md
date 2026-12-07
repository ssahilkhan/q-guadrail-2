# 04 — Research Master Index

**Phase:** 1 — Documentation Discovery & Consolidation (READ-ONLY)
**Target repository:** `D:\Projects\Quantum\Q_Gaudrail_main_candidate`
**Prepared:** 2026-12-07

This index maps the research corpus, states each document's purpose, and consolidates the reproducible findings. Findings marked **(read)** were opened in full; others are indexed by path and title and summarized only where a companion file was read.

---

## 1. Corpus map

```
research/
├─ papers/                                   # published/draft papers & references
├─ q_guardian_research_study/                # curated reproducible study (the core)
│  ├─ documents/                             # paper draft, baseline, lit review, audits
│  ├─ quantum_advantage/                     # E-series quantum-vs-classical study
│  ├─ e1_e5_quantum_experiments/             # E1–E5 experiment verdicts & CSVs
│  ├─ ml_contribution_audit/                 # does ML change decisions?
│  ├─ classical_validation/                  # classical detection validation
│  ├─ experiment_runs/                       # timestamped run artifacts (E1–E7)
│  ├─ data_manifests/                        # dataset manifests, leakage, length AUC
│  ├─ paper/                                 # LaTeX + PDF build
│  └─ side_worktree_reports/                 # phase2/fusion investigations
├─ experiments/
│  ├─ quantum_prompt_detection_50/           # 50-prompt cross-backend experiment
│  └─ quantum_integration_phase3/            # Phase-3 verification & fresh-clone evidence
└─ validation/phase3_security/               # 12 Phase-3 security reports
```

Plus verification/report trees outside `research/`:
`reports/quantum_verification/` (QV1–QV5), `reports/ml_baseline/`, `reports/ml_external_study/`, `reports/research_results/` (QSVM multiseed), `reports/security/`.

---

## 2. Papers and reference documents — `research/papers/`

| File | Purpose | Status |
|---|---|---|
| `Q-Guardian_Paper.md` **(read)** | IEEE-style conference paper (dated 2026-11-30) | draft |
| `25_Research_Paper_Outline.md` | paper outline | outline |
| `Q-Gaudrail_Technical_Reference.pdf` / `.docx` | technical reference (binary; not text-extracted) | reference |
| `Q-Gaudrail_Theory_Research_Companion.pdf` / `.docx` | theory companion (binary) | reference |
| `quantum-analysis-research.md` | quantum analysis notes | notes |
| `README.md` | papers index | index |

### 2.1 `Q-Guardian_Paper.md` — key numbers **(read)**

- **Fused classical detector:** in-domain **0.931**, external (JBB) **0.783**.
- **External FPR at default threshold:** **0.42** (high); a validation-chosen threshold transfers poorly, **FPR 0.70** on external data.
- **Guarded operating point:** FPR guardrail ≤0.15 relaxed to **0.30**; external realized **FPR 0.125**, **F1 0.671**.
- **Quantum (5-qubit QSVM, simulator):** test **AUC 0.730** (CI 0.709–0.750).
- Explicit **retraction** of an earlier QSVM artifact (see §6).

---

## 3. `research/q_guardian_research_study/` — curated study

### 3.1 `documents/` — narrative study outputs

| File | Purpose |
|---|---|
| `PAPER_DRAFT.md` | long-form paper draft (~49 KB) |
| `PROJECT_TECHNICAL_BASELINE.md` | technical baseline (~54 KB) |
| `EXPERIMENTAL_RESULTS.md` | consolidated results |
| `FEASIBILITY_ASSESSMENT.md` | feasibility judgment |
| `LITERATURE_REVIEW_DRAFT.md` | literature review (~62 KB) |
| `INTERNAL_PEER_REVIEW.md` | internal review |
| `PEER_REVIEW_DISPOSITION.md` | reviewer response |
| `NUMBERS_AUDIT.md` | numeric consistency audit |
| `EXPERIMENT_TRACKER.md` | E-experiment tracker |
| `E7_PREREGISTRATION.md`, `E7_PROVENANCE.md` | E7 pre-registration + provenance |
| `S0_S1_REPORT.md` | S0/S1 study report |
| `RESEARCH_GAP_CANDIDATES.md`, `RESEARCH_PROGRESS_REPORT.md`, `READINESS_REPORT.md` | program docs |
| `CITATION_VERIFICATION.md`, `CITATION_REVERIFICATION.md` | citation checks |
| `FIGURES_AND_TABLES.md` + `figures/fig{1,2,3}*.pdf` | figures/tables |

### 3.2 `quantum_advantage/` — quantum-vs-classical **(read `EXPERIMENTAL_FINDINGS.md`)**

- Baseline commit `2f5ae89`; worktree HEAD `e56cb6d`.
- **Verdict: NO predictive advantage, NO computational advantage, NO genuine advantage.**
- QSVM is **23× slower** cold scan and **140× slower** to train than classical baselines.
- The 5-qubit product-state kernel has an **exact classical closed form** (thus no computational separation).
- Companion data: `CLASSICAL_VS_QUANTUM_RESULTS.csv`, `PER_CATEGORY_RESULTS.csv`, `FEATURE_MAP_COMPARISON.csv`, `NOISE_ROBUSTNESS.csv`, `ADVERSARIAL_ROBUSTNESS.csv`, `RESOURCE_ACCOUNTING.csv`, `STATS_PAIRED_COMPARISONS.csv`, `FUSION_WEIGHT_SWEEP.csv`, `QUANTUM_OUTPUT_ANALYSIS/SUMMARY.csv`, `IMPROVEMENT_ROADMAP.md`, `QUANTUM_IMPLEMENTATION_MAP.md`, `REPRODUCIBILITY.md`, `corpus.csv`.

### 3.3 `e1_e5_quantum_experiments/` — E1–E5 verdicts **(read `VERDICTS.md`)**

- Snapshot `2f5ae89`; run `qexp_20261204_111357`.
- **Predictive: NO** — QSVM **AUC 0.593 ± 0.046**.
- **Computational: NO** — 5-qubit inference **76–108 ms** (no speedup).
- **Overall: NO.**
- Artifacts: `E1–E5` CSVs (`e1_category_metrics`, `e1_confusion_matrices`, `e1_provider_status`, `e2_metrics`, `e2_per_fold`, `e3_feature_maps`, `e4_scaling`, `e5_multiseed[_aggregate]`), `fig1_model_auc.svg`, `fig2_feature_maps.svg`, `fig3_scaling.svg`, `EXPERIMENTAL_FINDINGS.md`, `EXPERIMENT_PLAN.md`, `REPRODUCIBILITY.md`, `ARTIFACT_MANIFEST.json`, `run_manifest.json`.

### 3.4 `ml_contribution_audit/` — does ML change decisions? **(read `ML_CONTRIBUTION_AUDIT.md`)**

- Date 2026-12-04; code HEAD `e56cb6dc401fb155fb9f81154fd59a0acfc6135f`; Phase-7 worktree.
- **On 100 unseen prompts:** ML changed **2** decisions, **0** newly flagged.
- **On 510 prompts:** **22** changes.
- Decision is reconstructed from the **findings list alone** (`decision.py:58-110`); **ML alone can never cause a review or block** (rules dominate).
- **Fail-open** on missing/corrupt model.
- Model hash `5c1cc2dfbc97…a2c709` matches **none** of the 12 recorded training runs ⇒ training provenance not provable.
- Length-sensitivity erratum: earlier docs said "benign long / malicious short"; actual is **benign short / malicious long**.
- Data: `decision_reconstruction.csv`, `fusion_decomposition.csv`, `indirect_injection_probes.csv`, `length_group_attribution.csv`, `model_inspection.json`, `policy_sensitivity.csv`, `train_split_stats.json`.

### 3.5 `classical_validation/` — classical path **(read `EXPERIMENTAL_FINDINGS.md`)**

- Smoke test on **100 unseen prompts**; commit `e56cb6d`, branch `integration/phase7`; model `artifacts/training_xgboost_fix/model/hybrid_evaluator.joblib` (hash `5c1cc2dfbc97…a2c709`).
- **Classical path executes correctly**, **zero false positives**, but **~70% of attacks allowed**, ML adds little, rules dominate, length-sensitive, **fails open**.
- `provider_ids` include only four classical providers (no `qsvm`).
- Artifacts: `PREREGISTRATION.md`, `confusion_matrix.json`, `failure_cases.md`, `raw_predictions.csv`, `reproducibility.json`, `unseen_test_dataset.json`, `00_baseline_initial.txt`.

### 3.6 `experiment_runs/` — timestamped runs E1–E7

| Run | Type | Notes |
|---|---|---|
| `20261205_175756_E1_rules_only` | E1 | rules-only baseline, rule IDs by family |
| `20261205_181802/03_E2_scores_seed20261205–09` | E2 | 5 seeds of score pipeline |
| `20261205_182143_E4_length_only_baseline` | E4 | length-only baseline (confound check) |
| `20261205_184328_E3E6_analysis` | E3/E6 | in-family vs leave-one-dataset-out gap |
| `20261205_185849_E5_paired_layer_contrasts` | E5 | paired layer contrasts |
| `20261205_191236_E7_qkernel_infam` | E7 | **ABORTED** |
| `20261205_212101_E7_qkernel_infam` | E7 | in-family quantum kernel |
| `20261205_215849_E7_qkernel_lodo` | E7 | LODO quantum kernel |
| `20261205_222411_E7_analysis` | E7 | matched vs RBF, shot noise, diagnostics |

### 3.7 `data_manifests/`

`DOWNLOAD_MANIFEST.json`, `benchmark_v1_manifest.json`, `length_auc.csv`, `near_duplicate_pairs.csv` — dataset provenance, length-AUC (length confound), near-duplicate leakage checks.

### 3.8 `paper/`

`main.tex`, `references.bib`, `Q-Guardian_paper_DRAFT.pdf`, figures, `BUILD_VERIFICATION.md`, `CONVERSION_REPORT.md`, `README_BUILD.md`.

### 3.9 `side_worktree_reports/`

`QUANTUM_PHASE2_VERIFICATION.md`, `quantum_phase2_evaluation_results.json`, `FOCUSED_FUSION_RULE_ENGINE_INVESTIGATION.md`, `PROVENANCE.md` — investigations from side worktrees (untracked, preserved; per `DEFERRED_AND_HELD_WORK.md` not yet read for stale claims at release time).

---

## 4. `research/experiments/`

### 4.1 `quantum_prompt_detection_50/` (~23 files)

Cross-backend 50-prompt experiment with independent audit.
- Narrative: `EXPERIMENT_REPORT.md`, `INDEPENDENT_AUDIT.md`, `QUANTUM_AVAILABILITY_INVESTIGATION.md`, `QUANTUM_INTEGRATION_REPORT.md`, `BACKEND_EXECUTION_EVIDENCE.md`, `REPRODUCTION_INSTRUCTIONS.md`.
- Data: `EXPERIMENT_METRICS.json`, `CLASSICAL_RESULTS.json`, `HYBRID_RESULTS.json`, `CONFUSION_MATRICES.json`, `CROSS_MODE_DIFFERENCES.json`, `FP_FN_ANALYSIS.json`, `AUDIT_RECALCULATED_METRICS.json`, and per-backend results `QUANTUM_RESULTS_{aer,local,pennylane}.json`, `QUANTUM_MODEL_{HYD,ML,QML_AER,QML_LOCAL,QML_PENNYLANE}_RESULTS.json`, `PROMPT_DATASET_50.{csv,json}`.

### 4.2 `quantum_integration_phase3/` (~60 files)

- Narrative: `QUANTUM_PHASE3_VERIFICATION.md`, `GITHUB_PUBLICATION_INVENTORY.md`, `RELEASE_COVERAGE_MATRIX.md`, `README_CANDIDATE_PATHS.md`.
- `data/`: comparative evaluation, encoding diagnostics, cold-check, reload/import verification, publication inventory.
- `final_validation_evidence/`: fresh-clone and remediation evidence — full/targeted suite logs at various commits (`58a5a8b`, `980bea8`), app checks, secret scans, DB/API compare, seed sensitivity, and the **Phase-2 worktree manifest** (`phase2_worktree_manifest.json`) referenced by the deferred-work doc.
- `plots/`: `angle_distributions`, `kernel_pairwise_distribution`, `saturation` (v1 vs v2).svg.

---

## 5. Verification and report trees (outside `research/`)

### 5.1 `reports/quantum_verification/` — QV-1…QV-5

`PHASE_QV1_INDEPENDENT_AUDIT.md`, `PHASE_QV1_FINDINGS_INVENTORY.json`, `PHASE_QV2_REMEDIATION_REPORT.md`, `PHASE_QV3_DEEP_VERIFICATION_REPORT.md`, `PHASE_QV4_ADVANCED_FUNCTIONALITY_REPORT.md`, and QV5 `IMPLEMENTATION/EXPERIMENTAL_RESULTS/BENCHMARK_COMPARISON/SCIENTIFIC_VALIDATION/REPRODUCIBILITY/FINAL_VERDICT`. **QV-5 = PASS** on the quantum subsystem (513/513), simulator-only, "no quantum advantage claimed."

### 5.2 `reports/ml_baseline/`, `reports/ml_external_study/`, `reports/research_results/`, `reports/security/`

- ML baseline metrics + dataset manifests.
- External study manifest/final report, label mapping, leakage report.
- QSVM multiseed (10 seeds + summary) and single-split evaluation; `SHA256SUMS.txt`.
- pip-audit before/after dependency bump.

---

## 6. Retractions and integrity corrections (must be preserved)

An earlier QSVM result artifact was **retracted** (AUC ~0.499–0.500; JBB F1 0.000 INVALID) after four root causes were found:
1. **CZ gate bug**,
2. **`id()`-keyed kernel cache** (cache collisions),
3. **placeholder SVM** implementation,
4. **inverted risk score**.

The corrected 5-qubit QSVM result is **AUC 0.730** (single split, CI 0.709–0.750) and, in the controlled E-series, **AUC 0.593 ± 0.046** — i.e. **at or below classical**. Flagged in `docs/security/SECURITY_AUDIT_2026-11-30.md`, `research/papers/Q-Guardian_Paper.md`, `docs/historical/project_status/IMPLEMENTATION_STATUS.md`.

---

## 7. Consolidated research findings

### 7.1 Classical detection — effective in-domain, fragile out-of-domain
- In-domain AUC/F1 ~**0.93**; external JBB ~**0.78**.
- Default-threshold external **FPR 0.42**; validation-chosen threshold **overfits** (external FPR 0.70). Tuned/guarded operating point: **FPR 0.125, F1 0.671**.
- Classical path: zero FP on 100 unseen prompts but **~70% attacks allowed** (as validated; fail-open).

### 7.2 ML contributes almost nothing to decisions
- 2/100 and 22/510 decision changes; **0 newly flagged** in the headline set.
- Decision is made from **findings alone**; ML can't independently flag or block; **fails open**.
- Length is a confound (benign short / malicious long); model provenance unproven (hash unmatched).

### 7.3 No quantum advantage (multiple independent studies)
- **Predictive:** NO (QSVM 0.593 ± 0.046; JBB 0.507 ≈ chance; F1 0.187).
- **Computational:** NO (5-qubit inference 76–108 ms; 23×/140× slower; exact classical closed form for the product-state kernel).
- **Genuine:** NO.
- **QV-5:** mathematically verified simulator implementation (PSD/unitarity), still no advantage.

### 7.4 Hardware
- **No QPU execution** anywhere in the research corpus (see report 03).

---

## 8. Datasets, licensing, and reproducibility

- `research/q_guardian_research_study/EXTERNAL_DATA.md`: third-party/raw datasets are **not redistributed**; licence status **unverified**; retrieval requirements documented.
- `THIRD_PARTY_DATA_NOTICE.md` in `docs/release/`.
- Provenance/reproducibility: `ARTIFACT_MANIFEST.json`, `run_manifest.json`, `SHA256SUMS.txt`, `REPRODUCIBILITY.md` files, `reproducibility.json`, model hashes in sidecars.
- Primary internal datasets: `deepset/prompt-injections`, `jackhhao/jailbreak-classification`; external: JailbreakBench (JBB, 200 prompts). WildJailbreak not run.

---

## 9. Open research gaps

1. Threshold transfer / calibration on out-of-domain data (FPR instability).
2. ML's negligible decision contribution — no evidence it improves security outcomes.
3. Length confound not removed.
4. No quantum advantage; kernel classically simulable; noise-fragile.
5. No hardware validation.
6. Single external corpus (JBB); no WildJailbreak, no multi-corpus LODO beyond E3/E6.
7. Model provenance for the deployed hybrid model unproven.
8. Internal peer review exists; **independent external peer review not completed**.
