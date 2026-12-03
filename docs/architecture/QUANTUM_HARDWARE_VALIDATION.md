# Quantum hardware: status and remaining validation

**No quantum hardware execution has been performed or tested.** Every quantum result produced
and verified so far came from simulators (the in-repo numpy statevector simulator and PennyLane
`default.qubit`). Qiskit, Qiskit Aer and `qiskit-ibm-runtime` are **not installed** in the
development environment, so the code below is reviewed but unexecuted.

## What exists (reviewed, not executed)

| Piece | Where | State |
|---|---|---|
| Qiskit Aer simulator backend | `quantum/backends/qiskit_backend.py` `QiskitAerBackend` | Reports `supports_hardware=False`. Unexecuted here (needs `qiskit`, `qiskit-aer`). |
| IBM Runtime backend | same file, `QiskitRuntimeBackend` | Job API (`submit_circuit`, `job_status`, `cancel_job`, `job_result`), limits check (shots, qubit width), timeout cancels the provider job and never resubmits. `supports_hardware` is true only once a reachable backend was observed. Unexecuted. |
| Provenance | `base.py` `provenance()`, `CircuitResult.execution_kind` | Base backends report `hardware` only when `supports_hardware` is true; `QiskitRuntimeBackend.provenance()` reports `hardware` unconditionally (even when the backend is unavailable). Either way a simulator is never labelled hardware, but the label alone is not proof a job ran on a device. |
| Strict selection | `BackendManager` | A request that needs hardware gets a hardware backend or `BackendNotAvailableError`; no silent simulator fallback. Tested with fake hardware doubles only. |

## Requirements to run it

- Packages: `qiskit>=1.0`, `qiskit-aer>=0.13` (extra `quantum`), and **`qiskit-ibm-runtime`**,
  which is not in any extra in `pyproject.toml` yet.
- Credentials: the IBM Quantum token comes only from `SecretManager` (secret
  `IBM_QUANTUM_TOKEN`, consumer grant `quantum.runtime`) or an explicit `token=` argument. It is
  never read from `provider_options`, logged, or included in error text.
- Configuration: `QuantumBackendConfig.provider_options` keys `instance` (IBM instance/CRN) and
  `backend` (default `ibm_brisbane`).
- Access: an IBM Quantum account with access to the chosen backend; queue time is unbounded, so
  callers must use the job API and timeouts.
- Known gap: `QiskitRuntimeBackend._check_limits` reads `circuit.num_qubits`, which is 0 for
  dict circuits, so the device-width check is skipped for them (provider-side validation still
  applies). Unverified without the library installed.
- Hard limits do not apply to hardware (they protect statevector simulators); hardware limits
  come from the provider (`max_shots`, device qubit count) via `_check_limits`.

## Validation still required before any hardware claim

1. Install the packages in a throwaway environment and run the existing Qiskit tests unskipped.
2. Run `QiskitAerBackend` against the same closed-form checks used for PennyLane
   (`tests/unit/test_pennylane_scientific.py`): RY probability, GHZ, kernel closed form.
3. With a real token on a real device: submit, poll, cancel, time out; confirm `execution_kind`
   is `hardware`, no token appears in logs or errors, and a cancelled job is cancelled at the
   provider.
4. Measure noise: the SWAP-test kernel on hardware will not be PSD or have unit diagonal; the
   QSVM conditioning path must be evaluated on real noisy kernels.
5. Confirm the Runtime API calls match the installed `qiskit-ibm-runtime` version
   (compatibility is unverified).

Keep hardware validation separate from simulator acceptance: simulator acceptance does not
imply any of the above.
