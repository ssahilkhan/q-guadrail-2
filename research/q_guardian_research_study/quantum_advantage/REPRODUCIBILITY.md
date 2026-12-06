# REPRODUCIBILITY

All paths below are literal paths from this study. Every script lives in `scripts/` and writes only inside this research directory (`RD`).

```
RD   = D:\Projects\Quantum\Q_Gaudrail_research\quantum_advantage_20261204_113402
SNAP = C:\Users\hp\AppData\Local\Temp\claude\s\717557636021\scratchpad\qa_snap     (git archive 2f5ae89; may be deleted, recreate with the command below)
PY   = C:\Python314\python.exe
```

## 1. Code under test

| Item | Value |
|------|-------|
| Required baseline | commit `2f5ae897c5cde96550098e644a63a8de2dd9e90a`, branch `integration/phase7` (N1 included, N5 not) |
| Worktree HEAD at start and at end | `e56cb6dc401fb155fb9f81154fd59a0acfc6135f` (child of the baseline, adds N5 only) |
| How the baseline was used | read-only export: `git -C D:\Projects\Quantum\Q_Gaudrail_phase7 archive 2f5ae89 \| tar -x -C <SNAP>`; all code was imported from `<SNAP>\src` (`sys.path.insert`). No `git checkout` was run. |
| Deployed model bundle (live-API run) | `artifacts/training_xgboost_fix/model`, sha256 `5c1cc2df...` (1.5 MB; no QSVM). Not modified. |
| Training/eval data (read only) | `D:\Projects\Quantum\Q_Gaudrail_phase7\artifacts\training\run-1796299164\splits\{train,validation,test}.jsonl` |

## 2. Environment

Windows 11 Home 10.0.26300, 16 cores, 22.9 GB RAM, CPU only (no GPU, no quantum hardware). Python 3.14.6, numpy 2.5.1, scipy 1.18.0, pandas 3.0.5, scikit-learn 1.9.0, matplotlib 3.11.1, xgboost 3.3.0, psutil 7.2.2. No package was installed or upgraded. MongoDB 27017 was used only by the live app, with a throwaway database (`q_guardian_qa_live`) that is dropped at the end.

## 3. Configuration that was actually tested

* Quantum path (hard-coded in `HybridEvaluator.fit`, not changed): `LocalSimulatorBackend` (noiseless numpy statevector, 24-qubit cap), `AngleEncodingMap(num_qubits=5)`, `QuantumKernelEstimator(shots=128)` with SWAP test (11 qubits, depth 13, 17 gates), `SVC(kernel="precomputed", C=1.0)`.
* `quantum_feature_count=5` (length, word_count, line_count, token_estimate, entropy), 43 handcrafted features standardized by a `StandardScaler` fitted on the training subset.
* Fusion: `WeightedVotingStrategy`, weights rule 0.15 / isolation-forest 0.10 / random-forest 0.35 / xgboost 0.25 / qsvm 0.15, renormalized over valid providers, threshold 0.5, `calibrate=False`.
* Classical-only arm: the same fused pipeline restricted to the four classical providers (`ev._build_fusion({RULE, ANOMALY, CLASSIFIER, XGBOOST})`), so the arms differ only by whether the QSVM vote is included.

## 4. Seeds

* Experiments E3-E6, E8, E9: model seeds 0-9 (robustness: 0-4). The seed controls `random.Random(seed)` for the balanced training subsample, and the classical models' seeds. Because the training split holds only 162 malicious prompts and each seed uses 162 per class, **all malicious prompts are in every training subset; only the benign subsample and shuffle vary.**
* E7 kernels: data subsets seeds 0-2 (`random.Random(1000 + seed)`), backend seed = subset seed, repeat-run backend seed = subset seed + 50, reference kernel backend seed 777.
* E8 transforms: `random.Random(4242)`, identical variants for every model.
* E10 noise: the noisy simulator uses an **unseeded** `np.random.default_rng()` for its noise trajectories, so E10 numbers are not bit-reproducible; only the distribution is.
* The noiseless simulator is seeded per call (`default_rng(seed)`), so noiseless results are bit-identical across repeated runs (verified, `raw/latency_serial_seed0.json`).

## 5. Commands in the order they were run

```
# E1 corpus
PY scripts\build_corpus.py RD\corpus.csv
# E2 live app + API scan (launcher creates throwaway users and a random SECRET_KEY; it needs qa_research_dir.txt in the scratchpad containing RD)
PY scripts\start_qa_app.py
PY scripts\api_scan_corpus.py RD\corpus.csv RD\raw\api_scan_corpus.jsonl http://127.0.0.1:8985
# E3 seeds 0..9 (each ~104 s; ten were run concurrently)
PY scripts\exp_seed.py <seed> 162 RD\raw\seeds
# E4 matched classical controls
PY scripts\exp_baselines.py RD\raw
# E3-E6 analysis
PY scripts\analyze_main.py
# E7 kernels (one process per config)
PY scripts\exp_kernel.py <config_name> RD\raw\kernels     # config names are listed in CONFIGS inside the script
# E8 robustness (seeds 0..4) and aggregation
PY scripts\exp_robust.py <seed> RD\raw\robust
PY scripts\analyze_robust.py
# E9 latency, resources
PY scripts\exp_latency.py
PY scripts\make_resource.py
# E10 noise
PY scripts\exp_noise.py <noise_model> <prob> RD\raw\noise
# Plots
PY scripts\plots_main.py ; PY scripts\plots_robust.py
```

Dominant costs (measured, see `RESOURCE_ACCOUNTING.csv`): 10 QSVM fits of about 104 s each (run concurrently) and 10 scoring passes of 129 s (real) plus 282 s (synthetic) each. I did not record total study wall time.

## 6. Dataset provenance

* **deepset prompt-injections** (public, multilingual): 436 rows of the training split (162 malicious) and all 226 `real_val_test` prompts (val 110 + test 116). Overlap between splits verified 0. Public-data licence and exact upstream version are not recorded in the run directory; I did not check them.
* **Dolly** (1989 benign training rows) is used only in training, never for evaluation.
* **Synthetic corpus**: authored for this study, 510 prompts, no internet source, no real credentials (credential-looking strings are fabricated placeholders). Contains attack text; stored only as local CSV.

## 7. Limitations that affect reproducibility or interpretation

1. Simulator only; no hardware path exists in the codebase.
2. 5 of 43 features reach the circuit; results do not speak about richer quantum encodings.
3. Seeds 0-9 share one 226-prompt real evaluation set and (for malicious data) the same training positives; seed-to-seed variance therefore underestimates true sampling variance. I report prompt-level bootstrap CIs for this reason.
4. Training distribution confound: benign training text is long English Dolly, malicious is short deepset text, so length-type features (the only ones the QSVM sees) partly encode the data source. Evidence: harmless context added to benign prompts flips 95% of them to "malicious" (E8, T4).
5. Kernel experiments (E7, E10) use 100 training / 100 evaluation prompts and 3 subsets; differences of about 0.01 AUC between configs are inside the noise.
6. Latency numbers are single-machine; training numbers come from 10 concurrent processes on 16 cores, so absolute values are slightly pessimistic.
7. The inspected app ran from the `2f5ae89` snapshot; the `e56cb6d` worktree differs only by N5 (prepared-dataset scan targets), which does not touch scoring.

## 8. Secrets handling

No credential, token or API key is stored in this directory. The launcher writes random throwaway passwords to a scratchpad file (`creds_qa.json`) that is deleted at cleanup; the server logs in `raw/` were scanned for secret patterns before the study was closed (see the final report).

## 9. Preservation record and concurrent-modification observation

* **My code ran only from the `2f5ae89` export.** At the end of the study a fresh `git archive 2f5ae89` was diffed against that export: `src/` and `tests/` are identical (ignoring `__pycache__`). So the results are not affected by anything that happened to the live worktree.
* **The phase7 worktree was clean at the start** (0 status lines, 3 stashes; `00_baseline_initial.txt`). **At the end it showed 22 changed paths** (21 modified, 1 untracked; HEAD still `e56cb6d`), all with modification times between 14:11 and 14:40 on 2026-12-04 and still changing while I checked. Files include `src/q_guardian/security/decision.py`, `security/plugin.py`, `ml/plugin.py`, several docs, compose/Dockerfile/render files and tests. **None of these were written by this study**: my scripts write only to this research directory, the session scratchpad and a throwaway MongoDB database; the only thing they read from phase7 is the (git-ignored) training split data. The assignment asked me to confirm that no other process modifies the baseline; I cannot confirm that, and the evidence says another process does.
* A parallel worktree `D:\Projects\Quantum\Q_Gaudrail_research_qexp_20261204_111357` (detached at `2f5ae89`, containing an untracked `reports/research_results/quantum_experiments_qexp_20261204_111357/`) was created by another agent at 11:13 on the same date. I did not read, modify or use it.
* No commit, push, merge, reset, clean or stash was run by me. Stash count 3 and the other worktrees' states (main 33 changed/untracked, phase2 168, phase5 and phase6 clean) match the values recorded at the start.
