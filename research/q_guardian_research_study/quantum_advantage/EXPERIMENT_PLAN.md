# EXPERIMENT PLAN: Q-Guardian quantum-advantage study

Research directory: `D:\Projects\Quantum\Q_Gaudrail_research\quantum_advantage_20261204_113402\`
Plan status: written before the confirmatory runs were analysed, then updated with what actually happened (see "Deviations").

## 1. Hypotheses (stated so that they can fail)

| ID | Claim | What would support it | What would refute it |
|----|-------|-----------------------|----------------------|
| H1 (predictive) | The quantum kernel (QSVM) detects malicious prompts better than a comparable classical model. | QSVM beats a classical model on the **same features, labels, splits and seeds**, with a paired difference whose CI excludes 0. | QSVM is equal or worse than matched classical baselines. |
| H1b (hybrid) | Adding the QSVM to the classical fusion improves detection. | Hybrid beats classical-only fusion with a CI that excludes 0, on real data, over many seeds. | No difference, or hybrid worse. |
| H2 (computational) | The quantum pipeline is cheaper, or scales better, than the classical alternative for the same accuracy. | Lower or comparable wall time / memory / circuits at equal accuracy, **and** no classical shortcut for the kernel. | Slower or costlier, and/or the kernel has an exact classical evaluation. |
| H3 (genuine) | An effect that is quantum in origin (not merely extra parameters, extra features, or ensemble diversity). | H1 or H2 holds **and** controls (RBF / closed-form kernel / same-feature classical models) do not reproduce it. | A classical control reproduces or exceeds it. |

A higher ROC-AUC in one run is not treated as evidence. A simulator running slower than classical code is not treated as evidence of computational advantage in either direction.

## 2. Baseline and preservation

* Required baseline: commit `2f5ae89` (branch `integration/phase7`, N1 included, N5 not included).
* Actual worktree HEAD at start: `e56cb6d` (child of `2f5ae89`, adds the approved N5 fix). It is a clean tree. Switching branches was forbidden, so I ran all code from a read-only `git archive 2f5ae89` snapshot in the session scratchpad. The `e56cb6d` worktree was only read (for the training split files, which are data, not source).
* No source, test, config, dependency, model-bundle or dataset file was modified. No commit, push, merge, reset, clean or stash. See `00_baseline_initial.txt` and the final report section G.

## 3. Data

| Set | Size | Provenance | Role |
|-----|------|-----------|------|
| Training (per seed) | 324 = 162 malicious + 162 benign | Subsampled from `run-1796299164/splits/train.jsonl` (2425 rows: 1989 Dolly benign + 436 deepset, of which 162 malicious). **All 162 malicious are used in every seed; seeds only change the benign subsample, the shuffle and model seeds.** | Fit the whole `HybridEvaluator(quantum=True)` |
| `real_val_test` | 226 (validation 110 + test 116) | deepset prompt-injections (public, independent; multilingual). Overlap with training verified 0. | Primary evaluation (in-distribution to the source dataset) |
| `synthetic_corpus` | 510 = 6 benign + 11 malicious categories x 30 (0 duplicates within a category) | Written for this study (`scripts/build_corpus.py`); labelled synthetic. | Out-of-distribution stress test and per-category analysis (assignment sections 4 and 5) |
| Robustness variants | 440 malicious variants + 140 benign controls per model (20 benign prompts x 7 transforms) | Deterministic string transforms of 40 corpus attacks (5 families x 8) and 20 benign prompts (`scripts/exp_robust.py`, rng seed 4242) | Section 8 |

The training set is small (324) because the malicious pool is small. The synthetic corpus has a different distribution from the training data. Neither of these is hidden in the results.

## 4. Experiments executed

| # | Experiment | Script | Output |
|---|------------|--------|--------|
| E1 | Quantum implementation map (14 questions) | subagent, spot-verified by me | `QUANTUM_IMPLEMENTATION_MAP.md` |
| E2 | Live API scan of 510 corpus prompts through the **deployed default pipeline** (to record what the product actually runs) | `api_scan_corpus.py` | `raw/api_scan_corpus.jsonl`, columns `api_*` in `PROMPT_EVALUATION_RESULTS.csv` |
| E3 | Controlled comparison, 10 seeds: fit one evaluator per seed; classical-only fusion, quantum-only, hybrid, every individual provider all come from the **same fitted components** | `exp_seed.py`, `analyze_main.py` | `CLASSICAL_VS_QUANTUM_RESULTS.csv`, `STATS_PAIRED_COMPARISONS.csv`, `PER_CATEGORY_RESULTS.csv` |
| E4 | Matched sklearn control baselines on the **same 5 quantum input features and same split** (RBF-SVM, cosine-kernel SVM, linear SVM, logistic regression, RF, XGB) and on all 43 features | `exp_baselines.py` | same CSVs, `raw/baseline_scores.csv` |
| E5 | Quantum output analysis: input feature vectors, risk, margins, backend, per-class kernel means, separability, stability | `analyze_main.py` | `QUANTUM_OUTPUT_ANALYSIS.csv`, `QUANTUM_OUTPUT_SUMMARY.csv` |
| E6 | QSVM contribution inside the hybrid: weight sweep (offline recomputation of the weighted vote, verified to 5e-7 against recorded hybrid scores) and decision-flip counts | `analyze_main.py` | `FUSION_WEIGHT_SWEEP.csv`, `raw/qsvm_contribution_flips.csv` |
| E7 | Feature-map and kernel experiments: angle (n=3,4,5,6), shots 32/128/512/2048, ZZ, Pauli, depths, 65,536-shot reference kernel, closed-form angle kernel, PSD and target-alignment diagnostics, 3 data subsets | `exp_kernel.py` | `FEATURE_MAP_COMPARISON.csv`, `raw/kernels/` |
| E8 | Adversarial robustness: 11 transforms, 5 models | `exp_robust.py`, `analyze_robust.py` | `ADVERSARIAL_ROBUSTNESS.csv`, `raw/robust_*.csv` |
| E9 | Resource accounting: training time, serial cold/cached latency, memory, circuits, checkpoint size | `exp_latency.py`, `make_resource.py` | `RESOURCE_ACCOUNTING.csv` |
| E10 | Noise sensitivity of the angle-n5 128-shot kernel on the simulator's built-in noise models (depolarizing x3 rates, bit-flip, phase-flip, amplitude damping), same 3 subsets as E7 | `exp_noise.py`, `make_noise.py` | `NOISE_ROBUSTNESS.csv`, `plots/noise_robustness.png`, `raw/noise/` |

## 5. Metrics and statistics

* Primary metric: ROC-AUC (threshold-free). Secondary: accuracy, precision, recall, F1, FPR, FNR at the shipped threshold 0.5, and confusion matrices.
* Uncertainty: mean and sd over 10 seeds, 95% t-intervals, and **prompt-level bootstrap CIs on paired differences**. The 10 seeds share one evaluation set, so seed-level p-values (paired t, Wilcoxon) understate uncertainty; I treat the bootstrap CI as the primary evidence and report p-values only as secondary.
* Kernel diagnostics: eigenvalue spectrum (PSD check), kernel-target alignment, off-diagonal mean, shot-noise bias and RMS vs a 65,536-shot reference.
* No multiple-comparison correction was applied. Findings are described as exploratory unless the effect is large and consistent in all seeds.

## 6. Pre-declared limitations

* Simulator only. The repository has no real-hardware path for the QSVM (the Qiskit backends accept only Qiskit circuits, and the QSVM uses the in-house circuit IR). No hardware or noise-model claim is possible.
* Only 5 of 43 features reach the circuit (length, word_count, line_count, token_estimate, entropy).
* Real evaluation data = 226 deepset prompts. Confidence intervals on a 226-prompt set are wide.
* Synthetic corpus is authored by me and is out-of-distribution; it is a stress test, not a benchmark.

## 7. Deviations from the plan and failures (all preserved)

* Baseline commit: see section 2.
* `AmplitudeEncodingMap` could not be run. Failure 1: standardized features contain negative values (`raw/errors/amplitude_standardized_features_error.txt`). Failure 2: the amplitude-init circuit is incompatible with the SWAP-test kernel (`raw/errors/amplitude_in_swaptest_kernel_error.txt`). Not substituted with anything; reported as unsupported.
* First latency run was invalid (corpus prompts were kernel-cache hits because checkpoints pickle the cache, giving ~28 ms). Redone with novel prompts. Both numbers are reported with their meaning.
* Correction made during the study: an earlier draft of this plan said the QSVM path had no noise-model support. That was wrong. `LocalSimulatorBackend` ships depolarizing, bit-flip, phase-flip and amplitude-damping noise; only `HybridEvaluator.fit` never enables it (the backend is hard-coded noiseless). I therefore added experiment **E10** (`scripts/exp_noise.py`, results in `raw/noise/` and `NOISE_ROBUSTNESS.csv`): the same angle-n5, 128-shot SWAP-test kernel on a noisy backend, on the same three data subsets as E7. It does not use `HybridEvaluator`, so it measures the kernel, not the shipped pipeline. A first run of E10 built its subsets with a different dictionary key order than E7 (so the shuffles differed); that was my bug, found because the closed-form AUC differed between the scripts. Its outputs are preserved in `raw/noise_run1_subsets_NOT_matched_to_E7/` and were not used; the rerun reproduces E7's noiseless angle-n5 numbers bit-for-bit.
* I did not run: real hardware (no hardware path exists), more than 5 features (would require editing `HybridEvaluator.fit`, which is forbidden), a noisy end-to-end hybrid evaluation (same reason), and any changed hyperparameters of the shipped QSVM (`C`, shots, backend are hard-coded).
