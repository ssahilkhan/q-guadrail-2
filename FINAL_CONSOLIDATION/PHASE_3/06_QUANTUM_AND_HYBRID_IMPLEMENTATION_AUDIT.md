# Phase 3 — 06 Quantum and Hybrid Implementation Audit

Status: COMPLETE (read-only). Centered on `src/q_guardian/quantum/` and `evaluation/pipeline.py`.

## 1. Models

- **QSVM (`QSVMModel`) — IMPLEMENTED (real):** quantum-kernel SVM. Builds a Gram matrix via `kernel.compute_kernel_matrix`, conditions it (symmetrize + PSD clip via eigenvalues or ridge fallback), fits `sklearn.svm.SVC(kernel="precomputed", probability=True, class_weight="balanced")`, stores support vectors/alphas/intercept, supports one-vs-rest multiclass; `predict_quantum()` marks provenance (`quantum/models/qsvm.py:64-357`).
- **VQC (`VQCModel`) — IMPLEMENTED but NOT wired into live scans:** parameterized angle-encoding + Ry/RZ/CZ ansatz with expectation readout; `scipy.optimize.minimize` (COBYLA/SLSQP) with class weights and early stopping; prediction is local statevector probability and hard-reports simulator provenance (`quantum/models/vqc.py:120-605`). No backend/hardware execution path in this class; not registered in `HybridEvaluator`.

## 2. Feature maps and kernels

- Feature maps (`feature_maps/`): `ZZFeatureMap`, `AngleEncodingMap`, `AmplitudeEncodingMap`, `PauliFeatureMap` — all implemented with validation/caching and to-circuit conversion.
- Kernels: `QuantumKernelEstimator` (fidelity by composing x with inverse z, executed on the configured backend; symmetric/batched Gram-matrix path; provenance/job metadata) and `CompositeKernel` (weighted sum/product with PSD conditioning) — implemented.

## 3. Fusion

- `HybridFusionEngine` (`quantum/fusion/engine.py`) accepts `PredictionProvider`/`ThreatPrediction`, default strategy `StackingFusionStrategy`, default calibrator `none`.
- **All six strategies are implemented**, and `INTERFACE_ONLY_STRATEGIES = ()` (`fusion/strategies/__init__.py:25-35`): weighted_voting, confidence_based, stacking, adaptive, bayesian, max_confidence.
- The live scan path uses **weighted_voting** only (`evaluation/pipeline.py:65-68, 792-801`); the other strategies are reachable via the engine API but not by live scans.

## 4. Backends

| Backend | Class | Hardware | Provenance |
|---|---|---|---|
| Local NumPy statevector | `LocalSimulatorBackend` | no | `simulated`, 24-qubit / 100k-gate caps |
| PennyLane `default.qubit` | `PennyLaneBackend` | no | `simulated`, optional SDK |
| Qiskit Aer | `QiskitAerBackend` | no | `simulated`, optional SDK, 24-qubit cap |
| IBM Runtime | `QiskitRuntimeBackend` | yes (code path) | always `execution_kind=hardware` |

- `BackendManager` is a thread-safe lazy registry; hardware types are `QISKIT_RUNTIME` and `IBM_QUANTUM`; auto-registers local simulator; never substitutes a simulator for a hardware request.
- `QiskitRuntimeBackend` is documented in report 07; it enforces circuit/shot limits before touching the provider and uses `SamplerV2` with `backend.run` fallback.

## 5. Quantum in the live scan path (conditional, honest)

- `HybridEvaluator` builds providers rule/anomaly/RF/XGB and **optionally QSVM**. QSVM activates only when the loaded checkpoint is compatible and preprocessing is present; otherwise `quantum_status` and an excluded-provider entry are reported, never a silent classical substitution (`evaluation/pipeline.py:521-590, 874-915, 994-1003`).
- `ScanQuantumProvider` constrains input to the first `quantum_feature_count`, runs kernel scoring in a worker thread with a **20s timeout**, a 2-worker pool, and batch admission control; timeout/failure yields an invalid (excluded) prediction, not a fake score (`evaluation/pipeline.py:78-140, 774-915`).
- Request `mode` (auto/hybrid/qml) and `quantum_backend` flow through context vars from `AnalysisService.scan()` (`api/services/analysis.py:277-419`).

## 6. Hardware evidence in artifacts

Sampled artifacts show **no IBM hardware execution**:
- `artifacts/experiments/qsvm_evaluation/qsvm_evaluation.json`: aggregate metrics only; no execution_kind/backend/job_id.
- `artifacts/experiments/qsvm_multiseed/summary.json`: seed statistics only.
- `artifacts/training/deepset-rf-test/*.job.json`: local training-job metadata.
- `artifacts/quantum_model_v2_phase3/training_config.json`: `is_hardware:false`, local simulator.
- `research/experiments/.../BACKEND_EXECUTION_EVIDENCE.md`: Qiskit **Aer** UUID, local.

The code can carry IBM provenance fields (`job_id`, backend, shots, `execution_kind="hardware"`), but no artifact proves a QPU job. See report 07.

## 7. Performance notes

- QSVM Gram matrix is O(n^2) kernel evaluations (halved for symmetric), each a circuit execution; simulator scaling is exponential with qubits (24-qubit cap, 256 MiB statevector bound).
- VQC training cost is per-iteration full-sample statevector evaluation.
- Scan quantum path is bounded by the 20s timeout and 2 workers to protect throughput.

## 8. Status summary

IMPLEMENTED: QSVM, VQC (offline), 4 feature maps, 2 kernels, 6 fusion strategies, 4 backends (3 simulated + 1 hardware-capable), fusion engine, provider adapters, HybridEvaluator integration, analysis mode/backend reporting.
CONDITIONAL/PARTIAL: Qiskit/PennyLane (optional SDKs); quantum-in-scan (requires ML enabled + compatible trusted checkpoint); IBM hardware (code only, no evidence).
STUB/DISABLED: none in quantum core; `QuantumAnalysisPlugin` exists but is not evidenced as a live-scan path.

Evidence: `quantum_backend_inventory.csv`, `feature_implementation_matrix.csv`.
