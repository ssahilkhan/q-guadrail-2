# Production quantum model audit

Date: 2026-12-04. Scope: every saved model bundle in the five Q-Guardian worktrees, the training
pipeline, the research QSVM experiments and the runtime loader. Nothing was retrained, modified or
promoted for this audit. Bundles were inspected by reading `params.json`, size and sidecar files;
the two bundles whose quantum provider matters were also loaded read-only with
`HybridEvaluator.load_state` to read their runtime status.

## Short answer

**We do not have a production-ready quantum model.** We have (a) a validated quantum *implementation*
and published QSVM *research experiments*, (b) one quantum-trained *test* bundle that the runtime
now refuses as incompatible, and (c) a production artifact that is classical by design of its
training configuration. Nothing in the project demonstrates quantum hardware execution or quantum
advantage.

## Answers

### 1. Do we have a quantum-trained model already?

Yes, but only as a test artifact. Of the **65** saved `hybrid_evaluator.joblib` bundles found across
the five worktrees, exactly **2** have `"quantum": true` in `params.json`:

| Bundle | Size | Shots | Qubits | Sidecar | Date (file time) |
|---|---|---|---|---|---|
| `artifacts/test_model_quantum/` | 0.14 MB | 64 | 5 | none | 2026-12-02 18:51 |
| `artifacts/training/test_model_quantum/` (main worktree only, not published) | 0.14 MB | 64 | 5 | none | 2026-12-02 18:30 |

The other 63 are classical: 38 training runs in this worktree (`artifacts/training/run-*`, each
`quantum: false`), the production artifact, test round-trip bundles, and the `arm_d` research
candidate. A bundle's `params.json` can list a `qsvm` fusion weight without containing a quantum
model; the weight is configuration, not a provider.

### 2. Where is it stored?

`artifacts/test_model_quantum/` (published in this release, flagged as a test artifact). The same
experiment also exists in the main worktree under `artifacts/training/test_model_quantum/`
(not published; identical parameters).

### 3. Qiskit, PennyLane or another backend?

Neither. The bundle was trained on the project's **built-in `LocalSimulatorBackend`**
(`src/q_guardian/evaluation/pipeline.py`, `HybridEvaluator.fit`), loaded back as
`local-simulator`, `execution_kind = simulated`. The same is true of every published QSVM
experiment (`scripts/ml/qsvm_evaluation.py`, `scripts/ml/qsvm_multiseed.py`:
`LocalSimulatorBackend`, 5 qubits, 128 shots, 200 training samples). Qiskit Aer and PennyLane
backends exist and can now be *selected per scan* (see `docs/architecture/UNIFIED_INFERENCE_CONTRACT.md` 4.1),
but no model was ever *trained* on them.

### 4. Does it contain a usable quantum provider?

**No.** Loading it with the current runtime gives:

```
providers:      rule-engine, isolation-forest, random-forest, xgboost      (no qsvm)
quantum_status: incompatible - "its feature map predates input_range and was trained with a
                different encoding; retrain the model to use quantum scoring"
```

The QSVM inside is real (24 training samples, 23 support vectors, 5 qubits, 64 shots, angle
encoding), but the runtime deliberately refuses it (guard `_quantum_checkpoint_problem`,
Phase 7 finding P7-D5) because the angle feature map gained an `input_range` field after the bundle
was written. Scoring it with today's default would use an encoding its support vectors were never
fitted on. A QML scan on this bundle is therefore `unavailable`, not silently degraded to classical.

### 5. Test, research or production candidate?

| Artifact | Classification | Evidence |
|---|---|---|
| `artifacts/test_model_quantum/` | **Test artifact**, incompatible with the runtime | 24 samples, 64 shots, no sidecar, `quantum_status = incompatible` |
| QSVM experiments (`reports/research_results/qsvm/`) | **Research results** (in-memory runs, not saved models) | 10 seeds, 200 training samples, simulator only; no checkpoint was written |
| `artifacts/training_xgboost_fix/model/` | **Production artifact (classical)** | `quantum: false`, 4 providers, sidecar sha256 `5c1cc2dfbc97...` |
| `artifacts/models/arm_d_v1`, `training_arm_d` | Research candidate (classical), **not published** | `quantum: false`; model card says "Proprietary - internal use only" and describes the model as "hybrid quantum-classical" although its `qsvm.enabled` is `false` |

No bundle in the project is a "production candidate" for quantum.

### 6. Why does the deployed production artifact say `quantum: false`?

Because it was trained that way, on purpose or by default, not because quantum was removed:

* `artifacts/training_xgboost_fix/training_config.json` line 39: `"quantum": false`;
  `training_log.txt` line 9: `model : quantum=False n_estimators=50`.
* The training pipeline default is `ModelConfig.quantum: bool = False`
  (`src/q_guardian/training/config.py:110`). Only an explicit opt-in (config, or the "Enable
  quantum provider" checkbox on the Training page, `training.js`) trains a QSVM. The `benchmark`
  CLI path is the opposite (`--no-quantum` opts out).
* All 38 training runs in this worktree were also trained with `quantum: false`.
* The benchmark in the production run's own report
  (`artifacts/training_xgboost_fix/benchmark/report.md`) found that removing `qsvm` did not lower
  fused ROC-AUC or F1, so the quantum provider was not selected for production.

Consequence in the running system: QML on the production artifact is `unavailable`
(`qml_not_available`, decision REVIEW); HYD runs the four classical providers and reports
`degraded` (`ml_quantum_not_available`, `executed = ml`).

### 7. Can an existing artifact be promoted safely, or is retraining necessary?

**Retraining is necessary.** The only quantum-trained bundle is a 24-sample test model that the
runtime rejects, and re-labelling it would be dishonest. Training a new bundle (it takes minutes for
~200 samples) is a separate, explicitly approved task; it was not done here. Do not edit
`params.json` or the sidecar of an existing bundle to "enable" quantum.

### 8. What is required before calling a quantum model production-ready?

1. **Train** a bundle on the real training split with `quantum: true` (`quantum_cap` around the 200
   samples the experiments used; the kernel is O(n^2) circuit runs), on a pinned environment
   (`requirements-quantum.txt`, Python 3.13), saved with an integrity sidecar. Keep the current
   classical production artifact as the rollback.
2. **Evaluate against the classical bundle**, same splits and threshold, including the external
   set. Existing evidence (10 seeds, simulator, 200 training samples,
   `reports/research_results/qsvm/multiseed/summary.json`) is mixed and must not be summarised as
   "quantum is better" or "worse":

   | Pool | Metric | QSVM | RBF-SVM | Random forest | XGBoost |
   |---|---|---|---|---|---|
   | Internal test | F1 | **0.646** | 0.542 | 0.455 | 0.496 |
   | Internal test | ROC-AUC | 0.730 | **0.785** | 0.703 | 0.712 |
   | JailbreakBench (external) | F1 | 0.187 | 0.036 | 0.423 | **0.438** |
   | JailbreakBench (external) | ROC-AUC | 0.507 | 0.561 | 0.513 | 0.515 |

   The QSVM has the best internal F1, but its external ROC-AUC is at chance (0.507), as is every
   model's, and XGBoost/RF are far better on external F1. The QSVM matches the exact (noise-free)
   kernel statistically, so the gap is not shot noise. The decision to promote must be made on
   fresh numbers with a stated criterion, not on these.
3. **Resolve the finite-shot kernel issue.** At 64-128 shots the Gram matrix is not positive
   semidefinite (min eigenvalue about -0.1 to -0.36); training clips eigenvalues
   (`kernel_conditioning` in the log). Quantify the effect on accuracy, or raise shots.
4. **Run the runtime acceptance suite on the new bundle:** QML and HYD scans on the local simulator,
   and on Aer/PennyLane if those are to be offered, with `quantum_status = active`, fused score
   reproducible, and no `incompatible` status (`tests/integration/test_unified_inference_modes.py`
   and `tests/integration/test_scan_backend_selection.py` show the checks).
5. **Decide the backend policy.** Models are built on the local simulator; Aer/PennyLane can be
   requested per scan and give slightly different (shot-noise) scores. State which backend the
   production claim refers to.
6. **Operational limits:** QSVM scoring runs in a worker thread with a timeout; confirm latency
   under load (first Aer scan took several seconds in testing).
7. **Resolve licensing/provenance** of any research candidate before it is shipped (see `arm_d_v1`).

## What is real and what is not (for the paper)

Real, tested: the quantum kernel/QSVM implementation (513 quantum tests in the QV-5 report), three
simulator backends (local, Qiskit Aer, PennyLane) selectable per scan, the SWAP-test kernel matching
the closed-form overlap within 0.004 at 20,000 shots, ML/QML/HYD inference with honest reporting of
what ran.

Not demonstrated: any quantum *hardware* execution (`QiskitRuntimeBackend` exists but was never run
here), any quantum *advantage* (published results show the QSVM ahead of RF/XGB on internal-test F1 but at chance level on
the external split, and behind the classical RBF-SVM on internal ROC-AUC), and any *production* quantum model.

## Evidence index

* `artifacts/test_model_quantum/params.json`, `artifacts/training_xgboost_fix/model/params.json`,
  `artifacts/training_xgboost_fix/training_config.json`, `.../training_log.txt`,
  `.../benchmark/report.md`
* `src/q_guardian/training/config.py:110`, `src/q_guardian/evaluation/pipeline.py`
  (`_quantum_checkpoint_problem`, `HybridEvaluator.fit`, `_setup_providers`)
* `reports/research_results/` (README, `qsvm/multiseed/summary.json`), `reports/quantum_verification/`
* Model catalogue method: `params.json` + size + sidecar for all 65 bundles; two bundles loaded
  read-only on Python 3.14.6.
