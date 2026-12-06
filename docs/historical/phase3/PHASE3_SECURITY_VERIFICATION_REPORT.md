# Phase 3 Security Verification Report

| Item | Status | Evidence |
|---|---|---|
| F-07 default-deny | Verified | `test_policy_default_deny.py`; no-match, missing-field and invalid-default cases; legacy policies keep `allow`. |
| Policy hardening | Verified | NaN raises `PolicyEvaluationError`; depth cap; IN needs a list; naive datetimes rejected. |
| F-08 audit | Verified | `test_audit_f08.py`: schema and hash, tamper detection, correlation and actor propagation, redaction of 5 secret shapes, fail-open on emitter failure, `response_failed` on delivery failure. |
| F-15/F-25 metrics | Verified | `test_metrics_endpoint.py`. |
| F-22 registration limit | Verified | 429 after 5 attempts per IP. Counters are in-memory per process. |
| HSTS | Fixed | Sent only over HTTPS. |
| F-21 deserialization | Partly verified | Integrity only. Other call sites remain (see below). |
| F-09 / F-10 | Verified | `test_response_timeouts_idempotency.py`. A step timeout does not kill the handler thread. |
| JWT adversarial | Verified | Algorithm confusion, `none` and key confusion all raise `AuthenticationError`. |
| API-key store failure | Fails closed | |
| Real database | Not touched | Only `q_guardian_test` on port 27017. Port 27018 was not touched. |

## Open security items
- F-21: `training/evaluate.py`, `training/train.py` and scripts still load without the integrity wrapper.
- F-02 response-layer reconciliation is not done.
- `ruff` still reports issues in Phase 2 and Phase 4 files (`security/auth.py`, `quantum/*`, `secret_management/*`). I did not touch them.
- `mypy` reports 69 errors in 16 files. 40 are in `quantum/benchmarking.py`. Twelve are in Phase 3 areas: `response/integrations/_base.py` (2), `evaluation/pipeline.py` (2), `api/services/job_runner.py` (2), `api/services/analytics_service.py` (2), `api/realtime/events.py` (2), `api/services/training_service.py` (1), `api/v1/endpoints/api_keys.py` (1). Some of these predate this work. None has been fixed or checked against the base commit.
