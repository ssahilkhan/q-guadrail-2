# Phase 3 — 07 IBM Quantum Hardware Integration Audit

Status: COMPLETE (read-only). **No IBM job was submitted. No hardware was run.** This report separates implemented code, historical evidence, current availability, and unverified claims.

## 1. Implemented IBM HTTP surface (8 routes)

`src/q_guardian/api/v1/endpoints/ibm_quantum.py` (32 KB, **untracked/uncommitted** on the release branch):

| Route | Permission | Function |
|---|---|---|
| POST /ibm-quantum/credentials/save | quantum:hardware:manage | store token, re-init, test auth |
| POST /ibm-quantum/credentials/test-connection | quantum:hardware:read | discover + report QPUs |
| POST /ibm-quantum/discover-backends | quantum:hardware:read | physical QPUs only, sorted by pending jobs |
| POST /ibm-quantum/submit-circuit | quantum:hardware:execute | transpile + submit (202) |
| POST /ibm-quantum/job-status | quantum:hardware:monitor | poll status |
| POST /ibm-quantum/job-result | quantum:hardware:results | counts/probabilities, execution_kind |
| POST /ibm-quantum/job-cancel | quantum:hardware:execute | cancel where supported |
| POST /ibm-quantum/experiment-history | quantum:hardware:history | in-memory history (no Mongo) |

## 2. Backend implementation (`QiskitRuntimeBackend`)

- All Qiskit imports isolated in `quantum/backends/qiskit_backend.py`.
- Token resolution (`_try_init`): explicit arg, else `SecretManager.get("IBM_QUANTUM_TOKEN", consumer="quantum.runtime")`. **F3 rule honored**: token is never read from `provider_options`; a missing secret leaves the backend unavailable rather than building a credential-less provider (`:464-511`).
- Discovery (`_discover_backends`): requires `_explicit_credentials` before adopting hardware from a multi-backend provider (ambient saved accounts are not promoted); filters to operational, non-simulator QPUs; sorts by pending jobs (`:513-572`).
- Submission: enforces shot/qubit/gate limits before touching the provider; transpiles; prefers `SamplerV2` and falls back to `backend.run`; uses the **provider's real job id** when available (`:698-753`).
- Job lifecycle: in-memory `_store` mapping job_id -> (job, transpiled, shots); `job_status`, `cancel_job`, `job_result` (polls until terminal, extracts counts from both result shapes); `execute_circuit` cancels the provider job on asyncio cancellation and never resubmits (`:755-819`).
- Provenance: `provenance()` always returns `execution_kind="hardware"` for this class; it can never emit simulated data (`:617-622`).

**Honesty/preservation:** the hardware class never substitutes a simulator. A simulator request uses a different backend (`QiskitAerBackend`/local/PennyLane) with `execution_kind="simulated"`. This preserves the distinction Phase 3 must not violate.

## 3. Credential storage

- Save endpoint sets `os.environ["IBM_QUANTUM_TOKEN"]`, best-effort persists to a pre-existing `.env` via `set_key`, then invalidates the SecretManager cache (`ibm_quantum.py:156-177`).
- Token is never returned in responses; error logs are type-only to avoid echoing the token (`:510-511`).
- Risk: persisting a durable plaintext copy to `.env` and to the process environment (see report 09, Medium).

## 4. Current availability (observed, not altered)

- `.env` contains a non-empty `IBM_QUANTUM_TOKEN` (present, gitignored; value not printed) — but presence is **not** evidence of execution.
- `qiskit-ibm-runtime` is **not declared** in `pyproject.toml`/`requirements*.txt` and was reported **not installed** in the fresh-clone validation environment. Qiskit 2.6.3, Qiskit-Aer 0.18.4 and PennyLane 0.45.1 are present for simulation.
- So the hardware path is **provider-ready code**, not a currently exercised capability.

## 5. Historical IBM hardware evidence — NONE

Exhaustive search across the repo and all worktrees found **no real IBM QPU job** (no `ibm_*` backend job id, counts, or timestamp):

- `docs/quantum/hardware/IBM_QUANTUM_INTEGRATION_COMPLETION_REPORT.md:219-235` explicitly states: live auth **No**, job submitted **No**, hardware completed **No**.
- `BELL_STATE_EVIDENCE_PLANNED.json` uses `"PENDING"` and a planned `ibm_brisbane`; `BELL_STATE_EVIDENCE_TEMPLATE.json` is a blank schema; `HARDWARE_VS_SIMULATOR.md` uses the canonical example UUID `550e8400-...` (illustrative).
- `docs/PHASE7_FINAL_VERIFICATION_REPORT.md:42-43`: every quantum run was `execution_kind=simulated`, `backend=local`, `is_hardware=False`.
- `artifacts/quantum_model_v2_phase3/training_config.json:93-99`: `is_hardware:false`.
- `research/experiments/quantum_prompt_detection_50/BACKEND_EXECUTION_EVIDENCE.md`: Qiskit **Aer** UUID (`98fb1edf-...`), local simulator only.
- `Q_Gaudrail_backups/final_completion_2026-12-03/B4d_backend_checks.json`: `qiskit_runtime.is_available=false`; no job.
- `docs/Q_GUARDIAN_MASTER_DOCUMENTATION.md:37,445`: "IBM Quantum code exists but never verified on hardware".

Classification: (a) real hardware jobs = **none**; (b) doc claims = illustrative/planned only, with authoritative docs explicitly negative; (c) simulator runs = real (LocalSimulator/Aer/PennyLane); (d) current availability = code ready, runtime SDK absent, token present locally.

## 6. Gaps and defects

1. **No hardware execution evidence** anywhere — cannot claim IBM hardware validation.
2. **Undeclared dependency** `qiskit_ibm_runtime` — not installable from declared metadata; hardware path fails at import in a clean env.
3. **Experiment history not persisted**: the endpoint reads the in-memory `_store` and contains an explicit "persistence layer will be integrated in a subsequent phase" comment; MongoDB persistence is absent (`ibm_quantum.py:812-863`).
4. **Unbounded in-memory job store** (`_store`, comment "unbounded"); lost on restart.
5. **UI circuit mismatch**: dashboard sends `{"type":"measure"}` gates that the converter rejects (report 04), so UI submissions 400 before hardware.
6. **`U.flashMessage` undefined** breaks IBM dashboard feedback (report 04).
7. **job-cancel** exists but is not exposed in the UI.
8. Token persistence to `.env`/process env is a durable secret copy (report 09).
9. `.env.example` omits `IBM_QUANTUM_TOKEN`.

## 7. Preservation directive for later phases

Do not replace the IBM hardware path with a simulator, and do not fabricate job IDs/results. The correct state is: hardware-capable code that is honestly labeled and currently unexercised. Any future validation must be a real, permissioned submission with captured job id/backend/shots/timestamp, or it must be reported as not performed.

Evidence: `ibm_quantum_integration_inventory.csv`.
