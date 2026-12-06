# Backend Execution Evidence

## Test Environment
- **Python**: 3.13.17
- **Qiskit**: 2.6.3
- **Qiskit Aer**: 0.18.4
- **PennyLane**: 0.45.1
- **PennyLane Lightning**: 0.45.0
- **Commit**: 6b16a3b613e35ee5c07038d874fb8625123a47d7

---

## 1. Local Simulator Backend

### Circuit Execution Test
```python
from q_guardian.quantum.backends.simulator import LocalSimulatorBackend

be = LocalSimulatorBackend(num_qubits=3, shots=100)
circuit = {
    'num_qubits': 3,
    'gates': [
        {'type': 'h', 'qubits': [0], 'params': []},
        {'type': 'cx', 'qubits': [0, 1], 'params': []},
        {'type': 'cz', 'qubits': [1, 2], 'params': []}
    ],
    'measurements': [0, 1, 2]
}
result = await be.execute_circuit(circuit, shots=100)
```

### Results
```
Status: SUCCESS
Counts: {'000': 53, '110': 47}
Execution time: 1.054 ms
Provenance: {
    'execution_kind': 'simulated',
    'backend_type': 'local',
    'is_hardware': False
}
Metadata: {
    'num_qubits': 3,
    'circuit_depth': 3,
    'gate_count': 3,
    'seed': None,
    'noise_model': 'none'
}
```

### Kernel Evaluation Test
```python
from q_guardian.quantum.feature_maps.angle_encoding import AngleEncodingMap
from q_guardian.quantum.kernels.quantum_kernel import QuantumKernelEstimator

be = LocalSimulatorBackend(num_qubits=5, shots=1024)
fm = AngleEncodingMap(num_qubits=5)
k = QuantumKernelEstimator(feature_map=fm, backend=be, shots=1024)

x1 = [0.1, 0.2, 0.3, 0.4, 0.5]
x2 = [0.5, 0.4, 0.3, 0.2, 0.1]
x3 = [0.1, 0.2, 0.3, 0.4, 0.5]

k.evaluate(x1, x2)  # -> 0.97265625
k.evaluate(x1, x3)  # -> 1.0
k.compute_kernel_matrix([x1, x2, x3])
# -> [[1.0, 0.97265625, 1.0], [0.97265625, 1.0, 0.974609375], [1.0, 0.974609375, 1.0]]
```

### QSVM Training & Prediction
```python
from q_guardian.quantum.models.qsvm import QSVMModel

qsvm = QSVMModel(kernel=k, feature_map=fm, C=1.0)
qsvm.train(X_train, y_train)  # 6 samples, 2 classes
# Logs: kernel_conditioning (condition_number=231.6, min_eigen_raw=-0.025)
#       qsvm_trained (samples=6, support_vectors=6, training_time_s=0.117)

qsvm.predict(x)  # Works for all test points
```

---

## 2. Qiskit Aer Backend

### Circuit Execution Test
```python
from q_guardian.quantum.backends.qiskit_backend import QiskitAerBackend

be = QiskitAerBackend()  # Logs: qiskit_aer_initialized
result = await be.execute_circuit(circuit, shots=100)
```

### Results
```
Status: SUCCESS
Counts: {'000': 50, '110': 50}
Execution time: 378.446 ms
Provenance: {'job_id': '98fb1edf-63e2-4a65-807a-803e0312e8d7'}
```

### QSVM Training & Prediction
```python
be = QiskitAerBackend()
fm = AngleEncodingMap(num_qubits=5)
k = QuantumKernelEstimator(feature_map=fm, backend=be, shots=256)
qsvm = QSVMModel(kernel=k, feature_map=fm, C=1.0)

qsvm.train(X_train, y_train)
# Logs: kernel_conditioning (condition_number=182.4, min_eigen_raw=-0.032)
#       qsvm_trained (samples=6, support_vectors=6, training_time_s=4.157)

qsvm.predict(x)  # Works correctly
# class=0, confidence=0.5553
```

---

## 3. PennyLane Backend

### Circuit Execution Test
```python
from q_guardian.quantum.backends.pennylane_backend import PennyLaneBackend

be = PennyLaneBackend()  # Logs: pennylane_initialized
result = await be.execute_circuit(circuit, shots=100)
```

### Results (Simple Circuit)
```
Status: SUCCESS
Counts: {'000': 47, '110': 53}
Execution time: 8.934 ms
Provenance: {
    'num_qubits': 3,
    'gate_count': 3,
    'seed': None
}
```

### Kernel Evaluation Test (FAILS)
```python
be = PennyLaneBackend()
fm = AngleEncodingMap(num_qubits=5)
k = QuantumKernelEstimator(feature_map=fm, backend=be, shots=256)

# SWAP test circuit needs 11 qubits (2*5+1)
encoded1 = fm.encode(x1)  # 5 qubits
encoded2 = fm.encode(x2)  # 5 qubits
combined = k._build_kernel_circuit(encoded1.circuit, encoded2.circuit)
# combined['num_qubits'] = 11

result = await be.execute_circuit(combined, shots=10)
```

### Error
```
InvalidCircuitError: Circuit needs 11 qubits; backend is configured for 5

Traceback:
  File "pennylane_backend.py", line 154, in execute_circuit
    raise InvalidCircuitError(msg)
  Validation at line 152: if n > self._config.num_qubits:
    (n=11 from circuit, self._config.num_qubits=5)
```

### Root Cause
PennyLaneBackend creates device with `wires=self._config.num_qubits` (5) but SWAP test needs `2*n_features + 1` qubits. The validation incorrectly checks against configured qubits instead of `max_circuit_qubits=24`.

**Fix**: Change validation to use `self.max_circuit_qubits` and create device with `wires=n` (circuit's actual qubits).

---

## 4. HybridEvaluator with Quantum=True (Full Pipeline)

### Training
```python
evaluator = HybridEvaluator(
    quantum=True,
    quantum_shots=64,
    quantum_feature_count=5,
    quantum_cap=20,
    n_estimators=10,
    random_state=42,
)

evaluator.fit(texts, labels)
# Logs: isolation_forest_trained, random_forest_trained, xgboost_trained
#       kernel_conditioning, qsvm_trained (samples=6, support_vectors=6)

evaluator.provider_ids()  # ['rule-engine', 'isolation-forest', 'random-forest', 'xgboost', 'qsvm']
evaluator.quantum_status  # {'state': 'active', 'reason': ''}
```

### Mode Selection Test
```python
# ML mode (classical only)
fusion = evaluator._build_fusion(include_providers={"rule-engine", "isolation-forest", "random-forest", "xgboost"})
result = await evaluator._score_one_full(text, fusion, include)
# Providers: rule-engine, isolation-forest, random-forest, xgboost

# QML mode (quantum only) 
fusion = evaluator._build_fusion(include_providers={"qsvm"})
result = await evaluator._score_one_full(text, fusion, include)
# Providers: qsvm (quantum executed)

# HYD mode (all)
fusion = evaluator._build_fusion(include_providers=None)
result = await evaluator._score_one_full(text, fusion, None)
# Providers: rule-engine, isolation-forest, random-forest, xgboost, qsvm
```

---

## 5. Production Model (campaign_model_v2) - Quantum Absent

### Loading
```python
evaluator = HybridEvaluator.load_state(
    "artifacts/campaign_model_v2/model",
    trusted_root=".",
    require_integrity=True,
)

evaluator.provider_ids()  # ['rule-engine', 'isolation-forest', 'random-forest', 'xgboost']
evaluator.quantum_status  # {'state': 'absent', 'reason': ''}
evaluator.quantum  # False
```

### Mode Behavior on Production Model

| Requested Mode | Executed Mode | Fulfilled | Decision | Providers |
|---|---|---|---|---|
| ML | ml | True | block/warn/review/allow | 4 classical |
| HYD | ml | False | block/warn/review/allow | 4 classical (+ qsvm excluded) |
| QML | None | False | review (qml_not_available) | None (qsvm not_in_model) |

### API Scan Results (from experiment)
```
ML:     decision=block, executed=ml, providers=4 classical
HYD:    decision=block, executed=ml, providers=4 classical (+ qsvm not_available)
QML:    decision=review, executed=None, providers=[qsvm: not_in_model]
```

---

## Summary Table

| Backend | Circuit Exec | Kernel Eval | QSVM Train | QSVM Predict | Notes |
|---|---|---|---|---|---|
| Local Simulator | ✅ | ✅ | ✅ | ✅ | Fast (~1ms), pure Python |
| Qiskit Aer | ✅ | ✅ | ✅ | ✅ | Slower (~4s train), full Qiskit |
| PennyLane | ✅* | ❌ | ❌ | ❌ | Bug: qubit limit validation |

* Simple circuits work; SWAP test kernel fails due to qubit limit bug.

---

## Conclusion

**Quantum backends are operational** (Local, Aer) and can execute the full QSVM pipeline. The production model lacks a QSVM because it was trained with `quantum: false`. PennyLane has a configuration bug preventing SWAP test execution.