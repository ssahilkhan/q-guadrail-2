# Quantum Architecture Integration (Phase 2 design)

Companion to [PHASE_2_ENTERPRISE_ARCHITECTURE.md](PHASE_2_ENTERPRISE_ARCHITECTURE.md).
Everything marked PLANNED is design only. Q-F1 to Q-F6 (section 2) were fixed after the
design was written; they are TESTED here and **not independently verified**.

Quantum has three separate tracks. They share a name, not code, schedules or claims.

| Track | Subject | Touches |
|---|---|---|
| A | quantum computing adapters (simulators, hardware, other SDKs) | `q_guardian.quantum` |
| B | quantum machine learning research | evaluation pipeline, experiments |
| C | post-quantum cryptography (PQC) | authentication, TLS, key management; **not** `q_guardian.quantum` |

No hardware integration has been tested. No quantum advantage has been shown. Existing
simulator functionality stays, and quantum output never replaces classical detection.

## 1. What exists

| Area | Existing code |
|---|---|
| Backend abstraction | `backends/base.py` `QuantumBackend` (`is_available`, `execute_circuit`, `transpile`, `health`) |
| Selection | `backends/manager.py` `BackendManager`, with fallback order |
| Simulator | `backends/simulator.py` `LocalSimulatorBackend` (numpy statevector) |
| Qiskit | `backends/qiskit_backend.py` `QiskitAerBackend`, `QiskitRuntimeBackend` |
| Execution | `execution/executor.py` `CircuitExecutor` |
| QML | feature maps, quantum kernel, QSVM, kernel trainer, evaluation metrics |
| Fusion | `fusion/` providers, strategies, calibrator, `HybridFusionEngine` |
| Configuration and results | `config.py`, `data.py` (`CircuitResult`, `BackendInfo`) |
| Platform use | `evaluation/pipeline.py` builds a QSVM on `LocalSimulatorBackend` and wraps it in `QuantumModelProvider`; the optional hybrid evaluator detector reuses that pipeline |
| Packaging | optional extras `quantum` (Qiskit) and `quantum-pennylane`. Qiskit and PennyLane are not installed in the development environment. `qiskit-ibm-runtime`, which the runtime backend needs, is in no extra |

PennyLane is only an enum value and an extra. `CUDAQ` and `CUSTOM` are enum values only.

## 2. Findings from reading the code

The table describes the code **before** any fix.

Q-F1 to Q-F6 were reproduced with tests in `tests/unit/test_quantum_correctness.py`, which
failed first, and are now fixed (TESTED, not independently verified):

| # | Behaviour now |
|---|---|
| Q-F1 | when hardware is requested (`require_hardware`, a hardware `backend_type` or a hardware active backend) only hardware backends are eligible; otherwise `BackendNotAvailableError`. Simulator-to-simulator fallback logs a warning |
| Q-F2 | `get_backend_for_model` raises `CircuitExecutionError` when nothing satisfies the hardware and qubit requirements |
| Q-F3 | malformed circuits and unknown gates raise `InvalidCircuitError` before anything runs. A measurement list is range-checked but **still not applied** (all qubits are sampled) |
| Q-F4 | the seed reaches the local simulator, Aer (`seed_simulator`) and the evaluation pipeline. Unseeded counts are random. Reproducibility assumes the same numpy version. Each call reseeds, so repeated circuits get correlated sampling noise |
| Q-F5 | `backend_type` is respected; types without an adapter raise; an unavailable requested backend makes `health()` unhealthy |
| Q-F6 | `configuration()` redacts every extra field and every `provider_options` value except `backend`; `provider_options` is hidden from `repr`. `model_dump()` of the live config still contains the values, and Runtime execution errors still include vendor exception text (Q-F8) |

Q-F7 to Q-F10 are open and were not reproduced with tests. Each needs a failing test before
its fix. The hardware paths were tested with test doubles only.

| # | Finding | Why it matters |
|---|---|---|
| Q-F1 | `get_active_or_fallback` can return **any** available backend, permanently reassigns the active one, and logs only at info level | a hardware run can silently become a simulator run |
| Q-F2 | `get_backend_for_model(..., needs_hardware=True)` falls through to that fallback | it can return a simulator, or a backend with too few qubits. No production caller was found |
| Q-F3 | The local simulator treats a circuit object it does not recognise as an empty circuit, and ignores unknown gate types and the measurement list | a wrong result looks like a normal one. With Q-F1 this is the most serious combination |
| Q-F4 | The simulator's docstring says "deterministic", but sampling uses unseeded `np.random.choice`; `config.seed` is not used | experiments are not reproducible |
| Q-F5 | `QuantumAnalysisPlugin.initialize` creates the local simulator regardless of `config.backend.backend_type`; `health()` always reports healthy | a configured hardware backend is replaced without notice |
| Q-F6 | `QuantumAnalysisPlugin.configuration()` returns the full config dump, which would include a token placed in `provider_options` | possible secret exposure. Whether an API route returns this was not checked |
| Q-F7 | `QiskitRuntimeBackend` calls blocking `run()` and `result()` inside `async`, has no timeout, swallows initialisation errors, and sets `supports_hardware=True` unconditionally | blocks the event loop; capability is asserted, not observed. Compatibility with the current IBM runtime API is unverified |
| Q-F8 | `CircuitExecutor` documents timeout handling; `timeout_seconds` is not used. Errors include the underlying exception text | a hung job hangs the caller; vendor text may leak |
| Q-F9 | There is no submit, status or cancel interface, and `CircuitResult` has no explicit provenance field | real devices queue jobs; a consumer cannot reliably tell simulated from hardware results |
| Q-F10 | `QuantumModelProvider` maps any class other than `0` or `benign`, including `unknown`, to `threat`; without probabilities or a risk score, an `unknown` result with confidence 0 yields risk 1.0 and is not marked invalid | a model that could not decide can raise the fused risk. Check what `QSVMModel.predict` can return |

## 3. Target structure

```mermaid
flowchart TD
    subgraph Engine["shared security engine"]
        R[rules and features]
        C[classical models]
        F[HybridFusionEngine]
    end
    subgraph TrackA["q_guardian.quantum (Track A)"]
        P[QuantumModelProvider]
        X[CircuitExecutor]
        BM[BackendManager]
        S[LocalSimulatorBackend]
        QA[QiskitAerBackend]
        RT[QiskitRuntimeBackend<br/>unverified]
        PL[PennyLane adapter<br/>PLANNED]
    end
    J[job system<br/>PLANNED]
    SM[SecretManager]
    R --> F
    C --> F
    P -->|optional provider| F
    P --> X --> BM
    BM --> S
    BM --> QA
    BM --> RT
    BM -.-> PL
    RT -.-> SM
    J -.-> X
```

Dependency rules:

- The engine depends on the `PredictionProvider` contract, never on a quantum SDK.
- Vendor SDKs are imported only inside their backend module, and remain optional extras.
- `q_guardian.quantum` may import `secret_management`; the reverse is forbidden.
- The existing `q_guardian` top-level re-exports of quantum names stay.
- A quantum failure marks that provider's prediction invalid. It never removes or lowers a
  classical or rule finding.

## 4. Track A: quantum computing adapters

Extend `QuantumBackend`, `BackendManager` and `CircuitExecutor`. Do **not** add a second
backend abstraction.

### 4.1 Contracts (PLANNED)

**Strict selection.** A request that needs hardware gets hardware or an error.

```python
# PLANNED: stricter behaviour of the existing method
BackendManager.get_backend_for_model(num_qubits, needs_hardware=True)
#   returns an available backend with supports_hardware and enough qubits,
#   or raises. No fallback.
```

Simulator fallback stays available only where the caller asked for any backend, and each
fallback is logged as a warning and recorded in the result.

**Provenance** on every result, added to `CircuitResult` as optional fields so old
serialised data still loads:

```text
execution_kind: "simulator" | "hardware" | "unknown"   (default "unknown")
provider, device_name, provider_job_id, requested_backend, fallback_used
```

`execution_kind="hardware"` is set only from what the provider reports about the device that
ran the job. A vendor cloud simulator is `simulator`. Provenance is carried into
`ThreatPrediction`, analysis records and reports.

**Reject what cannot be run.** Backends raise on an unsupported circuit type or gate. The
simulator takes a seed. (Implemented: Q-F3, Q-F4.)

**Asynchronous jobs**, for providers that queue. This is a capability of backends that need
it, added with the first real adapter that implements it, so there is no interface without
an implementation:

```text
submit(circuit, shots) -> provider_job_id
status(provider_job_id) -> queued | running | done | failed | cancelled
result(provider_job_id) -> CircuitResult
cancel(provider_job_id)
```

### 4.2 Execution rules (PLANNED)

- Blocking SDK calls run off the event loop. Every call has an explicit timeout.
- Long hardware work runs through the job system in the
  [scaling design](HORIZONTAL_SCALING_ARCHITECTURE.md).
- **Never blindly resubmit a hardware job.** It may cost money. Persist `provider_job_id`
  right after submission; a retry first asks the provider about that id. Where submission
  outcome is unknown, the job fails and needs an operator decision. A local timeout does not
  prove the remote job stopped: cancel it and record the result of the cancel.
- Retries only for transport errors on read calls, bounded, with backoff.
- Resource limits: maximum qubits, shots, circuits per job, concurrent jobs and queue wait,
  checked before submission. Hardware use is off unless explicitly enabled, and has a
  per-tenant budget once tenants exist.
- Errors: stable code and sanitised message to callers; vendor text stays out of responses.

### 4.3 Credentials

Consumer `quantum.ibm` reads `IBM_QUANTUM_TOKEN` through
[SecretManager](SECRET_MANAGEMENT_ARCHITECTURE.md), at job time so rotation applies. The
token is passed to the SDK and not stored in config objects. `provider_options["token"]`
and the constructor argument keep working during a deprecation period, and
`configuration()` and every dump must redact them. Per-tenant provider accounts would need
tenant-scoped secret names (secret design, section 13).

### 4.4 Audit (PLANNED)

`quantum_job_submitted`, `completed`, `failed`, `cancelled`: principal, tenant, backend,
device, execution kind, shots, provider job id, correlation id. No circuit contents by
default (feature values derive from user prompts) and no credentials.

### 4.5 Claiming an integration

| Level | Evidence required |
|---|---|
| implemented | adapter code and unit tests |
| tested on simulator | runs against the vendor's local simulator with the SDK installed |
| tested on hardware | a recorded run on a real device: job id, device, date |

Only the third permits the words "hardware integration". PennyLane starts with its local
device and follows the same levels.

## 5. Track B: quantum machine learning research

Candidate topics: security prompt classification, anomaly detection, risk assessment,
fusion calibration. All are research, PLANNED for Phase 5.

Experiment rules:

- Classical baselines on the **same** data splits, features and metrics, with comparable
  tuning effort. Include a classical kernel matched to the feature count the quantum model
  can use, so a loss or gain from feature reduction is not attributed to quantum.
- State the sample cap: the pipeline can limit quantum training data (`quantum_cap`) and
  features (`quantum_feature_count`). Report both with every comparison.
- Fixed and recorded seeds, several seeds, uncertainty intervals.
- No test-set tuning. Record dataset version, code commit, backend, execution kind, shots,
  runtime and cost.
- Publish negative results. A simulator result says nothing about hardware performance.
- No claim of quantum advantage without evidence that survives these rules.

Promotion into the default pipeline needs a measured benefit over the classical baseline at
acceptable latency, an owner decision, and the failure behaviour in section 3.

## 6. Track C: post-quantum cryptography

This protects Q-Guardian against future quantum attacks on public-key cryptography. It does
not use a quantum computer and does not belong in `q_guardian.quantum`.

| Current use | Quantum relevance | Direction |
|---|---|---|
| JWT signing, HS256 (symmetric) | not broken by Shor's algorithm; Grover affects the margin, so keep a long random key | no PQC change needed; the `kid` key ring gives algorithm agility |
| API keys, SHA-256 of 256-bit random values | same reasoning | no change |
| Password hashes, bcrypt | strength depends on the password | no change |
| TLS (clients, MongoDB, providers) | key exchange and certificates are the exposed part, including "harvest now, decrypt later" | adopt hybrid classical/PQC key exchange when the TLS termination stack supports it |
| Certificates and any future asymmetric signatures (releases, audit records, federation) | exposed | choose algorithms through configuration; migrate with the platform's libraries |

Standards: NIST FIPS 203 (ML-KEM), FIPS 204 (ML-DSA), FIPS 205 (SLH-DSA). Confirm their
status and any newer guidance when this work starts.

Plan (PLANNED): (1) inventory every cryptographic use, library and certificate, including
the deployment's proxy and database; (2) agility: algorithm and key id are data, with
verification of current and previous; (3) enable hybrid TLS where vendors support it and
verify the negotiated group; (4) certificates and signatures as the ecosystem supports
them. **No custom cryptographic algorithms or protocol constructions**; maintained
libraries only. No PQC protection exists in Q-Guardian today and none may be claimed.

## 7. Blueprint

| Step | Change | Files (modify unless "new") | Depends on |
|---|---|---|---|
| A1 (done, TESTED) | failing tests, then fixes for Q-F3 and Q-F4 | `backends/simulator.py` | none |
| A2 (done, TESTED; fallback is not yet recorded in the result, needs A3) | strict hardware selection, visible fallback (Q-F1, Q-F2); existing fallback tests reviewed, not deleted | `backends/manager.py` | none |
| A3 | provenance fields | `data.py`, `fusion/adapters.py`, backends | none |
| A4 (Q-F5, Q-F6 done, TESTED; Q-F10 open) | redaction and backend selection from config (Q-F5, Q-F6); fix Q-F10 | `plugin.py`, `fusion/adapters.py` | none |
| A5 | executor timeout and sanitised errors (Q-F8) | `execution/executor.py` | none |
| A6 | token through SecretManager | `backends/qiskit_backend.py` | secret management steps 1-2 |
| A7 | verified IBM adapter with job lifecycle, off-loop calls, limits, audit (Q-F7, Q-F9) | `backends/qiskit_backend.py`, `pyproject.toml` | A2-A6, job store |
| A8 | PennyLane adapter | new `backends/pennylane_backend.py` | A2, A3 |
| B1 | reproducible comparison harness | new, beside `evaluation/` | A1 |
| C1 | cryptographic inventory | new document | none |

A3, Q-F10 and A5 are the remaining small fixes that need no external account.

Config changes (PLANNED): `QuantumBackendConfig` gains `allow_hardware: bool = False` and
limit fields with conservative defaults. No database change until A7, which uses the job
collection.

Tests: simulator and selection behaviour in `tests/unit/test_quantum_backends.py` and
`tests/unit/test_quantum_execution_plugin.py`. Vendor tests are separate, opt-in, and skip
visibly when the SDK or credentials are absent; a skip is not a pass.

Security acceptance: a hardware-required request never returns a simulator result; an
unsupported circuit or gate raises; no token appears in config dumps, health output, errors
or logs; quantum failure never lowers a classical result.

Integration acceptance: existing quantum tests pass; the framework imports and runs with no
quantum SDK installed; a simulator result is labelled `simulator` through to the report.

## 8. Status

| Item | Status |
|---|---|
| Backend abstraction, local simulator, QML and fusion code | exists (pre-Phase 2) |
| Qiskit Aer and IBM runtime backends | code exists; not exercised here with the SDKs; **no hardware verification** |
| PennyLane | not implemented |
| Q-F1 to Q-F6 | IMPLEMENTED, TESTED; not independently verified |
| Everything else in sections 4, 6 and 7 | PLANNED |
| Quantum advantage | not claimed |
| Post-quantum protection | not implemented, not claimed |

## 9. Trade-offs and what to revisit

| Choice | Gain | Cost | Revisit when |
|---|---|---|---|
| Extend the current abstraction | no duplicate layer, compatible | its circuit type is `Any`, so portability across SDKs is weak | a second vendor SDK is added: decide on a neutral circuit format such as OpenQASM |
| Fail instead of fall back for hardware | honest results | more visible errors | never silently; an explicit caller option may allow simulation |
| No automatic hardware resubmission | no duplicate charges | manual recovery | a provider offers idempotent submission |

## Phase 4 closure notes (angle encoding, limits, sealing of claims)

- **Fixed-function encoding.** `AngleEncodingMap` maps each feature independently from a fixed
  `input_range` (default -3..3, suited to standardised data, clipped) onto `feature_range`. The
  earlier per-sample min/max rescaling made `phi(x)` depend on the other features of the sample
  (every 2-feature vector with the same ordering gave the same circuit). QSVM results produced
  before this change are **not comparable** with results after it.
- **Limitation N2 (clipping).** Values outside `input_range` saturate and lose their order
  (0.27% of N(0,1) values per feature; more for heavy-tailed data). Widen `input_range` in
  `QuantumFeatureMapConfig` if the data is not standardised. Tested in
  `test_quantum_feature_maps.py::TestInputRangeClippingLimitation` and
  `test_quantum_kernels.py`.
- **Resource limits.** Every execution path checks limits before running (Phase 7: Qiskit Aer
  previously checked none, Qiskit Runtime did not bound circuit size, and the local simulator
  accepted zero/negative shots). Local simulator: 24 qubits (256 MiB statevector), 100 000 gates,
  shots >= 1 (above 65 536 capped and reported in `result.shots`). PennyLane: 24 qubits, 10 000
  gates, shots 1..65 536. Qiskit Aer: 24 qubits (or fewer if the backend reports fewer), 100 000
  gates, shots 1..65 536, every circuit of a batch. Qiskit Runtime: device width, 100 000 gates,
  shots 1..device max, checked before submission. Qiskit paths are tested with stand-in circuits
  only (Qiskit not installed). The SWAP-test kernel needs 2n+1 qubits, so at
  most 11 features; the kernel enforces this for any caller (clear error at construction) and the training API schema caps `quantum_feature_count` at 11; the CLI/YAML training config and `scan_service` have no separate cap. Worker threads
  cannot be cancelled after a timeout, which is why the gate cap exists.
- **Degenerate models.** A QSVM trained on one class is flagged `degenerate` and excluded from
  fusion (`is_valid=False`); it still predicts its single class when called directly.
- **Provenance.** Everything here ran on simulators. Qiskit and IBM Runtime hardware paths were
  not executed (Qiskit is not installed in the development environment); no hardware claim is made.

## Scan-to-quantum integration (implemented, opt-in via the trained checkpoint)

Boundary: `ThreatAnalysisPlugin` -> `HybridEvaluatorPromptDetector` -> `HybridEvaluator` ->
`HybridFusionEngine` -> `ScanQuantumProvider` (QSVM). Quantum is present in a scan only when the
loaded checkpoint was trained with `quantum=True`; the shipped `training_xgboost_fix` checkpoint
has no quantum provider, so the default scan is unchanged and classical-only.

- Fixed a real defect found while wiring this: the QSVM is trained on the first
  `quantum_feature_count` standardised features, but inference passed the full 43-feature vector.
  The strict encoder refuses that, so the provider was silently invalid on every call and never
  contributed (`evaluate()` filled its column with 0.0). `ScanQuantumProvider` now slices to the
  trained width. Earlier QSVM provider metrics produced by `evaluate()` after the encoder became
  strict should be treated as unreliable.
- Quantum inference runs in a worker thread (it blocks on simulator jobs) and is bounded by
  `QUANTUM_SCAN_TIMEOUT_S` (20 s). Timeout, backend failure, single-class (degenerate) models and
  malformed output (non-dict results, NaN/inf/out-of-range or non-numeric scores) all become an
  **invalid** prediction: excluded from fusion, never a threat or
  benign signal. The classical providers and rule engine are unaffected.
- Worker threads cannot be cancelled. Quantum scoring uses its own 2-thread pool; a timed-out
  or cancelled job that is still running is counted as abandoned until its thread finishes, and
  once both workers are occupied by abandoned jobs new quantum work is refused immediately
  (invalid prediction) instead of queueing. Jobs that never started are not counted.
- `HybridEvaluator.evaluate()` no longer zero-fills a provider that was excluded: it scores that
  provider on the samples it did score (reporting `scored_samples` / `total_samples`) and omits it
  when it scored none. The cross-validation benchmarks (`evaluation/benchmark.py`,
  `embeddings/benchmark.py`) tolerate an omitted provider and report `folds_scored` /
  `folds_total` for it.
- Error text kept in scan metadata is truncated to 300 characters.
- `/models/status` reports `quantum.active` true only when a loaded scan model has a quantum
  provider.
- Every scan records what the quantum provider did in `result["metadata"]["quantum"]`
  (`used`, `execution_kind`, `backend`, `is_hardware`, `error`) and the per-provider detail in
  `result["metadata"]["ml_detectors"]`. Hardware is never reported unless a backend observed it.
- No claim is made that quantum improves detection: on the repository's own experiments the
  angle-encoding kernel has a classical closed form and did not beat a classical RBF-SVM. Any
  accuracy claim needs a comparative experiment on the current (fixed-function) encoding.
- Tests: `tests/integration/test_scan_quantum_integration.py` (real fit, real scan path, real
  QSVM failures).
