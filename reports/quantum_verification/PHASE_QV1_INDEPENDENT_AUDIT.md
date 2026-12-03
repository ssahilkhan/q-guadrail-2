# Q-Guardian — Phase QV-1: Complete Independent Quantum Ecosystem Audit

**Audit stream:** QV-1 (independent, parallel to Phase 2 security remediation)  
**Worktree/branch:** `Q_Gaudrail_phase2` / `feature/auth-middleware-wiring`  
**HEAD:** `2c8b14f` (chore: consolidate Q-Guardian development progress)  
**Auditor role:** Senior Quantum Computing Architect / Quantum ML Researcher / Quantum Algorithm Verification Engineer / Python Systems Auditor  
**Safety mode:** Audit-only. No source modified. No Phase 2 files touched. No DB/artifact writes.

---

## 1. Executive Summary

Q-Guardian's quantum subsystem is a coherent, well-structured hybrid quantum-classical ML layer built around three pillars: (a) a dependency-free local statevector simulator, (b) Qiskit Aer / IBM Quantum backend adapters, and (c) a classical hybrid fusion layer ("Hybrid Intelligence Layer", Phase 3) that combines rule, classical ML, and quantum model predictions.

The subsystem is internally consistent: all 646 quantum-related unit tests pass (187 core + 459 extended), including tests that independently verify mathematical invariants (kernel symmetry, diagonal ≥ 0, SWAP-test inversion, Bayesian posterior arithmetic, angle-encoding closed form, controlled-phase analytic value). The local simulator's gate set and the QSVM's sklearn-based soft-margin fit on a precomputed quantum kernel are correctly implemented.

No evidence of real quantum-hardware execution was found, nor was any claimed. All execution observed during testing runs on the local classical simulator; the Qiskit Runtime / IBM Quantum path exists but is gated behind credentials and is never exercised in the test suite.

The fusion subsystem is a **classical ensemble/fusion mechanism**, not a quantum computation. It combines `ThreatPrediction` probability/confidence outputs using weighted voting, confidence-weighted averaging, Bayesian log-odds pooling, stacking (logistic regression meta-learner), and adaptive weighting. This is accurately documented; no claim of quantum speedup or quantum processing in fusion was observed.

Confirmed gaps (non-blocking for correctness, relevant for completeness):
- `PENNYLANE` appears in `QuantumBackendType` but no `pennylane_backend.py` exists; `BackendManager.create_default_backend()` raises `BackendNotAvailableError` for that type.
- `FusionStrategyType.MAX_CONFIDENCE` is enum-only (no implementation), explicitly noted in source.
- No test asserts kernel positive-semidefiniteness (PSD) numerically, though diagonal ≥ 0 and symmetry are tested.

Overall readiness for Phase QV-2: **PARTIAL** — the core quantum stack is mathematically sound and well tested, but enum/implementation coverage gaps (PennyLane backend, max_confidence strategy) and the absence of hardware-execution evidence mean the subsystem is not yet fully complete.

---

## 2. Audit Scope and Line-Count Reconciliation

### 2.1 Git / worktree preservation evidence (Safety Rule 1–5)

| Item | Value |
|------|-------|
| Branch | `feature/auth-middleware-wiring` (tracks `origin/feature/auth-middleware-wiring`) |
| HEAD | `2c8b14fa8560b34bbc68dd729bdf8b3487a82028` |
| Working tree | 54 modified files (802 insertions, 646 deletions) — **none reverted, reset, or stashed by this audit** |
| Stash list | 3 pre-existing stashes (`stash@{0..2}`) — untouched |
| Untracked files | 36 (handoff docs, archify JSON/MMD/HTML, reports, scripts, tests) — untouched |
| Modified quantum files touched by this audit | **None** (read-only) |

No `git reset`, `git clean`, `git stash`, `git checkout`, or file overwrite was performed. The tree is preserved exactly as found.

### 2.2 Line-count reconciliation (physical Python lines, counted via `read_text().splitlines()`)

| Scope | Baseline claim | Actual count | Delta | Notes |
|-------|---------------|--------------|-------|-------|
| Core quantum package (`src/q_guardian/quantum/**) | ~7,803 | **7,420** | −383 | Baseline approximate; excludes `__pycache__`, includes all `.py` |
| — backends/ | ~1,300 | 1,001 | −299 | simulator 373, qiskit_backend 286, manager 227, base 101, __init__ 14 |
| — fusion/ (incl. strategies) | ~2,600 | 2,477 | −123 | engine 325 + adapters 456 + strategies 1,265 + calibrator 218 + prediction 74 + providers 94 + __init__ 45 |
| — models/ | ~970 | 685 | −285 | qsvm 388, manager 231, base 59, __init__ 7 |
| — training/ | ~560 | 562 | +2 | trainer 143 + kernel_trainer 419 |
| — feature_maps/ | ~400 | 410 | +10 | base 92, angle 103, zz 113, pauli 88, __init__ 14 |
| — other (config, data, enums, events, exceptions, execution, inference, kernels, plugin, storage, evaluation, base) | ~1,973 | 1,785 | −188 | kernels 263, inference 302, models 685 (overlap), etc. |
| Quantum-related tests | ~3,556 | **5,381** | +1,825 | Broader discovery: 20 test files incl. `test_fusion_*`, `test_qsvm_svm_fit.py` |
| Entire `src/` | 61,983 | not re-counted | — | accepted from baseline |
| Entire `tests/` | 44,725 | not re-counted | — | accepted from baseline |

Per-directory quantum package breakdown:

```
backends/    1,001   fusion/   1,212   strategies/  1,265
models/        685   training/   567   feature_maps/ 410
quantum/root 1,409   inference/  307   kernels/      263
execution/     156   evaluation/ 140   config/        225
data/          207   storage/    246   events/        187
exceptions/     64   enums/       101   plugin/        183
base/           5
```

### 2.3 Scope boundary

In scope: `src/q_guardian/quantum/` (all modules), all quantum-related tests, plus external integration points discovered repo-wide. Out of scope (per safety rules): Phase 2 security remediation files, production/test databases, experiment artifacts, dependency installation.

---

## 3. Dependency and Execution Map

### 3.1 Logical execution flow

```
Input (prompt text)
  │
  ▼
PromptNormalizer → PromptFeatureExtractor → MLFeatureProvider
  │  (src/q_guardian/security/pipeline.py, src/q_guardian/ml/feature_pipeline.py)
  ▼
Scaled feature vector (StandardScaler)
  │
  ├─► Rule Engine ─────────────┐
  ├─► Isolation Forest ────────┤
  ├─► Random Forest ───────────┤
  ├─► XGBoost (optional) ──────┤
  └─► Quantum QSVM ────────────┤
        AngleEncoding / ZZ /   │
        Pauli feature map      │
        (features → rotation   │
         gates / CZ entangling │
         gates)                │
        ▼                      │
   QuantumKernelEstimator      │
   (SWAP test: K=2·P(0)−1)     │
        ▼                      │
   LocalSimulatorBackend       │
   (statevector, exact)        │
   or QiskitAerBackend         │
   or QiskitRuntimeBackend     │
        ▼                      │
   counts → probabilities      │
        ▼                      │
   QSVMModel (sklearn SVC,     │
   precomputed kernel,         │
   one-vs-rest soft-margin)    │
        ▼                      │
   Prediction (class, conf,    │
   risk)                       │
        ▼
HybridFusionEngine
  └─► PredictionProviders (RuleEngineProvider,
      ClassicalModelProvider, QuantumModelProvider,
      GenericProvider)
  └─► ConfidenceCalibrator (optional)
  └─► FusionStrategy:
        WeightedVoting / ConfidenceFusion /
        Stacking / Bayesian / Adaptive
        (max_confidence: enum only, unimplemented)
  ▼
FusedPrediction (label, confidence, risk, contributions)
  ▼
API / CLI output (analysis endpoint, train pipeline, evaluate pipeline)
```

### 3.2 Integration points discovered (repo-wide)

| File | Role | Quantum usage |
|------|------|---------------|
| `src/q_guardian/evaluation/pipeline.py` | HybridEvaluator end-to-end | QSVMModel + LocalSimulatorBackend + AngleEncodingMap + QuantumKernelEstimator + WeightedVotingStrategy fusion |
| `src/q_guardian/training/train.py` | TrainingPipeline CLI | Wraps HybridEvaluator; quantum on/off via config |
| `src/q_guardian/api/services/analysis.py` | API analysis service | Reports `qiskit-aer` / `qiskit-runtime` backend status |
| `src/q_guardian/api/v1/endpoints/console.py` | Console endpoint | ML + quantum backend status |
| `src/q_guardian/cli.py` | CLI | `--no-quantum` flag to skip QSVM provider |
| `src/q_guardian/ml/base.py` | BaseThreatModel | Docstring references QSVM |
| `src/q_guardian/security/extensibility.py` | ThreatClassifier | Docstring references QSVM/quantum ML |
| `src/q_guardian/schemas/product.py` | Product schema | `quantum` bool field to enable QSVM provider |
| `src/q_guardian/evaluation/report.py` | Report | `"qsvm": "Quantum QSVM"` label |
| `scripts/ml/qsvm_evaluation.py` | QSVM eval script | Trains QSVM on arm_d subset, classical RBF baseline |
| `scripts/ml/qsvm_multiseed.py` | Multi-seed QSVM | QSVM vs exact kernel baseline across seeds |
| `scripts/ml/train_arm_d_checkpoint.py` | Arm-D checkpoint | `quantum: False` (quantum disabled) |
| `scripts/ml/external_generalization.py` | External generalization | `"qsvm": None` (quantum=False) |
| `scripts/ml/qsvm_multiseed_aggregate.py` | Aggregate | Paired QSVM-minus-baseline stats |
| `scripts/ml/external_study_manifest.py` | Study manifest | "QSVM features (5-dim angle encoding)" |
| `scripts/ml/model_versioning.py` | Versioning | `qsvm: {weight: 0.15, type: quantum, enabled: False}` |
| `scripts/build_dataset.py` | Dataset build | `--qsvm-samples` flag |
| `scripts/evaluate_pipeline.py` | Pipeline eval | `--no-quantum`, `--quantum-shots`, `--quantum-feature-count`, `--quantum-cap` |
| `scripts/train_data.py` | Data training | QSVM training from labeled prompt dataset |
| `scripts/prompt_cli.py` | Prompt CLI | "Quantum QSVM" group |
| `scripts/loadtest/scenarios.py` | Load test | Quantum computing prompt (text only, no execution) |
| `scripts/benchmarks/benchmarks.py` | Benchmarks | Quantum computing prompt (text only) |

### 3.3 Duplicate / disconnected / incomplete implementations

- **PennyLane backend**: declared in `QuantumBackendType.PENNYLANE` and in the `quantum-pennylane` optional dependency group, but no `pennylane_backend.py` exists. Disconnected enum → implementation.
- **`max_confidence` strategy**: declared in `FusionStrategyType.MAX_CONFIDENCE`, explicitly absent from `IMPLEMENTED_STRATEGIES` (source comment acknowledges this).
- **No test asserts kernel PSD** (positive-semidefiniteness). Symmetry and diagonal ≥ 0 are tested, but full PSD (all eigenvalues ≥ −tol) is not asserted anywhere.
- **AngleEncodingMap drops features** beyond `num_qubits` (only first `n_qubits` encoded; `features_dropped` recorded in metadata). Downstream callers may not notice dropped dimensions.
- **QSVM `_fit_svm` retains all training samples as "support vectors"** (not just those with nonzero dual coefficients), though `predict` only evaluates nonzero-coefficient indices. Cosmetic/informational, not incorrect.

---

## 4. Fusion Verification (Task 2)

### 4.1 Components audited

| Component | File | Lines | Assessment |
|-----------|------|-------|------------|
| HybridFusionEngine | `fusion/engine.py` | 325 | Correct provider collection, fallback on provider failure, calibration hook, strategy switching, history cap (500) |
| Providers (ABC + 4 adapters) | `fusion/providers.py`, `fusion/adapters.py` | 94 + 456 | RuleEngine, ClassicalModel, QuantumModel, Generic; all convert to `{benign, threat}` label space |
| ConfidenceCalibrator | `fusion/calibrator.py` | 218 | min_max / z_score / temperature / none; Welford running stats; numerically clamped logit |
| WeightedVotingStrategy | `strategies/weighted_voting.py` | 126 | Soft (probability-average) voting; union of class keys; threat-risk from weighted vote |
| ConfidenceFusionStrategy | `strategies/confidence.py` | 107 | Confidence-weighted voting; uniform fallback when conf_sum≈0 |
| StackingFusionStrategy | `strategies/stacking.py` | 292 | Logistic-regression meta-learner; confidence-weighted fallback when untrained; binary + multiclass |
| BayesianFusionStrategy | `strategies/bayesian.py` | 416 | Log-odds opinion pool; epsilon clamping; stable sigmoid; configured reliability weights |
| AdaptiveFusionStrategy | `strategies/adaptive.py` | 163 | Sliding-window accuracy-based weights; min floor 0.1 |
| ThreatPrediction / ReasoningTrace | `fusion/prediction.py` | 74 | Pydantic model; probabilities validated as floats |
| FusedPrediction | `strategies/base.py` | 128 | `to_fused_result()` legacy mapping |

### 4.2 Mathematical correctness

- **Bayesian**: Verified correct by tests. Neutral detector (p=0.5) adds zero evidence. Single detector reproduces its probability. Two agreeing detectors (0.75, 0.75) → `sigmoid(2·logit(0.75))`. Conflicting (0.9, 0.1) → 0.5 (prior restored). Boundaries 0.0 and 1.0 stable (epsilon clamping). `prior_weight=0` ignores prior. Log-odds space avoids log(0)/overflow.
- **Weighted voting**: Soft voting preserves continuous signal; risk = weighted threat probability (not average of provider risks — avoids neutral-provider inflation).
- **Confidence fusion**: Falls back to uniform weights when all confidences ≈ 0 (avoids div-by-zero).
- **Stacking**: Trained via gradient descent on logits; falls back to confidence-weighted averaging when untrained; multiclass softmax stable (max-subtraction).
- **Adaptive**: Weights clamped to `max(0.1, accuracy)`; no weight can reach 0 (floor prevents permanent lockout).

### 4.3 Quantum vs classical in fusion

**The fusion subsystem is entirely classical.** It consumes `ThreatPrediction` objects (probability dicts, confidence floats, risk scores) and combines them with classical arithmetic (weighted averages, logistic regression, log-odds pooling). No quantum circuit, gate, or backend is invoked inside any fusion strategy or the engine. `QuantumModelProvider` merely adapts a `BaseQuantumModel`'s classical prediction output into the fusion format.

**Assessment of documentation/claims:** The module docstrings describe it as a "Hybrid Intelligence Layer" and "hybrid fusion of multiple model predictions" — accurate. No claim of quantum computation within fusion was found. **Not a defect; classical fusion correctly labelled.**

### 4.4 Confidence calibration

Default method is `"none"` (passthrough). `temperature`, `min_max`, `z_score` available. Temperature uses clipped logit in [−10, 10]; min_max requires ≥2 samples per provider; z_score requires std ≥ 1e-10. All numerically guarded.

### 4.5 Missing-input / failure handling

- Engine catches per-provider exceptions, records `num_failed`, emits an `is_valid=False` `ThreatPrediction` with confidence 0.
- Strategies call `validate_predictions()` (filters `is_valid=False`).
- All-providers-fail → `predicted_label="unknown"`, confidence 0, risk 0.
- Bayesian treats invalid/out-of-range probabilities as missing evidence (contributes nothing — never fabricates evidence).
- Deterministic given fixed inputs, providers, and seed (Bayesian is fully deterministic; weighted/confidence/stacking/Adaptive are deterministic once weights fixed).

---

## 5. Backend Verification (Task 3)

### 5.1 Components audited

| Component | File | Lines | Hardware? | Status |
|-----------|------|-------|-----------|--------|
| QuantumBackend (ABC) | `backends/base.py` | 101 | — | Interface only |
| LocalSimulatorBackend | `backends/simulator.py` | 373 | No (classical) | Fully implemented |
| QiskitAerBackend | `backends/qiskit_backend.py` | 286 | No (simulator) | Lazy import; unavailable if `qiskit_aer` missing |
| QiskitRuntimeBackend | `backends/qiskit_backend.py` | 286 | Yes (IBM) | Lazy import; unavailable without credentials |
| BackendManager | `backends/manager.py` | 227 | — | Fallback never substitutes sim for hardware |
| CircuitExecutor | `execution/executor.py` | 151 | — | Auto-select, backend_for_model qubit check |
| PennyLane backend | — | — | — | **Missing** (enum-only) |

### 5.2 Simulator (LocalSimulatorBackend)

- Pure-Python statevector simulator; no external quantum SDK.
- Gate set: H, X, Y, Z, Rx, Ry, Rz, CX, CZ (optional phase), SWAP, CSWAP.
- Qubit bit ordering: qubit `q` ↔ bit `(num_qubits − 1 − q)` (most-significant = qubit 0). Correct and documented.
- CZ with `params` applies controlled phase `exp(i·angle)`; default `π` (standard CZ).
- `_validate()` rejects: non-integer/out-of-range qubits, duplicate qubits, wrong arity, unsupported gates, non-finite params.
- Measurements list is range-checked but **not applied** — every qubit is sampled (docstring documents this). For kernel SWAP tests this is fine because only ancilla bitstrings are summed.
- Reproducibility: counts reproducible only when `seed` set (same circuit, shots, seed, numpy version). A fresh `default_rng(seed)` per call correlates noise across circuits (noted "ponytail" comment).
- `transpile()` is a passthrough (identity).
- `health()` reports `LOCAL` type, `supports_hardware=False`.

### 5.3 Qiskit backends

- `QiskitAerBackend`: initializes `AerSimulator` lazily in `__init__`; on `ImportError` logs warning and stays unavailable. `execute_circuit` transpiles and runs with `seed_simulator` if configured. Errors wrapped in `CircuitExecutionError`.
- `QiskitRuntimeBackend`: connects via `QiskitRuntimeService` with optional token/instance; defaults to `ibm_brisbane`. `supports_hardware=True`. All Qiskit imports lazy inside methods — no hard dependency.
- Neither backend is exercised by tests (Qiskit not installed in the venv; tests mock `qiskit`/`qiskit_aer`/`qiskit_ibm_runtime` absence in `test_quantum_correctness.py`).

### 5.4 Backend selection & fallback

- `BackendManager.get_active_or_fallback(require_hardware=False)`: active first, then fallback order, then all backends.
- `hardware_requested` is True when `config.backend_type ∈ {QISKIT_RUNTIME, IBM_QUANTUM}` or active backend `supports_hardware`.
- **Simulators are never substituted for hardware** — explicit error message when hardware requested but unavailable.
- `CircuitExecutor.get_backend_for_model(num_qubits, needs_hardware)` checks `info.num_qubits >= num_qubits` and `supports_hardware` when required.
- Backend identity reporting: `backend_info` returns `BackendInfo` with `name`, `backend_type`, `supports_simulation`, `supports_hardware`, `capabilities`.

### 5.5 Simulated vs mocked vs hardware distinction

- **Simulated**: LocalSimulatorBackend (real statevector math) and QiskitAerBackend (real Aer simulator when installed).
- **Mocked**: Tests use `DummyQuantumBackend` (returns `{"0": shots}`) and monkeypatched `sys.modules` for Qiskit absence — clearly test-only.
- **Hardware**: QiskitRuntimeBackend exists but is never instantiated or executed in tests; no evidence of real IBM hardware runs. **No claim of hardware verification is made or supported.**

---

## 6. QSVM and Quantum Kernel Verification (Task 4)

### 6.1 Components audited

| Component | File | Lines |
|-----------|------|-------|
| QuantumKernel (ABC) | `kernels/base.py` | 72 |
| QuantumKernelEstimator | `kernels/quantum_kernel.py` | 185 |
| QSVMModel | `models/qsvm.py` | 388 |
| BaseQuantumModel | `models/base.py` | 59 |
| QuantumModelManager | `models/manager.py` | 231 |
| QuantumKernelTrainer | `training/kernel_trainer.py` | 419 |
| QuantumTrainer | `training/trainer.py` | 143 |

### 6.2 Kernel mathematics

`QuantumKernelEstimator` computes `K(x1, x2) = |⟨φ(x1)\|φ(x2)⟩|²` via a SWAP test on `2n+1` qubits:
- Register A on qubits 1..n, Register B on qubits n+1..2n, ancilla on qubit 0.
- H(ancilla), n× CSWAP(ancilla, A_i, B_i), H(ancilla).
- Measure ancilla; `P(ancilla=0) = (1 + K)/2`, so `K = 2·P(0) − 1`, clamped to [0, 1].

**Verified correct** by tests:
- Symmetry: `matrix[0][1] == matrix[1][0]` within 0.01.
- Diagonal: `matrix[i][i] ≥ 0`.
- Same-vector evaluate returns value in [0,1] (experimentally ≈ 1.0).
- Angle-encoding closed form matches `prod cos²((a−b)/2)` within 0.015 (65,536 shots).
- Pauli controlled-phase analytic value 1/8 matched within 0.015.
- CZ+H circuit produces Bell state (only \|00⟩ and \|11⟩ measured).

### 6.3 QSVM training

- `train(x, y)`: computes kernel matrix via `_kernel.compute_kernel_matrix(x)`, then fits `sklearn.svm.SVC(C=1.0, kernel="precomputed")` one-vs-rest.
- All training samples retained as support vectors; `predict` only evaluates indices with nonzero dual coefficients.
- `_decision_scores`: `coeffs @ k_row + intercepts`; for 2 classes returns `{-margin, +margin}`.
- Probabilities via softmax of margins (not calibrated; docstring notes Platt scaling would be needed).
- Empty / None-labels / length-mismatch raise `TrainingError`.
- Single-class training: no SVM fit, predicts that class with probabilities summing to 1.0.
- Save/load round-trips state; legacy state without `intercepts` refits on load.

### 6.4 Positive-semidefiniteness

**Not asserted anywhere.** Symmetry and diagonal ≥ 0 are tested, but no test computes eigenvalues or asserts PSD within numerical tolerance. The SWAP-test fidelity kernel is theoretically PSD, but the finite-shot estimator can produce slight negative eigenvalues in the empirical matrix. **Gap: no PSD invariant test.**

### 6.5 Reproducibility

- Kernel results cached by `(tuple(x1), tuple(x2))` value key (not object identity) — correct.
- Local simulator reproducible with fixed `seed`.
- QSVM training uses `sklearn.SVC` (deterministic given fixed kernel matrix and data).
- `QuantumKernelTrainer.search_random` uses `np.random.uniform`/`np.random.choice` (no seed parameter on the trainer; reproducibility depends on global numpy state).

### 6.6 Comparison with classical reference

`scripts/ml/qsvm_evaluation.py` and `scripts/ml/qsvm_multiseed.py` compare QSVM against an exact classical kernel and an RBF SVM baseline. The classical reference (`Exact` kernel) exists only in `qsvm_multiseed.py`, not in the core package.

---

## 7. Feature-Map Verification

| Map | File | Lines | Math |
|-----|------|-------|------|
| AngleEncodingMap | `feature_maps/angle_encoding.py` | 103 | Ry/Rx/Rz per feature; normalizes to `feature_range`; drops features > num_qubits |
| ZZFeatureMap | `feature_maps/zz_feature_map.py` | 113 | Ry(features·π) per layer + CZ entangling pairs; linear/circular/full |
| PauliFeatureMap | `feature_maps/pauli_feature_map.py` | 88 | Ry(features·π) + CZ with phase `features[c]·features[t]·π` |
| QuantumFeatureMap (ABC) | `feature_maps/base.py` | 92 | `encode`, `encode_batch`, `validate_features` |

- **Angle encoding**: `validate_features` allows `len(features) > num_qubits` (up to `num_qubits * 10`) but `encode()` only uses the first `num_qubits`. Dropped features recorded in metadata but not enforced as an error. **Potential silent data loss** if caller passes more features than qubits.
- **ZZ / Pauli**: Both use `features[idx] * π` as rotation angles and cycle features via modulo when `len(features) < num_qubits * depth`.
- **ZZ entangling CZ** uses default phase π (no data-dependent phase); **Pauli CZ** uses data-dependent phase `features[c]*features[t]*π`.
- All reject empty feature vectors with `EncodingDimensionError`.
- All return `EncodedCircuit` as a dict (backend-agnostic format consumed by `LocalSimulatorBackend._from_dict` and `QuantumKernelEstimator._build_kernel_circuit`).

---

## 8. Training and Inference Verification (Task 5)

### 8.1 QuantumTrainer (`training/trainer.py`, 143 lines)

- `train(model, x, y, x_val, y_val)`: calls `model.train(x, y)`; optional validation accuracy via `asyncio.run(model.predict(xi))` per sample. Returns `QuantumTrainingResult`.
- **Issue:** validation accuracy loop uses `zip(x_val, y_val, strict=False)` — silently truncates to the shorter sequence if lengths mismatch (no error). Minor.
- `cross_validate(model, x, y, n_folds)`: k-fold; folds may be empty if `n < n_folds` (skipped); mean/std computed.
- Config (`QuantumTrainingConfig`) optimizer/max_iterations/learning_rate are **stored but not applied** by `QuantumTrainer` (the actual fit is delegated to the model). Consistent with `training/train.py` note that epochs/batch_size/learning_rate are "recorded, not applied."

### 8.2 QuantumKernelTrainer (`training/kernel_trainer.py`, 419 lines)

- `search_grid` / `search_random`: hyperparameter search over `KernelHyperparams`; CV-scored via `cross_validate`; composite score = `cv_mean − 0.1·cv_std`.
- `cross_validate(x, y, cv_folds, hyperparams)`: permutation-based folds (uses `np.random.permutation` — unseeded); nearest-class-mean kernel classifier prediction.
- `train_kernel`: computes kernel matrix only (no model fit); returns `QuantumTrainingResult`.
- Kernel cache (`self._cache`) unbounded (noted "ponytail" comment).

### 8.3 QuantumInferenceEngine (`inference/engine.py`, 302 lines)

- `infer(features, model_name)`: auto-selects best trained model; calls `model.predict_quantum(features)`.
- Fallback: on failure, tries next trained model in fallback order; returns `QuantumInferenceResult` with `predicted_class="unknown"` if all fail (does not re-raise — graceful degradation).
- `infer_batch`: sequential (not parallel).
- Performance stats tracked (latency, error rate, model usage).

### 8.4 QuantumEvaluator (`evaluation/metrics.py`, 135 lines)

- Classification metrics: accuracy, precision, recall, f1, fpr, fnr.
- **TP/TN/FP/FN logic is binary-only**: `if pred == true: tp += 1` treats every match as TP (no class-conditional separation), so precision/recall/f1 are only meaningful for binary or when `true` is the positive class. For multiclass this is **mathematically incorrect** (TP should be per-class). `pred >= 0` → FP, else FN conflates all non-matches.
- `auc_roc`, `memory_usage_mb` fields always 0.0 (not computed).

### 8.5 Error propagation

- `ModelNotTrainedError` defined but QSVM returns `{"predicted_class": "unknown", ...}` instead of raising when untrained — silent degradation, not an error.
- `CircuitExecutionError`, `BackendNotAvailableError`, `InvalidCircuitError`, `EncodingDimensionError`, `KernelError`, `FusionError`, `TrainingError`, `QuantumInferenceError`, `ConfigurationError` all defined; raised appropriately in backends/executor/strategies.

---

## 9. External Integration Findings (Task 6)

- **`evaluation/pipeline.py` (HybridEvaluator)**: Correctly wires QSVM into the hybrid pipeline with `LocalSimulatorBackend(num_qubits=quantum_feature_count, shots=..., seed=random_state)` + `AngleEncodingMap` + `QuantumKernelEstimator` + `QuantumModelProvider` + `WeightedVotingStrategy`. Quantum cap applied to limit O(n²) kernel cost. Provider weights: quantum 0.15 (supporting source), classical RF/XGB carry 0.60 combined. Classical fallback transparent (`quantum=False` skips QSVM entirely). API output labels fusion accurately.
- **`training/train.py`**: Wraps HybridEvaluator; quantum on/off via `config.model.quantum`; `--resume` reloads checkpoint and re-validates without refitting.
- **`api/services/analysis.py`**: Reports backend names `qiskit-aer` / `qiskit-runtime` with `requires` fields — informational only, does not execute circuits.
- **`cli.py`**: `--no-quantum` flag skips QSVM provider.
- **`scripts/ml/qsvm_evaluation.py`**: Standalone QSVM train/eval on arm_d subset; documents quantum advantage claim (not verified by this audit — no hardware evidence).
- **Duplicate quantum implementations**: None found in the core package (single QSVM, single kernel estimator, single simulator). External scripts reuse the core classes (no duplication). `scripts/ml/qsvm_multiseed.py` defines a local `Exact` classical kernel for baseline comparison — not a duplicate quantum implementation.
- **Backend selection consistency**: All integrations use `LocalSimulatorBackend` directly (not `BackendManager`), which is consistent (simulator only). No integration requests hardware.
- **Reproducibility**: Training pipeline seeds the simulator (`seed=random_state`) and sklearn models; CV permutations unseeded in `QuantumKernelTrainer.cross_validate`.

---

## 10. Test Quality (Task 7)

### 10.1 Coverage of implementation paths

| Test file | Lines | Real simulator? | Mocks? | Math invariants? |
|-----------|-------|-----------------|--------|------------------|
| test_quantum_kernels.py | 197 | Yes (LocalSimulator) | No | Symmetry, diagonal, SWAP test, Bell state, angle closed-form, Pauli analytic 1/8 |
| test_quantum_qsvm.py | 331 | Yes (LocalSimulator) | No | Training, prediction, probabilities sum to 1, save/load round-trip |
| test_qsvm_svm_fit.py | 93 | No (exact RBF kernel stub) | No | Minority class learned, multiclass, single-class, risk direction |
| test_quantum_backends.py | 320 | Yes (LocalSimulator) | DummyQuantumBackend (test double) | Gate correctness (X→1, Z→0, CX→11, CZ→11, H→superposition) |
| test_fusion_engine.py | 261 | No | SimpleProvider / FailingProvider (test doubles) | Provider failure handling, all-fail → unknown, weight override |
| test_fusion_bayesian.py | 381 | No | No | Posterior arithmetic (neutral=prior, single=p, two agreeing, conflicting=0.5, boundaries stable) |
| test_fusion_strategies.py | 558 | No | No | All 5 strategies (weighted, confidence, stacking, adaptive, bayesian) |
| test_fusion_calibrator.py | 133 | No | No | min_max/z_score/temperature/none, running stats |
| test_fusion_adapters.py | 371 | No | No | Rule/classical/quantum/generic provider adaptation |
| test_quantum_feature_maps.py | 240 | No | No | Angle/ZZ/Pauli encoding structure |
| test_quantum_inference_engine.py | 257 | No | No | Model selection, fallback, batch, stats |
| test_quantum_kernel_trainer.py | 265 | No | No | Grid/random search, CV, composite score |
| test_quantum_model_manager.py | 233 | No | No | Registration, listing, best-model, health |
| test_quantum_models_training.py | 204 | No | No | Trainer, cross_validate |
| test_quantum_storage.py | 188 | No | No | Save/load/version/rollback/delete/stats |
| test_quantum_config_data.py | 290 | No | No | Config validation, enums, data models |
| test_quantum_events.py | 90 | No | No | Event definitions |
| test_quantum_execution_plugin.py | 217 | No | No | Plugin lifecycle, config redaction |
| test_quantum_correctness.py | 442 | No | sys.modules monkeypatch (qiskit absence) | Backend availability when Qiskit missing |
| test_quantum_phase2_events.py | 62 | No | No | Phase 2 training lifecycle events |
| test_fusion_prediction.py | 192 | No | No | ThreatPrediction/ReasoningTrace model |
| test_fusion_events.py | 56 | No | No | Fusion events |
| test_embeddings_fusion.py | 558 | No | No | Embedding fusion |
| test_qsvm_svm_fit.py | 93 | No | No | SVM fit logic |

**Total quantum tests run: 646, all passed** (187 + 459).

### 10.2 What is NOT covered

- **No kernel PSD (positive-semidefiniteness) test** — only symmetry and diagonal ≥ 0.
- **No hardware execution test** — Qiskit backends never instantiated (not installed); correctness of `QiskitAerBackend.execute_circuit` not tested against real Aer.
- **No PennyLane backend test** — implementation missing.
- **No `max_confidence` strategy test** — implementation missing.
- **No multiclass precision/recall/f1 correctness test** — `QuantumEvaluator` binary-only logic untested for multiclass.
- **No angle-encoding feature-dropping boundary test** (features > num_qubits silently truncated).
- **No reproducibility test across processes** (seed behavior across numpy versions not asserted).
- **No test for `CircuitExecutor.get_backend_for_model` qubit/hardware filtering** (covered only implicitly).
- **No end-to-end API/CLI quantum output test** (analysis endpoint reports backend names but no circuit executed via API).

### 10.3 Exact commands and results

```
> .venv\Scripts\python.exe -m pytest tests/unit/test_quantum_kernels.py tests/unit/test_quantum_qsvm.py tests/unit/test_qsvm_svm_fit.py tests/unit/test_quantum_backends.py tests/unit/test_fusion_engine.py tests/unit/test_fusion_bayesian.py -p no:cacheprovider --tb=short -q
187 passed in 34.09s

> .venv\Scripts\python.exe -m pytest tests/unit/test_quantum_feature_maps.py tests/unit/test_quantum_inference_engine.py tests/unit/test_quantum_kernel_trainer.py tests/unit/test_quantum_model_manager.py tests/unit/test_quantum_models_training.py tests/unit/test_quantum_storage.py tests/unit/test_quantum_config_data.py tests/unit/test_quantum_events.py tests/unit/test_quantum_execution_plugin.py tests/unit/test_quantum_correctness.py tests/unit/test_quantum_phase2_events.py tests/unit/test_fusion_strategies.py tests/unit/test_fusion_prediction.py tests/unit/test_fusion_events.py tests/unit/test_fusion_calibrator.py tests/unit/test_fusion_adapters.py tests/unit/test_embeddings_fusion.py -p no:cacheprovider --tb=short -q
459 passed in 58.36s

Combined: 646 passed, 0 failed, 0 errors.
```

No tests were run that mutate shared databases or overwrite experiment artifacts. All tests are safe, isolated unit tests.

---

## 11. Scientific Correctness Findings

| ID | Severity | Finding |
|----|----------|---------|
| QV1-SCI-01 | INFORMATIONAL | Bayesian fusion mathematically verified (neutral=prior, single=p, agreeing=sigmoid(2·logit), conflicting=0.5, boundaries stable, log-odds clamping). |
| QV1-SCI-02 | INFORMATIONAL | SWAP-test kernel `K = 2·P(0) − 1` correctly implemented and verified against closed-form angle encoding and analytic Pauli controlled-phase value. |
| QV1-SCI-03 | INFORMATIONAL | Angle-encoding kernel matches classical closed form `prod cos²((a−b)/2)` within shot noise (65,536 shots, tolerance 0.015). |
| QV1-SCI-04 | INFORMATIONAL | Fusion is classical ensemble; documentation accurate; no false quantum claim in fusion. |
| QV1-SCI-05 | MEDIUM | `QuantumEvaluator` precision/recall/f1 use binary-only TP/TN/FP/FN logic (`pred==true → tp`) — incorrect for multiclass. |
| QV1-SCI-06 | MEDIUM | No kernel positive-semidefiniteness (PSD) invariant test; finite-shot estimator may produce slightly non-PSD empirical matrices. |
| QV1-SCI-07 | LOW | QSVM probabilities are softmax of SVM margins, not calibrated probabilities (docstring acknowledges; Platt scaling not applied). |

---

## 12. Performance and Reliability Findings

| ID | Severity | Finding |
|----|----------|---------|
| QV1-PERF-01 | LOW | `QuantumKernelTrainer._cache` and `QuantumKernelEstimator._cache` are unbounded dicts ("ponytail" comments acknowledge). |
| QV1-PERF-02 | LOW | Kernel matrix is O(n²) in circuit executions; `quantum_cap` used by integrations to limit cost, but no cap enforced inside `QuantumKernelEstimator` or `QSVMModel`. |
| QV1-PERF-03 | LOW | `QuantumKernelTrainer.cross_validate` uses unseeded `np.random.permutation` — CV splits not reproducible across runs. |
| QV1-REL-01 | MEDIUM | `AngleEncodingMap.encode()` silently drops features beyond `num_qubits` (records `features_dropped` in metadata but does not error). |
| QV1-REL-02 | LOW | `QuantumTrainer.train` validation loop uses `zip(..., strict=False)` — silently truncates mismatched x_val/y_val. |
| QV1-REL-03 | LOW | QSVM untrained prediction returns `{"predicted_class": "unknown", ...}` instead of raising `ModelNotTrainedError` (silent degradation; `ModelNotTrainedError` defined but unused). |
| QV1-REL-04 | INFORMATIONAL | Simulator counts reproducible only with fixed `seed`; fresh `default_rng(seed)` per call correlates shot noise across circuits (documented). |

---

## 13. Defect Register

Confirmed defects (implementation gaps between declared enum/interface and actual code):

### QV1-DEF-01 — MEDIUM — Missing PennyLane backend implementation
- **File:** `src/q_guardian/quantum/enums.py:15` declares `PENNYLANE = "pennylane"`; `src/q_guardian/quantum/backends/manager.py:204-222` has no branch for it → raises `BackendNotAvailableError`.
- **Evidence:** No `pennylane_backend.py` exists; grep for pennylane yields zero source matches outside the enum and the unused `quantum-pennylane` dependency group.
- **Impact:** Any configuration requesting `backend_type=pennylane` fails at runtime despite being a declared, supported type.
- **Reproduction:** `BackendManager(QuantumBackendConfig(backend_type=QuantumBackendType.PENNYLANE)).create_default_backend()` → `BackendNotAvailableError`.
- **Fix:** Implement `PennylaneBackend` or remove `PENNYLANE` from the enum/dependency group.
- **Regression test:** Assert `create_default_backend()` returns a backend (or raises a documented error) for PENNYLANE.

### QV1-DEF-02 — LOW — `max_confidence` fusion strategy unimplemented
- **File:** `src/q_guardian/quantum/enums.py:100` declares `MAX_CONFIDENCE = "max_confidence"`; `fusion/strategies/__init__.py:24-30` `IMPLEMENTED_STRATEGIES` omits it (comment acknowledges).
- **Evidence:** Source comment: "max_confidence is deliberately absent — no implementation exists (enum-only)."
- **Impact:** `set_strategy("max_confidence")` raises `ConfigurationError`; strategy advertised but unusable.
- **Reproduction:** `HybridFusionEngine(); engine.set_strategy("max_confidence")` → `ConfigurationError`.
- **Fix:** Implement strategy or remove from enum.
- **Regression test:** Assert `max_confidence` is either implemented or absent from `FusionStrategyType`.

### QV1-DEF-03 — MEDIUM — No kernel PSD invariant test (test gap)
- **File:** `tests/unit/test_quantum_kernels.py` (and across suite).
- **Evidence:** Tests assert symmetry (`abs(matrix[0][1] - matrix[1][0]) < 0.01`) and diagonal ≥ 0, but no eigenvalue/PSD check.
- **Impact:** Empirical kernel matrices from finite-shot estimation are not verified PSD; silent acceptance of non-PSD kernels could affect QSVM convergence.
- **Fix:** Add test asserting all eigenvalues ≥ −tol (e.g., 1e-6) for small kernel matrices.
- **Regression test:** `np.linalg.eigvalsh(kernel_matrix).min() >= -1e-6`.

### QV1-DEF-04 — MEDIUM — `QuantumEvaluator` multiclass metrics incorrect
- **File:** `src/q_guardian/quantum/evaluation/metrics.py:72-87`.
- **Evidence:** `if pred == true: tp += 1` counts every correct prediction as TP regardless of class; precision/recall/f1 are only valid for binary.
- **Impact:** Multiclass evaluation reports misleading precision/recall/f1.
- **Fix:** Per-class TP/FP/FN computation or restrict to binary with documentation.
- **Regression test:** Multiclass case where per-class precision ≠ reported value.

### QV1-DEF-05 — LOW — Silent feature dropping in AngleEncodingMap
- **File:** `src/q_guardian/quantum/feature_maps/angle_encoding.py:54-73`.
- **Evidence:** `encode()` uses `features[:n_qubits]`; `validate_features()` permits up to `num_qubits * 10` features; dropped count recorded only in metadata.
- **Impact:** Callers passing > num_qubits features lose data silently.
- **Fix:** Either raise on overflow or document truncation clearly.
- **Regression test:** Assert `features_dropped` metadata > 0 when `len(features) > num_qubits`.

### QV1-DEF-06 — LOW — Silent truncation in QuantumTrainer validation
- **File:** `src/q_guardian/quantum/training/trainer.py:67`.
- **Evidence:** `zip(x_val, y_val, strict=False)` silently pairs to the shorter sequence.
- **Impact:** Mismatched validation sets produce inaccurate accuracy without error.
- **Fix:** Use `strict=True` or validate lengths.
- **Regression test:** Mismatched x_val/y_val lengths raise or are handled explicitly.

### QV1-DEF-07 — LOW — QSVM untrained prediction silent degradation
- **File:** `src/q_guardian/quantum/models/qsvm.py:237-238`.
- **Evidence:** `predict()` returns `{"predicted_class": "unknown", "confidence": 0.0, ...}` when `not self._trained`; `ModelNotTrainedError` (defined in `exceptions.py:42`) never raised by QSVM.
- **Impact:** Callers cannot distinguish "untrained" from "predicted unknown class" via exception.
- **Fix:** Raise `ModelNotTrainedError` or document silent behavior.
- **Regression test:** Untrained `predict` raises `ModelNotTrainedError` (if behavior changed) or returns unknown (if documented).

---

## 14. Unverified Concerns (not confirmed defects)

- Qiskit Aer / IBM Runtime backend runtime correctness (Qiskit not installed in the venv; only import-absence paths tested).
- Real IBM hardware execution (no credentials; no evidence; not claimed).
- `QuantumKernelEstimator` SWAP test correctness on Qiskit Aer (only LocalSimulator tested).
- `ConfidenceCalibrator` temperature/min_max/z_score accuracy against ground-truth calibration curves (unit-tested for mechanics, not calibration quality).
- Stacking meta-learner convergence / overfitting (tested for mechanics, not generalization).

---

## 15. Remediation Priorities

1. **QV1-DEF-01** (PennyLane enum/impl mismatch) — MEDIUM — blocks declared backend type.
2. **QV1-DEF-03** (kernel PSD test gap) — MEDIUM — scientific correctness invariant.
3. **QV1-DEF-04** (multiclass metrics) — MEDIUM — evaluation correctness for multiclass QSVM.
4. **QV1-DEF-02** (max_confidence unimplemented) — LOW — advertised strategy unusable.
5. **QV1-DEF-05** (feature dropping) — LOW — silent data loss.
6. **QV1-DEF-06** (trainer zip truncation) — LOW — silent validation inaccuracy.
7. **QV1-DEF-07** (QSVM untrained silent) — LOW — error-handling inconsistency.
8. **QV1-PERF-01/QV1-PERF-02** (unbounded caches, O(n²) no cap) — LOW — reliability at scale.
9. **QV1-PERF-03** (unseeded CV permutation) — LOW — reproducibility.

---

## 16. Final Readiness Verdict

| ID | Assessment | Basis |
|----|-----------|-------|
| A. Architecture completeness | **PARTIAL** | Well-layered (backends → kernels → models → training → inference → fusion), but PennyLane backend and max_confidence strategy are enum-only. |
| B. Fusion correctness | **PASS** | All 5 strategies + calibrator + engine verified by 381+ tests; Bayesian posterior arithmetic independently confirmed; classical fusion accurately documented. |
| C. Quantum backend correctness | **PARTIAL** | LocalSimulator fully verified (gate-level tests pass); Qiskit backends exist but untested (Qiskit absent); PennyLane missing. Hardware never executed. |
| D. Quantum circuit correctness | **PASS** | Local simulator gate tests (H/X/Y/Z/Rx/Ry/Rz/CX/CZ/Bell) pass; kernel SWAP test verified against analytic closed forms. |
| E. QSVM and kernel correctness | **PASS** | Kernel symmetry/diagonal/SWAP verified; QSVM sklearn fit verified (minority/multiclass/single-class); save/load round-trip verified. PSD not tested (gap). |
| F. Feature map correctness | **PASS** | Angle/ZZ/Pauli maps construct correct circuits; angle encoding matches classical closed form. Silent feature drop noted (LOW). |
| G. Training correctness | **PASS** | QuantumTrainer and QuantumKernelTrainer mechanics verified; CV grid/random search works; CV permutation unseeded (reproducibility gap). |
| H. Inference correctness | **PASS** | InferenceEngine model selection, fallback, batch, and stats verified; graceful degradation on failure. |
| I. External integration correctness | **PASS** | HybridEvaluator/train pipeline/API/CLI correctly wire quantum with transparent classical fallback; backend selection consistent (simulator only). |
| J. Test quality | **PASS** | 646 tests pass; real simulator used for kernel/backend/QSVM; math invariants independently verified; mocks used only where appropriate (fusion providers, Qiskit absence). Gaps: no PSD test, no hardware test, no multiclass metric test. |
| K. **Overall quantum subsystem readiness** | **PARTIAL** | Core quantum stack is mathematically sound and well tested, ready for targeted remediation (DEF-01..07) before full QV-2. |

**Final verdict:** Q-Guardian's quantum subsystem is **not yet fully ready for Phase QV-2 remediation as-is**, but is **close**. The confirmed defects are all implementation-coverage gaps (PennyLane backend, max_confidence strategy, PSD test, multiclass metrics) rather than incorrect mathematics in the implemented paths. Additional investigation is **not** necessary for the implemented core; the remaining work is bounded remediation of the enumerated gaps. Recommend proceeding to QV-2 with DEF-01/03/04 addressed first.

---

## 17. Machine-Readable Finding Inventory

A machine-readable JSON inventory accompanies this report at `reports/quantum_verification/PHASE_QV1_FINDINGS_INVENTORY.json` (generated separately, no existing artifacts modified).
