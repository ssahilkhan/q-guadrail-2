# Degraded-detection policy and ML availability reporting

Scope: P0 of the 2026-12-04 ML contribution audit. This page covers availability reporting, the
decision policy when ML is not fully working, and how an all-providers-failed result is handled.
It does not change how ML scores influence decisions (they still do not; that is separate work).

## 1. ML availability on every scan

Every scan response carries an explicit state. It is never inferred from a risk score.

| `ml_status` | Meaning | `degraded` |
|---|---|---|
| `available` | ML ran and every expected provider contributed | false |
| `degraded` | ML ran but at least one expected provider did not contribute | true |
| `unavailable` | ML was expected but produced no valid inference (model missing or corrupt, detector crashed, every provider failed) | true |
| `not_configured` | No ML detector registered and none expected (rule-only library use) | false |
| `disabled` | ML turned off on purpose (`MLConfig.enabled = False`) | false |

Where it appears, on `POST /api/v1/analysis/scan`, `GET /api/v1/analysis/{id}` and the history list:

* `data.ml_status`, `data.detection_degraded`, `data.detection` (top level of the item);
* `data.payload.detection` (the same block inside the stored payload).

Records stored before this field existed report `ml_status: "unknown"`, never `available`.

`detection` fields: `ml_status`, `degraded`, `required_failed`, `detection_mode`
(`rules_and_ml`, `rules_and_ml_degraded`, `rules_only_degraded`, `rules_only`), `reason_codes`,
`providers` (`provider_id`, `status` ok/failed, `reason_code`), `policy_applied`,
`decision_floor`, `response_mode`.

Reason codes are stable and carry no paths, exception text or secrets:
`ml_model_not_found`, `ml_model_integrity_failed`, `ml_model_load_failed`, `ml_detector_error`,
`ml_classifier_error`, `ml_all_providers_failed`, `ml_provider_failed`,
`ml_optional_provider_failed`, `ml_inference_error`.

When ML is `unavailable`, no `ml_risk_score`, `ml_predictions` or `ml_anomaly_score` are reported
and no inference events are published. A 0.0 there would read as a benign prediction.

## 2. Decision policy (`MLConfig.degraded_policy`)

The policy is a **floor**: it can raise a decision, never lower one. There is no option that lets a
degraded scan return a plain ALLOW; to run without ML on purpose, set `enabled = False`
(reported as `disabled`, not degraded).

| Situation | Default floor | Options |
|---|---|---|
| `unavailable` | `review` | `unavailable_action`: `review`, `warn`, `reject` |
| `degraded`, a required provider failed | `warn` | `partial_action`: `warn`, `review` |
| `degraded`, only an optional provider failed (quantum `qsvm`) | none; reported only | not configurable |
| `available`, `not_configured`, `disabled` | none | |
| input failed validation | `review` (unchanged, existing behaviour) | |

`reject` answers `HTTP 503` with error code `DETECTION_UNAVAILABLE` and no verdict; library callers
of `ThreatAnalysisPlugin.scan_prompt` still receive a REVIEW decision, never ALLOW.

Why REVIEW and not 503 by default: REVIEW keeps the service answering and sends every scan to a
human while ML is out, so it fails safe without an outage. 503 is for deployments that must not
return any verdict without ML.

Rule findings still decide as before: a BLOCK stays BLOCK, and the floor only lifts weaker results.

## 3. All providers failed

If every provider fails (or fusion itself fails) the fused 0.0 is a placeholder, not a score.
`HybridFusionEngine.fuse` sets `metadata["inference_valid"] = False`; the detector then reports
`status: "unavailable"`, `reason_code: "ml_all_providers_failed"` and withholds `fused_score`. A
rule-provider exception is now an invalid provider (excluded from the vote), not a valid benign 0.0.

## 4. Readiness

`GET /api/v1/health/ready` now includes `degraded` and `ml` (`ml_status`, `reason_codes`, `detectors`,
`degraded_policy`, `accepting_scans`). It attempts the cached, integrity-checked model load, so a
missing or corrupt model is reported before the first scan. The probe returns HTTP 503 only when the
database is down or the policy would reject scans (`unavailable_action = "reject"`); otherwise a
degraded ML layer returns 200 with `degraded: true`. `/health` (liveness) is unchanged.

## 5. Operator notes

* Missing or corrupt model: scans return REVIEW with `ml_status: "unavailable"`; restore the bundle
  and restart (a load failure is cached until restart).
* `ml_status: "degraded"` with `ml_optional_provider_failed` is informational (quantum provider).
* Dashboards should alert on `detection_degraded` and on `/ready` `degraded`, not on risk scores.
