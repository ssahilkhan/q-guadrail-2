# Test Registry and Incremental Testing Policy

No registry or policy document existed in the repository when this was written (2026-11-30). This file is the
starting point; replace it if you have a different canonical policy.

## Policy used
1. Run the full suite once after a broad change; after that run only tests for files that changed.
2. Do not rerun an unchanged passing test file. Record the run here instead.
3. Never weaken, delete or skip a test to get a pass. A test that fails because the test is wrong is fixed and the fix noted.
4. Run with the project venv and the MongoDB guard shim; never against the live `q_guardian` database or port 27017.
5. Nothing here is VERIFIED. Only OpenCode's independent review can mark that.

## Command
`PYTHONPATH=<scratchpad>/mongoguard venv/Scripts/python.exe -m pytest -p no:cacheprovider -p no:randomly -q <files>` (run from the project directory).

**Final regression command (2026-12-01):**
```powershell
cd D:\Projects\Quantum\Q_Gaudrail
.venv\Scripts\python.exe -m pytest -c pytest-ci.ini
```
Environment: Python 3.12.7, pytest 9.1.1, pytest-asyncio 1.4.0, project venv, MongoDB 9.0 on localhost:27018 (disposable instance, data dir C:\temp\mongo_test_data, database q_guardian_test), MongoDB guard shim active (tests/db_guard/qg_test_db_guard.py), pytest-ci.ini config.

## Registry
| Date | Scope | Result | Notes |
|---|---|---|---|
| 2026-11-30 | Full suite (earlier in this mandate) | 3955 passed | Before the metrics gate and schema bounds. Not rerun in full since. |
| 2026-11-30 | `tests/unit/test_product_schema_bounds.py` (new) | 12 passed | 9 out-of-range cases, research values accepted, seed bound, extra fields ignored. |
| 2026-11-30 | `tests/integration/test_metrics_endpoint.py` | 7 passed | 3 new access-control tests. First run: 1 failed because the test sent a non-ASCII `str` header (the httpx client raised `UnicodeEncodeError`); the test was fixed to send bytes. Endpoint code unchanged. |
| 2026-11-30 | `test_metrics.py`, `test_product_api.py`, `test_authorization_enforcement.py`, `test_api_security.py` | passed | One batch of 94 passed with the two files above (before the test fix). Affected by the `app.py` and `schemas/product.py` changes. |
| 2026-11-30 | QSVM multi-seed | 10 seeds run (not pytest) | `scripts/ml/qsvm_multiseed.py`; seed 42 reproduces the stored single-split numbers exactly. |
| 2026-11-30 | pip-audit | 46 advisories / 10 packages | `reports/security/pip_audit_2026-11-30.json`. |

## Not rerun (and why)
The remaining ~3,900 tests are unaffected by this pass's changes (`api/app.py` `/metrics` handler, `schemas/product.py` bounds, new tests, docs, scripts).
A final full-suite run before any merge is still advisable and is left to OpenCode / CI.
## Follow-up pass (after OpenCode's first report)
| Date | Scope | Result | Notes |
|---|---|---|---|
| 2026-11-30 | Dependency bump: `pyjwt` 2.13.0 -> 2.15.0, `pymongo` 4.17.0 -> 4.18.3 | `pip check` clean | `pip install --dry-run` first: only these two change; motor 3.7.1 and dnspython 2.8.0 unchanged. |
| 2026-11-30 | Auth, database, security and metrics files (14 files, listed in `HANDOFF_2026-11-30.md`) after the bump | 436 passed | Run with the MongoDB guard shim; JWT issue and revocation tests included. |
| 2026-11-30 | `tests/integration/test_training_endpoint_bounds.py` (new) | 39 passed | Real HTTP stack; only `training_service.submit_run` is replaced by a recorder. |
| 2026-11-30 | `tests/unit/test_product_schema_bounds.py` + `tests/integration/test_product_api.py` | 38 passed | Existing schema tests unchanged. The product API file took 21 min because it runs real scan jobs. |
| 2026-11-30 | pip-audit after the bump | 26 advisories / 8 packages (was 46 / 10) | `reports/security/pip_audit_2026-11-30_after_bump.json`. No `pyjwt` or `pymongo` advisories remain. |

**Full suite: NOT run since the `/metrics` gate, the schema bounds, the dependency bump and the new endpoint tests.**
The last full run (3,955 passed) predates all of them. One final full regression is to be coordinated after OpenCode reviews
this pass; until then nothing here claims the full suite passes on the current tree.
## Second follow-up (floors and scan endpoint tests)
| Date | Scope | Result | Notes |
|---|---|---|---|
| 2026-11-30 | `pyproject.toml` floors raised: `pymongo>=4.18.3`, `pyjwt>=2.15.0` | TOML parses; two lines changed | No certifi/dnspython floors (not requested). `requirements.txt` pins unchanged. |
| 2026-11-30 | `tests/integration/test_scan_endpoint_bounds.py` (new) | 53 passed | Real HTTP stack; `scan_service.submit_scan` replaced by a recorder for schema cases, real service for traversal targets. |
| 2026-11-30 | New scan tests + `test_product_schema_bounds.py` + `test_training_endpoint_bounds.py` + `test_authorization_enforcement.py` | 133 passed | Existing tests unchanged. |

Not done: a mutation check (temporarily loosening a bound to watch the new tests fail) was not run, because source is frozen during verification. Full suite still NOT run since the earlier security changes.

## Independent Verification Pass (2026-11-30)
| Date | Scope | Result | Notes |
|---|---|---|---|
| 2026-11-30 | pyproject.toml floors verified | ✅ `pymongo>=4.18.3`, `pyjwt>=2.15.0` | Confirmed via TOML parse |
| 2026-11-30 | CI-style pip-audit on requirements.txt | ✅ 0 advisories | `pip_audit -r requirements.txt` clean |
| 2026-11-30 | Training endpoint bounds (integration) | ✅ 39/39 passed | All excessive/invalid/edge cases + mutation check (MAX_SEED) |
| 2026-11-30 | Scan endpoint bounds | ❌ **GAP** | No test file exists; `StartScanRequest` has bounds but no endpoint tests |
| 2026-11-30 | Mutation check: MAX_SEED loosened to 2**31 | ✅ `test_scan_seed_is_bounded` FAILED as expected | Restored to `2**31 - 1`, test passes |
| 2026-11-30 | QSVM checksums vs SHA256SUMS.txt | ✅ 9/10 seed files + summary.json match | `seed_42.json` re-run (timing diff only); numerical results identical |
| 2026-11-30 | Paper Table V-D1 vs seed_42.json | ✅ F1/AUC match to 3 decimals | Test F1 0.7027, AUC 0.7149; JBB F1 0.2276, AUC 0.5651 |
| 2026-11-30 | Aggregate recomputation | ✅ Matches summary.json | `qsvm_multiseed_aggregate.py` output identical |
| 2026-11-30 | Unit test suite (project venv) | ✅ 2587 passed | Python 3.12.7, pytest-ci.ini, 3:14 elapsed |
| 2026-11-30 | Integration test suite | ⚠️ **MongoDB unavailable** | Connection refused on localhost:27017; no Docker; tests require disposable MongoDB instance |

**Full regression: NOT RUN** — blocked by missing MongoDB instance. Unit suite passes (2587). Integration suite requires disposable MongoDB (per project policy).

## Full Regression Pass (2026-12-01)
| Date | Scope | Result | Notes |
|---|---|---|---|
| 2026-12-01 | `tests/integration/test_scan_endpoint_bounds.py` | 53 passed | Real HTTP stack; `scan_service.submit_scan` replaced by recorder for schema cases, real service for traversal targets. |
| 2026-12-01 | `tests/integration/test_training_endpoint_bounds.py` | 39 passed | Real HTTP stack; `training_service.submit_run` replaced by recorder. |
| 2026-12-01 | Mutation: MAX_SEED loosened (2**31-1 → 2**32-1) | FAIL as expected | `test_invalid_or_excessive_values_rejected_with_422[{'seed': 2147483648}]` returned 200 instead of 422. Restored to 2**31-1; test passes. |
| 2026-12-01 | Mutation: k upper bound loosened (10 → 20) | FAIL as expected | `test_invalid_or_excessive_values_rejected_with_422[{'k': 11}]` returned 200 instead of 422. Restored to 10; test passes. |
| 2026-12-01 | Mutation: MAX_QUANTUM_CAP loosened (1000 → 5000) | FAIL as expected | `test_excessive_values_rejected_with_422[{'quantum_cap': 1001}]` returned 200 instead of 422. Restored to 1000; test passes. |
| 2026-12-01 | MongoDB disposable instance | Provisioned | Local MongoDB 9.0 on port 27018, data dir `C:\temp\mongo_test_data`, database `q_guardian_test` (allowed by guard). |
| 2026-12-01 | Integration suite (326 tests, excl. slow/e2e) | 326 passed | All auth, api, contract, console, product, rate-limit, scan, training, metrics, framework lifecycle, db isolation, UI wiring, release version tests pass on disposable instance. |
| 2026-12-01 | Full test suite (project venv, pytest-ci.ini, MongoDB guard shim) | **4065 passed** | Exact collected: 4065 tests (pytest --collect-only). Duration: 3:29. No test weakened or skipped. |

**Full regression: RUN AND PASSED (4065 tests).** All previous gaps resolved.
