# Q-Guardian QUANTUM Implementation Map

- **Baseline commit:** `2f5ae89`
- **Method:** derived by reading source only (clean snapshot, nothing executed, no packages installed, no app run). Documentation was used only to flag disagreements; every statement below is tied to a source line unless marked **UNVERIFIED** or **DERIVED** (= follows analytically from the cited code but was not run).
- **Source root:** `src/q_guardian/` (all paths below are relative to it). Line numbers refer to the snapshot at the baseline commit.
- The shipped model bundle (`artifacts/training_xgboost_fix/model`) is git-ignored and is NOT in the snapshot, so anything about its contents is **UNVERIFIED** from source.

---

## 0. Executive summary (the 12 facts that matter)

1. The only quantum algorithm wired into the hybrid detector / training / scan path is a **QSVM**: a SWAP-test fidelity kernel evaluated on a **pure-Python numpy statevector simulator**, fed to an sklearn `SVC(kernel="precomputed")`. VQC exists but is reachable only from standalone benchmark/experiment harnesses.
2. Backend is hard-coded to `LocalSimulatorBackend` inside `HybridEvaluator.fit` (`evaluation/pipeline.py:422-426`). There is no kwarg to choose another backend, a noise model, a feature map or a kernel.
3. Feature map is hard-coded to `AngleEncodingMap` (`pipeline.py:427`): one `Ry(theta_i)` per feature, no entanglement, no reps. ZZ / Pauli / Amplitude maps exist but are unreachable from the pipeline.
4. Qubits: `quantum_feature_count` data qubits (default 5, `pipeline.py:287`); the kernel circuit uses `2n+1` (11 for the default). Simulator cap 24 qubits, so n <= 11 (`quantum_kernel.py:67-75`, `simulator.py:26`).
5. Kernel value: `K = clip(2*P(ancilla=0) - 1, 0, 1)` from **shot-sampled** counts (default `quantum_shots=128`), not an exact overlap (`quantum_kernel.py:137-142`). Simulator seed is fixed at `random_state=42`, so the "shot noise" is a fixed stream (DERIVED: effectively a deterministic quantisation; see 7).
6. QSVM score: sklearn SVC (C=1.0, no class weights, no Platt) -> margin `d` -> `softmax([-d, +d])` = `sigmoid(2d)` -> P(threat). Uncalibrated (`qsvm.py:324-362, 366-422`).
7. Hybrid fusion in `HybridEvaluator` is **weighted soft vote** (`WeightedVotingStrategy`), `calibrate=False`, default weights rule 0.15 / isolation-forest 0.10 / random-forest 0.35 / xgboost 0.25 / qsvm 0.15, renormalised over valid providers (`pipeline.py:208-214, 666, 694`; `weighted_voting.py:39-111`). Stacking/Bayesian/etc. are NOT used by the evaluator.
8. Decision threshold: fused score >= 0.5 (`MLConfig.anomaly_threshold`, `ml/config.py:29-34`; `evaluate(threshold=0.5)`, `pipeline.py:751`).
9. **The default scan path executes NO quantum circuit.** `training/config.py:110` and `configs/training.json:32` default `quantum` to `False`; docs state the shipped checkpoint has no QSVM provider (`docs/architecture/QUANTUM_ARCHITECTURE_INTEGRATION.md:316-323`, UNVERIFIED because the bundle is absent). A scan runs quantum only if the loaded checkpoint was trained with `quantum=True`.
10. Failure handling: any QSVM failure/timeout (20 s, `pipeline.py:60`) or degenerate model yields an *invalid* prediction that is excluded from fusion; classical scoring continues. Training-time quantum failure is NOT caught (fit raises).
11. Real hardware: a `QiskitRuntimeBackend` class exists (`backends/qiskit_backend.py:202-421`), but no code converts the dict circuits produced by the feature maps into Qiskit circuits, so it is not usable end-to-end from the pipeline (DERIVED from absence: no `QuantumCircuit(` construction outside backend, grep). Never executed (docs: SDK not installed).
12. Several "quantum config" objects are dead (no consumer): `QuantumFeatureMapConfig.feature_map_depth/entanglement/encoding_type/max_features(non-amplitude)`, all of `QuantumFusionConfig`, `evaluation_shots`, `benchmark_repetitions`, and `KernelHyperparams` in the kernel trainer (section 16).

---

## 1. Which quantum algorithms exist, and which are reachable (Q1)

| Component | Where | Reachable from HybridEvaluator / training / scan? |
|---|---|---|
| **QSVM** (`QSVMModel`) | `quantum/models/qsvm.py:107-577` | **YES** - only quantum model in `HybridEvaluator.fit` (`evaluation/pipeline.py:415-434`), `quantum=True` only. |
| **Quantum fidelity kernel** (`QuantumKernelEstimator`, SWAP test) | `quantum/kernels/quantum_kernel.py:49-207` | YES (via QSVM). |
| `CompositeKernel` (sum/product of kernels) | `quantum/kernels/composite_kernel.py:72-303` | NO (exported, never instantiated by pipeline). |
| **VQC** (`VQCModel`, RY/RZ+CZ ansatz, scipy optimiser, one-vs-rest) | `quantum/models/vqc.py:141-810` | NO from evaluator/training/scan. Used only in `quantum/benchmarking.py:229` and `datasets/experiments.py:284`, `embeddings/integration.py` (via `QuantumTrainer`). |
| `QuantumKernelTrainer` (grid/random search) | `quantum/training/kernel_trainer.py` | NO; and its hyper-parameters are not applied to any kernel (section 16). |
| `QuantumTrainer` | `quantum/training/trainer.py:19-98` | Only `embeddings/integration.py:19,98`; not the evaluator. Just calls `model.train` and a validation accuracy loop. |
| `QuantumInferenceEngine` (fallback chain over models) | `quantum/inference/engine.py:25-302` | NO consumer outside `quantum/`. |
| `QuantumAnalysisPlugin` (backend manager + executor + model registry) | `quantum/plugin.py:42-181` | NO: only imported in `__init__.py` re-exports; never instantiated by the API app (grep: no other reference). |
| `BackendManager` / `CircuitExecutor` | `quantum/backends/manager.py`, `quantum/execution/executor.py` | NO: the kernel calls `backend.execute_circuit` directly (`quantum_kernel.py:185`), bypassing the executor (and its retries/semaphore). |
| Fusion strategies: weighted voting, confidence, stacking, adaptive, bayesian, max_confidence | `quantum/fusion/strategies/__init__.py:25-32` | Only **weighted voting** is used by the evaluator (`pipeline.py:666`). The rest only via `HybridFusionEngine(strategy=...)` called by a researcher or `datasets/experiments.py:68`. |
| Enum values with no implementation | `quantum/enums.py:62-70` (`QNN`, `KERNEL_ESTIMATOR`, `ENSEMBLE`), `enums.py:8-18` (`CUDAQ`, `CUSTOM`, `ibm_quantum` adapter), `enums.py:50-59` (`SPSA`, `ADAM`, `GRADIENT_DESCENT`) | Declared only. `BackendManager.create_default_backend` raises for backend types with no adapter (`manager.py:236-238`); VQC accepts only scipy methods COBYLA/L-BFGS-B/Nelder-Mead/Powell/SLSQP/TNC (`vqc.py:95-102`) despite the module docstring listing SPSA (`vqc.py:20`). |

Not quantum-specific but part of the same ensemble: rule engine, IsolationForest, RandomForest, XGBoost (`pipeline.py:394-413`).

---

## 2. Which backend is used by default; selection; real hardware (Q2)

**In the pipeline (the only path that matters for experiments):** `LocalSimulatorBackend(num_qubits=quantum_feature_count, shots=quantum_shots, seed=random_state)` constructed unconditionally inside `fit` (`evaluation/pipeline.py:422-426`). No parameter selects anything else. The constructor `num_qubits` and `shots` are inert: `_num_qubits` is only reported in `backend_info`/`create_circuit` and `_shots` is never read (`quantum/backends/simulator.py:143-144,172,613`); the circuit size comes from the circuit dict and shots from the caller (`simulator.py:186-202`; kernel passes `self._shots`, `quantum_kernel.py:185`).

**Elsewhere (library level):** `BackendManager.create_default_backend()` (`backends/manager.py:196-243`) selects by `QuantumBackendConfig.backend_type` (default `SIMULATOR`, `quantum/config.py:23-26`):
- `SIMULATOR`/`LOCAL` -> `LocalSimulatorBackend` with noise config (`manager.py:210-223`)
- `QISKIT_AER` -> `QiskitAerBackend` (`manager.py:224-227`)
- `PENNYLANE` -> `PennyLaneBackend` (`manager.py:228-231`)
- `QISKIT_RUNTIME`/`IBM_QUANTUM` -> `QiskitRuntimeBackend` (`manager.py:232-235`)
- anything else -> `BackendNotAvailableError` (`manager.py:236-238`).
Hardware selection is strict: a hardware request never silently falls back to a simulator (`manager.py:114-167`).

**Backend capability matrix (from source):**

| Backend | Circuit input | Engine | Hardware | Notes |
|---|---|---|---|---|
| `LocalSimulatorBackend` | dict circuits (`_from_dict`, `simulator.py:505-524`) | numpy statevector | no (`simulator.py:175`) | default, noise-capable |
| `PennyLaneBackend` (`backends/pennylane_backend.py:64-345`) | dict circuits | `default.qubit` exact probs (`:160-169`), then numpy shot sampling (`:175-176,327-337`) | no (`:122`) | **No `amplitude_init`** (gate table `:41-47`); `cz` phase param ignored (`:316-317`), so a Pauli feature map would differ from the local simulator; circuit width must be <= `config.num_qubits` (default 5, so the 11-qubit SWAP-test kernel needs `num_qubits>=11`, `:154-156`); no noise. |
| `QiskitAerBackend` (`backends/qiskit_backend.py:66-199`) | **Qiskit `QuantumCircuit` objects only** (limit check reads `.num_qubits`, `:51-63`) | AerSimulator | no (`:111`) | Feature maps emit dicts; no dict->Qiskit translator exists -> cannot run the shipped feature maps (DERIVED). |
| `QiskitRuntimeBackend` (`:202-421`) | Qiskit circuits only | IBM Runtime job API | yes, `supports_hardware` only once a backend is observed (`:272`); default device `ibm_brisbane` (`:245`) | Token from `SecretManager` only (`:233-239`). Never run (docs: Qiskit not installed). |

**Real-hardware path:** code exists at class level only. It is not reachable from `HybridEvaluator`, cannot consume the feature-map dict circuits, and every produced result is labelled via `provenance()` (`backends/base.py:97-103`; hardware label only if `supports_hardware`). Conclusion: **no real-hardware experiment can be run without writing a dict->Qiskit circuit translator (source change).**

**Doc/code disagreement:** README (`README.md:235`) and `api/services/analysis.py:52-68,388-396` present Qiskit Aer/Runtime as shipped "available" backends; the console only checks whether the SDK module is importable (`_sdk_installed`), not whether the pipeline could use it.

---

## 3. Is it a simulator? (Q3)

Yes. `LocalSimulatorBackend` (`quantum/backends/simulator.py:120-622`):
- **Pure-Python/numpy dense statevector**, `np.zeros(2**n, complex)` initial `|0..0>` (`:228-232`). Gates applied by reshaping/indexing (`:417-482`).
- **Qubit ordering:** qubit 0 is the most-significant bit of the bitstring key (`:421-425`, `format(idx, f"0{n}b")` at `:248`). The kernel relies on this (`k.startswith("0")` = ancilla qubit 0, `quantum_kernel.py:141`).
- **Gate set:** h x y z rx ry rz cx cz(optional phase, default pi) swap cswap amplitude_init (`:57-65, 345-379`). Unknown gates raise `InvalidCircuitError` (`:378`).
- **Limits:** `MAX_SIMULATOR_QUBITS = 24` (256 MiB), `MAX_SIMULATOR_GATES = 100_000` (`:26-27`, enforced `:526-539`). Shots must be a positive int; capped at 65 536 (`:196-201`).
- **Shots semantics:** the statevector is exact; counts are random samples from `|amp|^2` via `np.random.default_rng(self._seed).choice(2**n, size=shots, p=probs)` (`:241-250`). Every qubit is sampled; the `measurements` list is range-checked but not applied (`:123-130` docstring, `:600-602`). Probabilities returned = counts/total (`:202-204`).
- **Seeding:** a *fresh* generator seeded with the same `seed` per circuit (`:245`; the source's own comment `:242-244` admits the noise is correlated across circuits). With seed=42 (the evaluator's default) all circuits use the same random stream.
  - DERIVED (numpy `Generator.choice` with `p` draws uniforms and bisects the CDF): the ancilla outcome is `U_k < P(ancilla=0)` for the same 128 uniforms `U_k` in every call, so the estimated `P0` is a deterministic, monotone staircase of the exact `P0` with resolution 1/128 (K resolution 2/128 = 0.0156), not independent noise. **UNVERIFIED empirically.**
- **Noise (optional, local only):** `NoiseModel` NONE/DEPOLARIZING/BIT_FLIP/PHASE_FLIP/AMPLITUDE_DAMPING with `NoiseConfig` probabilities (`:30-55`); applied after **every gate to every qubit of the register** (not only the gate's qubits) (`:237-239, 252-343`). Noise RNG is `np.random.default_rng()` **unseeded** (`:274, 296, 312`), so a noisy run is not reproducible even with `seed` set. "Amplitude damping" is a deterministic attenuation of `|1>`-amplitudes plus renormalisation (`:325-343`), not a Kraus-trajectory channel. The evaluator never enables noise (`pipeline.py:422-426`).
- Per-call result metadata includes `circuit_depth` (= number of gates, a sequential count, `:83-106`), `gate_count`, `seed`, `noise_model` (`:216-222`) - but `QuantumKernelEstimator` keeps only `result.probabilities` (`quantum_kernel.py:193`), so none of it survives to any pipeline output.

---

## 4. Feature maps / encodings (Q4)

All in `quantum/feature_maps/`. Emitted circuit is a plain dict `{"num_qubits","gates":[{"type","qubits","params"}],"measurements"}`.

| Map | File | Description | Used by pipeline? |
|---|---|---|---|
| **AngleEncodingMap** (name `angle-encoding`) | `angle_encoding.py:18-118` | one rotation per feature; default gate list `["ry"]`, cycles if several given (`:37,110-112`). Fixed per-feature affine map: clip to `input_range` (-3,3) -> `feature_range` (0, 3.14159) (`:86-106`; defaults `quantum/config.py:64-79`). Strict: more features than qubits raises (`:59-66`). | **YES, the only one** (`pipeline.py:427`) |
| ZZFeatureMap (`zz-feature-map`) | `zz_feature_map.py:18-113` | per layer: `Ry(pi*x_i)` on each qubit then `CZ` on entangling pairs (linear/circular/full). `depth` default 2. **Despite the name it is Ry+CZ, no Hadamard layer, no ZZ-phase `exp(i x_i x_j ZZ)`**; `config` is stored but not used - no normalisation, raw `x*pi` (`:82-101`). | No |
| PauliFeatureMap (`pauli-feature-map`) | `pauli_feature_map.py:127-201` | per layer: `Ry(pi*x_i)` then `CZ(phase = pi*x_i*x_{i+1})` on adjacent pairs; depth default 2; no normalisation. | No |
| AmplitudeEncodingMap | `amplitude_encoding.py:29-130` | divides features by their L2 norm (`:100`) and then loads `amplitude_i = sqrt(f_i/||f||_2)` (`:101-105`); non-negative features only (`:90-92`). Because `sum(amplitude_i^2) = ||f||_1/||f||_2 >= 1` (equal to 1 only for a one-hot vector), the loaded vector is **not unit norm** for general inputs, and the simulator rejects `amplitude_init` unless `norm^2 ~ 1` (`simulator.py:571-577`) (DERIVED, not executed; the docstring `:37-41` describes the sqrt-of-probabilities scheme but the code normalises with the L2 norm first). | No. Additionally **incompatible with the SWAP-test kernel**: the simulator requires `amplitude_init` to act on *all* qubits of the circuit (`simulator.py:550-559`) but the kernel shifts its qubits to `1..n`/`n+1..2n` inside a `2n+1`-qubit circuit (`quantum_kernel.py:159-169`) -> `InvalidCircuitError` (DERIVED). Also unsupported on PennyLane (`pennylane_backend.py:41-47`). |

**Config knobs that exist but are NOT consumed** (grep, no consumer): `QuantumFeatureMapConfig.encoding_type`, `.feature_map_depth`, `.entanglement` (`quantum/config.py:54-66`). Only `normalize_features`, `feature_range`, `input_range` are read (by `AngleEncodingMap`, `angle_encoding.py:87-95`) and `max_features` by `AmplitudeEncodingMap` (`:58`). Reps/depth/entanglement exist only as constructor args of `ZZFeatureMap`/`PauliFeatureMap`.

**What the pipeline actually feeds the map:** the **first 5 of the 43 standardised ML features** (`pipeline.py:416-417`). The 43-vector order is `length, word_count, line_count, token_estimate, entropy, uppercase_ratio, ...` (`ml/feature_pipeline.py:208-236`; 9 stats + 24 keywords + 10 others). So with defaults the QSVM sees only `length, word_count, line_count, token_estimate, entropy`, z-scored by a `StandardScaler` (`pipeline.py:390-392`), clipped to +-3 sigma and mapped to `[0, 3.14159]`.

---

## 5. Number of qubits (Q5)

- Data qubits `n = quantum_feature_count` (`HybridEvaluator.__init__`, `pipeline.py:287`, default **5**); used for the backend, the feature map, and slicing the feature matrix (`pipeline.py:417,422-427`). At inference `ScanQuantumProvider` slices the scaled vector to `n_features = quantum_feature_count` (`pipeline.py:129,481`).
- Circuit qubits per kernel evaluation: `2n + 1` (ancilla + two registers) (`quantum_kernel.py:68, 152-155`) = **11 for the default**.
- Limits: estimator refuses `2n+1 > backend.max_circuit_qubits` -> max **n = 11** on the local simulator (limit 24, `simulator.py:26,150-152`; check `quantum_kernel.py:67-75`). Only enforced if the backend exposes `max_circuit_qubits` (local and PennyLane do; Qiskit backends do not).
- API schema caps `quantum_feature_count` to 1..11, `quantum_shots` <= 100 000, `quantum_cap` <= 1000 (`schemas/product.py:14-17,60-64`). **CLI / JSON config / direct constructor have no such cap** (`training/config.py:110-113`; docs concur `QUANTUM_ARCHITECTURE_INTEGRATION.md:309-310`).
- Config model allows `QuantumBackendConfig.num_qubits` up to 100 (`quantum/config.py:27`) - not enforceable by the simulator.
- Cost scaling: training needs `n_train*(n_train+1)/2` circuit simulations (`quantum_kernel.py:115-121`); each scan prompt needs one circuit per support vector (`qsvm.py:374-377`). Each circuit is a dense `2^(2n+1)` simulation (2048 amplitudes at n=5).

---

## 6. Circuit depth and gate structure of the map actually used (Q6)

**Feature map (AngleEncodingMap, n qubits):** n gates, `Ry(theta_i)` on qubit i, `theta_i = 0 + (clip(z_i,-3,3)+3)/6 * 3.14159`. **No entanglement, no reps/repetitions, depth 1.** (`angle_encoding.py:108-118`). Resulting state is a product state `⊗_i (cos(theta_i/2)|0> + sin(theta_i/2)|1>)`.

**Kernel circuit built per K(x1,x2)** (`quantum_kernel.py:147-182`), total qubits `2n+1`, ancilla = qubit 0:
1. `Ry(theta_i(x1))` on qubit `1+i`, i = 0..n-1 (register A)
2. `Ry(theta_i(x2))` on qubit `1+n+i` (register B)
3. `H` on qubit 0
4. `CSWAP(0, 1+i, 1+n+i)` for i = 0..n-1
5. `H` on qubit 0

For n = 5: 5 + 5 + 1 + 5 + 1 = **17 gates** (`3n+2`), on 11 qubits. Hard-coded estimate in `get_circuit_info()`: `depth = 2n+3 = 13`, `gate_count = 3n+2 = 17` (`quantum_kernel.py:195-203`). True critical-path depth with parallel single-qubit layers is `n+3 = 8` (DERIVED). The simulator's reported `circuit_depth` is just the gate count (`simulator.py:83-106`). None of these values are surfaced by any scan/evaluate output.

**DERIVED analytic consequence:** because the encoding is a product of single-qubit `Ry` states, the ideal kernel is `K(x,x') = ∏_i cos^2((theta_i - theta'_i)/2)` - a separable, classically-computable kernel (no entanglement, no data re-uploading). The SWAP test measures it exactly in the infinite-shot limit. This is directly relevant to any "quantum advantage" claim for the default configuration: **there is no entangling feature map in the shipped pipeline**.

(For comparison, if ZZ/Pauli maps were swapped in: per layer `n` Ry then `n-1` (linear) CZ gates, repeated `depth` (default 2): `ZZFeatureMap.depth=2, n=5` -> 2*(5+4)=18 gates (`zz_feature_map.py:85-94,103-113`). Not reachable via the evaluator.)

---

## 7. Quantum kernels and how K is computed (Q7)

- **`QuantumKernelEstimator`** (`quantum_kernel.py:49-207`): `K(x1,x2) = |<phi(x1)|phi(x2)>|^2`, estimated by a **SWAP test**, **not** an exact statevector overlap and not a Hadamard test.
  - `P(ancilla=0) = (1 + |<phi(x1)|phi(x2)>|^2)/2`; the code sums sampled probabilities of all keys starting with `"0"` and returns `K = clip(2*P0 - 1, 0, 1)` (`:137-142`). Clipping at 0 biases near-orthogonal pairs upward (DERIVED).
  - Shots: `shots` ctor arg (default 4096, `:60-66`); the evaluator passes `quantum_shots` (default 128, `pipeline.py:428-432`). Std of `K` for `shots=128` at worst case (P0=0.5) is `2*sqrt(0.25/128) = 0.088` if the draws were independent (DERIVED; but see section 3: with the fixed seed they are not independent).
  - Cache: unbounded dict keyed by `(tuple(x1), tuple(x2))` (`:85, 127-144`); ordered pair, so `K(a,b)` and `K(b,a)` are separate samples.
  - Async bridge: a process-wide background event loop thread runs the async backend (`:24-46, 184-193`); per-circuit timeout = ctor `timeout_s`, else `backend._config.timeout_seconds`, else 30 s (`:79-83`, local simulator has no `_config` -> 30 s); raises `CircuitTimeoutError` (`:188-192`).
  - Symmetric matrix computes the upper triangle only (`:115-121`); the diagonal `K(x,x)` evaluates to exactly 1 under the SWAP test (identical states) - DERIVED.
- **`CompositeKernel`** (`composite_kernel.py:72-303`): weighted sum or product of component kernels, optional normalisation and PSD conditioning. Notes: `__init__` is defined twice (`:87` and `:116`; the second wins); `weights` are described as L1-normalised in the docstring but are stored raw (`:145-158`); conditioning applies only inside `compute_kernel_matrix` (`:271-278`), not in `evaluate`. Not used by the pipeline.
- `QSVMModel` adds its own PSD conditioning of the *training* kernel (eigenvalue floor 1e-12, ridge 1e-10, symmetrise) before fitting (`qsvm.py:55-104, 288-307`), but inference uses raw (unconditioned) `kernel.evaluate` values (`qsvm.py:374-377`) - a small train/inference mismatch.

---

## 8. From quantum output to a prediction/score (Q8)

QSVM (`qsvm.py`):
1. Train: raw kernel matrix -> optional PSD conditioning -> **`sklearn.svm.SVC(C=self._C, kernel="precomputed")`** fitted per positive class on the conditioned matrix (`:324-349`). `C=1.0`, no `class_weight`, `probability=False` (no Platt scaling), `random_state` stored but unused (`:140-150`, grep: only saved/loaded). Binary case: positive class = `classes[1]` (`:338`). Support vectors are pruned to non-zero duals (`:351-362`).
2. Inference: kernel row `k(x, sv_j)` evaluated by fresh circuits for every support vector (`:374-377`), `decision d = dual_coef @ k_row + intercept` (`:379`), binary scores `{class0: -d, class1: +d}` (`:391-392`).
3. `predict` returns `softmax` of the two scores (`:404-409`): `P(class1) = sigmoid(2d)`; the docstring itself says "not calibrated; Platt scaling recommended" (`:404`).
4. `QuantumModelProvider` (`quantum/fusion/adapters.py:299-458`) converts that to a `ThreatPrediction`: risk = `1 - P("0")` (`:409-418`; the QSVM's own `risk_score` field from `predict_quantum`, `qsvm.py:435`, is ignored when probabilities exist), label `threat` if risk >= 0.5 else `benign` (`:441-443`), confidence = max(risk, 1-risk) (`:447`).
5. Calibration: none. The evaluator calls `fusion.fuse(..., calibrate=False)` (`pipeline.py:694`); `ConfidenceCalibrator(method="none")` is the engine default anyway (`fusion/engine.py:50`).

VQC (not in pipeline): `P(qubit0 = 1)` after encode+ansatz is the threat probability; ansatz per layer `Ry,Rz` on each qubit then linear `CZ`, plus a final `Ry` layer; param count `L*2n + 2n`; defaults `num_layers=2`, `COBYLA`, `max_iterations=200`, `shots=1024` (`vqc.py:165-181, 307-345, 366-378, 444`). Early stopping args are stored but never used (`vqc.py:178-194`, grep).

---

## 9. Classical <-> quantum interaction in `HybridEvaluator` (Q9)

`evaluation/pipeline.py:282-485`:
1. One shared feature vector: `vector(text)` = normalize -> `PromptFeatureExtractor` -> `MLFeatureProvider` 43 features (`:354-361`) [+ optional semantic embedding, off by default `:293`]. A single `StandardScaler` fitted on the training set (`:390-392`).
2. Classical models (IsolationForest, RandomForest, XGBoost) train on all scaled features (`:394-413`). Rule engine is a provider on the raw text (`:444-450`).
3. QSVM trains on the **first `quantum_feature_count` scaled columns** only, optionally on the first `quantum_cap` rows (`:415-434`). **`quantum_cap` truncates `q_x[:cap]` without shuffling or stratification** (`:419-421`), so a sorted training set can produce a single-class QSVM (which is then flagged degenerate and excluded at scan time, `adapters.py:392-407`).
4. At inference each provider is called independently with the same scaled vector (`:690-694`); `ScanQuantumProvider` slices to the trained width (`:129`), runs in a 2-worker thread pool with a 20 s deadline (`:60-78,139-172`). There is no information flow between classical and quantum models other than the fusion vote: the QSVM does not consume classical outputs, and classical models do not consume quantum output.
5. Checkpoint compatibility gate: a QSVM whose feature-map config lacks a field added later (e.g. `input_range`) is refused with `quantum_status = incompatible` rather than migrated (`:228-248, 471-485`).

---

## 10. How the hybrid decision is computed (Q10)

`_build_fusion` always creates `HybridFusionEngine(strategy=WeightedVotingStrategy())` (`pipeline.py:661-670`) and registers each provider with its weight (`DEFAULT_PROVIDER_WEIGHTS`, `:208-214`: rule-engine 0.15, isolation-forest 0.10, random-forest 0.35, xgboost 0.25, qsvm 0.15; overridable via `provider_weights` kwarg `:291,307-309`).

`WeightedVotingStrategy.fuse` (`quantum/fusion/strategies/weighted_voting.py:39-111`):
- keep valid predictions only (`strategies/base.py:126-128`),
- `p_class = sum_i w_i * p_i(class) / sum_i w_i` over valid providers (`:55-86`) - weights are **renormalised over whoever is valid**, so an excluded QSVM silently re-distributes its 0.15 to the others (`:85-87`),
- fused `risk_score = p_threat` (`:95,101`), fused label = argmax class, fused `confidence = max p`.

Per-provider risk definitions (`fusion/adapters.py`): rule engine = sum of severity weights {info .1, low .2, medium .5, high .8, critical 1.0} capped at 1 (`:23-29, 64-71, 129`); IsolationForest = `clip(0.5 - decision_function)` (`ml/models/anomaly.py:121-122, 164-166`) used as-is (`adapters.py:207-227`); RF/XGB = `1 - P("benign")` (`adapters.py:236-247`); QSVM as in section 8.

**Not used by the evaluator, though documented/configured as defaults:** `StackingFusionStrategy` (engine default, `engine.py:49`; README/`docs/12` "default fusion strategy"), `QuantumFusionConfig` weights 0.3/0.5/0.2 and `strategy=STACKING` (`quantum/config.py:162-193`; no consumer), Bayesian/adaptive/confidence/max-confidence (only through direct `HybridFusionEngine` use; `set_strategy`/`fuse(strategy_name=...)`, `engine.py:123-149,153-226`).

---

## 11. Confidence and final decision (Q11)

**In the evaluator (`evaluate`, `score_texts`):** the output is the continuous fused threat score; the binary decision is applied only in metrics: `y_pred = score >= threshold`, default `threshold=0.5` (`pipeline.py:751`, `evaluation/metrics.py:197`).

**In the live scan** (`ml/detectors/hybrid_evaluator.py:154-230`):
- `risk_score = round(clip(fused, 0, 1), 4)` (`:181-182`).
- `confidence` = **weighted share of providers whose own (risk >= threshold) decision agrees with the fused decision** (`:232-258`); explicitly "not a calibrated probability" (`:243-244`). Threshold = `MLConfig().anomaly_threshold = 0.5` (`:83`, `ml/config.py:29-34`).
- A `PromptFinding` (category `UNKNOWN`) is emitted only if `risk_score >= 0.5`, severity banded HIGH >= 0.85, MEDIUM >= 0.65, else LOW (`:200-222, 260-271`).
- `InferenceEngine.run` averages detector `risk_score`s that are > 0 (`ml/inference/engine.py:110-111, 135`) and sets `metadata["ml_risk_score"]`.
- **The final ALLOW/WARN/REVIEW/BLOCK decision is NOT a threshold on the fused score.** It is the rule-style cascade over all findings: any CRITICAL -> BLOCK; >=2 HIGH -> BLOCK; 1 HIGH -> REVIEW; >=1 MEDIUM -> WARN; else ALLOW (`security/decision.py:90-105`). The ML finding contributes only through its severity band. The reported scan `risk_score` is `min(1, 1.2 * mean(severity_weight * finding.confidence))` over findings (`decision.py:123-156`), not the fused score. Then the policy engine may only escalate (`api/services/analysis.py:254-284`); the fused score is passed to policy as `ml_risk_score` (`:327-351`).

---

## 12. Failure / timeout behaviour (Q12)

Scan/evaluate path (all non-fatal; quantum is dropped, not guessed):
- **Timeout:** `ScanQuantumProvider` waits `QUANTUM_SCAN_TIMEOUT_S = 20.0` (`pipeline.py:60,155`); on expiry returns an invalid prediction `"quantum inference timed out after 20.0s"` (`:169-172`). A finished-late result is still used (`:160-168`).
- **Thread accounting:** worker threads cannot be cancelled; pool of 2 (`QUANTUM_SCAN_WORKERS`, `:73-74`); timed-out running jobs are counted as abandoned (`:174-185`); when both workers are abandoned, new calls are refused immediately as invalid `"quantum workers are busy"` (`:132-136`).
- **Batch fairness:** during `evaluate`/`score_texts`, a semaphore admits quantum calls only as fast as workers exist (`:80-97, 122-126`) so the timeout bounds execution, not queueing.
- **Backend/exception inside prediction:** caught in `QuantumModelProvider.predict` -> invalid, `error_message=str(exc)` (`adapters.py:356-366`). `HybridFusionEngine._collect_predictions` also wraps any provider exception (`engine.py:236-255`).
- **Malformed numbers (NaN/inf/out of [0,1]/non-numeric):** invalid (`adapters.py:272-296, 368-376`). **No decision / "unknown" class:** invalid (`:382-390`). **Single-class (degenerate) QSVM:** invalid (`:392-407`; flagged at `qsvm.py:223,421,443`).
- **Fusion:** invalid predictions are dropped before voting (`base.py:126-128`) and recorded in `fused.metadata["excluded_providers"]` (`engine.py:206-212`). If *every* provider is invalid the fused result is empty (`risk 0.0`, label `unknown`, `weighted_voting.py:46-47,113-126`). A strategy exception yields an `unknown` fused prediction (`engine.py:185-202`).
- **Surfacing:** per-provider `{provider_id,is_valid,execution_kind,backend,is_hardware,error}` list (`pipeline.py:701-736`), excluded reasons truncated to 300 chars (`:61-67`); a warning log per exclusion (`:737-743`).
- **Partial scoring in `evaluate`:** a provider is scored only on samples it produced; result carries `scored_samples`, `total_samples`, `exclusion_reasons`; no 0.0 is invented (`:791-821`). An incompatible QSVM yields `{scored_samples: 0, exclusion_reasons}` (`:823-831`).
- **Detector level:** if the model bundle cannot load, the detector returns risk 0 / confidence 0 with `metadata.status = "unavailable"` and a reason (`ml/detectors/hybrid_evaluator.py:166-178`); `InferenceEngine` swallows detector exceptions (`ml/inference/engine.py:114-115`); `ThreatAnalysisPlugin` swallows ML errors and continues rule-only (`ml/plugin.py:222-223`).
- **Where it is NOT caught:** (a) quantum **training**: `fit` has no try/except around `qsvm.train` (`pipeline.py:433-434`); a kernel timeout (`CircuitTimeoutError`, 30 s/circuit, `quantum_kernel.py:188-192`) or an `EncodingDimensionError` for `quantum_feature_count > 11` (`:67-75`) aborts the whole fit/training job. (b) A hardware request never falls back to simulation (`manager.py:146-167`).

---

## 13. What is exposed vs. not exposed; public entry points (Q13)

### 13.1 Exposed through supported interfaces
- **`HybridEvaluator.evaluate(dataset, threshold=0.5, include_providers=None)`** (`pipeline.py:749-837`) returns, per provider and `"fusion"`: `detection_metrics` (accuracy/precision/recall/F1/MCC/ROC-AUC/PR-AUC/calibration, `evaluation/metrics.py:175-211`), `scored_samples`, `total_samples`, `exclusion_reasons`; plus `"scores"`: one row per sample with every provider's continuous risk (incl. `qsvm`), `fusion`, `label`, `text` (`:833-836`).
- `HybridEvaluator.score_texts(texts) -> list[float]` (fused only, `:613-627`); async `score_text_details(text) -> {provider: risk, "fusion": ...}` (`:629-645`); async `score_text_report(text) -> (scores, provider_report)` where each report entry has `provider_id, is_valid, execution_kind, backend, is_hardware, error` (`:647-657, 701-736`).
- `evaluator.quantum_status` = `{"state": active|absent|incompatible, "reason"}` (`:471-485`); `provider_ids()`, `provider_weights`.
- **Scan API** (`POST /api/v1/analysis/scan`): whole analysis payload returned (`api/v1/endpoints/analysis.py:29-47,78-85`), including `metadata.quantum` = `{used, execution_kind, backend, is_hardware, error}` only when a qsvm provider entry exists (`ml/plugin.py:30-46, 216-221`) and `metadata.ml_detectors["hybrid-evaluator"]` = `{status, model, fused_score, threshold, provider_ids, provider_weights, per_provider_scores, providers[], excluded_providers[]}` (`hybrid_evaluator.py:187-198`).
- **Console/health:** `GET /api/v1/console/models` -> `quantum.active`, `quantum.model_status`, `fusion_strategies`, SDK-installed flags (`api/services/analysis.py:374-421`; endpoint `api/v1/endpoints/console.py:53-67`); detector `health()` exposes quantum state (`hybrid_evaluator.py:273-299`).
- **Dataset-level scans** (`/api/v1/scans`, `api/services/scan_service.py`): per-provider metrics, `partial_scoring`, `quantum_status` (`:138-139,152-161,181-182,392-393`). Training runs record the `model` block incl. `quantum` bool (`training_service.py:81-86`), `params.json` and `training_config.json` persist `quantum_shots`, `quantum_feature_count`, `quantum_cap` (`pipeline.py:504-518`).
- **UI:** scan history shows quantum-not-used note (`ui/static/js/views/scan_history.js:33-35,149`); "Quantum" view lists backends/fusion strategies only (`ui/static/js/views/quantum.js:20-61`) and states it is "not part of the default scan path" (`:46,50`; `pipeline.js:34`).

### 13.2 NOT exposed by any supported interface (would require code access)
| Internal | Why not exposed |
|---|---|
| Quantum feature vector actually encoded (the 5 scaled/clipped columns, the `theta_i` angles) | internal to `ScanQuantumProvider`/`AngleEncodingMap.encode`; only the full unscaled vector is reachable via public `HybridEvaluator.vector(text)`/`feature_matrix(texts)` + public attribute `scaler` (`pipeline.py:354-377`), the slicing/clip/affine map must be reproduced by hand. |
| Kernel matrix | stored in private `QSVMModel._kernel_matrix` (`qsvm.py:162,284`), absent from `save()` (`:518-541`) and from all outputs. A *fresh* matrix can be recomputed via public `qsvm.kernel.compute_kernel_matrix(x1, x2=None)` (`quantum_kernel.py:103-123`) - but it is a new sample, not the trained one (cache aside). Conditioning diagnostics are public: `qsvm.conditioning_diagnostics` (`qsvm.py:261-263`). |
| Measurement counts / probabilities of the ancilla | `CircuitResult.counts` produced by `backend.execute_circuit` (`simulator.py:209-223`) but dropped by the estimator (`quantum_kernel.py:193`). Only reachable by calling the backend yourself. |
| Circuit depth / gate count | `kernel.get_circuit_info()` is a public method but returns a formula (`quantum_kernel.py:195-203`); the simulator's `circuit_depth` metadata is the gate count and is discarded. Not in any API/result. |
| Shot count at runtime | `evaluator.quantum_shots` attribute and `params.json`/benchmark `config.evaluator.quantum_shots` (`evaluation/benchmark.py:105-111`); the kernel's `_shots` is private (`quantum_kernel.py:78`). Not in scan responses. |
| Simulator seed, noise state | private (`simulator.py:145,148`); not recorded in any artifact except `CircuitResult.metadata.seed`. |
| Raw SVM margin `d`, support-vector indices | recoverable only via `qsvm.predict()` `scores` (`qsvm.py:414-422`, rounded to 4 dp) or `qsvm.support_vectors`/`support_labels`/`bias` properties (`:240-251`); not in scan output (scan shows only `1 - P(benign)`). |
| Per-prompt kernel row / latency | not recorded. |

### 13.3 Public Python entry points a researcher can call without editing source

```python
HybridEvaluator(*, quantum: bool = True, quantum_shots: int = 128,
                quantum_feature_count: int = 5, quantum_cap: int | None = None,
                n_estimators: int = 50, contamination: float = 0.2,
                provider_weights: dict[str, float] | None = None,
                random_state: int = 42, use_semantic_embedding: bool = False,
                embedding_model_name: str = "sentence-transformers/all-MiniLM-L6-v2",
                rf_n_estimators: int | None = None, xgb_n_estimators: int | None = None)
# evaluation/pipeline.py:282-297 ; also exported from q_guardian.evaluation (evaluation/__init__.py:37,52)
.fit(texts: list[str], labels: list[int]) -> None                       # :381
.evaluate(dataset, threshold: float = 0.5, include_providers: set[str] | None = None) -> dict   # :749
.score_texts(texts) -> list[float]                                      # :613 (uses asyncio.run)
async .score_text_details(text) / .score_text_report(text)              # :629 / :647
.save_state(directory) / HybridEvaluator.load_state(directory, *, trusted_root=None, require_integrity=False)  # :489 / :557
```
Note `evaluate`/`score_texts` call `asyncio.run` (`:627, 781`), so they fail inside an already-running loop (e.g. a notebook) - use a thread or an async wrapper (observation).

Other public constructors usable standalone (all exported from `q_guardian.quantum`, `quantum/__init__.py:65-97`):
```python
LocalSimulatorBackend(num_qubits: int = 5, shots: int = 1024, seed: int | None = None,
                      noise_config: NoiseConfig | None = None)        # simulator.py:136-148
NoiseConfig(model=NoiseModel.NONE, depolarizing_prob=0.0, bit_flip_prob=0.0,
            phase_flip_prob=0.0, amplitude_damping_prob=0.0)           # simulator.py:39-55
AngleEncodingMap(num_qubits: int = 5, config: QuantumFeatureMapConfig | None = None,
                 rotation_gates: list[str] | None = None)              # angle_encoding.py:29-37
ZZFeatureMap(num_qubits: int = 4, depth: int = 2, entanglement: str = "linear", config=None)   # zz_feature_map.py:30-36
PauliFeatureMap(num_qubits: int = 4, depth: int = 2, config=None)      # pauli_feature_map.py:135-140
AmplitudeEncodingMap(num_qubits: int | None = None, config=None)       # amplitude_encoding.py:47-51
QuantumKernelEstimator(feature_map, backend, shots: int = 4096, timeout_s: float | None = None)   # quantum_kernel.py:60-66
CompositeKernel(kernels, operation="sum", weights=None, normalize=False, psd_validation=True,
                kernel_ridge=1e-10, eigen_floor=1e-12, name=None)      # composite_kernel.py:116-126
QSVMModel(kernel, feature_map, name="qsvm", version="1.0.0", C=1.0, kernel_ridge=1e-10,
          eigen_floor=1e-12, psd_validation=True, random_state=42)     # qsvm.py:130-141
VQCModel(feature_map, backend, num_layers=2, name="vqc", version="1.0.0", optimizer="COBYLA",
         max_iterations=200, init_strategy="deterministic", init_seed=42, init_scale=0.1,
         class_weights=None, early_stopping_patience=None, early_stopping_min_delta=1e-4,
         shots=1024)                                                    # vqc.py:165-181
QuantumFeatureMapConfig(encoding_type=ANGLE, feature_map_depth=2, entanglement="linear",
         feature_range=(0.0, 3.14159), input_range=(-3.0, 3.0), normalize_features=True, max_features=32)   # config.py:49-79
```
Then `qsvm.train(x, y)`; `await qsvm.predict(features)`; `qsvm.kernel.compute_kernel_matrix(...)`; `backend.execute_circuit(circuit_dict, shots=...)` gives raw counts. A standalone experiment (custom feature map + custom backend/noise + shot count + kernel matrix inspection) is therefore possible **without** the HybridEvaluator.

Also public: `DetectionBenchmark(evaluator_kwargs=None).run(dataset, k=5, seed=42, threshold=0.5, ablate=True, progress=None)` (`evaluation/benchmark.py:73-84`) - K-fold CV and per-provider ablation (ablation loops over `ALL_PROVIDERS` incl. `qsvm`, `:188-199`); `QuantumBenchmark(BenchmarkConfig(num_qubits=4, shots=1024, seed=42, test_size=0.3, n_seeds=5, cv_folds=5, n_jobs=1, include_vqc=True, confidence_level=0.95)).run(X, y, include_vqc=True, seeds=None)` (`quantum/benchmarking.py:77-87,471-526`); CLI `q-guardian benchmark [--no-quantum] [--k] [--seed] ...` (`cli.py:538-549`; **quantum defaults ON here**, `:358`, whereas `model train` defaults to quantum OFF).

REST (opt-in training of a quantum-enabled bundle): `POST /api/v1/training` accepts `quantum`, `quantum_shots` (1..100000), `quantum_feature_count` (1..11), `quantum_cap` (1..1000) (`schemas/product.py:60-64`; `api/v1/endpoints/training.py:60-90`; overrides applied `training_service.py:240-249`). The API does not accept feature map, backend, seed for the quantum path, kernel type, `C`, or noise.

---

## 14. What a NORMAL single-prompt scan uses (Q14)

Flow of `POST /api/v1/analysis/scan`:
1. `analysis.py:55-85` -> `AnalysisService.scan` (`api/services/analysis.py:220-325`) -> `ThreatAnalysisPlugin.scan_prompt` (`ml/plugin.py:166-240`): normalise, validate, feature extraction, rule engine, then ML inference only if a detector is registered (`:203-208`), then `SecurityDecisionEngine.decide` (`:226`), then policy (`analysis.py:254-284`), persistence and audit.
2. The ML detector is registered at service construction only if `MLConfig().enabled` (default `True`, no env override, plain `BaseModel`, `ml/config.py:19`) **and** the file pair `<artifacts_root>/artifacts/training_xgboost_fix/model/{hybrid_evaluator.joblib,params.json}` exists (`api/services/analysis.py:167-198`, `ml/detectors/hybrid_evaluator.py:40-55,108-116`). Artifacts are git-ignored (`.gitignore:65`), so a fresh checkout has **no ML detector at all** and the scan is rule-only.
3. When the bundle exists, the detector loads it lazily (`hybrid_evaluator.py:118-152`) and calls `score_text_report` (`:180`).

**Does the default scan execute any quantum circuit? No, by default.** A circuit is executed in a scan only if the loaded checkpoint contains a `qsvm` provider, which requires it to have been trained with `quantum=True` (`pipeline.py:415-434`, `:480-485`). The product default for training is `quantum=False` (`training/config.py:110`, `configs/training.json:32`, `training_service.py` override only when set). Docs state the shipped `training_xgboost_fix` checkpoint has no quantum provider (`docs/architecture/QUANTUM_ARCHITECTURE_INTEGRATION.md:316-323`; `docs/26_P0.3_Runtime_ML_Integration_Report.md:205`) - **UNVERIFIED from source** because the bundle is not present. If a quantum-trained checkpoint is dropped into that path, each scan runs **one 11-qubit simulation per support vector** inside a worker thread under a 20 s deadline.

Quantum used **only in training/evaluation/benchmarking**: `HybridEvaluator.fit/evaluate`, `DetectionBenchmark` (CV default `quantum=True`, `evaluation/benchmark.py:106`, `cli.py:358`), `scan_service` `model_eval`/`cv` dataset scans (`scan_service.py:117-165, 248-265`), `QuantumBenchmark`, `datasets/experiments.py`.

---

## 15. Every configurable knob for quantum experiments (and where)

| Knob | Where set | Default | Notes |
|---|---|---|---|
| Quantum on/off | `HybridEvaluator(quantum=)` `pipeline.py:285`; `ModelConfig.quantum` `training/config.py:110`; API `quantum`; CLI `benchmark --no-quantum` | evaluator `True`; training config `False` | different defaults by entry point |
| Shots | `quantum_shots` `pipeline.py:286` / `ModelConfig` `config.py:111` / API (<=100 000) / `QuantumKernelEstimator(shots=4096)` | 128 (pipeline) / 4096 (raw estimator) / 1024 (`QuantumBenchmark`, but **not forwarded to the kernel**: `benchmarking.py:170` builds `QuantumKernelEstimator(feature_map, backend)` -> 4096, while `shot_count=self.config.shots` reports 1024, `:208`) | reported shots can differ from used shots in the benchmark |
| Data qubits | `quantum_feature_count` `pipeline.py:287` / API <=11 | 5 | circuit qubits = 2n+1 |
| Training subset | `quantum_cap` `pipeline.py:288` / API <=1000 | None | first-N, unstratified |
| Seed | `random_state` `pipeline.py:292` (-> simulator seed `:425`) | 42 | in the evaluator it seeds only the quantum simulator (RF/IF use `MLConfig.random_state`, `ml/models/classifier.py:115`); `QSVMModel.random_state` unused; `TrainingPipelineConfig.seed` is forwarded as `random_state` (`training/config.py:181`); `DetectionBenchmark.run(seed=)` seeds fold generation only |
| Feature map | **none in pipeline** (hard-coded `pipeline.py:427`) | angle/Ry | ZZ/Pauli/Amplitude only standalone |
| Entanglement | `ZZFeatureMap(entanglement=)` only (`zz_feature_map.py:34`); `QuantumFeatureMapConfig.entanglement` is dead | linear | angle map has none |
| Reps / depth | `ZZFeatureMap/PauliFeatureMap(depth=2)`, `VQCModel(num_layers=2)`; `QuantumFeatureMapConfig.feature_map_depth` dead | - | not reachable from evaluator |
| Kernel type | none in pipeline (hard-coded `QuantumKernelEstimator`, `pipeline.py:428`); `CompositeKernel` standalone | SWAP-test fidelity | |
| Backend / noise | none in pipeline (hard-coded `LocalSimulatorBackend`, no noise, `pipeline.py:422`); standalone `LocalSimulatorBackend(noise_config=)`, `QuantumBackendConfig.noise_*` via `BackendManager` (`quantum/config.py:41-46`) | none | noise RNG unseeded |
| Angle scaling | `QuantumFeatureMapConfig.input_range/feature_range/normalize_features` (only via a custom `AngleEncodingMap(config=...)`) | (-3,3) -> (0, 3.14159) | |
| SVM `C`, conditioning | `QSVMModel(C, kernel_ridge, eigen_floor, psd_validation)` | 1.0, 1e-10, 1e-12, True | not reachable from evaluator |
| Fusion weights | `provider_weights` `pipeline.py:291`, `ModelConfig.provider_weights` | 0.15/0.10/0.35/0.25/0.15 | evaluator-wide, also used for ablation sets |
| Fusion strategy | none in evaluator (hard-coded weighted voting, `:666`); standalone `HybridFusionEngine.set_strategy` | weighted_voting (evaluator) / stacking (engine) | |
| Decision threshold | `evaluate(threshold=)`, `EvalConfig.threshold`, scan `MLConfig.anomaly_threshold` | 0.5 | scan threshold is a constant `MLConfig()` default |
| Quantum inference timeout / workers | module constants `QUANTUM_SCAN_TIMEOUT_S=20.0`, `QUANTUM_SCAN_WORKERS=2` (`pipeline.py:60,73`) | 20 s / 2 | `timeout_s` default bound at function definition (`:115`), so monkey-patching the constant does not change the default |
| Kernel circuit timeout | `QuantumKernelEstimator(timeout_s=)` | 30 s | |
| Ablation | `evaluate(include_providers=)`, `DetectionBenchmark.run(ablate=)` | all | |

---

## 16. Things that would force a researcher to modify source

1. **Choose a feature map, kernel, backend, noise model, SVM `C`, or fusion strategy inside `HybridEvaluator`** - all hard-coded in `fit`/`_build_fusion` (`pipeline.py:422-434, 666`). Workarounds without editing files: subclass and override `fit` (precedent: `ModeHybridEvaluator`, `embeddings/fusion.py:208-236`) or build a `QSVMModel` yourself, assign `evaluator.qsvm`, and call the private `_setup_providers()` (`pipeline.py:438`). Note the checkpoint-compat check inspects the map's pydantic `_config` (`:228-248`).
2. **Use a real/other-SDK backend**: needs a dict->Qiskit circuit translator (none exists) and, for Aer/Runtime, SDK installs outside the default dependencies (`pyproject.toml:54-62`; Runtime is in no extra per docs).
3. **Inspect kernel matrices, shot counts, counts, depth per prompt**: not returned by any API (section 13.2); requires calling backend/kernel directly.
4. **Change the 20 s timeout / 2-worker pool**: constants/default-argument bound at import (`pipeline.py:60,73,115`).
5. **Amplitude encoding with the SWAP kernel**: fails against the simulator's `amplitude_init` all-qubits rule (section 4).
6. **Independent shot noise** (rather than the fixed seeded stream): the simulator reseeds per circuit (`simulator.py:245`); needs `seed=None` which the evaluator does not expose (`random_state` is always passed, `pipeline.py:425`).
7. **Kernel hyper-parameter search**: `QuantumKernelTrainer` records `KernelHyperparams` (`feature_map_reps`, `entanglement`, `depth`, `shots`, `regularization`, `optimizer`, `learning_rate`, ...) but never applies them: `train_kernel` just calls `kernel.compute_kernel_matrix` (`kernel_trainer.py:271-273`) and `cross_validate` ignores `hyperparams` (`:299-351`; scores differ only through an unseeded `np.random.permutation`, `:308`). Searching "feature-map reps" therefore changes nothing.
8. **Reproducing the exact training kernel**: not persisted (`qsvm.py:518-541`); `_train_X`/support vectors are persisted, so the matrix must be recomputed (with the same seed the staircase noise reproduces, DERIVED).
9. **`quantum/benchmarking.py` / `datasets/experiments.py` harnesses**: `QuantumBenchmark._run_qsvm` passes the full feature vector, not a `num_qubits` slice (`benchmarking.py:167-180`), so inputs wider than `num_qubits` raise from the strict encoder. `datasets/experiments.py:run` references `self.config.seed_offset` (not a field of `ExperimentConfig`, `:79-91`, used at `:547`) and appends to an undefined `results` (`:558-578`) - statically evident defects (not executed -> **UNVERIFIED at runtime**).

---

## 17. Where docs and code disagree

| Claim (doc) | Code reality |
|---|---|
| `docs/12_Quantum_ML_Documentation.md:311-315, 543`: kernel built on `2n` qubits with a **Hadamard test**, `4n` gates, `depth=2n`, cache keyed by `id(x)`. | SWAP test on **`2n+1`** qubits, `3n+2` gates, `depth=2n+3` estimate, cache keyed by value tuples (`quantum_kernel.py:57,68,147-203,127`). |
| `docs/12:295`: angle `_normalize` min-max rescales per sample (constant input -> midpoint). | Fixed per-feature clip+affine from `input_range` to `feature_range` (`angle_encoding.py:86-106`). |
| README `:241`, `docs/12:453,547`: default fusion strategy is **Stacking**. | True for `HybridFusionEngine` / `QuantumFusionConfig`, but `HybridEvaluator` hard-codes **weighted voting** (`pipeline.py:666`). |
| `docs/12:544`: kernel shots 4096 / 1024 (trainer). | Evaluator uses 128 (`pipeline.py:286`); `QuantumBenchmark` reports 1024 but runs 4096 (`benchmarking.py:170,208`). |
| README `:235`, `analysis.py:52-68,388-396`: Qiskit Aer / IBM Quantum backends shipped. | Class stubs exist but cannot execute the framework's dict circuits; never exercised (docs themselves say so, `QUANTUM_ARCHITECTURE_INTEGRATION.md:314-315`). |
| README (`:238`) "quantum kernel hyper-parameter trainer (grid/random search)". | Hyper-parameters are recorded, not applied (section 16.7). |
| `ZZFeatureMap` / `PauliFeatureMap` names | Ry + CZ circuits, no ZZ-phase / Hadamard layer (`zz_feature_map.py:85-94`). |
| `qsvm.py:12` "Deterministic training with configurable random seed" | `random_state` is not used when fitting (`qsvm.py:140-150`, grep); determinism comes only from the simulator seed. |
| `vqc.py:20` lists SPSA; `QuantumTrainingConfig.optimizer` default COBYLA with ADAM/SPSA enum values | VQC supports only scipy methods (`vqc.py:95-102`); `QuantumTrainingConfig` is only read to report the optimizer name (`trainer.py:88`). |
| UI Quantum view / `QuantumAnalysisPlugin` described as integrated "layer" | Plugin is never instantiated in the API app; `framework/config.py:45-49` `QuantumConfig.enabled/backend` has no consumer found in grep. |
| `docs/architecture/QUANTUM_ARCHITECTURE_INTEGRATION.md:316-323` "shipped checkpoint has no quantum provider" | Consistent with defaults, but **not checkable from source** (bundle absent). |

---

## 18. Items I could not verify (UNVERIFIED)

- Contents/params of the shipped `training_xgboost_fix` bundle (absent from snapshot).
- Any runtime behaviour (nothing was executed): timings per circuit, the staircase-noise inference in sections 3 and 7, the amplitude-encoding incompatibility, and the dead-code claims in `datasets/experiments.py` are derived by reading.
- Whether Qiskit/PennyLane code paths work with the installed SDK versions (Qiskit "not installed in the development environment" per docs).
- Behaviour of `StackingFusionStrategy`, `BayesianFusionStrategy`, `AdaptiveFusionStrategy`, `ConfidenceFusionStrategy`, `MaxConfidenceFusionStrategy`, `ConfidenceCalibrator` internals (read only for registration/wiring, not their math).
- `quantum/storage.py`, `quantum/models/manager.py`, `quantum/events.py` (persistence/versioning/events) were not analysed beyond reachability.

---

## 19. Experimental verification addendum (added after the experiments were run)

Sections 0-18 were written from source only. The experiments (see `EXPERIMENTAL_FINDINGS.md`) were then run against the same snapshot of `2f5ae89`. Status of the map's claims:

| Map claim | Status | Evidence |
|---|---|---|
| QSVM is the only quantum algorithm in the pipeline; backend is the local numpy simulator (facts 1, 2) | **CONFIRMED at runtime** | All 7,360 per-prompt QSVM outputs (10 seeds x 736 prompts) have `backend=local`, `execution_kind=simulated`, `is_hardware=False`, `valid=True`, no error (`QUANTUM_OUTPUT_ANALYSIS.csv`); `quantum_status.state="active"`, backend `local-simulator`, `supports_hardware=false` (`raw/seeds/log_seed*.json`). |
| Feature map = angle encoding, no entanglement (fact 3) | **CONFIRMED, and stronger** | The measured kernel matches the closed form `prod_i cos^2((a_i-b_i)/2)` up to shot noise; an SVM on the closed form scores AUC 0.853 vs 0.839 for the measured 128-shot kernel (`FEATURE_MAP_COMPARISON.csv`). The kernel is classically computable exactly. |
| 11 qubits, depth 13, 17 gates for n=5 (facts 4, section 6) | **CONFIRMED** | `circuit_info` in `raw/seeds/log_seed0.json`: `num_qubits 11, depth 13, gate_count 17`. |
| Kernel from 128 shots; simulator reseeds per call so shot noise is a fixed stream (fact 5, sections 3 and 7, flagged DERIVED) | **CONFIRMED** | Repeat scoring of 40 novel prompts x 3 repeats is bit-identical; `K(i,j)==K(j,i)` (asymmetry 0.0); measured 128-shot kernel sits as a staircase (off-diagonal values take only 65 distinct levels, all multiples of 1/64, as expected from `2*k/128 - 1`) with RMS error 0.046 and mean bias -0.017 against a 65,536-shot reference (`raw/kernel_bias_vs_reference.csv`, plot `kernel_gram_and_noise_angle_n5.png`). |
| Uncalibrated `sigmoid(2d)` score (fact 6) | **CONFIRMED** | `qsvm_margin_logit_half` column; risks span 0.001-1.0 and are not calibrated (mean benign risk 0.24-0.38 across seeds on real data). |
| Weighted-vote fusion with the stated weights (fact 7) | **CONFIRMED** | Offline recomputation of the weighted vote from recorded provider scores reproduces recorded hybrid scores to <1e-6 (`FUSION_WEIGHT_SWEEP.csv`, first row). |
| Default scan path executes no quantum circuit (fact 9) | **CONFIRMED for the deployed bundle** | 510 live `POST /api/v1/analysis/scan` calls: `api_quantum_in_pipeline=False` for all 510; providers reported are rule-engine, isolation-forest, random-forest, xgboost only. |
| PSD conditioning of the training kernel only; inference uses raw kernel (section 8, line 145) | **CONFIRMED, with magnitude** | Raw 324 x 324 training Gram has 157-160 negative eigenvalues (min about -2.4 to -2.8, max 255-280) in every logged seed; the model floors them at 1e-12 and adds 1e-10 ridge (`conditioning` in `log_seed*.json`). |
| `AmplitudeEncodingMap` incompatible with the SWAP kernel (section 4/16.5, DERIVED) | **CONFIRMED** | Two failures preserved: `raw/errors/amplitude_standardized_features_error.txt` (negative inputs), `raw/errors/amplitude_in_swaptest_kernel_error.txt` (amplitude_init vs SWAP test). |
| `ZZFeatureMap` / `PauliFeatureMap` are Ry+CZ circuits (section 17) | **CONFIRMED indirectly** | Both run in the standalone kernel path and give AUC 0.745-0.795 with kernel-target alignment 0.095-0.118 (angle n=5: 0.036), i.e. a different kernel; not analysed at gate level again. |
| Timeout (20 s) and failure-to-invalid handling (fact 10, section 12) | **NOT EXERCISED** | Zero QSVM failures or timeouts in 7,360 scored prompts, so this behaviour was not observed at runtime. Still **UNVERIFIED**. |
| Real hardware path unusable (fact 11) | **NOT EXERCISED** | Never attempted; no hardware, no credentials. Only the static finding stands. |
| Contents of the shipped bundle (section 18, first bullet) | **PARTIALLY RESOLVED** | The bundle loaded by the live app (`training_xgboost_fix/model`, 1.5 MB) exposed four providers and no QSVM. |

### 19.1 Corrections and additions to the map

1. **Noise models do exist in the simulator.** `LocalSimulatorBackend(noise_config=NoiseConfig(...))` supports depolarizing, bit-flip, phase-flip and amplitude damping (`backends/simulator.py:30-54, 237-239, 252-330`; configuration fields in `quantum/config.py:41-46`; wired by `backends/manager.py:211-222`). The evaluator never enables them (section 16.1 stays true). Behaviour read from source: **one random trajectory per circuit execution, applied to every qubit after every gate, drawn from an unseeded `np.random.default_rng()`**, so a noisy kernel is neither reproducible nor symmetric. Results: `NOISE_ROBUSTNESS.csv` (E10).
2. Section 16.6 ("needs `seed=None`") should be read together with the simulator's own comment at `simulator.py:242-244`: the maintainers already document that a fixed seed replays the same noise for every circuit.
3. Section 0 fact 5 says the simulator seed is fixed at `random_state=42`. I did not test the value 42 directly; I tested the consequence (bit-identical repeats).
