# Unified ML / QML / HYD inference contract

Scope: the "Unified ML/QML/HYD Inference and UI Integration" milestone. It defines one result
shape for every inference mode, makes the API, stored history and dashboard report the same facts,
and keeps the approved P0 degraded-detection policy. It does not change thresholds, features,
training, quantum algorithms or fusion weights.

## 1. Existing flow (read from the code, not the docs)

```
POST /api/v1/analysis/scan            api/v1/endpoints/analysis.py
  -> AnalysisService.scan             api/services/analysis.py
       -> ThreatAnalysisPlugin.scan_prompt        ml/plugin.py
            normalize -> validate -> features -> RuleEngine findings
            -> InferenceEngine.run                ml/inference/engine.py
                 -> HybridEvaluatorPromptDetector.detect   ml/detectors/hybrid_evaluator.py
                      -> HybridEvaluator.score_text_inference   evaluation/pipeline.py
                           -> HybridFusionEngine (weighted soft vote) over providers:
                              rule-engine, isolation-forest, random-forest, xgboost, [qsvm]
            -> assess_detection (P0 availability)  -> SecurityDecisionEngine (+ degraded floor)
            -> build_inference_report              security/inference_contract.py   (new)
       -> AdvancedPolicyEngine.evaluate (escalate-only)
       -> history.add -> response
GET  /console/models, /console/summary, /analysis, /analysis/{id}   -> dashboard
```

Where ML, QML and HYD used to diverge: they did not exist as concepts. The scan ran every provider
the loaded model carried, and quantum took part only if the model happened to include a QSVM. A
caller could not ask for a mode, and the response could not say which one ran. Quantum was
described on the Quantum page as "not part of the default scan path", while the scan path did run
a QSVM whenever the model had one.

## 2. Modes

| Mode | Runs | Executed when |
|---|---|---|
| `ml` | rule engine, isolation forest, random forest, XGBoost | a classical provider contributed |
| `qml` | QSVM only | the QSVM contributed and nothing else did |
| `hyd` | all of the above, fused | classical and quantum both contributed |
| `auto` (default) | every provider the loaded model has | whatever contributed |

`requested` is what the caller asked for. `executed` is derived from which providers returned a
valid result that entered fusion, never from the request. `fulfilled` says whether they match.

* `qml` against a model without a usable quantum provider is **unavailable** (`qml_not_available`,
  decision REVIEW under the P0 policy). Classical providers are never substituted for it.
* `hyd` against such a model runs the classical providers and reports **degraded**
  (`ml_quantum_not_available`, optional-provider gap): `executed = ml`, `fulfilled = false`,
  benign prompts stay ALLOW.
* `ml` never runs the QSVM, so a failing QSVM does not degrade an ML scan.

## 3. Canonical result (`data.inference`, also `data.payload.inference`)

Additive: every existing response field is unchanged. Records stored before the contract have
`inference: null` and `ml_status: "unknown"`; nothing is reconstructed.

| Field | Meaning |
|---|---|
| `contract_version` | `"1.0"` |
| `mode` | `requested`, `executed` (or null), `fulfilled`, `reason_codes` |
| `decision` | final decision after the policy layer |
| `risk.score` | **decision risk**: severity-weighted finding confidence from the decision engine (the pre-existing `risk_score`) |
| `risk.model_score` | **model score**: fused weighted soft-vote threat probability over contributing providers; null when no valid inference |
| `confidence` | provider **agreement** (weighted share of contributors whose own verdict matches the fused one). Uncalibrated; labelled `ensemble_agreement_uncalibrated`. Null when no valid inference |
| `detection` | P0 availability: `ml_status`, `degraded`, `required_failed`, `reason_codes`, `policy_applied`, `decision_floor` |
| `providers[]` | per provider: `provider_id`, `provider_type`, `state` (contributed / failed / not_requested / not_available), `attempted`, `executed`, `succeeded`, `score` (only if succeeded), `contributed`, `weight`, `effective_weight`, `execution_kind`, `backend`, `is_hardware`, `reason_code`, `reason` |
| `fusion` | `strategy`, `fused_score`, `recomputed_score` (independent `sum(w x score)/sum(w)`), `reproducible`, `threshold`, `weights`, `effective_weights`, `excluded` |
| `model` | detector, artifact label, runtime state, registered providers, quantum state |
| `policy` | degraded policy applied, policy-engine result, `policy_override`, `decision_before_policy` |
| `execution` | processing time, whether ML executed |

Rules the builder enforces: a score exists only for a provider that succeeded; non-finite or
out-of-range scores are dropped; an unavailable inference has no `model_score`, no `confidence`
and no fused score; classical providers report `execution_kind: "classical"` and no provider is
ever reported as hardware unless the backend says so.

`executed` for a provider means its own backend ran (a crash, timeout or busy quantum queue is
`executed: false`). `attempted` means fusion invoked it.

## 4. Request

`POST /api/v1/analysis/scan` accepts optional `mode`: `auto | ml | qml | hyd` (anything else is
HTTP 422). Omitting it is `auto`, which is the previous behaviour.

## 5. Dashboard

* Scanner: mode selector; the result renders `inference` only. The old static "Active" ML badge,
  the "(rule findings)" risk label and the duplicated summary fields were removed.
* Detection list and report: ML status and the mode that ran (with what was asked, if different).
* Models: four separate lists, never merged: artifact inventory (disk), registered components,
  loaded runtime models (from the running detector), active providers.
* Quantum: capability, quantum-trained artifact, provider initialised, and live participation
  counted from stored scans. It no longer claims quantum is outside the scan path.
* Dashboard: "Live Prompt Scans" (from `/console/summary` `inference`) is separate from the batch
  evaluation scans, which are relabelled as such.

## 6. Defects fixed on the way

1. Policy engine could **lower** a decision (a matched `warn` policy turned a BLOCK into WARN). It
   now only escalates; `policy_override` is true only when it changed the decision.
2. The Scanner showed a hard-coded "Active" ML badge whenever any ML score existed.
3. Headline risk was labelled "(rule findings)" although ML findings feed it.
4. `statusBadge` rendered `available` in the warning colour; availability now has its own tones.
5. The Quantum page contradicted the scan path.

## 7. Findings recorded, not changed (separate milestones)

* **Production bundle has no quantum provider.** `artifacts/training_xgboost_fix/model` was trained
  with `quantum: false` (its `params.json` still lists a `qsvm` weight, which is configuration,
  not a provider). QML is therefore **unavailable on the production artifact**; HYD runs as ML
  with a degraded status. QML/HYD success is demonstrated on a quantum-trained bundle built in the
  tests, on the local simulator. Real hardware was not used.
* `qiskit` is installed but `qiskit_machine_learning`, `qiskit_aer` and `pennylane` are not; the
  QSVM runs on the built-in `LocalSimulatorBackend`.
* **Finite-shot kernel noise.** Measured at 64 shots on a 6-sample Gram matrix of a trained scan QSVM
  (production config uses 128), the matrix was not positive semidefinite (smallest eigenvalue
  about -0.10). The closed-form
  overlap check passes at 20,000 shots. Whether this hurts QSVM accuracy is an open question for
  the quantum milestone.
* Detection quality is unchanged: 30% attack recall on unseen prompts, length bias and indirect
  injection remain. Example: the isolation forest scored 0.45 on a benign geography question.
* The decision engine still does not use the model score directly; ML influences decisions only
  through the finding it raises at or above the threshold (0.5).
* Confidence is an agreement measure. It reads 1.0 whenever providers agree, including when they
  agree on a wrong answer. It is not calibrated and must not be read as a probability.
* The degraded policy is code-configured (no environment override), and a model load failure is
  cached until restart (both from P0).

## 8. Compatibility

No breaking change. New: request `mode`, response `inference`, `/console/models` keys
(`ml.artifacts`, `ml.registered`, `ml.runtime`, `ml.active_providers`, `quantum.capability`,
`quantum.artifact_trained_with_quantum`, `quantum.provider_initialized`), `/console/summary`
`inference`. Behaviour change: a policy `warn`/`review` no longer lowers an existing decision.
