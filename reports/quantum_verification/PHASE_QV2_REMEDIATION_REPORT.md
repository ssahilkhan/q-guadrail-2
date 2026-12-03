# Q-Guardian — Phase QV-2: Quantum Subsystem Targeted Remediation Report

**Baseline:** QV-1 Independent Audit (`reports/quantum_verification/PHASE_QV1_INDEPENDENT_AUDIT.md`)
**Findings inventory:** `reports/quantum_verification/PHASE_QV1_FINDINGS_INVENTORY.json`
**Worktree/branch:** `Q_Gaudrail_phase2` / `feature/auth-middleware-wiring`
**HEAD:** `2c8b14f` (unchanged by this remediation)
**Safety mode:** Remediation of quantum subsystem only; Phase 2 security work untouched; no source databases/artifacts overwritten; no dependencies installed.

---

## 1. Initial Repository State

| Item | Value |
|------|-------|
| Branch | `feature/auth-middleware-wiring` (tracks `origin/feature/auth-middleware-wiring`) |
| HEAD | `2c8b14fa8560b34bbc68dd729bdf8b3487a82028` |
| Pre-existing working-tree changes | 54 modified files (Phase 2 security remediation + unrelated work) — **preserved, not reverted** |
| Pre-existing stashes | 3 (`stash@{0..2}`) — untouched |
| QV-1 quantum test baseline | 646 tests passing |
| QV-1 overall verdict | PARTIAL |
| QV-1 confirmed defects | 7 (QV1-DEF-01 .. QV1-DEF-07) |

### Pre-existing modifications (NOT made by this remediation — preserved as-is)

The following files were already modified in the working tree before QV-2 began (Phase 2 security work and unrelated changes). They were **not** touched by this remediation:

- `src/q_guardian/quantum/backends/simulator.py` (pre-existing)
- `src/q_guardian/quantum/kernels/quantum_kernel.py` (pre-existing)
- `src/q_guardian/quantum/models/qsvm.py` (pre-existing — QV-2 changes layered on top)
- `src/q_guardian/security/**`, `src/q_guardian/policy/**`, `src/q_guardian/api/**`, `src/q_guardian/risk/**`, `src/q_guardian/database/**`, `src/q_guardian/middleware/**`, `src/q_guardian/observability/**`, `src/q_guardian/response/**`, `tests/security/**`, `tests/integration/test_api_*.py`, etc.

### New/modified by QV-2 (quantum workstream only)

**New source files:**
- `src/q_guardian/quantum/backends/pennylane_backend.py`
- `src/q_guardian/quantum/fusion/strategies/max_confidence.py`

**Modified source files:**
- `src/q_guardian/quantum/backends/__init__.py`
- `src/q_guardian/quantum/backends/manager.py`
- `src/q_guardian/quantum/evaluation/metrics.py`
- `src/q_guardian/quantum/feature_maps/angle_encoding.py`
- `src/q_guardian/quantum/fusion/strategies/__init__.py`
- `src/q_guardian/quantum/models/qsvm.py`
- `src/q_guardian/quantum/training/trainer.py`

**New test files:**
- `tests/unit/test_quantum_pennylane_backend.py`
- `tests/unit/test_fusion_max_confidence.py`
- `tests/unit/test_quantum_evaluator.py`

**Modified test files:**
- `tests/unit/test_quantum_correctness.py` (removed PENNYLANE from "no adapter" parametrize)
- `tests/unit/test_quantum_feature_maps.py` (silent-drop test → raises)
- `tests/unit/test_quantum_kernels.py` (added PSD verification suite)
- `tests/unit/test_quantum_models_training.py` (added zip-mismatch regression tests)
- `tests/unit/test_quantum_qsvm.py` (untrained-predict tests → expect `ModelNotTrainedError`)
- `tests/unit/test_qsvm_svm_fit.py` (untrained tests → expect `ModelNotTrainedError`; added `pytest` import)

---

## 2-3. Findings, Evidence, and Root Causes

### QV1-DEF-01 — PennyLane Backend (MEDIUM)

**Original evidence:** `QuantumBackendType.PENNYLANE` declared in `src/q_guardian/quantum/enums.py:15` and the `quantum-pennylane` optional dependency group declared in `pyproject.toml:60-63`, but no `pennylane_backend.py` existed. `BackendManager.create_default_backend()` raised `BackendNotAvailableError` for `PENNYLANE`. Grep for `pennylane` returned zero source matches outside the enum and unused dependency group.

**Root cause:** Declared backend type with no implementing adapter — an enum/implementation gap.

**Resolution:** Implemented a genuine `PennyLaneBackend` (see section 4).

---

### QV1-DEF-02 — max_confidence Strategy Unimplemented (LOW)

**Original evidence:** `FusionStrategyType.MAX_CONFIDENCE = "max_confidence"` declared in `enums.py:100`, but `fusion/strategies/__init__.py` `IMPLEMENTED_STRATEGIES` omitted it with the comment "`max_confidence` is deliberately absent — no implementation exists (enum-only)." `HybridFusionEngine.set_strategy("max_confidence")` raised `ConfigurationError`.

**Root cause:** Enum entry with no strategy implementation.

**Resolution:** Implemented `MaxConfidenceFusionStrategy` and registered it (see section 4).

---

### QV1-DEF-03 — No Kernel PSD Invariant Test (MEDIUM)

**Original evidence:** `tests/unit/test_quantum_kernels.py` asserted kernel symmetry (`abs(matrix[0][1] - matrix[1][0]) < 0.01`) and diagonal >= 0, but no test computed eigenvalues or asserted positive-semidefiniteness within numerical tolerance.

**Root cause:** Missing test coverage for a core mathematical invariant of quantum kernel matrices.

**Resolution:** Test-only addition — a `TestKernelPSDVerification` suite (no kernel source modified).

---

### QV1-DEF-04 — QuantumEvaluator Multiclass Metrics Incorrect (MEDIUM)

**Original evidence:** `src/q_guardian/quantum/evaluation/metrics.py:72-87` computed `tp` as "every correct prediction" (`if pred == true: tp += 1`), `tn` was never incremented, so `precision == accuracy`, `fpr` was `fp/(fp+0)` (=1 when any error), and `fnr` was meaningless. Only valid for binary; mathematically incorrect for multiclass.

**Root cause:** Binary-only confusion-matrix logic applied to a single set of metric fields without per-class decomposition or multiclass averaging.

**Resolution:** Per-class TP/FP/FN/TN with macro-averaged precision/recall/f1/fpr/fnr (see section 4).

---

### QV1-DEF-05 — AngleEncoding Silent Feature Dropping (LOW)

**Original evidence:** `src/q_guardian/quantum/feature_maps/angle_encoding.py:54-73` — `encode()` used `features[:n_qubits]` where `n_qubits = min(len(normalized), num_qubits)`, silently dropping features beyond `num_qubits`; `validate_features()` allowed up to `num_qubits * 10` features. Dropped count recorded only in metadata.

**Root cause:** `encode` truncated to `num_qubits` without error, while `validate_features` advertised a much larger capacity — silent data loss.

**Resolution:** `encode` now raises `EncodingDimensionError` when `len(features) > num_qubits`; `validate_features` tightened to `0 < len(features) <= num_qubits`.

---

### QV1-DEF-06 — Trainer Silent Zip Truncation (LOW)

**Original evidence:** `src/q_guardian/quantum/training/trainer.py:67` — `for xi, yi in zip(x_val, y_val, strict=False):` silently paired to the shorter sequence when validation feature/label lengths mismatched, producing inaccurate accuracy without error.

**Root cause:** `strict=False` zip on validation data with no length validation.

**Resolution:** Explicit length check raising `ValueError` with an informative message before zipping.

---

### QV1-DEF-07 — QSVM Untrained Prediction Silent Degradation (LOW)

**Original evidence:** `src/q_guardian/quantum/models/qsvm.py:237-238` — `predict()` returned `{"predicted_class": "unknown", "confidence": 0.0, ...}` when `not self._trained`; `ModelNotTrainedError` (defined in `exceptions.py:42`, docstring "Raised when prediction is attempted on untrained model") was never raised by QSVM.

**Root cause:** Untrained state not validated; silent "unknown" return instead of the documented exception.

**Resolution:** `predict()` raises `ModelNotTrainedError` when not trained.

---

## 4. Files Modified and Implementation Details

### 4.1 QV1-DEF-01 — PennyLane backend

**New file:** `src/q_guardian/quantum/backends/pennylane_backend.py`

Implemented `PennyLaneBackend(QuantumBackend)` following the existing `QiskitAerBackend` / `LocalSimulatorBackend` patterns:
- All `pennylane` imports are **lazy** (inside `_try_init` and `execute_circuit`) — no hard dependency; other packages never import PennyLane directly.
- `_try_init()` constructs `qml.device("default.qubit", wires=num_qubits, seed=seed)`. On `ImportError`, sets `_available = False` and records the error; nothing is silently substituted.
- `execute_circuit()` validates the circuit dict (`_validate_dict` — gate arity, qubit range, finite params, matching the local simulator's validation), builds a PennyLane `QNode` applying the gates (`H, X, Y, Z, Rx, Ry, Rz, CX, CZ, SWAP, CSWAP`), returns `qml.probs()`, then derives shot-based `counts` and `probabilities` in the standard `CircuitResult` format.
- `transpile()` is a documented passthrough (PennyLane executes directly).
- `backend_info` reports `backend_type = PENNYLANE`, `supports_simulation = True`, `supports_hardware = False`.
- `import_error()` exposes the import failure reason (or `None`).

**Modified:** `src/q_guardian/quantum/backends/__init__.py` (export `PennyLaneBackend`); `src/q_guardian/quantum/backends/manager.py` (added `PENNYLANE` branch to `create_default_backend`).

**Dependency-unavailable behavior:** When `pennylane` is not installed, `is_available()` is `False`, `backend_info.status` is `UNAVAILABLE`, and `execute_circuit`/`transpile` raise `BackendNotAvailableError` (message includes the import error). Verified by test (PennyLane is not installed in this environment; the execution path is verified via a mocked `pennylane` module).

---

### 4.2 QV1-DEF-02 — max_confidence fusion strategy

**New file:** `src/q_guardian/quantum/fusion/strategies/max_confidence.py`

Implemented `MaxConfidenceFusionStrategy(FusionStrategy)`:
- **Deterministic selection:** selects the valid prediction with the highest `confidence`.
- **Tie-breaking:** sorts by `(-confidence, provider_id)` — the lexicographically smallest `provider_id` wins, making the result independent of provider registration order.
- **Missing/invalid confidence:** predictions with `is_valid == False`, non-finite confidence, or confidence outside `[0,1]` are excluded via `_usable_predictions()` (defensive; pydantic already bounds `confidence` at construction).
- **Probability validation:** `_validate_probabilities()` rejects non-finite or out-of-range probability values.
- **Empty/all-excluded:** returns `predicted_label="unknown"`, confidence 0, risk 0, `num_providers=0`.
- `weights` and `**kwargs` accepted for interface compatibility (ignored — confidence is intrinsic).

**Modified:** `src/q_guardian/quantum/fusion/strategies/__init__.py` (export, add to `IMPLEMENTED_STRATEGIES`, removed "enum-only" comment; `INTERFACE_ONLY_STRATEGIES` remains empty).

---

### 4.3 QV1-DEF-03 — Kernel PSD verification tests

**Modified:** `tests/unit/test_quantum_kernels.py` (test-only; no kernel source changed).

Added `TestKernelPSDVerification` covering:
- Symmetry, diagonal in `[0,1]`, diagonal ≈ 1 for identical vectors (within shot noise).
- PSD: `numpy.linalg.eigvalsh` minimum eigenvalue >= shot-noise tolerance for Angle, ZZ, and Pauli feature maps (shots=8192, tol=0.12).
- Single-sample and duplicate-sample edge cases.
- Tolerance-scales-with-shots test (few shots → wide tolerance; many shots → tight tolerance) explicitly distinguishing shot noise from genuine non-PSD failure.

No mathematically correct kernel behavior was modified.

---

### 4.4 QV1-DEF-04 — QuantumEvaluator multiclass metrics

**Modified:** `src/q_guardian/quantum/evaluation/metrics.py` (`evaluate()`).

Replaced the binary-only confusion logic (`tp` = every correct prediction, `tn` never set) with per-class TP/FP/FN/TN decomposition:
- `accuracy = correct / total` (unchanged meaning).
- `precision`, `recall`, `f1`, `fpr`, `fnr` computed per class then **macro-averaged**. Macro averaging is correct for multiclass and reduces to standard binary values for two-class problems.
- Validation: failed predictions (`-1`) never count as TP/FP; classes derived from `set(y_test) | predicted classes`; missing classes handled (precision/recall = 0 for never-predicted classes).
- Metadata now records `classes` and `average: "macro"` for transparency.

Compared against `sklearn.metrics.precision_recall_fscore_support(..., average="macro")` in tests.

---

### 4.5 QV1-DEF-05 — AngleEncoding silent feature dropping

**Modified:** `src/q_guardian/quantum/feature_maps/angle_encoding.py` (`encode`, `validate_features`).

- `encode()` raises `EncodingDimensionError` when `len(features) > num_qubits` (informative message: reduce feature dimension or increase `num_qubits`). Empty vector still raises.
- `validate_features()` now returns `0 < len(features) <= num_qubits` (was `<= num_qubits * 10`).
- `features_dropped` metadata is now always `0` (no silent discard).
- Fewer-than-`num_qubits` features still work (uses exactly `len(features)` qubits).

**Caller fix:** `QSVMModel.classify_quantum()` (`models/qsvm.py`) now slices its 12-dim PromptFeatures vector to `[: self._feature_map.num_qubits]` explicitly — the same first-`num_qubits` behavior as before, but explicit and documented rather than silent.

---

### 4.6 QV1-DEF-06 — Trainer silent zip truncation

**Modified:** `src/q_guardian/quantum/training/trainer.py` (`train()` validation loop).

- Before zipping validation pairs, checks `len(x_val) != len(y_val)` and raises `ValueError` with an informative message ("Validation feature/label length mismatch: N features vs M labels").
- Uses `zip(x_val, y_val)` (default strict) after validation.

---

### 4.7 QV1-DEF-07 — QSVM untrained prediction

**Modified:** `src/q_guardian/quantum/models/qsvm.py` (`predict`).

- Added `ModelNotTrainedError` to imports.
- `predict()` now raises `ModelNotTrainedError` (`"QSVM model '...' is not trained; call train() before predict()."`) when `not self._trained`, instead of returning `{"predicted_class": "unknown", ...}`.
- Trained prediction behavior unchanged.
- Downstream consumers (`QuantumModelProvider`, `QuantumInferenceEngine`) already catch exceptions and degrade gracefully (`is_valid=False` / fallback), so raising is safe.

---

## 5. New Regression Tests

| File | Tests | Purpose |
|------|-------|---------|
| `tests/unit/test_quantum_pennylane_backend.py` | 11 | Unavailable behavior when `pennylane` missing; `BackendNotAvailableError` on execute/transpile; manager registration; mocked-PennyLane execution (H superposition, X flip, CX Bell correlation, invalid circuit rejection) |
| `tests/unit/test_fusion_max_confidence.py` | 16 | Highest-confidence selection, winner probabilities, tie-breaking by provider_id (input-order independent), invalid/empty input → unknown, non-finite/out-of-range confidence excluded, probability validation raises |
| `tests/unit/test_quantum_evaluator.py` | 8 | Binary vs sklearn macro; binary perfect; multiclass vs sklearn macro; imbalanced multiclass; single class; failed predictions (-1); class_names mapping; unknown class → failed |
| `tests/unit/test_quantum_kernels.py` (+) | 8 new | PSD for Angle/ZZ/Pauli maps, diagonal=1 for identical, single sample, duplicates, tolerance vs shots |
| `tests/unit/test_quantum_feature_maps.py` (~) | modified | `encode_more_features_than_qubits_raises`, fewer-features OK, `features_dropped == 0` |
| `tests/unit/test_quantum_models_training.py` (+) | 2 | Validation length mismatch → failed result with message; length match → completes |
| `tests/unit/test_quantum_qsvm.py` (~) | modified | Untrained `predict`/`predict_quantum`/`classify_quantum` → `ModelNotTrainedError` |
| `tests/unit/test_qsvm_svm_fit.py` (~ / +) | modified + 2 | Untrained `predict`/`predict_quantum` → `ModelNotTrainedError`; added `pytest` import |
| `tests/unit/test_quantum_correctness.py` (~) | modified | Removed PENNYLANE from "no adapter" parametrize (now has adapter) |

---

## 6. Test Commands and Actual Results

Run from `D:\Projects\Quantum\Q_Gaudrail` with `.\.venv\Scripts\python.exe`:

**Full quantum unit suite (691 tests):**
```
.venv\Scripts\python.exe -m pytest tests/unit/test_quantum_kernels.py tests/unit/test_quantum_qsvm.py tests/unit/test_qsvm_svm_fit.py tests/unit/test_quantum_backends.py tests/unit/test_fusion_engine.py tests/unit/test_fusion_bayesian.py tests/unit/test_quantum_pennylane_backend.py tests/unit/test_fusion_max_confidence.py tests/unit/test_quantum_evaluator.py tests/unit/test_quantum_feature_maps.py tests/unit/test_quantum_inference_engine.py tests/unit/test_quantum_kernel_trainer.py tests/unit/test_quantum_model_manager.py tests/unit/test_quantum_models_training.py tests/unit/test_quantum_storage.py tests/unit/test_quantum_config_data.py tests/unit/test_quantum_events.py tests/unit/test_quantum_execution_plugin.py tests/unit/test_quantum_correctness.py tests/unit/test_quantum_phase2_events.py tests/unit/test_fusion_strategies.py tests/unit/test_fusion_prediction.py tests/unit/test_fusion_events.py tests/unit/test_fusion_calibrator.py tests/unit/test_fusion_adapters.py tests/unit/test_embeddings_fusion.py -p no:cacheprovider --tb=short -q
```
**Result: 691 passed, 0 failed, 0 errors (93.79s)**

**External quantum integration tests (33 tests):**
```
.venv\Scripts\python.exe -m pytest tests/unit/test_evaluation_pipeline.py tests/unit/test_hybrid_evaluator_detector.py -p no:cacheprovider --tb=short -q
```
**Result: 33 passed, 0 failed (7.17s; warnings are pre-existing joblib/xgboost NumPy deprecation notices, unrelated to this remediation)**

**QV-1 baseline comparison:** 646 → 691 (+45 new regression tests across the 7 findings). No regression introduced.

### Environmental limitations / skipped items

- **PennyLane is not installed** in this environment (`ModuleNotFoundError: No module named 'pennylane'`). The PennyLane backend was therefore verified for: clean import, `is_available()==False`, `BackendNotAvailableError` on execute/transpile, manager registration, and execution logic via a **mocked** `pennylane` module. Real PennyLane execution could not be executed here; the backend follows the same lazy-import contract as the (also uninstalled) Qiskit backends.
- **Qiskit / Qiskit Aer / IBM Quantum are not installed.** Qiskit backend runtime correctness was not exercised (consistent with QV-1); only import-absence paths are tested. No claim of real IBM hardware execution is made or supported (no credentials, no hardware runs).
- No tests were run that mutate shared databases or overwrite experiment artifacts.

---

## 7. Remaining Limitations

None of the seven confirmed defects (QV1-DEF-01 .. QV1-DEF-07) remain unresolved. All are addressed or explicitly justified:

- QV1-DEF-01 (PennyLane): implemented; unavailable-without-dependency behavior is honest, not a silent fallback.
- QV1-DEF-02 (max_confidence): implemented and registered; deterministic tie-breaking.
- QV1-DEF-03 (kernel PSD): comprehensive tests added; kernel source unchanged (mathematically correct).
- QV1-DEF-04 (multiclass metrics): per-class + macro averaging, verified against sklearn.
- QV1-DEF-05 (AngleEncoding drop): explicit `EncodingDimensionError`; caller `classify_quantum` sizes explicitly.
- QV1-DEF-06 (trainer zip): explicit length validation, informative error.
- QV1-DEF-07 (QSVM untrained): raises `ModelNotTrainedError`; trained behavior unchanged.

**Known out-of-scope items (not defects introduced by this remediation):**
- Kernel positive-semidefiniteness is *tested*, not enforced (finite-shot estimation can yield marginally non-PSD matrices; tests use shot-noise tolerance).
- `QuantumKernelTrainer.cross_validate` uses unseeded `np.random.permutation` (reproducibility note from QV-1).
- `QuantumKernelEstimator._cache` and `QuantumKernelTrainer._cache` remain unbounded (documented "ponytail" notes).
- Qiskit Aer / PennyLane real-SDK execution not available in this environment.

---

## 8. Final Git Status

No `git reset`, `clean`, `stash`, `checkout`, or file overwrite was performed. All pre-existing working-tree changes (including Phase 2 security remediation) are preserved. Only quantum workstream files were added/modified.

```
Branch: feature/auth-middleware-wiring
HEAD:   2c8b14fa8560b34bbc68dd729bdf8b3487a82028
Stashes: 3 (untouched)
```

### Phase 2 preservation confirmation

Phase 2 security files were **not** modified by this remediation. Confirmed via `git diff`: the changed files are exclusively quantum workstream source (`src/q_guardian/quantum/**`) and quantum tests (`tests/unit/test_quantum*.py`, `tests/unit/test_qsvm_svm_fit.py`, `tests/unit/test_evaluation_pipeline.py`, `tests/unit/test_hybrid_evaluator_detector.py`). Security directories `src/q_guardian/security/`, `src/q_guardian/policy/`, `src/q_guardian/api/`, `src/q_guardian/risk/`, `src/q_guardian/database/`, and their tests retain their pre-existing modifications exactly as found; no security file was altered by QV-2.

---

## 9. Final Acceptance Verdict

| Criterion | Status |
|-----------|--------|
| All seven findings addressed | YES (QV1-DEF-01 .. 07 all remediated) |
| No known regression introduced | YES (691 quantum + 33 integration tests pass) |
| No critical/high quantum defects unresolved | YES |
| Quantum test suite passes | YES (691 passed) |
| Hardware verification claimed without evidence | NO (none claimed) |
| Phase 2 security work preserved | YES |

**Final verdict: PASS**

Q-Guardian's quantum subsystem is now fully remediated against the QV-1 findings. All seven confirmed defects are resolved, the test suite grew from 646 to 691 passing tests with new regression coverage for every finding, external integration paths remain green, and Phase 2 security remediation is fully preserved. The subsystem is ready to proceed beyond QV-2.
