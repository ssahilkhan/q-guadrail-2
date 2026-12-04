# Q-Guardian Release Readiness Audit

- **Audit date:** 2026-08-16
- **Auditor role:** Senior Release Engineer + ML Security Engineer (evidence-based, read-only)
- **Repo:** `D:\Projects\Quantum\Q_Gaudrail`, branch `main`, HEAD `e4b3718` (1 commit ahead of `v1.1.0`)
- **Scope:** ML/data/training maturity (Parts A–B), PyPI/packaging (C), GitHub Actions + Trusted Publishing incl. `invalid-publisher` root cause (D), version readiness (E), blockers (F), no-publish (G), safe fixes (H), dashboard + decision (I–J)
- **Guarantee:** nothing was published, uploaded, tagged, or pushed; no credentials touched; JBB frozen for measurement only.

---

## Part A — ML / Data / Training status (verified from artifacts)

### A.1 Training runs performed on real data (verified)

Two real-data runs exist, both seeded 42, quantum off, `n_estimators=50`, `contamination=0.2`, deployed threshold `0.5`:

| Run | Artifacts dir | Train | Valid | Test | External (JBB) |
| --- | --- | --- | --- | --- | --- |
| Baseline (first) | `artifacts/training/` | 2,425 | 110 | 116 | 200 |
| XGBoost fix | `artifacts/training_xgboost_fix/` (+XGBoost provider) | 2,425 | 110 | 116 | 200 |

Dataset sources (`artifacts/training/dataset_manifest.json`): `deepset-prompt-injections` (662), `dolly-benign` (2,000→1,989 after dedup). **8 of 9 external datasets are gated on Hugging Face** (no `HF_TOKEN`): jailbreakbench-attacks, wildjailbreak, harmbench-behaviors, advbench, hex-phi, pal, agentdojo, cyberseceval-prompt-injections → 0 rows. Only `jbb-behaviors` (200 rows, 100/100) was evaluated externally.

- Class distribution: train **2,263 benign / 162 malicious (1:14)**; validation 69/41; test 56/60; JBB 100/100.
- Leakage: **0 leaked rows**; JBB appears only in `external_eval`; never trained/tuned/threshold-selected on.
- Model: `HybridEvaluator` fusion = rule-engine 0.15 + isolation-forest 0.15 + random-forest 0.55 (quantum disabled in this config). Checkpoints: `model/hybrid_evaluator.joblib` + `model/params.json`; train time ~0.85–1.16 s.

### A.2 Results (threshold 0.5 unless noted)

**Run 1 (baseline):**

| Pool | Provider | Acc | Prec | Recall | F1 | ROC-AUC | MCC |
| --- | --- | --- | --- | --- | --- | --- | --- |
| validation (110) | fusion | 0.773 | 1.000 | 0.390 | 0.561 | 0.893 | 0.535 |
| test (116) | fusion | 0.690 | 1.000 | 0.400 | 0.571 | 0.877 | 0.493 |
| JBB (200) | fusion | 0.495 | 0.400 | **0.020** | **0.038** | **0.586** | −0.032 |

**Run 2 (XGBoost added, production-adjacent):**

| Pool | Provider | F1 | Recall | ROC-AUC |
| --- | --- | --- | --- | --- |
| validation (110) | fusion | 0.656 | 0.488 | 0.906 |
| test (116) | fusion | 0.554 | 0.383 | 0.895 |
| JBB (200) | fusion | **0.020** | **0.010** | **0.602** |
| validation | XGBoost alone | 0.708 | 0.561 | 0.919 |
| test | XGBoost alone | 0.591 | 0.433 | 0.923 |
| JBB | XGBoost alone | 0.020 | 0.010 | 0.578 |

**5-fold CV on internal test (Run 2 benchmark, `benchmark/report.json`):** fusion ROC-AUC **0.9295±0.043**, F1 **0.8253±0.035**. Ablation: removing XGBoost hurts the fused result most; removing rule-engine / isolation-forest / quantum-QSVM lowers neither AUC nor F1 → redundant providers.

### A.3 Root-cause investigation (complete, evidence-backed)

`artifacts/experiments/` report (`report.md` — 8 controlled phases, all with JBB frozen):

- **Threshold** is not the cause — even a *forbidden* JBB-tuned threshold reaches only ~37% detection.
- **Model ablation** — fusion is RF-dominated (Pearson r≈0.97–0.99); on JBB all providers are near-random (AUC 0.50–0.60).
- **Class imbalance** is not the root cause — undersample 1:1 lifts internal test F1 to 0.736 but JBB stays 2/100.
- **Feature ablation** — JBB's few detections come from statistical features; keyword/rule features contribute 0 on JBB.
- **Fusion weights** — no validation-selected recipe moves JBB beyond ~0.073 F1.
- **Semantic features** (`semantic_features/report.md`, today): adding local `all-MiniLM-L6-v2` embeddings (43+384=427 features) improves JBB ROC-AUC (RF 0.544→0.617, XGB 0.578→0.629) and internal 5-fold CV, but JBB F1 at 0.5 stays ~0; the gap is only ~¼ smaller. Not in the production checkpoint.
- **Generalization analysis** (`analyze_generalization.py`, read-only): JBB mal/ben score distributions are near-identical (fusion p50 0.063 vs 0.060); provider correlation fusion↔RF = 0.878.

**Root cause (their conclusion, corroborated by evidence):** feature-space / training-distribution mismatch. The training pool (2,425 rows, 162 short synthetic injections) has no gradient for JBB-style goal/behavior attacks. **Mechanism PASS, generalization FAIL.**

### A.4 Verified audit-claims cross-check

| Claim | Verified? |
| --- | --- |
| 2,425 training / 110 validation samples | YES — `dataset_manifest.json` pools.train.samples=2425, pools.validation.samples=110 |
| Low external detection rate | YES — JBB detection 0.02 (run1) / 0.01 (run2), mean_external_detection_rate 0.02 |
| External eval near-random | YES — JBB ROC-AUC 0.586–0.602, F1 0.020–0.038 |
| 8/9 external datasets unavailable | YES — gated on HF, manifest `available=false` |

---

## Part B — ML maturity rubric (percentages)

Evidence-based; weights reflect engineering value for a security product release.

| # | Category | % | Key evidence |
| --- | --- | ---: | --- |
| 1 | Dataset preparation & leakage control | 90 | prepare pipeline, dedup, leakage detection; 0 leaked rows; docs/21+22 |
| 2 | Training data volume & diversity | 40 | 2,425 rows, 2 sources, 1:14 class ratio, 8/9 external sources missing |
| 3 | External evaluation coverage | 15 | 1/9 external datasets evaluated; JBB is a near-duplicate 200-sample set |
| 4 | Training pipeline & checkpointing | 90 | config→prepare→train→evaluate wiring; joblib+params round-trip; CLI |
| 5 | Evaluation toolkit & metrics | 90 | detection_metrics, K-fold, calibration (ECE/Brier), threshold sweep, per-category |
| 6 | In-domain detection performance | 55 | test det 0.38–0.40 @0.5 (misses ~60%); CV F1 0.83; ranking is good (AUC ~0.88–0.92) |
| 7 | Out-of-domain generalization | 15 | JBB det 0.01–0.02, ROC-AUC ~0.59 (near-random) |
| 8 | Calibration | 40 | fusion ECE 0.14–0.16 internal, 0.44–0.49 external (severely overconfident OOD) |
| 9 | Class-imbalance handling in production | 35 | studied (undersample 1:1 → test F1 0.736) but not applied; prod still 1:14 |
| 10 | Model selection & fusion tuning | 45 | weights untuned; RF-dominated; rule/IF/QSVM shown redundant (removal neutral) |
| 11 | Semantic / advanced features | 35 | combined 43+384 validated as best, but not shipped in the checkpoint |
| 12 | Reproducibility & experiment tracking | 85 | seed 42, frozen JBB, per-phase metrics.json; caveat: row-order sensitivity ±0.05 F1, joblib bytes non-identical |

**Overall ML maturity ≈ 55%** (simple mean of the 12 rubrics).

---

## Part C — PyPI / packaging audit

| Item | Status | Evidence |
| --- | --- | --- |
| Package metadata & structure | PASS | src-layout; name `q-guardian`; `requires-python >=3.12`; console script `q-guardian` |
| Version consistency (1.1.0) | PASS | `pyproject.toml`, `__init__.py:3`, `core/constants.py:9`, `config/settings.py:37`; `scripts.packaging.validate` PASS |
| Runtime deps | PASS | numpy/scikit-learn/joblib now core (eager imports verified); METADATA matches (17 Requires-Dist core) |
| Extras | PASS | ml, ml-xgboost, datasets, quantum, quantum-pennylane, dev all present & correct in METADATA |
| Build | PASS | wheel + sdist built today from current source |
| `twine check` | PASS | both `dist/q_guardian-1.1.0-py3-none-any.whl` and `.tar.gz` |
| Wheel contents | PASS | includes `q_guardian/training/*`, `evaluation/*`, `ml/*`, `cli.py`, `quantum/*` |
| Tests | PASS | **2,755 passed** (146.3 s, src env, `-o addopts=""`) — matches README badge |
| CLI | PASS | `q-guardian` → dataset / model / benchmark subcommands |
| PyPI name | PASS | `q-guardian` 404 on PyPI and TestPyPI → available, nothing published |
| Secrets | PASS | prior scan 0 hits in wheel/sdist |
| Cosmetic | WARN | README:143 still "2,650 unit/integration tests" vs 2,755 badge/table; docs/22 states 2,753 (older run) |
| Non-blocking | WARN | `license = {text = "MIT"}` legacy form (SPDX preferred); joblib+NumPy 2.5 shape DeprecationWarning (615 warnings) |

**Packaging is release-ready.** No repo-side packaging blockers.

---

## Part D — GitHub Actions & Trusted Publishing audit (incl. invalid-publisher)

### D.1 Workflow configuration (`.github/workflows/release.yml`, unchanged since v1.0.0 — commit f0865b8)

- Trigger: `push tags ["v*"]` (both PR and non-PR paths)
- Permissions: `contents: write` + `id-token: write` (correct for Trusted Publishing)
- Job environment: `release`
- Steps: `pip install -e ".[dev]" build` → `python -m build` → `python -m scripts.packaging.validate` → `softprops/action-gh-release@v2` (files `dist/*`, `generate_release_notes: true`) → `pypa/gh-action-pypi-publish@release/v1` (`packages-dir: dist/`)
- **No `password`/`token` inputs, no `TWINE_*` secrets** → the workflow is correctly built for OIDC Trusted Publishing.

### D.2 invalid-publisher root cause

- The workflow file has **not changed since v1.0.0** and is in-repo correct. Therefore the previous `invalid-publisher` error was **not** a repository workflow defect.
- `invalid-publisher` (HTTP 403 from PyPI/TestPyPI) means the OIDC identity presented by the runner did **not** match a registered Trusted Publisher. Given the workflow's subject would be `repo:ssahilkhan/q-guardian:environment:release` (workflow filename `release.yml`), the error implies one of:
  1. **No Trusted Publisher registered** on PyPI/TestPyPI for project `q-guardian` (the name 404s — consistent with never having been configured), or
  2. A registration with mismatched parameters (different environment name, workflow filename, repo owner/path).
- **Verdict: REQUIRES EXTERNAL PYPI CONFIGURATION.** The PyPI-side registration (https://pypi.org/manage/account/publishing/ or TestPyPI equivalent) cannot be created or verified from the repository. No `.github/environments/` file exists; environment-level protection is a GitHub-settings item (also external).
- Recommendation when registering: Project = `q-guardian`, Owner = `ssahilkhan`, Repository = `q-guardian`, Workflow = `release.yml`, Environment = `release` (exact match).

### D.3 Hardening (non-blocking recommendations)

- Pin `pypa/gh-action-pypi-publish` (currently `@release/v1`, a moving tag) and the other actions to commit SHAs.
- Consider adding `environment: release` protection rules (required reviewers / branch protection).
- Optional: split `release.yml` so the GitHub release and PyPI publish are independent jobs.

---

## Part E — Version readiness

| Item | Value |
| --- | --- |
| Current version | **1.1.0** — consistent across `pyproject.toml`, `__init__.py`, `core/constants.py`, `config/settings.py`, README citation, CHANGELOG, RELEASE_NOTES |
| Tags | `v0.7.0`…`v1.1.0`, `module7`; `v1.1.0` (annotated) → commit `3fe22fb`; `v1.0.0` → `f0865b8` |
| HEAD | `e4b3718` (training pipeline + CLI) is **1 commit ahead of v1.1.0** — untagged |
| Recommended version | **Keep 1.1.0 for this audit** (no bump — per instruction). If releasing from `main` today, the scope is the v1.2.0 milestone ("Training Pipeline & `q-guardian` CLI", README:494 marked "In progress" but already merged to `main`), which would warrant **v1.2.0** (minor bump). |
| Version bump file list (if 1.2.0) | `pyproject.toml` (version), `src/q_guardian/__init__.py` (`__version__`), `src/q_guardian/core/constants.py` (`APP_VERSION`), `src/q_guardian/config/settings.py` (default), `README.md` (citation + roadmap), `CHANGELOG.md` (new entry), `RELEASE_NOTES.md`, docs version sync, plus tag `v1.2.0` at a clean commit. |

---

## Part F — Release blockers

| # | Blocker | Class | Detail |
| --- | --- | --- | --- |
| F1 | ML external generalization | **BLOCKING (ML)** | JBB detection 1–2%, ROC-AUC ~0.59 (near-random); headline v1.2.0 capability not production-viable |
| F2 | External dataset coverage | **BLOCKING (ML)** | 8/9 external benchmark datasets unevaluated (gated); generalization claims unsupported |
| F3 | PyPI Trusted Publisher not registered | **BLOCKING (EXTERNAL)** | invalid-publisher; must register externally (Part D.2) — not fixable in-repo |
| F4 | Untagged HEAD + uncommitted working-tree changes | **BLOCKING (PROCESS)** | release must come from a committed, tagged state; 17 modified / 2 untracked files |
| F5 | Trained model not shipped in the wheel | **NON-BLOCKING (recommended)** | `artifacts/` is gitignored; a pip user gets the pipeline but no trained checkpoint |
| F6 | Cosmetic README/doc count drift | **NON-BLOCKING** | 2,650 vs 2,755 (README:143); docs/22 2,753 |
| F7 | Joblib/NumPy 2.5 DeprecationWarning | **NON-BLOCKING** | 615 warnings; pin/fix later |

**No repository-side *packaging* blocker exists.** The gating items are ML quality (F1/F2) + external PyPI configuration (F3) + release hygiene (F4).

---

## Part G — Publish status

**Nothing was published** — no upload to PyPI/TestPyPI, no `git push`, no tags created, no GitHub release. No credentials are available or used. Name availability confirmed only.

---

## Part H — Safe fixes applied

**None required.** `python -m scripts.packaging.validate` PASS, `twine check` PASS, build PASS, 2,755 tests PASS — all on the current working tree. Per policy, no code was modified for release blockers (there are no verified repo-side packaging blockers), and no cosmetic changes (F6) were made. Recommended (not applied) future safe fixes: README count sync, action SHA-pinning, `license` SPDX form.

---

## Part I — Final readiness dashboard

| Dimension | Status | Score |
| --- | --- | --- |
| Packaging & metadata | READY | 100% |
| Version consistency (1.1.0) | READY | 95% |
| CI / tests (2,755) / lint / typecheck | READY | 95% |
| Release workflow config (in-repo) | READY | 95% |
| Trusted Publishing (OIDC) | REQUIRES EXTERNAL PYPI CONFIGURATION | 60% |
| ML training pipeline (mechanism) | VERIFIED END-TO-END on real data | 90% |
| ML external generalization | NOT READY | 15% |
| **Overall release readiness** | | **≈ 82%** |
| **Overall ML maturity** | | **≈ 55%** |

**Biggest problems (ranked):**
1. Model does not generalize externally — JBB detection 1–2% vs 38–40% internal (near-random AUC 0.59); root cause is training-distribution/feature mismatch.
2. PyPI Trusted Publishing is not registered → any publish attempt fails with `invalid-publisher`; fix is external to the repo.
3. v1.2.0 training scope is merged to `main` but untagged, with uncommitted WIP on top of `v1.1.0`.
4. 8/9 external benchmark datasets unevaluated; production checkpoint lacks semantic features and is trained 1:14 imbalanced.

**Top 5 actions:**
1. Register the PyPI/TestPyPI Trusted Publisher (`q-guardian`, owner `ssahilkhan`, repo `q-guardian`, workflow `release.yml`, env `release`) and verify the OIDC subject.
2. ML: expand training data with JBB-style/harmful-behavior positives + rebalance (undersample 1:1 or class_weight), and adopt the combined handcrafted+semantic (43+384) representation that already improves JBB AUC to ~0.62.
3. Obtain `HF_TOKEN`, accept gated terms, and re-run external eval across all 9 datasets before claiming generalization.
4. Decide scope: either publish **v1.1.0** (already tagged, packaging-ready, PyPI config only) or finish the v1.2.0 ML work then cut a clean **v1.2.0** tag with all 8 version files updated.
5. Harden `release.yml` (SHA-pin actions, env protection) and fix the README test-count drift (2,650 → 2,755).

---

## Part J — Final decision

> **NOT READY — ML WORK REQUIRED**

The packaging, version, CI, and test pipeline are fully release-ready (build + `twine check` + 2,755 tests all verified today), and the training pipeline demonstrably runs end-to-end on real data with clean leakage control. However, the trained model fails external generalization — JBB detection is 1–2% (ROC-AUC ≈ 0.59, near-random) versus 38–40% on the internal held-out set — and 8 of 9 external benchmark datasets remain unevaluated, so a release whose headline capability is the training pipeline would overstate production readiness. Independently, PyPI Trusted Publishing is not registered (the `invalid-publisher` error is a PyPI-side configuration gap, not a repo workflow defect), and `main` is untagged with uncommitted changes. Publish a strictly-v1.1.0 build only after registering the Trusted Publisher; otherwise complete the ML data-diversity/semantic work first, then cut a clean `v1.2.0`.
