# Phase 5.1 - Release Closure, Packaging Integrity & Publication Readiness

## Verdict

**PASS WITH LIMITATIONS - BLOCKED API REGRESSION**

Every independently testable Phase 5.1 criterion passes (package import, dependency
isolation, wheel + sdist build, distribution metadata, license metadata, external
consumer install, quickstart execution, non-API regression, quantum-simulator
subset). The API-dependent regression cannot be certified because a concurrent IBM
Quantum development task owns source files that are currently mid-refactor and
declare an unregistered permission. That work is preserved untouched and handed
off below.

This is **not** a claim that the complete regression suite passed.

- Source baseline: branch `release/v2.0.0-publication`, HEAD
  `e1c4c8c5a788d9f6e9302e26751104a816852753`.
- No commit, push, tag, publish, or discard was performed.
- No user/concurrent files were reverted, deleted, or edited.

## Environment

- Windows, PowerShell 5.1, Python 3.13.17, pytest 9.2.0, pytest-asyncio 1.5.0.
- Release artifacts built from a clean `git worktree` at HEAD with only the
  Phase 5.1 files overlaid (see Distribution). The live working tree was never
  used as a build source because it contains concurrent, in-progress edits.

## 1. Constraint Compliance

- Preserved all pre-existing reports (3 modified, 8 untracked) and `docs/quantum/`.
- Did not revert/delete `ibm_quantum.py`, the router changes, the UI changes, or
  `quantum:hardware:manage`.
- Did not modify the concurrent IBM Quantum implementation.
- Did not edit the user's `.env` (port 27117 unchanged).
- No commit, push, tag, or publish.

## 2. Baseline

- HEAD: `e1c4c8c5a788d9f6e9302e26751104a816852753`
  (`chore: organize research reports, scripts, and docs`).
- Initial Phase 5 failures to close: 2 (`test_auth.py`, `test_f21_deserialization.py`).
- During the session a separate, concurrent IBM Quantum task began editing the
  working tree (mtimes 00:19-00:52+). Those edits are the source of every
  remaining regression failure.

## 3. Failure A - AUTH_USERS / `.env` test isolation (FIXED)

Root cause: `AuthenticationService` reads `AUTH_USERS` through the application
`SecretManager`, whose environment provider is built as
`ChainMap(os.environ, dotenv_values(".env"))` in
`src/q_guardian/secret_management/wiring.py`. The autouse fixture in
`tests/unit/test_auth.py` only called `monkeypatch.delenv(...)`, so a developer's
local `.env` (which has an active `AUTH_USERS`) still provisioned users and
`users_configured` was `True`.

Fix (`tests/unit/test_auth.py`): the `_clean_auth_env` fixture now disables the
`.env` fallback (`monkeypatch.setattr(wiring, "dotenv_values", lambda *a, **k: {})`),
closes the cached secret-manager singleton, clears `AUTH_USERS`/`API_KEYS`, and
rebuilds from the cleared process environment. This preserves real provisioned
users (tests that `monkeypatch.setenv`) while removing the local-`.env` leak.
No authentication behavior was weakened.

Result: `test_no_users_configured_returns_none` passes.

## 4. Failure B - F21 deserialization inventory (FIXED)

Root cause: `src/q_guardian/models/loading.py` contains one `joblib.load(artifact)`
call (line ~178) that is genuinely guarded: `load_state` first calls
`_validated_checkpoint(...)` (containment, size, optional sha256 sidecar) at
line ~138. The inventory test's expected set predated this guarded site.

Fix (`tests/unit/test_f21_deserialization.py`): added
`"src/q_guardian/models/loading.py": 1  # _validated_checkpoint first` to the
deliberate inventory. This is not a weakening: the site is guarded, and the
test's own contract says new load sites must be added deliberately.

Result: `test_no_unguarded_pickle_loads_remain` passes.

Targeted verification (current tree):

```
python -m pytest tests/unit/test_auth.py tests/unit/test_f21_deserialization.py -q -p no:cacheprovider
# 71 passed, 1 skipped in 11.10s
ruff check tests/unit/test_auth.py tests/unit/test_f21_deserialization.py
# All checks passed!
```

## 5. Dependency Boundaries

`import q_guardian` transitively loads: pydantic, pydantic-settings, python-dotenv,
structlog, httpx, orjson, numpy, scikit-learn, joblib. It does not load fastapi,
uvicorn, motor, pymongo, jwt, bcrypt, qiskit, pennylane, or xgboost (verified with
`sys.modules`).

`pyproject.toml` was restructured so the core is a library install and the server/
database are opt-in:

- Core `dependencies`: pydantic, pydantic-settings, python-dotenv, structlog,
  httpx, orjson, numpy, scikit-learn, joblib.
- `[api]`: fastapi, uvicorn[standard], pyjwt, bcrypt, and `q-guardian[db]`
  (auth repositories are Mongo-backed; `[api]` therefore includes `[db]`).
- `[db]`: motor, pymongo.
- Existing extras preserved: `ml`, `ml-xgboost`, `datasets`, `quantum`,
  `quantum-pennylane`, `quantum-all`, `langgraph`.
- New `[all]` combined extra references the above.
- `[dev]` now explicitly includes fastapi/uvicorn/motor/pymongo/pyjwt/bcrypt so
  `pip install -e ".[dev]"` keeps the API/DB test suites working.

`requirements-runtime.txt` (used by the Docker build before `pip install --no-deps .`)
already installs fastapi/uvicorn/motor/pymongo/pyjwt/bcrypt, so the container is
unaffected.

## 6. Install Matrix (fresh venvs, outside the repo)

Each scenario: new venv under `%TEMP%\opencode\qg_matrix\<scenario>`, install the
wheel with the named extra, assert presence/absence of expected modules, then run
a behavioral check.

| Scenario | Install | Result |
| --- | --- | --- |
| core | `wheel` | CORE_OK findings=3 risk=1.0 mode=rules-only; no api/db/auth/quantum/xgboost leaked |
| api | `wheel[api]` | API_OK title=Q-Guardian; fastapi/uvicorn/motor/pymongo/jwt/bcrypt present; no quantum/xgboost leak |
| db | `wheel[db]` | DB_OK; motor/pymongo present; no fastapi/auth leak |
| ml | `wheel[ml-xgboost]` | ML_OK xgboost=3.4.1; ClassicalMLDetector importable; no api/db leak |
| quantum | `wheel[quantum-pennylane]` | QUANTUM_OK pennylane=0.45.1; LocalSimulatorBackend importable; no api/db/xgboost leak |

The final wheel (rebuilt after the README update) was re-validated end-to-end for
core and sdist installs; the extra metadata is byte-for-byte the same set as the
matrix build (only README long-description text changed).

## 7. External Developer Quickstart

- Added `QUICKSTART.md` (external consumer: core install, RuleEngine scan,
  StandardPipeline async scan, extras table, API server command).
- Updated `README.md` Installation section for the new core/api/db boundaries.
- Executed the documented snippets verbatim against an installed wheel from
  site-packages (not the source tree):

```
RuleEngine -> 3 findings (pi-001, sp-001, sp-003)
StandardPipeline(mode="rules") -> risk_score 1.0, detection_mode rules-only
import origin: <venv>\Lib\site-packages\q_guardian\__init__.py
```

No `StandardPipeline(config=config).run(input_data)` placeholder was used; the
checks call the real constructors and signatures.

## 8. License Metadata (resolved)

- `LICENSE` is MIT (Copyright 2026 Q-Guardian Research Team); `LICENSE_PENDING.md`
  confirms MIT in effect.
- `pyproject.toml`: replaced deprecated `license = {text = "MIT"}` with the PEP 639
  SPDX form `license = "MIT"` plus `license-files = ["LICENSE"]`; removed the
  deprecated `License :: OSI Approved :: MIT License` classifier; raised the build
  backend to `setuptools>=77.0` (PEP 639). License identity is unchanged (MIT).
- Built wheel metadata confirms `License-Expression: MIT` and `License-File: LICENSE`.

## 9. Distribution Artifacts (final)

Built from a clean `git worktree` at HEAD `e1c4c8c` with only Phase 5.1 files
overlaid. Concurrent IBM Quantum files are confirmed absent from both artifacts
(`ibm_quantum` in wheel: False; in sdist: False).

| Artifact | Size (bytes) | SHA-256 |
| --- | --- | --- |
| `q_guardian-2.0.0-py3-none-any.whl` | 970018 | `765AE0144537D308EB95449E94FE08CE057F016E4F5D51AAD3C18405695D291F` |
| `q_guardian-2.0.0.tar.gz` | 744768 | `605F6F5B6DB2139E8D6F9FD6E5B5F0DF2A0CAF8DC065E1DBEDD25DE808A392AC` |

Checks:
- Wheel `METADATA`: `Name: q-guardian`, `Version: 2.0.0`, `Requires-Python: >=3.12`,
  `License-Expression: MIT`, `License-File: LICENSE`, correct core `Requires-Dist`,
  and all extras (`api`, `db`, `ml`, `ml-xgboost`, `datasets`, `quantum`,
  `quantum-pennylane`, `quantum-all`, `langgraph`, `all`, `dev`).
- Real merge-conflict markers (line-start `<<<<<<<`/`>>>>>>>` or a standalone
  `=======` line): none in the wheel or sdist. (An earlier naive substring scan
  flagged `=======` comment separators; those are not conflict markers.)
- Fresh-venv installs from site-packages:
  - final wheel core: CORE_OK findings=3 risk=1.0 mode=rules-only, no leaks.
  - final sdist: install + import + RuleEngine OK.

## 10. Regression Results

Command (stable snapshot, completed):

```
python -m pytest tests/unit -q -p no:cacheprovider --continue-on-collection-errors
```

- Tests collected: 3420
- Executed: 3354 passed, 49 skipped, 17 failed
- Collection-blocked: 0 at that snapshot
- Duration: 343.52s

All 17 failures are attributable to the concurrent IBM Quantum task, not to
Phase 5.1:

- Quantum runtime/backend (16 failures): `test_phase7_circuit_resource_limits.py`,
  `test_quantum_provenance.py`, `test_runtime_secret.py` -- errors include
  `BackendNotAvailableError`, `AttributeError: 'QiskitRuntimeBackend' object has
  no attribute '_backend'` (the concurrent rewrite renamed internals), and
  missing-backend selection.
- Permission matrix (1 failure):
  `test_authorization_enforcement.py::TestRoles::test_declarable_permissions_cover_the_matrix`
  fails because the concurrent task added quantum permissions to
  `DEFAULT_ROLE_PERMISSIONS` without updating that test's expected set.

After that snapshot the concurrent task continued editing and the tree became
intermittently uncollectable (see the conflict section), so later full-suite runs
are not trustworthy. A bounded unaffected subset reached 2069 tests with zero
failures before stalling in `test_quantum_backends.py`, which passed in the 343s
run; the stall is a new consequence of the concurrent backend rewrite.

Phase 5.1's two fixed tests are included in the 3354 passed and remain green in
isolation (71 passed, 1 skipped).

## Concurrent IBM Quantum Integration Conflict

### Symptom

```
ValueError: unknown permission: 'quantum:hardware:manage'
```

Later, while the task was still editing, the same import path failed with:

```
ImportError: cannot import name 'get_backend_manager' from
q_guardian.quantum.backends.manager
```

### Where the permission is declared

`src/q_guardian/api/v1/endpoints/ibm_quantum.py`:

- line 187: `require_permission("quantum:hardware:manage")`
- line 256/332: `quantum:hardware:read`
- line 426: `quantum:hardware:execute`
- line 515: `quantum:hardware:monitor`
- line 584: `quantum:hardware:results`
- line 658: `quantum:hardware:history`

### Central registry

`src/q_guardian/security/auth.py::AuthorizationService.DEFAULT_ROLE_PERMISSIONS`
defines roles `admin` (`["*"]`), `operator`, `analyst`, `service`.

`src/q_guardian/security/http_auth.py` derives the declarable catalog at import:

```python
PERMISSIONS = frozenset(
    permission
    for permissions in AuthorizationService.DEFAULT_ROLE_PERMISSIONS.values()
    for permission in permissions
    if permission != "*"
) | {"apikey:manage"}
```

Note `admin` is `"*"` and is therefore excluded from `PERMISSIONS`; admin-only
declarable permissions must be added explicitly (the existing precedent is
`apikey:manage`).

### How validation happens during import

`require_permission(permission)` raises `ValueError` immediately when
`permission not in PERMISSIONS`. FastAPI evaluates route `dependencies=[...]` at
module import, so importing `q_guardian.api` (via `api/v1/router.py` ->
`ibm_quantum.py`) raises before any test runs.

### Current observed state (moving target)

- During the session the concurrent task added five permissions
  (`read`, `execute`, `monitor`, `results`, `history`) to role lists in
  `auth.py`, but `quantum:hardware:manage` is still absent from `PERMISSIONS`.
- `router.py` was also observed both including and not including `ibm_quantum`;
  at the final snapshot it imports `ibm_quantum.py`, which imports a not-yet-defined
  `get_backend_manager`. The endpoint is actively being edited.

### Effect on test collection

Nine unit files import `q_guardian.api` and are affected:

1. `tests/unit/test_analysis_summary_history_counts.py` (module-level)
2. `tests/unit/test_artifact_path_safety.py` (module-level)
3. `tests/unit/test_authorization_enforcement.py`
4. `tests/unit/test_honest_delivery.py`
5. `tests/unit/test_metrics.py` (module-level)
6. `tests/unit/test_phase3_platform_remediation.py` (module-level)
7. `tests/unit/test_phase3_verifier_fixes.py`
8. `tests/unit/test_realtime_events_job.py` (module-level)
9. `tests/unit/test_secret_wiring.py`

Additionally, `tests/conftest.py::pytest_collection_modifyitems` calls
`_model_bundle_missing()` -> `default_model_dir()` -> imports
`q_guardian.api.services.artifacts`. When the runtime model bundle is absent, this
aborts collection globally with `INTERNALERROR` even if the nine files are ignored.
Setting `QGUARDIAN_REQUIRE_MODEL_BUNDLE=1` short-circuits that hook.

### Ownership boundary and minimal remediation (NOT implemented here)

The IBM Quantum workstream owns the fix. The minimal correct integration fix,
following the existing least-privilege pattern, is:

- Central file: `src/q_guardian/security/http_auth.py` -- add
  `"quantum:hardware:manage"` to the admin-only declarable set currently written as
  `| {"apikey:manage"}`. Do NOT grant it to `operator`, `analyst`, or `service`;
  `admin` already holds `"*"`. Grant to a non-admin role only with explicit,
  deliberate approval.
- Keep `quantum:hardware:read/execute/monitor/results/history` assignments as the
  workstream intends (operator/analyst/service), consistent with least privilege.
- Update `tests/unit/test_authorization_enforcement.py::TestRoles::test_declarable_permissions_cover_the_matrix`
  to reflect the newly added role permissions.
- Resolve the in-progress backend refactor so `ibm_quantum.py` and
  `q_guardian/quantum/backends/manager.py` agree on `get_backend_manager`, and
  `QiskitRuntimeBackend` exposes the attribute the runtime tests expect
  (`_backend` vs `_backends`).

### Reproduce

```bash
# With router importing ibm_quantum and the permission unregistered:
python -m pytest tests/unit --collect-only -q
# or
python -c "import q_guardian.api"
```

## 11. Independent Criteria Checklist

| Criterion | Status |
| --- | --- |
| Core-only package import | PASS |
| Dependency isolation (core vs api/db/ml/quantum) | PASS |
| Wheel build | PASS |
| Sdist build | PASS |
| Wheel install in fresh venv | PASS |
| Sdist install in fresh venv | PASS |
| Distribution metadata (extras/Requires-Dist) | PASS |
| License metadata (SPDX MIT + LICENSE file) | PASS |
| External consumer installation | PASS |
| Quickstart execution | PASS |
| Non-API regression | PASS (3354 passed; 17 concurrent failures) |
| Quantum-simulator subset | PASS up to the concurrent-backend stall |
| Full API regression | BLOCKED BY CONCURRENT INTEGRATION CONFLICT |
| Complete suite certification | BLOCKED BY CONCURRENT INTEGRATION CONFLICT |

## 12. Final Git Audit

- Branch: `release/v2.0.0-publication`
- HEAD: `e1c4c8c5a788d9f6e9302e26751104a816852753`
- No commit/push/tag/publish performed.

Tracked modifications at final snapshot:

- Phase 5.1: `README.md`, `pyproject.toml`, `tests/unit/test_auth.py`,
  `tests/unit/test_f21_deserialization.py`
- Phase 5 reports (pre-existing): `docs/release/phase_reports/PHASE5_ARCHITECTURE_GENERALIZATION.md`,
  `PHASE5_PACKAGE_INSTALLATION_REPORT.md`, `PHASE5_PUBLIC_API_REPORT.md`
- Concurrent IBM Quantum (owned by other task, preserved):
  `src/q_guardian/api/v1/router.py`, `src/q_guardian/quantum/backends/qiskit_backend.py`,
  `src/q_guardian/security/auth.py`, `src/q_guardian/ui/static/index.html`

Untracked at final snapshot:

- Phase 5.1: `QUICKSTART.md`, this report
- Phase 5 reports (pre-existing): `PHASE5_CONFIGURATION_REPORT.md`,
  `PHASE5_DEVELOPER_EXPERIENCE_REPORT.md`, `PHASE5_DOCUMENTATION_REPORT.md`,
  `PHASE5_EXTENSION_SYSTEM_REPORT.md`, `PHASE5_EXTERNAL_CONSUMER_VALIDATION.md`,
  `PHASE5_FINAL_AUDIT.md`, `PHASE5_INTEGRATION_REPORT.md`,
  `PHASE5_REGRESSION_REPORT.md`
- Pre-existing: `docs/quantum/`
- Concurrent IBM Quantum: `src/q_guardian/api/v1/endpoints/ibm_quantum.py`,
  `src/q_guardian/ui/static/js/views/ibm_quantum_dashboard.js`, `test_output.txt`,
  `test_syntax.js`, `test_syntax2.js`

The working tree is live: earlier snapshots additionally showed
`src/q_guardian/ui/static/js/views/quantum.js` and `settings.js` modified; the
concurrent task has since reverted/changed them. This report records the final
snapshot above.

## 13. Handoff to the IBM Quantum Workstream

1. Missing permission: `quantum:hardware:manage` is declared but not in the
   declarable catalog.
2. Central file to correct: `src/q_guardian/security/http_auth.py` (`PERMISSIONS`
   union; add `manage` alongside `apikey:manage` as admin-only). Alternatively add
   it to a deliberately chosen non-admin role only with approval.
3. Route importing it: `src/q_guardian/api/v1/endpoints/ibm_quantum.py:187`.
4. Least-privilege assignment: admin-only by default (admin holds `"*"`); do not
   spread `manage` to operator/analyst/service.
5. Nine affected test files: listed in the conflict section above.
6. Reproduce: `python -m pytest tests/unit --collect-only -q` or
   `python -c "import q_guardian.api"`.
7. Additional in-progress breakages to resolve on your side:
   `get_backend_manager` not exported by `q_guardian/quantum/backends/manager.py`,
   and `QiskitRuntimeBackend` missing `_backend` (has `_backends`).

Phase 5.1 stopped before editing any concurrent feature file.

---

## 14. Post-closure follow-up (IBM Quantum)

The IBM Quantum workstream handed off in §13 has since been completed. Full
detail is in
[`docs/quantum/hardware/IBM_QUANTUM_INTEGRATION_COMPLETION_REPORT.md`](../../quantum/hardware/IBM_QUANTUM_INTEGRATION_COMPLETION_REPORT.md).

Outcome there: **PASS WITH LIMITATIONS** — the API import blocker is resolved,
all 9 previously blocked test files run, and the full unit suite is green
(3434 collected, 3385 passed, 49 skipped, 0 failed). Limitation: no physical
QPU job was executed because no live IBM credentials were supplied.

This section is a reference and outcome only. The historical results and
verdict recorded above are unchanged.
