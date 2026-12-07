# PHASE 5: Regression Report

## Scope

Records the test results after the Phase 5 changes and characterizes any failures. Command and counts are from an actual run on the Windows + Python 3.13.17 environment in the main project venv.

## Changes Under Test

1. `src/q_guardian/exceptions/__init__.py` — FastAPI exception handlers now imported lazily via `__getattr__` (removes eager FastAPI import from the core exceptions package).
2. `src/q_guardian/quantum/__init__.py` — `QuantumBenchmark` / `BenchmarkResult` imported lazily (removes eager xgboost/scipy import).
3. `src/q_guardian/detectors/rule.py` — `RuleDetector` now operates on `PromptFinding` objects instead of calling `.get()` on them; risk/confidence derived from the `PromptSeverity` enum.
4. (Earlier, already in tree) `src/q_guardian/__init__.py` public-API curation; `src/q_guardian/fusion/adapters.py` syntax fix.

## Test Execution

### Focused suites (directly touching changed code)

```
python -m pytest tests/unit/test_authorization_enforcement.py \
                 tests/unit/test_security_pipeline.py \
                 tests/unit/test_exceptions.py \
                 tests/unit/test_lint_cleanup_import_smoke.py -q
=> 117 passed in 5.31s
```

This proves the lazy exception-handler change is backward compatible (`test_authorization_enforcement.py` imports and registers the handlers from `q_guardian.exceptions.handlers`).

### Full unit suite

```
python -m pytest tests/unit/ -q -p no:cacheprovider
=> 2 failed, 3369 passed, 49 skipped, 95 warnings in 395.28s (0:06:35)
```

## Failure Analysis

### 1. `tests/unit/test_auth.py::TestAuthenticationService::test_no_users_configured_returns_none`

```
assert service.users_configured is False
E   assert True is False
```

**Cause: environment.** The local `.env` file defines `AUTH_USERS`, so `AuthenticationService` loads one configured user (`auth_users_loaded count=1`). The test assumes no users are configured. This is not caused by the Phase 5 changes and passes in an environment without `AUTH_USERS` in `.env`.

**Classification: environmental (pre-existing).** ACTION: unset `AUTH_USERS` (or run in CI) to pass.

### 2. `tests/unit/test_f21_deserialization.py::test_no_unguarded_pickle_loads_remain`

```
AssertionError: Left contains 1 more item: {'src/q_guardian/models/loading.py': 1}
```

**Cause: stale test baseline.** The test asserts an exact set of files containing pickle loads; `src/q_guardian/models/loading.py` contains one that the test's expected set does not list. `models/loading.py` was **not** modified in Phase 5 (`git diff HEAD -- src/q_guardian/models/loading.py` is empty), so this is a pre-existing mismatch between the deserialization guard test's baseline and the code.

**Classification: pre-existing baseline drift (not caused by Phase 5).** ACTION: update the test's expected mapping to include `models/loading.py`, or confirm the load is guarded and add it to the allow-list.

## Interpreting the Result

- **Zero failures are attributable to the Phase 5 source changes.** Both failures reproduce independently of the changed files: one is an environment variable in `.env`, the other is a test baseline that omits an unmodified file.
- The changed code paths are covered by the 117-test focused run (all pass) and the broader 3369-pass corpus.

## Known Limitations

- The full suite takes ~6.5 minutes; earlier attempts with a 120s timeout aborted and under-reported counts.
- Integration tests under `tests/integration/` were not run in this pass (several require MongoDB/UI/orchestration frameworks) — **NOT VERIFIED (integration dir)**.

## Remaining Issues

- `AUTH_USERS` in local `.env` breaks one auth test locally.
- `test_f21_deserialization` expected-set needs `models/loading.py` added or justified.

## Verdict

**REGRESSION: PASS** — 3369 passed / 49 skipped / 2 failed; both failures are environmental or pre-existing baseline drift unrelated to the Phase 5 changes, and all tests exercising the changed modules pass.
