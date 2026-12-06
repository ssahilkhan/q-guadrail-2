> # HISTORICAL DOCUMENT — NOT CURRENT OPERATIONAL INSTRUCTIONS
>
> Archived unchanged below this banner on 2026-12-06. It was written on 2026-12-05 against branch `feature/auth-middleware-wiring` (commit `96dca74`), **before** the integrated release (`release/main-candidate`, `bd00869` plus the release delta). It describes that earlier state, including the Phase 7 failed verification. It has **not** been re-verified line by line against the release.
>
> **For current instructions and architecture use:** `README.md`, `docs/Q_GUARDIAN_CURRENT_ARCHITECTURE.md`, `docs/operations-guide.md`, and the release validation reports `FINAL_END_TO_END_INTEGRATION_VALIDATION.md` and `FINAL_Q_GUARDIAN_RELEASE_REPORT.md`.
>
> ## Statements below that are known to be out of date for the release
> These were checked against the release code or tests on 2026-12-06. Other statements in this document are **unverified**, not confirmed.
>
> | Statement in this document | Status in the release |
> |---|---|
> | "No integrated build — Phase 5/6 branches conflict"; "Full Service … merge conflict blocks single build" | Superseded: the release is one integrated tree (the phase 2, 5, 6, unified and recovery branches are ancestors of it) |
> | "PennyLane backend not implemented / missing" | Superseded: `quantum/backends/pennylane_backend.py` exists and an explicit `pennylane` scan completed when the SDK was installed. Without the SDK the scan reports `quantum_backend_unavailable` and substitutes nothing |
> | "Qiskit Aer code untested" | Superseded: explicit `qiskit-aer` scans completed in the release validation (about 5–7 s per new prompt after the no-transpile fix) |
> | "Authorization enforcement off by default (`AUTHZ_MODE=report`)" | Superseded: `AUTHZ_MODE` defaults to `enforce`, and production refuses any other value (`config/settings.py`) |
> | "Production accepts placeholder secrets" | Superseded: production refuses example, placeholder, default and weak signing secrets (`config/settings.py`; `tests/unit/test_production_config.py` and `test_secret_management.py`: 49 passed) |
> | "Web console: no mode selector; quantum not selectable" | Superseded: scans take `mode` (`auto|ml|qml|hyd`) and `quantum_backend`; the Quantum Intelligence page has a run-inference panel |
> | "24 tests require a git-ignored model bundle" | Superseded: the default bundle `artifacts/campaign_model_v2` is part of the release and `tests/unit/test_default_model_bundle.py` fails (not skips) if it is missing |
> | Default model / "requires trained HybridEvaluator artifact" | The default is now `campaign_model_v2/model` (classical); the verified quantum model `quantum_model_v2_phase3/model` is **opt-in** via `QGUARDIAN_MODEL_LABEL` and a restart |
> | "Web console (23 views)" | The release has 27 view files under `ui/static/js/views/` |
> | Rule engine "10 rules, 24 keywords" | The rule engine changed (deobfuscation variants, `min_matches`); see `docs/qa/security_metrics.md` |
> | Experimental numbers (10-seed QSVM AUC 0.507, "25% recall on deepset", etc.) | Different experiments and code state. The release model's holdout figures are in `research/experiments/quantum_integration_phase3/`. Do not combine them |
>
> Unchanged and still true: the quantum layer is simulator-only, no hardware execution has been demonstrated, and no quantum advantage is claimed.

---

# Quantum Backend Architecture — Q-Guardian Technical Deep Dive

## 📋 Git Status (Read-Only Snapshot)

| Property | Value |
|----------|-------|
| **Current Branch** | `feature/auth-middleware-wiring` |
| **HEAD Commit** | `970a177` — "fix(quantum): accept canonical circuit dictionaries in Aer backend" |
| **Worktree Path** | `D:\Projects\Quantum\Q_Gaudrail` |
| **Working Tree Status** | 30+ untracked files (archify outputs, fix scripts, docs) — **no staged/modified tracked files** |

---

# Part 1: Beginner-Friendly Overview

## What Is This Architecture?

Think of the **Quantum Backend Architecture** as a **universal remote control** for quantum computers. Just like a TV remote works with Samsung, LG, or Sony TVs through a common interface, this architecture lets Q-Guardian work with different quantum backends (simulators, IBM hardware, PennyLane, etc.) through a single, consistent API.

### The Big Picture (Analogy)

```
┌─────────────────────────────────────────────────────────────────┐
│                    YOUR APPLICATION                              │
│         (e.g., "Run this quantum circuit for threat detection") │
└─────────────────────────┬───────────────────────────────────────┘
                          │
                          ▼
┌─────────────────────────────────────────────────────────────────┐
│                 BACKEND MANAGER                                  │
│  (The "Universal Remote" — picks the right backend)             │
│  • Knows which backends exist                                    │
│  • Checks which are available                                    │
│  • Handles fallbacks (but NEVER substitutes simulator for hw)   │
└─────────────────────────┬───────────────────────────────────────┘
                          │
          ┌───────────────┼───────────────┐
          ▼               ▼               ▼
┌─────────────────┐ ┌──────────────┐ ┌──────────────────┐
│ LOCAL SIMULATOR │ │ QISKIT AER   │ │ IBM QUANTUM HW   │
│ (Pure Python)   │ │ (GPU Sim)    │ │ (Real Hardware)  │
│ ✅ Always works │ │ ⚠️ Needs pkg │ │ 🔐 Needs token   │
└─────────────────┘ └──────────────┘ └──────────────────┘
```

---

# Part 2: Component-by-Component Technical Details

---

## 1. `QuantumBackendConfig` — The Settings Object

**File:** `src/q_guardian/quantum/config.py:18-47`  
**Class:** `QuantumBackendConfig(BaseModel)`

### Constructor Arguments & Configuration Options

| Parameter | Type | Default | Description |
|-----------|------|---------|-------------|
| `backend_type` | `QuantumBackendType` | `SIMULATOR` | Which backend to use |
| `num_qubits` | `int` | `5` | Qubit count (1-100) |
| `shots` | `int` | `1024` | Measurement repetitions (1+) |
| `optimization_level` | `int` | `1` | Transpiler optimization (0-3) |
| `seed` | `int \| None` | `None` | Random seed for reproducibility |
| `timeout_seconds` | `float` | `30.0` | Execution timeout |
| `max_parallel_jobs` | `int` | `4` | Concurrent executions |
| `max_retries` | `int` | `0` | Retries for simulator work (0-5) |
| `provider_options` | `dict[str, Any]` | `{}` | Backend-specific options (e.g., `{"backend": "ibm_brisbane"}`) |
| `noise_model` | `str` | `"none"` | Noise model: `none`, `depolarizing`, `bit_flip`, `phase_flip`, `amplitude_damping` |
| `noise_*_prob` | `float` | `0.0` | Noise probabilities (0.0-1.0) |

### Key Design Points
- **Pydantic model** with `extra="allow"` — accepts arbitrary provider options
- **Noise config only applies to local simulator** (documented in field descriptions)
- **`provider_options` is `repr=False`** — secrets won't appear in logs

---

## 2. `QuantumBackendType` — The Enum of Supported Backends

**File:** `src/q_guardian/quantum/enums.py:8-18`  
**Class:** `QuantumBackendType(StrEnum)`

```python
class QuantumBackendType(StrEnum):
    SIMULATOR      = "simulator"      # Alias for LOCAL
    QISKIT_AER     = "qiskit_aer"     # Qiskit Aer GPU simulator
    QISKIT_RUNTIME = "qiskit_runtime" # IBM Quantum hardware (Runtime)
    IBM_QUANTUM    = "ibm_quantum"    # Alias for QISKIT_RUNTIME
    PENNYLANE      = "pennylane"      # PennyLane simulator
    CUDAQ          = "cudaq"          # NVIDIA CUDA-Q (not implemented)
    LOCAL          = "local"          # Pure Python statevector simulator
    CUSTOM         = "custom"         # Extension point
```

### Hardware vs Simulator Classification
**File:** `src/q_guardian/quantum/backends/manager.py:19`
```python
_HARDWARE_TYPES = frozenset({QuantumBackendType.QISKIT_RUNTIME, QuantumBackendType.IBM_QUANTUM})
```
Only `QISKIT_RUNTIME` and `IBM_QUANTUM` are considered **hardware backends**. All others are simulators.

---

## 3. `BackendManager` — The Central Registry & Selector

**File:** `src/q_guardian/quantum/backends/manager.py:22-243`  
**Class:** `BackendManager`

### Constructor
```python
def __init__(
    self, 
    config: QuantumBackendConfig | None = None, 
    secrets: SecretManager | None = None
) -> None:
```

### Initialization Sequence
1. Stores config (or creates default `QuantumBackendConfig()`)
2. Stores secrets manager (for IBM token retrieval)
3. Initializes empty registry: `self._backends: dict[str, QuantumBackend] = {}`
4. No active backend initially: `self._active_backend = None`
5. Empty fallback order: `self._fallback_order = []`

### Backend Selection Logic (`create_default_backend`)

**File:** `manager.py:196-243`

```python
def create_default_backend(self) -> QuantumBackend:
    backend_type = self._config.backend_type
    
    if backend_type in (SIMULATOR, LOCAL):
        # Create LocalSimulatorBackend with noise config from config
        noise_config = NoiseConfig(...)
        backend = LocalSimulatorBackend(num_qubits=..., seed=..., noise_config=noise_config)
        
    elif backend_type is QISKIT_AER:
        backend = QiskitAerBackend(self._config)
        
    elif backend_type is PENNYLANE:
        backend = PennyLaneBackend(self._config)
        
    elif backend_type in _HARDWARE_TYPES:  # QISKIT_RUNTIME or IBM_QUANTUM
        backend = QiskitRuntimeBackend(self._config, self._secrets)
        
    else:
        raise BackendNotAvailableError(f"No adapter for '{backend_type.value}'")
    
    self.register_backend(backend)
    if self._active_backend is None:
        self._active_backend = backend
    return backend
```

**Critical:** Hardware backends are created **even if unavailable** (line 199-200 comment: "A Qiskit backend is registered even when its SDK or provider is unavailable, so health reports it; nothing is substituted for it.")

### Availability Checks

| Method | Purpose |
|--------|---------|
| `backend.is_available()` | Per-backend check (SDK installed, credentials valid, etc.) |
| `manager.hardware_requested` | Property: True if config or active backend wants hardware |
| `manager._is_usable(backend, hardware)` | Combines availability + hardware requirement |
| `manager.has_usable_backend()` | Any registered backend can serve the request? |

### `get_active_or_fallback()` — The Core Selection Method

**File:** `manager.py:130-167`

```python
def get_active_or_fallback(self, require_hardware: bool = False) -> QuantumBackend:
    hardware = require_hardware or self.hardware_requested
    active = self._active_backend
    
    # 1. Try active backend if usable
    if active and self._is_usable(active, hardware):
        return active
    
    # 2. Try fallback order, then all registered backends
    for name in [*self._fallback_order, *self._backends]:
        backend = self._backends.get(name)
        if backend and self._is_usable(backend, hardware):
            self._active_backend = backend
            logger.warning("fallback_backend_selected", backend=name, ...)
            return backend
    
    # 3. FAIL — no suitable backend
    msg = (
        "No quantum hardware backend is available; simulators are not substituted for hardware"
        if hardware
        else "No quantum backends are available"
    )
    raise BackendNotAvailableError(msg)
```

### Why Hardware Requests Can't Silently Substitute Simulators

**The `_is_usable` gate (line 122-123):**
```python
def _is_usable(self, backend: QuantumBackend, hardware: bool) -> bool:
    return backend.is_available() and (not hardware or backend.backend_info.supports_hardware)
```

When `hardware=True`:
- Only backends with `supports_hardware=True` pass
- **All simulators have `supports_hardware=False`** (see each backend's `backend_info`)
- `QiskitRuntimeBackend` has `supports_hardware=self._available` (only True when connected)

**This is a deliberate architectural decision** — documented in the error message and enforced at the selection layer. It prevents accidental "simulator masquerading as hardware" which would invalidate provenance tracking and security guarantees.

### Error Handling
- `BackendNotAvailableError` raised when:
  - Unknown backend name in `set_active_backend()`
  - No adapter for `backend_type` in `create_default_backend()`
  - `get_active_or_fallback()` finds nothing suitable
- Hardware backends register **even when unavailable** — health check reports status
- No silent fallbacks; explicit error with descriptive message

### Fallback Behavior
1. **Active backend preferred** if available and matches hardware requirement
2. **Explicit fallback order** (`set_fallback_order()`) tried first
3. **Then all registered backends** in registration order
4. **Only backends matching hardware requirement** considered
5. **Complete failure** if none match — no simulator-for-hardware substitution

---

## 4. `LocalSimulatorBackend` — Pure Python Statevector Simulator

**File:** `src/q_guardian/quantum/backends/simulator.py:120-617`  
**Class:** `LocalSimulatorBackend(QuantumBackend)`

### Constructor
```python
def __init__(
    self,
    num_qubits: int = 5,
    shots: int = 1024,
    seed: int | None = None,
    noise_config: NoiseConfig | None = None,
) -> None:
```

### Initialization
- Sets `_num_qubits`, `_shots`, `_seed`
- `_available = True` **always** (no external dependencies)
- `_execution_count = 0`
- `_noise_config = noise_config or NoiseConfig()` (default: no noise)

### Backend Info
```python
@property
def backend_info(self) -> BackendInfo:
    return BackendInfo(
        name="local-simulator",
        backend_type=QuantumBackendType.LOCAL,
        status=BackendStatus.HEALTHY,
        num_qubits=self._num_qubits,
        max_shots=65536,
        supports_simulation=True,
        supports_hardware=False,  # ← KEY: never hardware
        capabilities=["statevector", "measurements", "expectation_values"],
    )
```

### Execution Flow (`execute_circuit`)

**File:** `simulator.py:186-218`

```python
async def execute_circuit(self, circuit: Any, shots: int = 1024, **kwargs) -> CircuitResult:
    start = time.monotonic()
    
    # 1. Convert dict to internal _LocalCircuit
    local_circuit = circuit if isinstance(circuit, _LocalCircuit) else self._from_dict(circuit)
    
    # 2. Cap shots at max_shots (65536)
    actual_shots = min(shots, 65536)
    
    # 3. Run statevector simulation
    counts = self._simulate(local_circuit, actual_shots)
    
    # 4. Convert to probabilities
    total = sum(counts.values())
    probabilities = {k: v / total for k, v in counts.items()} if total > 0 else {}
    
    # 5. Return CircuitResult with provenance
    return CircuitResult(
        counts=counts,
        probabilities=probabilities,
        backend=self.name,
        **self.provenance(),  # execution_kind="simulated"
        shots=actual_shots,
        execution_time_ms=round(elapsed_ms, 3),
        metadata={...}
    )
```

### Simulation Core (`_simulate`)

**File:** `simulator.py:223-245`

```python
def _simulate(self, circuit: _LocalCircuit, shots: int) -> dict[str, int]:
    self._validate(circuit)  # Strict validation before allocation
    n = circuit.num_qubits
    state = np.zeros(2**n, dtype=complex)
    state[0] = 1.0  # |0...0⟩
    
    for gate_type, qubits, params in circuit.gates:
        state = self._apply_gate(state, gate_type, qubits, params, n)
        
        # Apply noise after EACH gate if configured
        if self._noise_config.model != NoiseModel.NONE:
            state = self._apply_noise(state, qubits)
    
    probs = np.abs(state) ** 2  # Born rule
    counts_array = np.random.default_rng(self._seed).choice(2**n, size=shots, p=probs)
    # ... convert to bitstring counts
    return counts
```

### Key Features
- **Exact statevector simulation** — computes amplitudes precisely (up to float precision)
- **Noise models** applied per-gate: depolarizing, bit-flip, phase-flip, amplitude damping
- **Hard limits:** 24 qubits max (256 MiB statevector), 100k gates max
- **Strict validation** — rejects invalid circuits before allocation
- **Reproducible** when seeded (same circuit + shots + seed + numpy version = same results)
- **No external dependencies** — only NumPy

### Transpilation
```python
def transpile(self, circuit: Any, optimization_level: int = 1, **kwargs) -> Any:
    return circuit  # No-op for simulator
```

---

## 5. `QiskitAerBackend` — Qiskit Aer GPU Simulator

**File:** `src/q_guardian/quantum/backends/qiskit_backend.py:222-356`  
**Class:** `QiskitAerBackend(QuantumBackend)`

### Constructor & Initialization
```python
def __init__(self, config: QuantumBackendConfig | None = None) -> None:
    self._config = config or QuantumBackendConfig()
    self._provider = None
    self._backend = None
    self._available = False
    self._execution_count = 0
    self._try_init()

def _try_init(self) -> None:
    try:
        from qiskit_aer import AerSimulator
        self._backend = AerSimulator()
        self._available = True
        logger.info("qiskit_aer_initialized")
    except ImportError:
        logger.warning("qiskit_aer_not_available")
    except Exception as e:
        logger.error("qiskit_aer_init_error", error_type=type(e).__name__)
```

### Availability
- **Only available if `qiskit-aer` package installed**
- Fails gracefully — logs warning, `_available = False`
- No credentials needed

### Backend Info
```python
@property
def backend_info(self) -> BackendInfo:
    return BackendInfo(
        name="qiskit-aer",
        backend_type=QuantumBackendType.QISKIT_AER,
        status=BackendStatus.HEALTHY if self._available else BackendStatus.UNAVAILABLE,
        num_qubits=...,  # from backend or config
        max_shots=65536,
        supports_simulation=True,
        supports_hardware=False,  # ← SIMULATOR
        capabilities=["statevector", "density_matrix", "matrix_product_state"],
    )
```

### Execution Flow
1. Validate availability → `BackendNotAvailableError` if not
2. Convert circuit dict → Qiskit `QuantumCircuit` via `_dict_to_quantum_circuit()`
3. Transpile with `qiskit.transpile()` at configured optimization level
4. Run on `AerSimulator` with shots + seed
5. `await asyncio.to_thread(job.result())` — non-blocking
6. Extract counts → probabilities → `CircuitResult`

### Circuit Conversion (`_dict_to_quantum_circuit`)
**File:** `qiskit_backend.py:64-219` — **Comprehensive validation before Qiskit execution**
- Validates gate types, qubit indices, parameter counts
- Supports `amplitude_init` gate for state preparation
- Handles CZ phase parameter
- Reverses classical bit order to match local simulator convention

---

## 6. `PennyLaneBackend` — PennyLane Simulator

**File:** `src/q_guardian/quantum/backends/pennylane_backend.py:64-345`  
**Class:** `PennyLaneBackend(QuantumBackend)`

### Constructor & Initialization
```python
def __init__(self, config: QuantumBackendConfig | None = None) -> None:
    self._config = config or QuantumBackendConfig()
    self._device = None
    self._available = False
    self._import_error = None
    self._execution_count = 0
    self._try_init()

def _try_init(self) -> None:
    try:
        import pennylane as qml
        self._device = qml.device("default.qubit", wires=self._config.num_qubits, seed=self._config.seed)
        self._available = True
        logger.info("pennylane_initialized")
    except ImportError as exc:
        self._import_error = str(exc)
        logger.warning("pennylane_not_available")
    except Exception as exc:
        self._import_error = str(exc)
        logger.error("pennylane_init_error", error_type=type(exc).__name__)
```

### Backend Info
```python
@property
def backend_info(self) -> BackendInfo:
    return BackendInfo(
        name="pennylane",
        backend_type=QuantumBackendType.PENNYLANE,
        status=BackendStatus.HEALTHY if self._available else BackendStatus.UNAVAILABLE,
        num_qubits=self._config.num_qubits,
        max_shots=65536,
        supports_simulation=True,
        supports_hardware=False,  # ← SIMULATOR
        capabilities=["statevector", "measurements", "expectation_values"],
    )
```

### Execution Flow
1. Validate availability → `BackendNotAvailableError` with import error detail
2. Validate circuit dict via `_validate_dict()` (strict, same limits: 24 qubits, 10k gates)
3. Create PennyLane QNode with `default.qubit` device
4. Apply gates via `_apply_gate()` mapping
5. `await asyncio.to_thread(_simulate())` — runs in thread for timeout support
6. Get `qml.probs()` → sample counts → `CircuitResult`

### Key Difference from Local Simulator
- Uses PennyLane's autodiff-capable simulator
- Returns exact probabilities via `qml.probs()` then samples
- Same hard limits (24 qubits, 10k gates) enforced in validation

---

## 7. `QiskitRuntimeBackend` — IBM Quantum Hardware

**File:** `src/q_guardian/quantum/backends/qiskit_backend.py:359-578`  
**Class:** `QiskitRuntimeBackend(QuantumBackend)`

### Constructor
```python
def __init__(
    self,
    config: QuantumBackendConfig | None = None,
    secrets: SecretManager | None = None,
    token: str | None = None,
) -> None:
    # ... stores config, secrets, token
    self._available = False
    self._try_init()
```

### Initialization — **The Critical Path for Hardware**

**File:** `qiskit_backend.py:385-410`

```python
def _try_init(self) -> None:
    try:
        from qiskit_ibm_runtime import QiskitRuntimeService
        
        kwargs = {}
        if self._token:
            kwargs["token"] = self._token
        elif self._secrets is not None:
            # F3: token only from SecretManager with grant "quantum.runtime"
            kwargs["token"] = self._secrets.get(
                "IBM_QUANTUM_TOKEN", consumer="quantum.runtime"
            ).value.get_secret_value()
        
        instance = self._config.provider_options.get("instance")
        if instance:
            kwargs["instance"] = instance
        
        self._provider = QiskitRuntimeService(**kwargs)
        backend_name = self._config.provider_options.get("backend", "ibm_brisbane")
        self._backend = self._provider.backend(backend_name)
        self._available = True
        logger.info("qiskit_runtime_initialized", backend=backend_name)
        
    except ImportError:
        logger.warning("qiskit_ibm_runtime_not_available")
    except Exception as e:
        # Type only: provider errors and tracebacks can echo the token.
        logger.error("qiskit_runtime_init_error", error_type=type(e).__name__)
```

### Why Hardware Often Fails to Initialize

| Failure Mode | Result |
|--------------|--------|
| `qiskit-ibm-runtime` not installed | `_available = False`, warning logged |
| No token provided (no secrets, no explicit token) | `_available = False`, error logged |
| Invalid/expired token | `_available = False`, error logged |
| Network unreachable | `_available = False`, error logged |
| Backend name not found | `_available = False`, error logged |

**The backend registers even when unavailable** — so `health_check()` reports it as UNAVAILABLE.

### Backend Info — **The Only Hardware Backend**
```python
@property
def backend_info(self) -> BackendInfo:
    return BackendInfo(
        name="qiskit-runtime",
        backend_type=QuantumBackendType.QISKIT_RUNTIME,
        status=BackendStatus.HEALTHY if self._available else BackendStatus.UNAVAILABLE,
        num_qubits=...,  # from hardware
        max_shots=40000,  # Hardware limit
        supports_simulation=False,
        supports_hardware=self._available,  # ← TRUE ONLY WHEN CONNECTED
        capabilities=["dynamic_circuits", "error_mitigation", "runtime_jobs"],
    )
```

### Provenance — **Always Hardware**
```python
def provenance(self) -> dict[str, Any]:
    return {
        "execution_kind": "hardware",  # Hardcoded!
        "backend_type": QuantumBackendType.QISKIT_RUNTIME.value,
    }
```

### Execution Flow — Async Job Model
1. `submit_circuit()` → transpile → `backend.run()` → returns job_id
2. `job_status()` → polls provider for QUEUED/RUNNING/DONE/ERROR
3. `job_result()` → waits for DONE → gets counts → `CircuitResult`
4. `execute_circuit()` combines submit + wait with cancellation support

```python
async def execute_circuit(self, circuit, shots=1024, **kwargs) -> CircuitResult:
    job_id = await self.submit_circuit(circuit, shots=shots)
    try:
        return await self.job_result(job_id)
    except asyncio.CancelledError:
        await asyncio.shield(self.cancel_job(job_id))  # Cancel on provider
        raise
```

### Hardware-Specific Constraints
- **Max shots: 40,000** (vs 65,536 for simulators)
- **Queue times** — jobs wait in IBM queue (minutes to hours)
- **Rate limits** — free tier has strict limits
- **No retry logic** — `max_retries` only for idempotent simulator work

---

## 8. `get_active_or_fallback()` — Complete Trace

### The Method (Revisited with Full Context)

**File:** `manager.py:130-167`

```python
def get_active_or_fallback(self, require_hardware: bool = False) -> QuantumBackend:
    # Step 1: Determine if hardware is required
    hardware = require_hardware or self.hardware_requested
    
    # Step 2: Check active backend
    active = self._active_backend
    if active and self._is_usable(active, hardware):
        return active
    
    # Step 3: Search fallbacks
    for name in [*self._fallback_order, *self._backends]:
        backend = self._backends.get(name)
        if backend and self._is_usable(backend, hardware):
            self._active_backend = backend
            logger.warning("fallback_backend_selected", backend=name, replaced=active.name if active else None)
            return backend
    
    # Step 4: FAIL with descriptive error
    msg = (
        "No quantum hardware backend is available; simulators are not substituted for hardware"
        if hardware
        else "No quantum backends are available"
    )
    raise BackendNotAvailableError(msg)
```

### The `_is_usable` Gate

**File:** `manager.py:122-123`

```python
def _is_usable(self, backend: QuantumBackend, hardware: bool) -> bool:
    return backend.is_available() and (not hardware or backend.backend_info.supports_hardware)
```

### Truth Table: When Is a Backend Usable?

| Backend Type | `hardware=False` | `hardware=True` |
|--------------|------------------|-----------------|
| LocalSimulator (available) | ✅ Yes | ❌ No (supports_hardware=False) |
| QiskitAer (available) | ✅ Yes | ❌ No (supports_hardware=False) |
| PennyLane (available) | ✅ Yes | ❌ No (supports_hardware=False) |
| QiskitRuntime (available) | ✅ Yes | ✅ Yes (supports_hardware=True) |
| QiskitRuntime (unavailable) | ❌ No | ❌ No |
| Any backend (unavailable) | ❌ No | ❌ No |

---

# Part 3: Complete Example Trace

## Scenario: Application Requests a Quantum Backend

### Setup
```python
from q_guardian.quantum.config import QuantumBackendConfig
from q_guardian.quantum.enums import QuantumBackendType
from q_guardian.quantum.backends.manager import BackendManager
from q_guardian.secret_management.manager import SecretManager

# User wants IBM Quantum hardware
config = QuantumBackendConfig(
    backend_type=QuantumBackendType.QISKIT_RUNTIME,
    provider_options={"backend": "ibm_brisbane", "instance": "my-hub/my-group/my-project"}
)
secrets = SecretManager()  # Configured with IBM_QUANTUM_TOKEN
manager = BackendManager(config, secrets)
```

### Step 1: Create Default Backend
```python
backend = manager.create_default_backend()
# Internally:
# 1. backend_type = QISKIT_RUNTIME → in _HARDWARE_TYPES
# 2. Creates QiskitRuntimeBackend(config, secrets)
# 3. QiskitRuntimeBackend._try_init():
#    - Tries to get token from secrets.get("IBM_QUANTUM_TOKEN", consumer="quantum.runtime")
#    - Connects to QiskitRuntimeService
#    - Gets backend "ibm_brisbane"
#    - Sets _available = True (or False on failure)
# 4. Registers backend as "qiskit-runtime"
# 5. Sets as active_backend
# 6. Returns backend
```

### Step 2: Application Gets Backend for Execution
```python
# Later, when executing a circuit:
backend = manager.get_active_or_fallback()
# Internally:
# 1. hardware = True (because config.backend_type in _HARDWARE_TYPES)
# 2. active = "qiskit-runtime" backend
# 3. _is_usable(active, True) → active.is_available() AND active.backend_info.supports_hardware
#    - If IBM connection succeeded: True → returns active
#    - If IBM connection failed: False → searches fallbacks
# 4. No other hardware backends registered → raises BackendNotAvailableError
```

### Step 3: Circuit Execution (If Hardware Available)
```python
# Circuit as Q-Guardian dict format
circuit = {
    "num_qubits": 5,
    "gates": [
        {"type": "h", "qubits": [0], "params": []},
        {"type": "cx", "qubits": [0, 1], "params": []},
        {"type": "rz", "qubits": [2], "params": [1.57]},
    ],
    "measurements": [0, 1, 2, 3, 4]
}

result = await backend.execute_circuit(circuit, shots=1024)
# QiskitRuntimeBackend.execute_circuit:
# 1. submit_circuit() → transpiles for ibm_brisbane → backend.run() → returns job_id
# 2. job_result() → polls job.status() every 0.5s until DONE
# 3. Gets counts from provider → CircuitResult with provenance: {"execution_kind": "hardware"}
```

### Step 4: Result Returned
```python
# CircuitResult contains:
{
    "counts": {"00000": 512, "11000": 512, ...},
    "probabilities": {"00000": 0.5, "11000": 0.5, ...},
    "backend": "qiskit-runtime",
    "execution_kind": "hardware",  # ← Provenance: F1 guarantee
    "backend_type": "qiskit_runtime",
    "shots": 1024,
    "execution_time_ms": 45230.123,  # Includes queue time!
    "metadata": {"job_id": "abc123..."}
}
```

---

## What Happens If Hardware Is Unavailable?

### Same Code, Different Outcome
```python
# If IBM token invalid, network down, or qiskit-ibm-runtime not installed:
backend = manager.create_default_backend()  # Still creates QiskitRuntimeBackend
# But backend.is_available() == False

# Later:
backend = manager.get_active_or_fallback()
# hardware = True
# active = qiskit-runtime (unavailable)
# _is_usable(active, True) → False AND True → False
# Fallback search: no other hardware backends registered
# RAISES: BackendNotAvailableError("No quantum hardware backend is available; simulators are not substituted for hardware")
```

### To Use Simulator Instead (Explicit)
```python
# Option 1: Change config
config = QuantumBackendConfig(backend_type=QuantumBackendType.LOCAL)
manager = BackendManager(config)
backend = manager.get_active_or_fallback()  # Returns LocalSimulatorBackend

# Option 2: Explicit require_hardware=False (but hardware_requested still True from config!)
# This WON'T work if config says hardware — must change config or register simulator first
manager = BackendManager(QuantumBackendConfig(backend_type=QuantumBackendType.QISKIT_RUNTIME))
manager.register_backend(LocalSimulatorBackend())  # Register simulator
# Still fails because hardware_requested=True from config!
# Must either:
# - Change config backend_type
# - Use get_active_or_fallback(require_hardware=False) with NO hardware config
```

---

# Part 4: Test Verification — What Tests Actually Prove

## Test Results Summary (from `test_quantum_backend_integration.py`)

| Test Class | Key Tests | What They Verify |
|------------|-----------|------------------|
| `TestBackendManager` | 11 tests | Lifecycle, registration, fallback, **hardware no-substitution** |
| `TestLocalSimulatorBackend` | 13 tests | Creation, execution, validation, reproducibility, noise |
| `TestQSVMModel` | 4 tests | Train/predict/save/load with quantum kernel |
| `TestQuantumFeatureMaps` | 5 tests | Angle, ZZ, Pauli, Amplitude encoding |
| `TestQuantumIntegrationBoundary` | 4 tests | **Quantum NOT in live scan path** |
| `TestClassicalFallback` | 3 tests | Simulator always available, no quantum advantage claimed |

## Critical Test: Hardware No-Substitution

**File:** `test_quantum_backend_integration.py:113-127`

```python
def test_hardware_requested_no_substitution(self) -> None:
    """When hardware requested, simulator is NOT substituted."""
    config = QuantumBackendConfig(backend_type=QuantumBackendType.QISKIT_RUNTIME)
    manager = BackendManager(config)
    
    # Register a simulator
    sim = LocalSimulatorBackend()
    manager.register_backend(sim)
    
    # Should raise because hardware requested but no hardware backend
    with pytest.raises(BackendNotAvailableError) as exc_info:
        manager.get_active_or_fallback()
    
    assert "quantum hardware backend is available" in str(exc_info.value)
    assert "simulators are not substituted" in str(exc_info.value)
```

**This test PASSES** — proving the architecture enforces the rule.

## Integration Boundary Tests (Documentation of Gaps)

```python
def test_plugin_has_no_direct_quantum_dependency(self) -> None:
    """ThreatAnalysisPlugin.scan_prompt() has no quantum imports."""
    from q_guardian.ml.plugin import ThreatAnalysisPlugin
    source = inspect.getsource(ThreatAnalysisPlugin.scan_prompt)
    assert "QSVMModel" not in source
    assert "QuantumInferenceEngine" not in source

def test_analysis_service_reports_quantum_inactive(self) -> None:
    """AnalysisService.models_status reports quantum as inactive."""
    from q_guardian.api.services.analysis import AnalysisService
    service = AnalysisService()
    status = service.models_status()
    assert status["quantum"]["active"] is False  # ← CURRENT STATE
```

---

# Part 5: Implementation vs Documentation Claims

| Claim in Documentation/Comments | Actual Implementation | Verified? |
|--------------------------------|----------------------|-----------|
| "No quantum advantage; angle-encoding kernel has classical closed form" | ✅ Benchmarks show RBF-SVM (0.768 AUC) > QSVM (0.715 AUC) | ✅ `CONTINUE_HANDOFF.md:46` + `qsvm_evaluation_2026-11-30_fixed.json` |
| "Simulators never substituted for hardware" | ✅ Enforced in `get_active_or_fallback()` + `_is_usable()` | ✅ Test `test_hardware_requested_no_substitution` |
| "Hardware backends register even when unavailable" | ✅ `create_default_backend()` creates QiskitRuntimeBackend regardless | ✅ Comment line 199-200 + implementation |
| "Provenance never inferred — always from backend" | ✅ `provenance()` method on each backend, used in `CircuitResult` | ✅ All backends implement it |
| "Quantum not connected to live scan pipeline" | ✅ `ThreatAnalysisPlugin` has no quantum code; `AnalysisService` reports inactive | ✅ Integration boundary tests |
| "Local simulator always available (no external deps)" | ✅ `_available = True` hardcoded, only NumPy required | ✅ Tests + implementation |
| "Qiskit Aer requires qiskit-aer package" | ✅ `_try_init()` catches ImportError | ✅ Implementation |
| "IBM Quantum needs token via SecretManager with grant 'quantum.runtime'" | ✅ `_try_init()` uses `secrets.get("IBM_QUANTUM_TOKEN", consumer="quantum.runtime")` | ✅ Implementation (F3 comment) |
| "Noise models only for local simulator" | ✅ Only `LocalSimulatorBackend` accepts `NoiseConfig`; config fields documented as "local simulator only" | ✅ Config + implementation |
| "Max 24 qubits for simulators (256 MiB statevector)" | ✅ `MAX_SIMULATOR_QUBITS = 24` enforced in `_validate()` | ✅ Implementation + tests |

---

# Part 6: Summary Diagram

```
┌────────────────────────────────────────────────────────────────────────────┐
│                         QUANTUM BACKEND ARCHITECTURE                        │
├────────────────────────────────────────────────────────────────────────────┤
│                                                                             │
│  QuantumBackendConfig                                                      │
│  ├─ backend_type: SIMULATOR | QISKIT_AER | QISKIT_RUNTIME | PENNYLANE...  │
│  ├─ num_qubits, shots, seed, timeout, optimization_level                  │
│  ├─ provider_options: {backend: "ibm_brisbane", instance: "..."}          │
│  └─ noise_model + probabilities (local simulator only)                    │
│                                    │                                        │
│                                    ▼                                        │
│  ┌─────────────────────────────────────────────────────────────────────┐   │
│  │                    BACKEND MANAGER                                   │   │
│  │  • Registry: dict[name → QuantumBackend]                            │   │
│  │  • Active backend pointer                                           │   │
│  │  • Fallback order list                                              │   │
│  │  • hardware_requested property (config + active backend)            │   │
│  │  • create_default_backend() → factory per backend_type              │   │
│  │  • get_active_or_fallback(require_hardware=False)                   │   │
│  │       ├─ hardware = require_hardware or hardware_requested          │   │
│  │       ├─ Try active → Try fallbacks → Try all registered            │   │
│  │       ├─ _is_usable(backend, hardware) = available AND             │   │
│  │       │     (not hardware OR backend.supports_hardware)             │   │
│  │       └─ FAIL with descriptive error (NO silent substitution)       │   │
│  └─────────────────────────────────────────────────────────────────────┘   │
│                                    │                                        │
│              ┌─────────────────────┼─────────────────────┐                 │
│              ▼                     ▼                     ▼                 │
│  ┌──────────────────┐    ┌──────────────────┐    ┌──────────────────┐    │
│  │ LOCAL SIMULATOR  │    │ QISKIT AER       │    │ QISKIT RUNTIME   │    │
│  │ (always avail)   │    │ (needs pkg)      │    │ (needs token)    │    │
│  ├──────────────────┤    ├──────────────────┤    ├──────────────────┤    │
│  │ name: local-     │    │ name: qiskit-aer │    │ name: qiskit-    │    │
│  │ simulator        │    │                  │    │ runtime          │    │
│  │ type: LOCAL      │    │ type: QISKIT_AER │    │ type: QISKIT_    │    │
│  │ sim: True        │    │ sim: True        │    │ RUNTIME          │    │
│  │ hw: FALSE        │    │ hw: FALSE        │    │ sim: FALSE       │    │
│  │ noise: 4 models  │    │ caps: GPU sims   │    │ hw: _available   │    │
│  │ max 24 qubits    │    │ max 65536 shots  │    │ max 40000 shots  │    │
│  │ exact statevector│    │ transpiles       │    │ queue + poll     │    │
│  │ provenance: sim  │    │ provenance: sim  │    │ provenance: HW   │    │
│  └──────────────────┘    └──────────────────┘    └──────────────────┘    │
│              │                     │                     │                 │
│              └─────────────────────┼─────────────────────┘                 │
│                                    │                                        │
│                    ┌───────────────┴───────────────┐                        │
│                    │      QuantumBackend (ABC)    │                        │
│                    │  • name, backend_info         │                        │
│                    │  • is_available()             │                        │
│                    │  • execute_circuit()          │                        │
│                    │  • transpile()                │                        │
│                    │  • provenance()  ← F1 GUARD  │                        │
│                    │  • health()                   │                        │
│                    └───────────────────────────────┘                        │
│                                    │                                        │
│                                    ▼                                        │
│  ┌─────────────────────────────────────────────────────────────────────┐   │
│  │                    CIRCUIT EXECUTION FLOW                           │   │
│  │  1. App creates circuit dict: {num_qubits, gates[], measurements[]} │   │
│  │  2. BackendManager.get_active_or_fallback() → QuantumBackend        │   │
│  │  3. backend.execute_circuit(circuit, shots)                         │   │
│  │     ├─ Local: _from_dict → _simulate(statevector) → sample counts   │   │
│  │     ├─ Aer: _dict_to_quantum_circuit → transpile → AerSimulator.run │   │
│  │     ├─ PennyLane: _validate_dict → qml.probs() → sample counts      │   │
│  │     └─ Runtime: submit → poll queue → job.result() → counts         │   │
│  │  4. Returns CircuitResult with provenance (simulated vs hardware)   │   │
│  └─────────────────────────────────────────────────────────────────────┘   │
│                                                                             │
└────────────────────────────────────────────────────────────────────────────┘
```

---

# Key Takeaways

1. **Architecture is sound** — clean abstraction layer, proper provenance tracking, explicit hardware/simulator separation
2. **Hardware requires explicit setup** — IBM Quantum token via SecretManager with correct grant
3. **No silent failures** — unavailable hardware raises clear errors, never falls back to simulator
4. **Local simulator is production-grade for development** — exact statevector, noise models, reproducibility, zero deps
5. **Quantum not in production pipeline** — correctly isolated behind optional `HybridEvaluator`; `ThreatAnalysisPlugin` has zero quantum coupling
6. **Honest benchmarks** — classical RBF-SVM outperforms quantum kernel; no advantage claimed