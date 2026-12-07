# 05 — IBM Quantum Integration Blueprint

Status: Phase 4 design report. This is a **blueprint (recommendation)**, not an implementation. No IBM job was submitted, no credential was read, no dependency installed. Do not read `GitHub pat.txt`.

Current IBM code (VERIFIED): `api/v1/endpoints/ibm_quantum.py` (32,264 B, **UNCOMMITTED**), `quantum/backends/qiskit_backend.py` (35,246 B), dashboard `ibm_quantum_dashboard.js` (23,012 B, UNCOMMITTED). 8 POST routes. Permissions `quantum:hardware:{manage,read,execute,monitor,results,history}`. `qiskit_ibm_runtime` is **not declared/installed**. No real QPU evidence exists.

---

## 5.1 The twelve blueprint points

### P1 — Credential provisioning (SecretManager-only)
Token obtained via SecretManager grant `quantum.runtime`. **Never** pass the token through `provider_options` or request payloads (F3 invariant). Endpoint accepts a reference/handle, not the secret. (Current code partially complies; verify and close gaps — G-19.)

### P2 — Explicit backend discovery
`_discover_backends` must require `_explicit_credentials` and return only operational, non-simulator backends by default; simulators are labelled and opt-in. Discovery never implies execution.

### P3 — Circuit translation contract
Single canonical translator: supported gates `h/x/y/z/rx/ry/rz/cx/cz/swap/cswap/amplitude_init` plus a `measurements` list of qubit indices. **A `measure` gate type is invalid** (UI currently sends it — G-06). Reject with a structured 400 that names the allowed contract. Validate qubit range, parameter arity, and `_MAX_GATES`.

### P4 — Execution lifecycle and caps
Submit → job id → poll status → fetch results → cancel. Enforce `_MAX_SHOTS=65536`, `_MAX_AER_QUBITS=24`, `_MAX_GATES=100_000`, request timeouts, and a bounded job store (current in-memory store is unbounded — G-24). All hardware execution requires explicit user action + `quantum:hardware:execute`.

### P5 — Result normalization
Normalize provider counts into a canonical result schema (bitstring→count, shots, backend, job id, timestamp). Results are immutable once recorded.

### P6 — Durable experiment persistence (see §5.2)
Replace the in-memory experiment history with durable storage (G-02). Every execution references a persisted experiment record.

### P7 — Provenance and audit
Record truthfully: `execution_kind` = `simulator` | `hardware` (current `provenance()` always returns `hardware` — G-01), backend name, provider job id, submitting user, timestamps, circuit hash, and result hash. Never record the token. Emit an audit event per submission and per result fetch.

### P8 — API surface and permissions
Keep the 8 routes under `/ibm-quantum/*`, each gated by its `quantum:hardware:*` permission and the route-permission validator. Add no route without a declared permission (startup guard enforces this).

### P9 — UI integration
Lab dashboard under `/ui`. Fix before enabling: replace 9 `U.flashMessage` calls with `U.toast` (G-05); change 3 `{"type":"measure"}` sends to the `measurements` contract (G-06); show simulator vs hardware badge from provenance.

### P10 — Failure and observability
Timeout, retry (bounded), rate limit, degraded-status reporting. Metric counters for submissions/success/failure/timeout. Errors must not leak credentials or provider internals.

### P11 — Security controls
No secrets in logs/errors; SSRF-safe outbound (reuse `response/transports` guard pattern); least-privilege; per-user rate limits; audit trail; no cross-user experiment visibility (tie to history scoping S-01).

### P12 — Evidence gates (no claim without proof)
Before any "IBM hardware integrated" statement: (a) contract tests green against a mocked runtime, (b) one authorized real-QPU execution persisted with job id + provenance + result hash, (c) provenance verified truthful. Until then, classify IBM as **code path present, unvalidated**.

---

## 5.2 Experiment-history storage decision (RECOMMENDATION + justification)

**Recommendation: hybrid — metadata + results in a dedicated MongoDB collection `quantum_experiments`; large binary artifacts on disk (or GridFS) referenced by sha256.**

Rationale:
- MongoDB is already the system of record and connected at startup; adding one collection + indexes is low-risk and requires no new infrastructure.
- Experiment metadata needs queryability (by user, backend, status, time, execution_kind) and indexing — a file-only store cannot serve this.
- Results (counts JSON) are small and belong with metadata for atomic read.
- Large artifacts (e.g. 41 MB qv2 joblib, exported datasets) should not bloat documents; store on disk/GridFS with a `sha256` reference.
- Retention can use a TTL index or explicit archival job; provenance is preserved by never mutating records.

Rejected alternatives:
- **Files-only**: no indexed query, weak concurrency, no per-user scoping.
- **Redis/in-memory**: non-durable; already the current defect.
- **Separate SQLite**: single-writer and process-coupled; conflicts with the monorepo Mongo model.
- **New external DB**: unnecessary operational burden for the current scale.

Schema sketch (recommendation):
```
quantum_experiments {
  _id, experiment_id, owner_user_id,
  backend_name, execution_kind, provider_job_id,
  circuit_hash, gate_count, qubit_count, shots,
  status, submitted_at, completed_at,
  result: {counts, shots, backend},
  result_hash, artifact_refs:[{path,sha256,kind}],
  error, audit_ref
}
```
Indexes: `(owner_user_id, submitted_at desc)`, `(provider_job_id)`, `(status)`.

---

## 5.3 What must NOT be claimed

- Do not claim hardware execution, quantum advantage, or production readiness.
- Do not force hardware or VQC into live scans.
- Do not treat in-memory history as durable.

Implementation belongs to Phases 5–8; this report only fixes the design contract.
