# FINAL_TEST_RESULTS

Date: 2026-12-07 · Branch `release/v2.0.0-publication` · Python 3.12 venv `.venv` · Windows 11

## 1. Full suite (one run, final source)

```
PYTHONPATH=src SECRET_KEY=test-secret-key-for-ci-only pytest tests
=========== 5981 passed, 9 skipped, 5 xfailed in 558.65s (0:09:18) ===========
```

- 0 failures, 0 errors.
- The hermetic conftest forces `mongodb://localhost:27018` and DB `q_guardian_test`. A throwaway `mongod` on 27018 (temp dbpath) served the run. Ports 8000, 27017 and 27117 were not touched by the tests.
- The 9 skips and 5 xfails are pre-existing, declared conditions (e.g. optional bundles or datasets absent). None were added to hide a failure.

New or changed tests that ran in that pass:

| File | Covers |
|---|---|
| `tests/unit/test_g11_trusted_artifacts.py` (new, 6) | unlisted digest rejected; trusted artifact round-trips; malicious pickle blocked even with a trusted hash; tampered file fails the sidecar; artifact outside the trusted root rejected; packaged manifest covers every shipped bundle |
| `tests/unit/test_quantum_lab_service.py` (new, 20) | every preset builds; bad sizes/NaN rejected; Bell on the simulator reports `simulated`/`is_hardware=false`; same seed reproducible; IBM and unknown backends refused (409); shot/qubit caps; invalid circuit is 422; document whitelist (traversal → 404); overview never claims hardware evidence |
| edits to the G-04 / G-11 / ML-status / UI-wiring suites | expectations updated to the stricter loader and per-user history; security behavior was not relaxed |

## 2. Build and clean-install verification

- `python -m build` → `dist/q_guardian-2.0.0-py3-none-any.whl` (1,006,589 B) and `dist/q_guardian-2.0.0.tar.gz` (783,094 B), built from the final source.
- SHA-256 wheel `041591e146494da67b1199e8f6fb63f73f62175ef177beda07247f83c0947677`, sdist `bfa9fec8c1de08643caae106929851cee2eb20a41d0f077ae363b8db28dabeed`.
- Wheel contents checked: `quantum_lab` service and endpoint, `security/trusted_artifacts.txt`, `theme-quantum.css`, `views/quantum_lab.js`. No QuantumDevTOOL files.
- The final wheel was force-reinstalled in a separate clean venv and checked there:
  - `importlib.metadata.version("q-guardian")` is `2.0.0`.
  - The packaged G-11 manifest loads with 6 digests.
  - A Bell circuit on the local simulator returned `{'00': 259, '11': 241}`, `execution_kind=simulated`.
  - The `q-guardian --help` CLI runs.
- The wheel does not ship trained model bundles, so in a bare install ML reports `ml_model_not_found`. That is honest, expected behavior. Bundles live under `artifacts/` in the repo checkout.
- The distribution name was verified from `pyproject.toml` (`q-guardian`). It has **not** been published to PyPI, and no claim is made that it is.

## 3. Live checks against a running server (port 8000, since stopped)

- Login with a provisioned user; the Quantum Lab routes enforce `quantum:lab:read` / `quantum:lab:run`.
- G-04: a record created by user A returned 404 for user B; admin could list all.
- G-11: with the packaged manifest the shipped `quantum_model_v2_phase3` bundle loaded and classical/hybrid inference worked. Before the fix ML reported `ml_model_integrity_failed`.
- The browser pass covered the dashboard, scan, Quantum Lab (overview, circuit lab, compare, research results) and the dark theme with no console errors. Screenshots are in `docs/screenshots/`.

## 4. Lint

`ruff check` is clean on the new files (`quantum_lab.py`, `endpoints/quantum_lab.py`, `artifact_integrity.py`, the two new test files). A repo-wide ruff pass was not run, so no repo-wide claim is made.

## 5. Not tested, and why

- Real IBM QPU execution: forbidden by instruction. No hardware result exists.
- AgentDojo / Agent Security Bench: no harness or results in the project.
- GitHub CI: the repair is on branch `ci/repair-pr-checks`, which was not merged or pushed.
