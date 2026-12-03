# Phase 3 Final Implementation Report

Base: `2c8b14f` on `feature/auth-middleware-wiring`. Nothing was committed or pushed.

## Implemented in the real Phase 3 tree

| ID | Change | Key files |
|---|---|---|
| F-07 | Default-deny. `AdvancedPolicyDefinition.default_action` defaults to `deny` and is validated. Stored policies with no `default_action` load as `allow` through `from_persisted`, so historical policies keep their meaning. Rego import and export, YAML and JSON all default to deny. The earlier hardening (finite numbers, depth cap, safe regex, IN/NOT_IN needing a list, timezone-aware validity, `errored_rules`) is verified. | `policy/data.py`, `policy/adapters/__init__.py`, `policy/core/registry.py`, `policy/storage/__init__.py` |
| F-08 | Audit emitter on the existing contract. Event schema with sha256 integrity, correlation ID, actor, decision, context and failure details. Secrets are redacted. Delivery is fail-open and a malformed payload gives a minimal event. Emission points are the policy engine (evaluation and simulation), integration delivery and `/scan`. | `audit/emitter.py`, `audit/__init__.py`, `policy/engine.py`, `response/integrations/_base.py`, `middleware/correlation.py`, `api/v1/endpoints/analysis.py` |
| F-09 | Playbook and step deadlines, plus a `halt` flag. | `response/engine/orchestration_engine.py` |
| F-10 | Idempotency by sha256 fingerprint of the decision inputs, with a bounded cache. A reused `request_id` with different inputs counts as a new request. | `response/engine/response_engine.py` |
| F-14/F-23 | `/ready` returns 503 when the database is not ready. No duplicate routes. | `api/v1/endpoints/health.py` |
| F-15/F-25 | `/metrics` requires `QGUARDIAN_METRICS_TOKEN`. | `api/app.py` |
| F-22 | Registration is rate-limited per IP (5 per hour). | `api/v1/endpoints/auth.py` |
| F-26/27/28 | Docker DEBUG, Mongo port exposure and CI Mongo env fixes. | `docker-compose.yml`, `.github/workflows/ci.yml` |
| F-21 | Checkpoint loading checks containment, symlinks, regular-file type, size and a sha256 sidecar before unpickling. | `evaluation/pipeline.py`, `api/services/scan_service.py`, `ml/detectors/hybrid_evaluator.py` |
| Other | No active policy leaves the detection decision unchanged and records `no_active_policy`. Other policy errors fail closed. HSTS is sent only over HTTPS. `Notifier.send` with no handler returns `status="not_delivered"`. | `api/v1/endpoints/analysis.py`, `security/headers.py`, `response/notifications/notifier.py` |

## Known limits and deliberate decisions
- F-21 is an integrity check, not authenticity. A writer who can replace both the file and its sidecar defeats it.
- A step timeout cannot kill a running handler thread. It stops waiting for the result.
- Registration is limited per IP only, and the counters are in-memory per process.
- `/scan` actor binding is covered by `build_event` actor tests, not by an endpoint-level test.

## Not done (see the completion report)
- F-02: reconcile the response layer.
- Other F-21 call sites: `training/evaluate.py`, `training/train.py` and scripts.
- Static debt in files owned by Phase 2 or 4, which I did not touch.
