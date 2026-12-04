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

### 4.1 Quantum backend selection

`POST /api/v1/analysis/scan` also accepts `quantum_backend`: `auto | local-simulator | qiskit-aer |
pennylane` (anything else is HTTP 422). `auto` or omitted keeps the backend the model was built
with (the built-in local simulator).

* The QSVM kernel is a SWAP-test overlap, so any simulator that runs the framework's circuit
  dictionaries estimates the same quantity. The stored model is not retrained or modified: a
  per-request copy of the model gets a kernel on the chosen backend (`evaluation/scan_backends.py`).
* An explicit backend is used or refused with `quantum_backend_unavailable` (SDK missing,
  initialisation failed) or `quantum_backend_unsupported`; it is never replaced by another one.
  QML then has no provider and is **unavailable** (REVIEW); HYD runs the classical providers and is
  **degraded** (`executed = ml`).
* What ran is read from the backend (`provenance()`), reported per provider as `backend` (the
  backend's own type id) and `backend_id` (the selectable id; empty if none ran). The mode report
  carries `requested_backend`. `execution_kind` is `simulated`; `is_hardware` is never true here.
* `qiskit-aer` runs framework circuit dicts through the dict-to-`QuantumCircuit` adapter that was
  written and tested in the main worktree (`QiskitAerBackend`); it was copied unchanged and made
  to coexist with the Phase 7 resource limits (circuit dicts are bounded before conversion).
* The scores differ slightly between backends because each estimates the kernel from finite shots.
  Cold Aer/PennyLane scans are slower (seconds, first use) than the local simulator.
* `GET /console/models` `quantum.scan_backends` lists each selectable backend (SDK importable) and
  `/console/summary` `inference.quantum_backend_used` counts the backend that actually ran in
  stored scans. "Available" is capability only.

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
* In the default interpreter only `qiskit` is installed, so the QSVM runs on the built-in
  `LocalSimulatorBackend`; Aer and PennyLane exist in the 3.13 quantum environment and are selectable
  there (section 4.1).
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

### Detection-quality limitations (unchanged by this work, stated plainly)

* Recall on unseen attack prompts is about 30%; indirect prompt injection is mostly missed; the
  features are length-sensitive (long benign text is scored higher).
* The model score does not feed the decision engine directly: a finding is raised only when the
  fused score reaches 0.5, so ML moves a decision only through that threshold finding.
* The isolation forest is noisy on benign text (0.45 on a geography question), which the soft vote
  dilutes but does not remove.
* Confidence is provider agreement and reads 1.0 when providers agree, including when wrong.
* Thresholds, training artifacts and weights were deliberately not changed here.

## 8. Compatibility

No breaking change. New: request `mode` and `quantum_backend`, provider `backend_id`, mode `requested_backend`, response `inference`, `/console/models` keys
(`ml.artifacts`, `ml.registered`, `ml.runtime`, `ml.active_providers`, `quantum.capability`,
`quantum.artifact_trained_with_quantum`, `quantum.provider_initialized`), `quantum.scan_backends`, `/console/summary`
`inference` (incl. `quantum_backend_used`). Behaviour change: a policy `warn`/`review` no longer lowers an existing decision.
