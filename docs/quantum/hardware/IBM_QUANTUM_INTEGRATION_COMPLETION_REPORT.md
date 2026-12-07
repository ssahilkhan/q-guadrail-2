# IBM Quantum Integration — Completion Report

| Field | Value |
|---|---|
| Status | **PASS WITH LIMITATIONS** |
| Date | 2026-12-07 |
| Branch | `release/v2.0.0-publication` |
| HEAD | `e1c4c8c5a788d9f6e9302e26751104a816852753` (unchanged) |
| Working tree | Live / uncommitted (see §11) |
| Physical QPU execution | **Not performed** (see §9) |

This report closes the IBM Quantum integration workstream that was in progress
when the Phase 5.1 release closure handed off. It records the original blocker,
every change, the security and least-privilege verification, the regression
evidence, the honest hardware-execution status, and the final git state.

No API keys, tokens, or credentials were provided, read from a live provider,
printed, or stored during this work.

---

## 1. Original blocker

`src/q_guardian/api/v1/endpoints/ibm_quantum.py` declared the route permission
`quantum:hardware:manage`, but that permission was not in the declarable
catalog (`PERMISSIONS` in `src/q_guardian/security/http_auth.py`). Route
validation therefore raised at startup:

```
ValueError: Unknown permission 'quantum:hardware:manage'
```

Consequences before the fix:

- `import q_guardian.api` and `create_app()` failed.
- 9 unit-test files could not be collected or run.
- The IBM Quantum feature files themselves were untracked/in-progress:
  - `src/q_guardian/api/v1/endpoints/ibm_quantum.py`
  - `src/q_guardian/ui/static/js/views/ibm_quantum_dashboard.js`
- Two latent code defects were also identified and fixed during completion:
  - `QiskitRuntimeBackend` had lost `_backend` while `health()`/`transpile()`
    still referenced it.
  - `get_backend_manager` did not exist / was not exported.

---

## 2. Permission changes

### 2.1 Role grants (`src/q_guardian/security/auth.py`)

`AuthorizationService.DEFAULT_ROLE_PERMISSIONS` now grants the six IBM
permissions:

| Role | IBM Quantum permissions | Other significant grants |
|---|---|---|
| `admin` | all (via `"*"`) | everything |
| `operator` | `read`, `execute`, `monitor`, `results`, `history`, `manage` | existing analysis/scan/training/report/console |
| `analyst` | `read`, `results` | existing read/analysis |
| `service` | `read` | `scan:create`, `analysis:read` |

`manage` is therefore deliberately **not** spread beyond operator/admin; the
Phase 5.1 handoff suggested admin-only, but the product requirement is that an
operator can save credentials. Least privilege is preserved per role.

### 2.2 Declarable catalog (`src/q_guardian/security/http_auth.py`)

`PERMISSIONS` is the union of all role permissions (excluding `"*"`) plus
`apikey:manage`. Because operator now holds `quantum:hardware:manage`, the word
is registered and route validation succeeds:

```python
PERMISSIONS = frozenset(...) | {"apikey:manage"}
```

Verified: `python -c "import q_guardian.api"` → `API_IMPORT_OK`.

---

## 3. Least-privilege verification

The authorization matrix test was extended with all eight IBM routes and run
independently of the application:

| Route | Permission | operator | analyst | service | admin |
|---|---|---|---|---|---|
| `POST /ibm-quantum/credentials/save` | `quantum:hardware:manage` | ✓ | ✗ | ✗ | ✓ |
| `POST /ibm-quantum/credentials/test-connection` | `quantum:hardware:read` | ✓ | ✓ | ✓ | ✓ |
| `POST /ibm-quantum/discover-backends` | `quantum:hardware:read` | ✓ | ✓ | ✓ | ✓ |
| `POST /ibm-quantum/submit-circuit` | `quantum:hardware:execute` | ✓ | ✗ | ✗ | ✓ |
| `POST /ibm-quantum/job-status` | `quantum:hardware:monitor` | ✓ | ✗ | ✗ | ✓ |
| `POST /ibm-quantum/job-result` | `quantum:hardware:results` | ✓ | ✓ | ✗ | ✓ |
| `POST /ibm-quantum/job-cancel` | `quantum:hardware:execute` | ✓ | ✗ | ✗ | ✓ |
| `POST /ibm-quantum/experiment-history` | `quantum:hardware:history` | ✓ | ✗ | ✗ | ✓ |

Behavioral tests confirm 401 without credentials, 403 for analyst on the
credential-save route, and 200 for operator/admin. Denied requests never reach
the handler (no token is stored).

---

## 4. Backend manager refactor

`src/q_guardian/quantum/backends/manager.py`:

- Added process-wide lazy accessors:
  - `get_backend_manager(config=None, secrets=None)`
  - `reset_backend_manager()`
- Guarded by `threading.Lock`; double-checked initialization.
- Building the manager performs **no** provider authentication and constructs
  no backend, so importing the app, starting it, or calling the accessor never
  contacts IBM.
- `src/q_guardian/quantum/backends/__init__.py` exports both functions.

`src/q_guardian/api/v1/endpoints/ibm_quantum.py::_get_ibm_quantum_backend()`
now obtains the shared manager, reuses an existing `qiskit-runtime` backend, or
registers exactly one `QiskitRuntimeBackend` with
`backend_type=QISKIT_RUNTIME`. Wrong-type collisions return 503 rather than
silently degrading.

---

## 5. Qiskit runtime backend fixes

`src/q_guardian/quantum/backends/qiskit_backend.py`:

- `__init__` tracks `self._backend` and keeps it in sync with
  `_backends`/`_selected_backend`.
- `_try_init`:
  - Token comes only from an explicit argument or `SecretManager`
    (`IBM_QUANTUM_TOKEN`, consumer `quantum.runtime`).
  - Missing-secret errors are no longer swallowed as a generic failure.
  - Availability uses `provider.is_available()` when callable, otherwise
    `_backend is not None`.
  - Logs only the exception type, never values.
- `_discover_backends` uses `provider.backends()` when available (filters
  operational/non-simulator, sorts by pending jobs), otherwise falls back to
  the configured backend name. Sets both `_backend` and `_selected_backend`.
- `_active_backend` property returns `_selected_backend or _backend`.
- `backend_info` uses the active backend, falls back to config `num_qubits`,
  reports `max_shots=40000`, and sets
  `supports_hardware = _available and active is not None`.
- `provenance()` always records `execution_kind="hardware"`.
- `submit_circuit` checks availability, then resource limits, then the active
  backend; `job_result` no longer passes a duplicate `execution_kind`.
- `transpile()` / `health()` use the active backend with guards.
- Added `has_job(job_id)` for the API layer.

---

## 6. API / frontend integration

The endpoint module exposes 8 JSON routes (prefix `/api/v1/ibm-quantum`),
all requiring authentication and a declared permission (see §3):

1. `POST /credentials/save`
2. `POST /credentials/test-connection`
3. `POST /discover-backends`
4. `POST /submit-circuit`
5. `POST /job-status`
6. `POST /job-result`
7. `POST /job-cancel` (additive; frontend does not call it)
8. `POST /experiment-history`

Implementation details:

- Credential save:
  - Empty/whitespace token → 400.
  - Token stored through `_store_ibm_token()`: `os.environ["IBM_QUANTUM_TOKEN"]`,
    best-effort `dotenv.set_key` only when a `.env` exists, then secret-manager
    invalidation.
  - **No** fallback that writes the token into
    `provider_options["token"]`.
  - Backend is resolved after the token is visible and re-initialized off the
    event loop.
  - Response reports only `authenticated` + timestamp; the token is never
    echoed.
- Circuit submission:
  - Accepts QASM (`QuantumCircuit.from_qasm_str`) or a gate dictionary
    (`_dict_to_quantum_circuit`).
  - Missing Qiskit → 503; invalid circuit → 400; unavailable backend → 503.
- Job status/result/cancel:
  - Unknown job → 404 via `has_job()`.
  - Status/result read the in-memory job store; cancel delegates to
    `cancel_job`.
- All blocking backend work (init, discovery, submit, result fetch) runs via
  `asyncio.to_thread` to avoid blocking the event loop.

Frontend contract
(`src/q_guardian/ui/static/js/views/ibm_quantum_dashboard.js`) is unchanged and
matches routes 1–6; `job-cancel` is purely additive.

---

## 7. Dependency behavior

- Qiskit/Qiskit Runtime remains an **optional** dependency.
- Importing `q_guardian`, building the app, and resolving the shared manager
  succeed without Qiskit and without a token.
- When Qiskit is absent, circuit submission returns 503 with a stable message.
- When a token is absent, the backend resolves but `is_available()` is false;
  no provider call is attempted at import time.

---

## 8. Security verification

- Raw token is never returned by any endpoint (asserted by test) and never
  logged; only exception types and booleans are logged.
- Token source is `SecretManager` with the new `quantum.runtime` grant
  (`IBM_QUANTUM_TOKEN` only) in `src/q_guardian/secret_management/wiring.py`.
- No secret is written into backend config or `provider_options`.
- `.env` is git-ignored; `_store_ibm_token` only touches it if it already
  exists.
- Every IBM route declares `get_current_principal` plus exactly one
  `require_permission`, verified by the inventory test.

---

## 9. Actual hardware execution status

Milestones are reported separately and honestly:

| Milestone | Status |
|---|---|
| Feature implemented (endpoint + backend + UI contract) | **Yes** |
| Provider integration code complete | **Yes** |
| Live IBM authentication verified | **No** — no credentials supplied |
| Real backend discovered from provider | **No** |
| Job submitted to physical QPU | **No** |
| Hardware execution completed | **No** |
| Hardware results verified | **No** |

No job IDs, backend names, or execution timestamps are claimed. The integration
is *provider-ready*; a live run requires a user-supplied IBM Quantum token and
is outside this pass.

---

## 10. Test evidence

### New test file

`tests/unit/test_ibm_quantum_integration.py` — **14 passed**:

- All six IBM permissions are known/declarable.
- Role-grant matrix (operator/analyst/service/admin) is least privilege.
- All eight routes mounted; API builds.
- Credentials route: operator/admin 200, analyst 403, anonymous 401, empty
  token 400; token never echoed; denied/anonymous requests store nothing.
- Manager is a lazy process-wide singleton; building it never calls
  `_try_init`.
- Endpoint resolves a `QiskitRuntimeBackend` with
  `backend_type=QISKIT_RUNTIME` without authenticating.

### Targeted runs

| Scope | Result |
|---|---|
| `test_quantum_provenance.py` + `test_phase7_circuit_resource_limits.py` + `test_runtime_secret.py` | 40 passed |
| `test_authorization_enforcement.py` | 29 passed |
| 9 previously blocked files + 4 quantum files + new integration file | 204 passed |
| Phase 5.1 files (`test_auth.py`, `test_f21_deserialization.py`) | 71 passed, 1 skipped |

### Full regression

```
python -m pytest tests/unit -q -p no:cacheprovider
3385 passed, 49 skipped, 0 failed, 0 errors — exit 0 (325.48s)
collected 3434
```

Comparison with the Phase 5.1 snapshot (3420 collected / 3354 passed / 17
failed / 49 skipped):

| Metric | Phase 5.1 | Now | Delta |
|---|---|---|---|
| Collected | 3420 | 3434 | +14 (new tests) |
| Passed | 3354 | 3385 | +31 |
| Failed | 17 | 0 | −17 |
| Skipped | 49 | 49 | 0 |

`+31 = 17 previously failing tests fixed + 14 new tests`. No test file was
skipped, deleted, or marked xfail to reach this result.

Lint: `ruff check` passes on every changed/new Python file.

---

## 11. Final git state

- Branch: `release/v2.0.0-publication`
- HEAD: `e1c4c8c5a788d9f6e9302e26751104a816852753` — **unchanged**
- No commit, push, tag, publish, or upload was performed.
- Port **27117** is unchanged (only historical documentation references it).
- Phase 5.1 artifacts are untouched:
  - `dist/q_guardian-2.0.0-py3-none-any.whl` — 970,018 bytes
  - `dist/q_guardian-2.0.0.tar.gz` — 744,768 bytes

Tracked modifications include: `README.md`, `pyproject.toml`,
`src/q_guardian/api/v1/router.py`,
`src/q_guardian/quantum/backends/{__init__,manager,qiskit_backend}.py`,
`src/q_guardian/secret_management/wiring.py`,
`src/q_guardian/security/auth.py`, `src/q_guardian/ui/static/index.html`,
`tests/unit/{test_auth,test_authorization_enforcement,test_f21_deserialization}.py`,
and the Phase 5 reports.

Untracked (preserved, no deletion): `QUICKSTART.md`, `docs/quantum/`,
`docs/release/phase_reports/PHASE5_*.md` (including the 5.1 report),
`src/q_guardian/api/v1/endpoints/ibm_quantum.py`,
`src/q_guardian/ui/static/js/views/ibm_quantum_dashboard.js`,
`tests/unit/test_ibm_quantum_integration.py`, plus concurrent scratch files
(`fix_*.py`, `test_*.js`, `test_output.txt`).

---

## 12. Remaining limitations

1. **No physical QPU execution.** No IBM token was available, so the hardware
   milestones in §9 remain unmet.
2. **Job history is in-memory.** `job-status`/`job-result`/`experiment-history`
   read the backend's in-memory store; history does not survive a restart.
3. **Provider API shapes are validated with fakes**, not against a live IBM
   account; `_discover_backends` tolerates both `backends()` and
   single-backend providers.
4. **No live browser E2E** for the dashboard; the frontend was validated by
   route-contract match and API tests.
5. Concurrent work may still be adding scratch files; those are preserved and
   out of scope.

---

## 13. Verdict

**PASS WITH LIMITATIONS**

The original blocker is resolved, least-privilege authorization is enforced,
the backend manager is a lazy process-wide singleton, the runtime backend is
correct and tested, the API is integrated with the existing frontend contract,
and the complete unit suite passes with zero failures. The limitation is
factual rather than a code defect: no physical IBM Quantum job was executed
because no live credentials were supplied, so hardware execution remains an
open, separately tracked milestone.
