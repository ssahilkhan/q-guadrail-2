# Quantum Availability Investigation

## Executive Summary

This investigation answers 12 specific questions about quantum backend availability, QSVM training, and quantum integration in the Q-Guardian production model (`campaign_model_v2`, commit 6b16a3b).

**Key Finding**: The production model was trained with `quantum: false` and has **no QSVM provider**. All quantum modes (QML, HYD) fall back to classical-only behavior or report unavailability.

---

## 1. Are Qiskit and Qiskit Aer actually installed in the interpreter used by the running application?

**Yes.** Verified in Python 3.13.17:
- `qiskit`: 2.6.3
- `qiskit-aer`: 0.18.4
- `qiskit-machine-learning`: 0.9.1
- `pennylane`: 0.45.1
- `pennylane-lightning`: 0.45.0

Installation via `pip install -e ".[quantum-all]"` in the project's `.venv`.

---

## 2. Can Aer create and execute a quantum circuit independently?

**Yes.** Direct test:
```python
from q_guardian.quantum.backends.qiskit_backend import QiskitAerBackend
be = QiskitAerBackend()
result = await be.execute_circuit(circuit, shots=100)
# Returns valid counts, execution_time_ms ~378ms
```

QiskitAerBackend initializes successfully (`qiskit_aer_initialized` log) and executes circuits via `AerSimulator().run()`.

---

## 3. Can PennyLane execute an actual circuit?

**Partially.** PennyLaneBackend initializes (`pennylane_initialized` log) and `is_available() == True`. However, **SWAP test kernel execution fails** due to a qubit limit bug:

```
InvalidCircuitError: Circuit needs 11 qubits; backend is configured for 5
```

The SWAP test requires `2*n + 1` qubits (11 for n=5 features), but PennyLaneBackend creates device with `wires=self._config.num_qubits` (5). The validation at line 152 checks against configured qubits instead of actual device capacity (`max_circuit_qubits=24`).

**Fix needed**: PennyLaneBackend should create device with `wires=circuit_num_qubits` and validate against `max_circuit_qubits`.

---

## 4. Can the LocalSimulatorBackend execute a circuit?

**Yes.** Pure Python statevector simulator with noise models:
- No external dependencies
- Executes circuits in ~1ms
- Supports H, X, Y, Z, Rx, Ry, Rz, CX, CZ, SWAP, CSWAP, amplitude_init
- Noise models: depolarizing, bit-flip, phase-flip, amplitude damping

---

## 5. Does Q-Guardian register these backends correctly?

**Yes.** BackendManager registers all three:
- `local-simulator` (LocalSimulatorBackend)
- `qiskit-aer` (QiskitAerBackend)  
- `pennylane` (PennyLaneBackend)

`BackendManager.create_default_backend()` instantiates based on `QuantumBackendConfig.backend_type`. All backends implement `QuantumBackend` ABC with `execute_circuit`, `transpile`, `health()`, `provenance()`.

---

## 6. Why does the loaded campaign model report quantum=false?

**Because it was trained with `quantum: false`.** 

Evidence from `artifacts/campaign_model_v2/model/params.json`:
```json
{
  "quantum": false,
  "quantum_shots": 128,
  "quantum_feature_count": 5,
  "quantum_cap": null,
  "provider_weights": {
    "rule-engine": 0.15,
    "isolation-forest": 0.1,
    "random-forest": 0.35,
    "xgboost": 0.25,
    "qsvm": 0.15
  }
}
```

The `qsvm` weight exists (0.15) but `quantum: false` prevents QSVM training in `HybridEvaluator.fit()` (line 453: `if self.quantum:`).

---

## 7. Was the production model trained without a QSVM?

**Yes.** `HybridEvaluator.fit()` only trains QSVM when `self.quantum == True` (line 453). With `quantum: false`:
- Lines 453-472 (QSVM training) are skipped
- `self.qsvm` remains `None`
- `_setup_providers()` registers only classical providers (lines 476-523)
- `quantum_status` set to `{"state": "absent", "reason": ""}` (line 509)

Both model bundles in repo have `quantum: false`:
- `artifacts/training_xgboost_fix/model/params.json`: `"quantum": false`
- `artifacts/campaign_model_v2/model/params.json`: `"quantum": false`

---

## 8. Does QML require a trained quantum model artifact?

**Yes.** The inference contract (line 342-360 in `hybrid_evaluator.py`):

```python
if mode == InferenceMode.QML and not any(p in QUANTUM_PROVIDER_IDS for p in selected):
    return DetectionResult(
        ...,
        metadata={
            "status": "unavailable",
            "reason": "quantum inference was requested but the loaded model has no usable quantum provider",
            "reason_code": "qml_not_available",
            "inference_valid": False,
            "providers": [_missing_quantum_entry(...)],  # qsvm marked not_in_model
        }
    )
```

Classical providers are **NOT substituted** for QML (line 344: "Classical providers are NOT substituted: that would report a classical result as a quantum one").

---

## 9. Is HYD a genuine hybrid implementation or merely an ML fallback?

**ML fallback.** When HYD is requested but model has no quantum provider (line 376-387):

```python
if mode == InferenceMode.HYD and not any(e["provider_id"] in QUANTUM_PROVIDER_IDS for e in provider_report):
    provider_report.append(_missing_quantum_entry(...))
```

Classical providers still run, but:
- `executed` mode = `ml` (not `hyd`)
- `fulfilled` = `False`
- `reason_codes` includes `ml_quantum_not_available`
- Quantum provider marked `state: "not_available"` with `reason_code: "ml_quantum_not_available"`

---

## 10. Does the prompt-injection detection pipeline call a quantum classifier at inference time?

**No, for the production model.** The loaded `campaign_model_v2` has:
- `quantum_status.state = "absent"`
- No QSVM in `provider_ids()`
- `hybrid_evaluator.quantum_active()` returns `False`

Only when a model is trained with `quantum: true` does the pipeline include `ScanQuantumProvider` wrapping the QSVM, which calls the quantum kernel via the selected backend.

---

## 11. Is the quantum result used in the final detection score or label?

**No, for the production model.** With no QSVM:
- Fusion runs over classical providers only
- `fusion.excluded` includes `qsvm`
- `fusion.effective_weights` renormalized over classical only
- Decision based on classical fusion score

If a quantum model were loaded, the QSVM score would contribute 15% weight (per `DEFAULT_PROVIDER_WEIGHTS`).

---

## 12. Configuration, dependency, registration, artifact-loading or dimension-validation errors?

### Found Issues:

| Issue | Location | Impact |
|-------|----------|--------|
| PennyLane SWAP test qubit limit | `pennylane_backend.py:152` | PennyLane cannot execute kernel circuits (needs 11 qubits, config=5) |
| No quantum-trained model in repo | `artifacts/*/model/params.json` | Production model lacks QSVM entirely |
| QSVM weight present but unused | `params.json: "qsvm": 0.15` | Misleading - weight exists but provider absent |
| sklearn version mismatch warnings | Model loading | `InconsistentVersionWarning` for scikit-learn 1.9.0 vs 1.9.1 |
| XGBoost serialization warning | Model loading | Recommends `Booster.save_model` instead of pickle |

### Working Correctly:
- Qiskit Aer backend registration and execution
- Local simulator backend registration and execution  
- Quantum kernel computation (SWAP test) on Local and Aer
- QSVM training and prediction on Local and Aer
- HybridEvaluator with `quantum: true` trains and uses QSVM
- Mode contract correctly reports `fulfilled: false` when quantum unavailable

---

## Evidence: Quantum Execution Proof

### Local Simulator
```
k(x1, x2) = 0.97265625
k(x1, x1) = 1.0
Kernel matrix: [[1.0, 0.97265625, 1.0], [0.97265625, 1.0, 0.974609375], [1.0, 0.974609375, 1.0]]
QSVM trained: True, Support vectors: 6
Prediction: class=0, confidence=0.5527
```

### Qiskit Aer
```
QSVM trained: True, Support vectors: 6, training_time_s=4.157
Prediction: class=0, confidence=0.5553
```

### PennyLane (fails)
```
InvalidCircuitError: Circuit needs 11 qubits; backend is configured for 5
```

---

## Conclusion

The quantum **software stack is fully functional** (Local, Aer), but the **production model artifact was trained without quantum**. To enable QML/HYD:
1. Retrain model with `quantum: true` (requires `HybridEvaluator(quantum=True)`)
2. Fix PennyLane backend qubit limit validation
3. Save new artifact with `quantum: true` and valid QSVM checkpoint