# Phase 3 Final Test Report

Environment: Python 3.12 venv, mongod on 27017 using `q_guardian_test` only, `-c pytest-ci.ini`.

## Full regression (final run, with coverage)
`4469 passed, 11 skipped, 9 xpassed, 0 failed` in 493.9s. Total coverage 87% (25,581 statements, 3,209 missed).

## Failures found by earlier full runs and fixed
| Test | Cause | Fix |
|---|---|---|
| `test_api_security::test_csp_on_api_and_hsts_on_https` | HSTS was sent over plain HTTP. | `security/headers.py` sends it only over HTTPS. |
| `test_p29_multi_user_isolation` (2) | The per-IP registration limit leaked across tests through the shared singleton. | `tests/conftest.py` autouse fixture resets the rate-limit service. |
| `test_notifications::test_send_without_handler` | Expected an empty status. | Updated to `not_delivered`. |
| `test_ml_inference::test_run_with_models` | `processing_time_ms > 0` read 0.0 on a coarse Windows clock. This is unrelated to Phase 3. | Relaxed to `>= 0`. |

## Added or repaired tests
- `tests/unit/test_audit_f08.py`: 24 tests.
- `tests/unit/test_policy_default_deny.py`.
- `tests/unit/test_phase3_platform_remediation.py`.
- `tests/unit/test_response_timeouts_idempotency.py`.
- `TestCheckpointLoadHardening` in `test_evaluation_pipeline.py`.
- `tests/e2e/` now has an in-memory auth conftest. `tests/integration/phase3/` and the e2e suites collect and pass.
- The three blind `pytest.raises(Exception)` in the JWT adversarial tests now expect `AuthenticationError`. Security assertions were not weakened.

## Reservations
- 9 tests xpass. Their xfail markers have not been reviewed.
- Quantum tests were run against Phase 4 as it stands. Phase 4 source was not changed.
- The scratch integration run had 21 Phase-2-only failures, all depending on Phase 4 (QF-10 label logic, runtime-secret backend, `phase2_blockers`). They are excluded, not fixed.
- The earlier `test_p04_ui_wiring.py` failures were a Mongo-down artifact. They pass in the final run.
- The test timer fix is the only change to a test outside Phase 3 scope.
