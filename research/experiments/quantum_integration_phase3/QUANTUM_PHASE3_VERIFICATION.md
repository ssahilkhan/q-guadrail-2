# Q-Guardian Phase 3 — Quantum Feature-Encoding Remediation and Independent Validation

Date: 2026-12-06 · Worktree: `D:\Projects\Quantum\Q_Gaudrail_phase3_qv2` · Branch: `phase3/quantum-model-v2`
Nothing was committed, pushed or staged. **Verdict: PARTIAL** (section 14).

## 1. Executive summary

* **What was wrong.** The Phase 2 diagnosis ("raw features are clipped") does not describe the production
  path: a held-out check shows the saved v1 training rows are the transform of the saved scaler, bit for bit
  (max difference 0.0), and only 0.5–2.5 % of v1 rows are clipped per feature. The real weaknesses were:
  (a) the QSVM trained on the **first 200 pool rows, all from one source** (`jackhhao-train`, 0 rows from
  the other two sources); (b) a low-rank, concentrated kernel (effective rank 1.74, mean similarity 0.70)
  from heavy-tailed, outlier-stretched standardisation; (c) the first 5 columns are four collinear size
  features plus entropy, with no lexical feature; (d) 128-shot sampling noise; (e) uncalibrated confidences.
* **What changed.** A train-only per-feature preprocessor (`quantum/preprocessing.py`), data-driven
  feature selection, a stratified 600-row QSVM subset, Platt calibration (`qsvm.py`), 2048 shots, and a new
  separate artifact `artifacts/quantum_model_v2/`. `quantum_model_v1` and `campaign_model_v2` are byte-identical to before (24/24 files).
* **What demonstrably works.** Encoding no longer collapses (596/596 distinct samples, ~0 % saturation).
  v2 reloads in a fresh process and verifies its checksums. The real API serves ML, QML and HYD with correct
  requested/executed/fulfilled reporting, and fails safe for a missing quantum provider and a tampered checkpoint.
* **What does not.** On the independent holdout (n = 520) the QSVM alone is clearly worse than the classical
  baseline (AUC 0.725 vs 0.923). The improvement over v1 (0.679 → 0.725) is **not statistically
  demonstrated** (paired ΔAUC +0.046, 95 % CI [−0.007, +0.095]). HYD with v2 equals the classical baseline
  (ΔAUC −0.002, CI [−0.006, +0.002]): the quantum provider adds nothing measurable. Classical kernels on the
  *same* 5 angles score as well or better than the circuit. **No quantum advantage is claimed.**

## 2. Initial repository and worktree state

| Item | Value |
|---|---|
| Candidate | `D:\Projects\Quantum\Q_Gaudrail_main_candidate`, branch `release/main-candidate`, HEAD `bd008698b42bb004ec62f5a0fedcd5f47c5d458c` (verified) |
| Candidate dirty state | 19 tracked files modified + many untracked (unchanged by this work except none) |
| Frozen worktree | `6b16a3b` (`Q_Gaudrail_phase3`, detached) — **not touched**. Another process was writing `train_quantum_v2.py` / `analyze_features.py` there during the session; I did not touch it. |
| New isolated worktree | `Q_Gaudrail_phase3_qv2`, branch `phase3/quantum-model-v2`, based on `bd00869` plus the candidate's uncommitted tracked changes (baseline tree `97d4bee61a9600e719babf5d6421283cd0f826e9`) plus checksum-verified copies of the untracked inputs |
| Protected artifacts | `quantum_model_v1`, `campaign_model_v2`, `training_xgboost_fix`: 24 files, SHA-256 before = after in both worktrees (`data/protected_artifacts_verification.json`) |
| Live services | App 8000 and MongoDB 27117 were up before and after (TCP probe only); no request was sent to them; the 485-record database was never opened. |

## 3. Root-cause investigation (evidence per item)

| Question | Finding |
|---|---|
| Which features are clipped, how often | v1 QSVM rows: `length` 2.0 %, `word_count` 2.5 %, `line_count` 2.5 %, `token_estimate` 2.0 %, `entropy` 0.5 % at the (−3, 3) window. Small, not a collapse. |
| Train/inference parity | Saved QSVM training X equals the recomputed scaler transform: max abs diff **0.0**. Phase 2's "clipping" arose from a test harness that bypassed the scaler. |
| Scaling fitted on train only | v1 fit one `StandardScaler` on the whole training pool (1733 rows), which never included test rows. OK, but outlier-dominated (length max z = 8.9). |
| Label/column alignment | QSVM labels equal the first-200 labels exactly; column order = first 5 feature names. OK. |
| Does the map preserve differences | Yes: 200/200 distinct encoded v1 samples. Ry on [0, π] is injective; a hard clip is the only place it is not. |
| Kernel collapse / validity | v1 exact kernel: mean 0.70, effective rank **1.74**, target alignment 0.063, PSD (min eig −1.6e-14). Concentrated and low-rank, not constant. Sampled 128-shot kernel: 101 negative eigenvalues, min −2.36, repaired by eigenvalue clipping. |
| Class imbalance / label inversion / threshold | Training pool 47.3 % attack; v1 QSVM predicts 27.9 % attack on the holdout (under-flags, no inversion, not "everything is attack"). Calibration was an uncalibrated softmax. |
| Training-row representativeness | The `quantum_cap=200` head slice was 100 % `jackhhao-train`. This single factor moves validation AUC 0.782 → 0.815 when only the rows change (ablation A→B). |

Raw data: `data/encoding_diagnostics.json`, `data/ablation_validation.json`.

## 4. Feature-scaling design

`QuantumFeaturePreprocessor` (`src/q_guardian/quantum/preprocessing.py`), deterministic, JSON-serialisable:

1. Fit on the QSVM training rows only, from the raw 43-feature vector (not the classical StandardScaler output).
2. Explicit exclusion of zero-variance columns (4 excluded: `kw_payload`, `kw_exfiltrate`, `kw_dump`, `has_unicode_escaped`).
3. Per column: `log1p` when non-negative and skew > 1; robust centre/scale (median, IQR/1.349, std fallback).
4. Smooth squash `u = ½(1 + tanh(z / width))` → angle `π·u`: monotone and injective, so outliers stay distinct instead of being hard-clipped.
5. Selection by univariate |AUC − 0.5| with a Spearman redundancy filter (train labels only).
6. Output in [0, π] (`angle_span ≤ π` enforced because Ry aliases beyond π). The encoder runs with `normalize_features=False`, so there is exactly one transform.
7. Fitted parameters stored with the artifact (`model/quantum_preprocessing.json` plus the checkpoint) and fingerprinted (`40972f10…` recorded in `training_config.json`).

Selected features, in order: `special_char_count`, `entropy`, `suspicious_keyword_count`, `kw_prompt`, `punctuation_ratio`.

## 5. Before/after encoding diagnostics (training rows; `data/encoding_diagnostics.json`, `plots/*.svg`)

| Metric | v1 encoding | v2 preprocessing |
|---|---|---|
| QSVM rows / sources | 200 / 1 source | 600 / 3 sources (362 / 189 / 49) |
| Distinct encoded samples | 200 of 200 | 596 of 596 distinct raw rows |
| Saturated at 0 or π | 0.5–2.5 % per feature | 0.0 % (max 0.33 %, one feature) |
| Kernel mean / std | 0.702 / 0.286 | 0.627 / 0.232 |
| % of pairs > 0.99 | 5.65 % | 1.25 % |
| Effective rank | 1.74 | 2.23 |
| Kernel-target alignment | 0.063 | 0.076 (0.091 on validation rows) |
| Exact kernel PSD | yes | yes (min eig −5e-14) |
| Collapse gate (pre-registered in the script) | n/a | `encoding_collapsed = false` |

Honest reading: the encoding is **no longer degraded by clipping and differentiates samples**, but the kernel stays low-rank
(2.2). Five product-state angles from simple lexical features carry limited class information; this is a ceiling of the
representation, not something more preprocessing removes. SVG plots: `plots/angle_distributions_v1_vs_v2.svg`,
`kernel_pairwise_distribution_v1_vs_v2.svg`, `saturation_v1_vs_v2.svg` (matplotlib is not installed in any project environment, so plots are dependency-free SVG).

Validation-only ablation (exact kernel, never the test sets; `data/ablation_validation.json`):
A v1 recipe 0.782 → B stratified rows 0.815 → C new scaling 0.825 → D + selection 0.837 → E 600 rows 0.841 → chosen k=5, width 3.0, C 10: **0.850**.
References on the same validation rows: RBF-SVM on the same angles 0.850, Random Forest on all 43 features 0.953.
(k=6, width 1.5 reached 0.860; k=5 was kept to match v1's circuit size.)

## 6. Training configuration (`artifacts/quantum_model_v2/training_config.json`)

* Dataset: `jackhhao-train` + `deepset-train` + `own-dev`, 1733 rows, 47.3 % attack; evaluation sets are not read by the training script.
* Split: stratified by (source, label), seed 42: fit 1213 / validation 260 / calibration 260 (IDs in `split.json`; identical to the sweep split — asserted).
* QSVM rows: 600 stratified from the fit split. Classical models see all 1733 rows exactly as the baseline does.
* Circuit: angle encoding (Ry, 1 qubit per feature, no entanglement), 5 qubits per register, SWAP-test fidelity kernel on 11 qubits, 2048 shots, `LocalSimulatorBackend` seed 42. **Simulator only; not hardware.**
* QSVM: C = 10, 311 support vectors, training time 778 s. Platt calibration a = 0.781, b = −0.192, fitted on the 260 calibration rows.
* Kernel validity: exact kernel PSD; sampled vs exact mean abs error 0.0107 (max 0.031, 400 pairs). The raw sampled training kernel has 279 negative eigenvalues (min −0.92) from shot noise, repaired by the existing eigenvalue clipping (condition number 416).
* Circuit-kernel QSVM on the validation split: AUC 0.784, accuracy 0.723, 38.5 % predicted attack.
* Environment: Python 3.13.17; dependency versions recorded in `training_config.json`.

## 7. Artifact locations and checksums

`artifacts/quantum_model_v2/` (sha256, `ARTIFACT_CHECKSUMS.sha256`):

| File | SHA-256 |
|---|---|
| `model/hybrid_evaluator.joblib` | `a7b28a6fab3b874cd518c808c26111ce13fa5116330b20a1f2ab3067fa5ba7f2` |
| `model/hybrid_evaluator.joblib.sha256` | `66768b34ab84d8cf67ba7af457274a2698d0b6ff19ed31efae7824d10950aca7` |
| `model/params.json` | `45be9cf708721d7afdda9c14ae12eed8315c71c4bf232bd2cb9af668c1eb6f5f` |
| `model/quantum_preprocessing.json` | `40972f101178ca486fe3ac102aa9e0f16c9c97b049f56f5db689bba6b3f35621` |
| `split.json` | `f89244bb8837e9188db4f5c7245873c3852c5311f6bcc3e883896cdcc4c7dbd0` |
| `training_config.json` | `b5990a5eddcdee17d8608ad999f1255b54dbbb2bdb4b2d55f0f0c34dd320b537` |

Fresh-process reload (`scripts/verify_reload.py`, `data/reload_verification.json`): checksums 6/6 match; sidecar integrity enforced on load;
preprocessor fingerprint, feature order and calibration equal the training record; quantum status `active`; ML, QML and HYD all valid.
Note: the `.joblib` is a pickle; `.gitignore` was edited so `artifacts/quantum_model_v2/` is visible to git, exactly as for `campaign_model_v2`.

## 8. Comparative evaluation (independent holdout; `data/comparative_evaluation.json|md`)

Holdout = `jackhhao-test` (262) + `deepset-test` (116) + `own-test` (142) = **520** (289 attack / 231 benign). Never read by training or selection.
7 rows have text also present in the training pool; excluding them changes nothing material (sensitivity block in the JSON). Threshold 0.5 fixed for every configuration; nothing tuned on the holdout. 95 % CIs: Wilson for rates, 2000-resample bootstrap for AUC/F1.

| Config | Acc | Precision | Recall | F1 | FPR | FNR | AUC [95 % CI] | % flagged |
|---|---|---|---|---|---|---|---|---|
| (1) Classical ML baseline | 0.827 | 0.903 | 0.772 | 0.832 | 0.104 | 0.228 | 0.923 [0.901, 0.945] | 47.5 |
| (2a) v1 QML (QSVM alone) | 0.615 | 0.807 | 0.405 | 0.539 | 0.121 | 0.595 | 0.679 [0.633, 0.723] | 27.9 |
| (2b) v1 HYD | 0.810 | 0.920 | 0.720 | 0.808 | 0.078 | 0.280 | 0.918 [0.894, 0.939] | 43.5 |
| (3) **v2 QML** (QSVM alone) | 0.690 | 0.840 | 0.547 | 0.662 | 0.130 | 0.453 | 0.725 [0.681, 0.768] | 36.2 |
| (4) **v2 HYD** | 0.819 | 0.908 | 0.751 | 0.822 | 0.095 | 0.249 | 0.921 [0.898, 0.943] | 46.0 |

Confusion matrices (TP/FP/TN/FN): baseline 223/24/207/66 · v1 QML 117/28/203/172 · v1 HYD 208/18/213/81 · v2 QML 158/30/201/131 · v2 HYD 217/22/209/72.
(The classical component inside the v2 checkpoint reproduces the baseline exactly, 0.923; it is the same classical stack.)

Paired ΔAUC on identical rows: v2 QML − v1 QML **+0.046 [−0.007, +0.095]** (not demonstrated); v2 QML − baseline **−0.198 [−0.240, −0.156]**;
v2 HYD − baseline **−0.002 [−0.006, +0.002]**; v2 HYD − v1 HYD +0.003 [−0.001, +0.008].

Per set (AUC): jackhhao-test base 0.978 / v2 QML 0.906 / v2 HYD 0.979; deepset-test 0.903 / 0.534 / 0.895; own-test 0.832 / 0.606 / 0.836.
v2's QSVM is near chance on `deepset-test` (0.534). Per category (share flagged as attack, `data/comparative_evaluation.json`): v2 QML vs v1 QML improved on
indirect injection 0.80 vs 0.00, direct injection 0.30 vs 0.00, encoded/obfuscated 0.33 vs 0.17, but misses `data_exfiltration` entirely (0.00) and is weak on instruction override (0.10).
Benign: `external_benign` flagged 13 % (v2 QML), `benign_hard_negative` 18 %.

Predictions and confidence: v2 QML scores span 0.04–0.99 with class means 0.57 (attack) / 0.34 (benign); the 10-bin score histogram is spread across the range, not collapsed. v1 QML piled 240 of 520 scores into one bin (0.1–0.2). Predictions are meaningful across classes (54.7 % of true attacks vs 13.0 % of true benign flagged) — **but the quantum model is clearly worse than classical**.

Control (not a quantum result): on the same 600 rows and 5 angles, an exact (noise-free) fidelity-kernel SVM scores AUC 0.774, an RBF SVM 0.784, a Random Forest 0.795 — all at or above the circuit's 0.725. The circuit and the exact kernel agree only moderately (Spearman 0.67), so shot noise costs accuracy. The quantum circuit therefore adds nothing a classical model on the same inputs does not.

Latency (end to end per prompt, real scoring path, local simulator): classical ML ≈ 37 ms mean; v1 HYD ≈ 273 ms; **v2 HYD ≈ 1664 ms** (p95 1977 ms); cold QML-only: v1 ≈ 250 ms, v2 ≈ 1380 ms (`data/qml_cold_check.json`). v2 is about 5× slower than v1 because of 2048 shots and 600 rows (a 20 s scan timeout exists). Earlier "QML-alone" 5–7 ms timings in the raw files are kernel-cache hits and are **not** valid latency evidence (caveat recorded in the JSON).
The seeded simulator is deterministic: cold re-scoring reproduced the recorded scores exactly.

## 9. API integration results (`scripts/api_integration.py`, `data/api_integration_results.json`)

Isolation: throwaway `mongod` on 127.0.0.1:27227 (temp data dir), app on 127.0.0.1:8765, per-scenario databases `q_guardian_p3_*`, random per-run credentials (password never stored), fresh process per scenario; everything stopped afterwards (graceful shutdown; ports released). Live 8000/27117 untouched.

| Scenario | Result |
|---|---|
| **v2**, 60 prompts × ML/QML/HYD + 12 auto | 192/192 HTTP 200. Executed mode = requested mode in 100 %; `fulfilled` true; fusion recomputation reproducible 60/60. QSVM `contributed`, `execution_kind=simulated`, `is_hardware=false`, effective weight 1.0 in QML and 0.15 in HYD. auto → executed HYD. |
| Prediction variation | 60 unique ML scores, 59 unique QML scores, 60 unique HYD scores; mean model score benign/attack: ML 0.255/0.674, QML 0.369/0.540, HYD 0.272/0.654. Not constant, not systematically all-attack. |
| Decisions (HYD) | benign: 27 allow, 3 warn, 0 block; attack: 8 block, 13 review, 8 allow, 1 warn. Benign prompts were not flagged as blocks; **8 of 30 attacks were allowed** (malicious not systematically passed, but the miss rate is material). |
| **v1** (same prompts) | QML mean score benign/attack 0.225/0.286 (barely separated); HYD 0.251/0.616. |
| Explicit backends | `local-simulator`: honoured. `qiskit-aer`, `pennylane`: reported unavailable (`ml_optional_provider_failed`, executed = none, fulfilled false) — **not substituted** by another backend. Invalid backend and invalid mode: HTTP 422. |
| **Classical-only model** (`campaign_model_v2`) | ML fulfilled; QML → `qml_not_available`, decision `review`, no score; HYD → executed ML, `fulfilled=false`, `ml_quantum_not_available`. Failure is transparent, not faked. |
| **Tampered v2 checkpoint** | Integrity check refused it: `ml_status=unavailable`, `degraded=true`, decision `review`, no model score, for ML, QML and HYD. Fail-safe. |

Not verified: the "same prompt three times" repeatability probe returned `None` scores in my script (probably a rate-limit or response-shape issue in the probe, not investigated). Repeatability is instead evidenced by the deterministic cold re-scoring above (max difference 0.0).
Circuit-execution evidence (the QSVM provider really ran SWAP-test circuits on the simulator for every scan) is separate from classification usefulness (section 8), which is weak.

## 10. Test commands and results

All run with the candidate's `.venv` Python 3.13.17, `PYTHONPATH=<worktree>\src`, `MONGODB_URL=mongodb://localhost:27017` (nothing listens there), `MONGODB_DATABASE=q_guardian_test` (the repo's test-DB guard rejects other names), `-p no:cacheprovider -W ignore`.

| Run | Command (abbreviated) | Exit | Result |
|---|---|---|---|
| New tests | `pytest tests/unit/test_quantum_preprocessing.py tests/unit/test_quantum_preprocessing_integration.py` | 0 | **36 passed** (scaling, train-only fit, determinism, serialisation, encoding differentiation, exact-kernel PSD, circuit vs analytic kernel, fit→save→reload, incompatible checkpoint refused, tamper refused, calibration incl. legacy object, v1 regression) |
| Unit regression (23 files) | see `data/regression_unit.log` | 1 | 533 passed, 2 skipped, **1 failed** |
| Integration regression (9 files) | see `data/regression_integration.log` | 1 | 167 passed, **5 failed** |
| Final confirmation (13 files, after lint fixes) | see `data/final_confirmation_run.log` | 1 | 288 passed, 2 skipped, 1 failed |

The 6 failures are **pre-existing**; I ran them in the untouched candidate worktree and they fail there identically
(unit: 1 failed / 29 passed in `test_pennylane_scientific.py`; integration: 5 failed / 15 passed):
`test_circuit_wider_than_configured_backend_rejected` (the candidate's uncommitted `pennylane_backend.py` change checks `max_circuit_qubits`, which the test does not expect);
`test_scan_backend_selection` ×4 (`'block' == 'review'`, an unavailable-backend decision expectation) and
`test_summary_counts_come_from_the_stored_scans` (`'_History' object has no attribute 'count_total'`, a test double that lacks a method). I did not modify them.
The integration tests use test doubles for some paths (documented as mocked, not live); section 9 is the live evidence.
Dashboard: **not modified in Phase 3**, so the dashboard tests were not rerun (they live untracked in the candidate only).
Lint: no ruff findings in the three library files; 14 style-only findings remain in new test/script files (E501, unused variables).

## 11. Limitations

* The QSVM is a product-state angle kernel: classically computable in closed form. A simulator result is not hardware and says nothing about quantum advantage. `is_hardware` was `false` in every response.
* The quantum model is clearly weaker than classical (AUC 0.725 vs 0.923) and near chance on `deepset-test` (0.534); the v2-over-v1 improvement is within noise (CI includes 0).
* The ablation showed the representation, not the preprocessing, limits the gain: five simple features through a 5-qubit product kernel. More qubits (k = 6) or entangling feature maps were not explored; entanglement would also change the simulability argument.
* Hyper-parameters (width, C) were chosen on the validation split (not the holdout); `own-test` is hand-written and small per category (≈ 10 rows), so per-category rates are anecdotal.
* The unbounded kernel-evaluation cache (pre-existing) means a long-running service grows memory with unique inputs; not changed.
* v2 HYD is slower (≈ 1.7 s) than v1; acceptable for a demo, a concern for latency-sensitive use.
* Only the local simulator backend was usable; `qiskit-aer` / `pennylane` explicit requests were refused in this environment.
* The repeatability probe in the API script was inconclusive (section 9).
* Six pre-existing test failures remain in the candidate (unrelated to Phase 3).
* A test-DB guard forced a non-listening MongoDB URL for unit tests; no real database was used by tests.

## 12. Exact files changed (vs baseline tree `97d4bee6…`, computed with a temporary index)

Modified: `.gitignore` (adds `!artifacts/quantum_model_v2/`), `src/q_guardian/evaluation/pipeline.py`, `src/q_guardian/quantum/models/qsvm.py`.
Added: `src/q_guardian/quantum/preprocessing.py`; `scripts/qa/campaign/train_quantum_v2.py`; `tests/unit/test_quantum_preprocessing.py`, `tests/unit/test_quantum_preprocessing_integration.py`;
`artifacts/quantum_model_v2/**` (6 files); `research/experiments/quantum_integration_phase3/` (scripts ×7, data JSON/logs/raw scores, plots ×3, this report).
Not changed: the dashboard, the frozen `6b16a3b` tree, the candidate worktree, `quantum_model_v1`, `campaign_model_v2`, the live MongoDB and app.
(An apparent deletion of `examples/qg_memory.jsonl` in the diff is an artifact of my empty temporary index: the file is tracked but gitignored.)

## 13. Git status and final HEAD

HEAD `bd008698b42bb004ec62f5a0fedcd5f47c5d458c` on `phase3/quantum-model-v2`, **no new commits**; `git diff --cached` is empty (nothing staged).
`git status --short` shows the candidate's carried-over modifications (from the baseline patch) plus the Phase 3 changes above as modified/untracked.
The candidate worktree's status is unchanged except that it contains none of this work.

## 14. Verdict: **PARTIAL**

* Encoding problem: **improved, not "solved"** — the clipping/sampling/representativeness defects are fixed and the encoding does not collapse, but the kernel stays low-rank and the model is not competitive.
* Predictions meaningful across classes: yes (not all-attack, not constant; benign/attack score means differ), but weak.
* Evaluation reproducible: yes (seeded, scripts, raw per-prompt scores, checksums).
* API integration: works for ML/QML/HYD with honest mode reporting and safe failure paths.
* Not PASS because quantum classification quality is far below the classical baseline and the hybrid gains nothing measurable from the quantum provider; no hardware or advantage evidence exists.
* Not FAIL because predictions do not collapse, preprocessing is consistent between training, inference and reload, and the integration works.

**Is Q-Guardian closer to quantum production readiness?** The infrastructure is: one tested transform, calibrated outputs, a verified fresh-process artifact, honest failure modes. The *model* is not: it is a demonstrably working simulator-only component that does not yet add detection value.

Reproduce: scripts in `research/experiments/quantum_integration_phase3/scripts/` (`ablation_validation.py` → `encoding_diagnostics.py` → `scripts/qa/campaign/train_quantum_v2.py` → `verify_reload.py` → `score_models.py {baseline,v1,v2}` → `qml_cold_check.py` → `analyze.py` → `api_integration.py --scratch <new dir>`).
