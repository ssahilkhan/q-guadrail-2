# Q-Guardian technical baseline (code-traced)

Repo investigated (read-only): `D:\Projects\Quantum\Q_Gaudrail_main_candidate`, branch `release/main-candidate`.
HEAD `914dec0` is as stated in the task; it was not independently verified (no git access used).
Investigation date: 2026-12-05. Package version in `pyproject.toml`: `2.0.0`.

Conventions
- All paths are relative to the repo root. `file:function` = where the behaviour is implemented.
- Nothing was executed. Every behavioural statement comes from reading code, or from committed artifact
  files (`artifacts/**`), which I read but did not regenerate. Statements marked **[inference]** are my
  deduction from code, not something the code states.
- Docs were used only as pointers. Where a doc disagrees with code it is listed in section 12.
- Status tags: `IMPLEMENTED-AND-WIRED` (called on the production scan path), `IMPLEMENTED-UNWIRED`
  (real code, nothing on the scan path calls it), `EXPERIMENTAL` (research/benchmark code),
  `INTERFACE-ONLY` (stub, dead config, or abstract), `UNVERIFIED` (reason given).

---

## 0. Headline findings (read this first)

1. There are **two different "scan" endpoints**. `POST /api/v1/analysis/scan` scores one prompt.
   `POST /api/v1/scans` is a *dataset-level* benchmark job (cross-validation or checkpoint evaluation)
   whose "verdict" measures **detector recall on a labelled pool, not prompt risk** (section 1).
2. The shipped production model (`artifacts/training_xgboost_fix/model`) has `"quantum": false` in
   `params.json`. **Quantum does not participate in default production inference.** The QSVM code path is
   wired but inert with this artifact. The only published quantum bundle (`artifacts/test_model_quantum`)
   is a pre-`input_range` checkpoint that docs say the runtime refuses.
3. The production scan path uses exactly **one fusion strategy, `weighted_voting`**
   (`evaluation/pipeline.py:SCAN_FUSION_STRATEGY`). The other five strategies (including Bayesian) are
   implemented and unit-tested but unreachable from any scan, config or API setting.
4. The `risk/` package (risk engine, trust engine, confidence engine, risk policy, actions,
   `risk/explainability`) and the whole `response/` package are **not on the scan path**. Only
   `examples/prompt_test_harness.py` chains detection -> fusion -> risk -> policy -> response, on a
   synthetic-corpus model.
5. The `policy/` engine *is called* on every API scan, but the default deployment registers no policy, so it
   returns `no_active_policy` and changes nothing.
6. Final decisions come from a hand-written severity cascade (`security/decision.py`), not from the ML
   score. ML influences the decision only by emitting one synthetic finding when fused score >= 0.5.
   That finding is at most HIGH, and no shipped detector ever emits CRITICAL, so the ML layer alone can
   never produce BLOCK.
7. Shipped model quality is weak off-distribution: fusion recall 0.383 on internal test and 0.01 on the
   external JBB set at the fixed 0.5 threshold (`artifacts/training_xgboost_fix/evaluation.md`).
8. The QSVM sees only the **first five** of 43 features (`length`, `word_count`, `line_count`,
   `token_estimate`, `entropy`), through single-qubit Ry angle encoding with no entangling gates.
   **[inference]** the resulting kernel is a product-state kernel, classically computable in closed form.

---

## 1. What problem does Q-Guardian solve (per the code)?

Prompt-level screening of text sent to an LLM/agent: classify a prompt as ALLOW / WARN / REVIEW / BLOCK
for prompt injection, jailbreak, system-prompt leak, exfiltration, encoding obfuscation and homoglyph
spoofing. The scope is **prompt text only**.

| Entrypoint | Path | What it really does |
|---|---|---|
| Per-prompt scan (the product) | `POST /api/v1/analysis/scan` -> `api/v1/endpoints/analysis.py:scan_prompt` -> `api/services/analysis.py:AnalysisService.scan` | Runs the pipeline in section 2 on one prompt; persists to Mongo history |
| Dataset "security scan" | `POST /api/v1/scans` -> `api/v1/endpoints/scans.py:start_scan` -> `api/services/scan_service.py:submit_scan/_run_scan` | Background job: K-fold CV (`evaluation/benchmark.py:DetectionBenchmark`) or `model_eval` of a saved checkpoint on `test`+`external_eval` pools; verdict from fusion recall |
| Python SDK | `sdk/client.py:scan_prompt` | HTTP client for `/analysis/scan`. No local detection |
| SDK facade | `sdk/guardian.py:Guardian.scan_prompt` | Dispatches to plugins registered for interface `prompt_scanner`. `pyproject.toml` declares no `q_guardian.plugins` entry point, so with no manual registration it returns `{}` |
| CLI | `cli.py` (`q-guardian dataset/model/benchmark`) | Dataset prep, training, evaluation, benchmark. **No single-prompt scan command** |
| Demo REPL | `scripts/prompt_cli.py` -> `examples/prompt_test_harness.py:Pipeline` | Separate demo pipeline (trains on a synthetic corpus). Not production |

Scope limits visible in code: no scanning of tool calls, agent memory or model outputs in the API path.
`runtime/` tracks sessions/tools/memory but does not classify them (`runtime/managers.py`).
The LangGraph adapter (`adapters/langgraph.py:process_prompt`) re-runs a **rule-only** pipeline.

Nomenclature trap: `/scans` verdict levels (`low_risk`/`review`/`high_risk`,
`scan_service.py:_verdict`, thresholds 0.8/0.5 on fusion recall) mean "the detector's recall on this pool is
high/medium/low". `low_risk` does not mean the data is low risk.

---

## 2. Actual detection architecture: scan endpoint to final verdict

Trace for `POST /api/v1/analysis/scan` (auth: `Depends(get_current_principal)` at router level plus
`require_permission("scan:create")`):

| # | Step | Function (file) | Notes |
|---|---|---|---|
| 1 | Request schema | `schemas/console.py:ScanRequestSchema` | `prompt` (<=100k chars), optional `mode` in {auto,ml,qml,hyd}, `quantum_backend` in {auto,local-simulator,qiskit-aer,pennylane} |
| 2 | Context vars | `AnalysisService.scan` sets `requested_inference_mode`, `requested_quantum_backend` (`security/inference_contract.py`) | Detector reads them without a signature change |
| 3 | Orchestrate | `ml/plugin.py:ThreatAnalysisPlugin.scan_prompt` | Singleton via `get_analysis_service()` (lru_cache) |
| 4 | Normalize | `security/pipeline.py:PromptNormalizer.normalize` | NFKC, strip Unicode Cf/Cc, collapse whitespace |
| 5 | Validate | `PromptValidator.validate` | empty / >100k chars / >10k lines / U+FFFD / NUL |
| 6 | Features | `PromptFeatureExtractor.extract` | length, entropy, URL count, keyword hits, etc. (15 fields) |
| 7 | Rules | `RuleEngine.analyze` (19 default rules; `security/encoding.py`, `security/homoglyph.py`) | Runs even when validation failed |
| 8 | ML inference | `ml/inference/engine.py:InferenceEngine.run` -> `ml/detectors/hybrid_evaluator.py:HybridEvaluatorPromptDetector.detect` | Only if `MLConfig().enabled` and a detector is registered |
| 8a | Lazy model load | `_ensure_loaded` -> `evaluation/pipeline.py:HybridEvaluator.load_state` | sha256 sidecar required; joblib/pickle; load in thread |
| 8b | Mode selection | `inference_contract.py:providers_for_mode` | ml = classical, qml = qsvm only, hyd/auto = all registered |
| 8c | Feature vector | `HybridEvaluator.vector` -> `ml/feature_pipeline.py:MLFeatureProvider.extract_vector` -> `StandardScaler` | 43 handcrafted features; the `features` arg passed to the detector is ignored |
| 8d | Providers | `quantum/fusion/adapters.py:RuleEngineProvider/ClassicalModelProvider/QuantumModelProvider`, `evaluation/pipeline.py:ScanQuantumProvider` | rule-engine, isolation-forest, random-forest, xgboost, [qsvm] |
| 8e | Fusion | `quantum/fusion/engine.py:HybridFusionEngine.fuse(calibrate=False)` with `strategies/weighted_voting.py:WeightedVotingStrategy` | see section 5 |
| 8f | ML finding | `HybridEvaluatorPromptDetector._run_detection` | One `PromptFinding(rule_id="hybrid-evaluator")` iff fused >= 0.5 |
| 9 | Merge | `ThreatAnalysisPlugin.scan_prompt`: `analysis.findings.extend(ml_result.findings)` | rule + ML findings in one list |
| 10 | Availability | `ml/plugin.py:assess_detection` -> `security/detection_status.py:DetectionStatus` | states: available/degraded/unavailable/not_configured/disabled |
| 11 | Decision | `security/decision.py:SecurityDecisionEngine.decide` (+ `_apply_degraded_policy`) | cascade, section 6 |
| 12 | Report | `security/inference_contract.py:build_inference_report` | `analysis.inference` |
| 13 | Policy | `AnalysisService.scan` -> `policy/engine.py:AdvancedPolicyEngine.evaluate` | escalate-only; no-op by default |
| 14 | Persist/audit | `database/repositories/analysis_history.py`; `audit.emit_audit_event` | SCAN_INITIATED/COMPLETED/FAILED |
| 15 | Response | `endpoints/analysis.py:_to_item` -> `AnalysisItemSchema` | `decision`, `risk_score`, `detection`, `inference`, full `payload` |

Not on the path (verified by grep, no imports from `api/`): `risk/*`, `response/*`, `embeddings/*`,
`quantum/inference`, `quantum/models/manager`, `quantum/plugin`, `ml/models/ensemble.py`,
`ThreatAnalysisPlugin.initialize` (never called by `api/`, so `_publish_events` returns early and no
event-bus events are emitted on API scans).

The production model is found via `ml/detectors/hybrid_evaluator.py:default_model_dir` =
`artifacts_root()/artifacts/training_xgboost_fix/model`; `api/services/artifacts.py:artifacts_root` uses
`QGUARDIAN_ARTIFACTS_DIR`, else CWD if it contains `src/q_guardian`, else the source tree. A different
working directory without that env var means "model not found" (decision floor REVIEW, see section 4).

---

## 3. How rule-based, classical ML and quantum ML are integrated

Integration is **two-level**, and rules appear twice:

1. Level A (decision input): rule findings (`RuleEngine`) and one optional ML finding are concatenated into
   `analysis.findings`. `SecurityDecisionEngine` sees only findings.
2. Level B (inside the ML detector): `HybridEvaluator` fuses five providers by weighted soft vote:
   `rule-engine` 0.15, `isolation-forest` 0.10, `random-forest` 0.35, `xgboost` 0.25, `qsvm` 0.15
   (`evaluation/pipeline.py:DEFAULT_PROVIDER_WEIGHTS`; identical in `artifacts/.../params.json`).
   The `rule-engine` provider is a *second* run of the same `RuleEngine` (`RuleEngineProvider`) turned into a
   probability.

Consequence **[inference]**: one rule hit can contribute to the decision twice (as a finding, and by raising
the fused score that produces the ML finding). Evidence is not independent.

Provider score semantics (all mapped to a `threat` probability so they can be averaged,
`quantum/fusion/adapters.py`):

| Provider | Threat score `p_i` |
|---|---|
| rule-engine | `min(1, sum(severity weight))`, weights info .1, low .2, med .5, high .8, crit 1.0; rule confidences are ignored |
| isolation-forest | `clamp(0.5 - IsolationForest.decision_function)`; trained unsupervised on all (mostly benign) rows, `contamination=0.2` (`ml/models/anomaly.py`) |
| random-forest / xgboost | `1 - P(benign)` from `predict_proba` (uncalibrated) (`ml/models/classifier.py`, `ClassicalModelProvider`) |
| qsvm | `P(class 1)` = softmax of SVM margins `[-d, d]` (not calibrated, per comment in `quantum/models/qsvm.py:predict`) |

Quantum is a *provider inside the evaluator*, not a separate path. With the shipped artifact
(`quantum:false`) `HybridEvaluator.qsvm is None`, `quantum_status={"state":"absent"}` and the provider list is
4 classical providers. Requesting `qml` yields `unavailable` (reason `qml_not_available`); `hyd` yields
`degraded` with `ml_quantum_not_available`, `executed=ml` (`hybrid_evaluator.py:_run_detection`,
`inference_contract.py:derive_executed_mode`).

Other things that look like integration but are not:
`ml/models/ensemble.py:EnsembleDetector`, `ml/training/trainer.py`, `ml/storage.py:ModelStorage`,
`ml/models/model_manager.py` (persistence side), `models/ml/` (empty directory, default
`MLConfig.model_storage_path`), `embeddings/` (library), `MLConfig.use_tfidf/ngram_range/ensemble_weights/
use_statistical` (zero readers outside `ml/config.py`; grep).

---

## 4. Failure behaviour: provider unavailable, model not loaded, quantum backend missing

Verified in `ml/plugin.py:assess_detection`, `security/decision.py:_apply_degraded_policy`,
`security/detection_status.py`, `ml/detectors/hybrid_evaluator.py`, `evaluation/pipeline.py`.

| Situation | `ml_status` | Decision effect | Evidence |
|---|---|---|---|
| `MLConfig.enabled=False` | `disabled` | none (rules only) | `assess_detection` |
| Enabled, no detector and none declared | `not_configured` | none | `assess_detection` |
| Artifact missing at startup | `unavailable` (`ml_model_not_found`) | floor **REVIEW** | `AnalysisService._register_hybrid_evaluator_detector` -> `declare_ml_unavailable` |
| Artifact corrupt / sha256 mismatch / load error | `unavailable` (`ml_model_integrity_failed` / `ml_model_load_failed`) | floor REVIEW | `classify_load_error` (keyword match on exception text) |
| Detector or engine raised | `unavailable` (`ml_detector_error` / `ml_inference_error`) | floor REVIEW | `InferenceEngine.run` except; `scan_prompt` except |
| All providers invalid / fusion failed | `unavailable` (`ml_all_providers_failed`) | floor REVIEW; fused 0.0 withheld | `HybridFusionEngine.fuse` sets `inference_valid`; `_run_detection` |
| A required classical provider failed | `degraded` | floor **WARN** | `required_failed=True` |
| Only the optional provider `qsvm` failed/absent/timeout (20 s) | `degraded` | **no floor**; `policy_applied="none_optional_provider_only"` | `OPTIONAL_PROVIDER_IDS={"qsvm"}`; `ScanQuantumProvider` timeout |
| Explicit backend unusable (`qiskit-aer`/`pennylane` SDK missing) | qsvm excluded with `quantum_backend_unavailable`; never substituted | as above | `evaluation/scan_backends.py:_build`, `ScanQuantumProvider._target_for` |
| `qml` requested, no quantum provider | `unavailable` (`qml_not_available`); classical NOT substituted | floor REVIEW | `_run_detection` |
| Quantum workers all stuck | qsvm invalid ("workers are busy") | as optional failure | `_quantum_abandoned >= QUANTUM_SCAN_WORKERS` |
| Legacy quantum checkpoint | `quantum_status=incompatible`; qsvm excluded | as optional failure | `_quantum_checkpoint_problem` |
| Input fails validation | n/a | REVIEW with `risk_score=0.0` (early return; degraded policy skipped) | `decide` |

Policy options (`DegradedDetectionPolicy`): `unavailable_action` review|warn|**reject**;
`partial_action` warn|review. `reject` makes `AnalysisService.scan` raise `DetectionUnavailableError`
(HTTP 503, code `DETECTION_UNAVAILABLE`). The floor can only raise a decision.

Verified caveat: `MLConfig` is a plain `BaseModel` constructed with defaults
(`AnalysisService.__init__`, `ThreatAnalysisPlugin.__init__`); I found **no env var or settings wiring** for
`enabled` or `degraded_policy`. The docs say operators "set `enabled=False`"; in the shipped API that means a
code change. `reject` is likewise reachable only programmatically.

Doc claim confirmed by code: `docs/DEGRADED_DETECTION_POLICY.md` defaults (REVIEW / WARN / optional=none).
Also confirmed: a crashed rule provider is excluded, not counted as a benign vote
(`RuleEngineProvider.predict` except branch); invalid/NaN quantum output is excluded
(`QuantumModelProvider._malformed_numbers`); single-class QSVM is excluded (`degenerate`).

Residual gap (verified): `policy_context["ml_risk_score"]` defaults to `0.0` when ML is unavailable
(`AnalysisService._build_policy_context`). The code comment says rules must read `ml_status`, but a
comparator rule on `ml_risk_score` would treat "no model" as "benign".

---

## 5. Fusion strategies: what exists, what runs

Inventory (`quantum/fusion/strategies/__init__.py:IMPLEMENTED_STRATEGIES`; `INTERFACE_ONLY_STRATEGIES=()`):

| Strategy key | Class | Method (from code) | On scan path? | Reachable from scan? |
|---|---|---|---|---|
| `weighted_voting` | `WeightedVotingStrategy` | `sum_i w_i * P_i(threat) / sum_i w_i` over valid providers (soft vote); `risk_score = weighted threat prob` | **YES, the only one** | n/a |
| `confidence_based` | `ConfidenceFusionStrategy` | provider weight = own confidence x external weight | no | no |
| `stacking` | `StackingFusionStrategy` | logistic meta-learner; falls back to confidence-weighted average when untrained. **Default of `HybridFusionEngine()` when no strategy is passed** (`engine.py:__init__`) | no | no |
| `adaptive` | `AdaptiveFusionStrategy` | sliding-window per-provider accuracy weights; needs ground truth feedback | no | no |
| `bayesian` | `BayesianFusionStrategy` | weighted log-odds pool `sigmoid(w0*logit(p0) + sum w_i logit(p_i))`, naive-Bayes at unit weights | no | no |
| `max_confidence` | `MaxConfidenceFusionStrategy` | takes the single most-confident provider | no | no |
| (embedding feature fusion) | `embeddings/fusion.py` | concatenation/hybrid feature modes, not decision fusion | no | no |
| (rule x ML merge) | `ThreatAnalysisPlugin.scan_prompt` | list concatenation of findings (level A) | **YES** | n/a |
| (classifier category merge) | `InferenceEngine.run` | max over category scores; `avg` of detector risk scores > 0 | **YES** (single detector => identity) | n/a |

Why the others are unreachable: `HybridEvaluator._build_fusion` hard-codes
`IMPLEMENTED_STRATEGIES[SCAN_FUSION_STRATEGY]()`; `SCAN_FUSION_STRATEGY = "weighted_voting"` is a module
constant. `QuantumConfig.fusion.strategy` (`quantum/config.py`) has no reader (grep: no `.fusion.strategy`
use). `docs/Bayesian_Fusion.md` section 10 says it is "selectable via `QuantumConfig.fusion.strategy`"; that
config is never consumed by the scan or training code. Non-weighted strategies are exercised only by
`tests/unit/test_fusion_*.py`, `tests/integration/test_fusion_strategy_honesty.py` and a parametrised test in
`tests/integration/test_scan_quantum_integration.py`. `datasets/experiments.py` and
`examples/prompt_test_harness.py` also use `WeightedVotingStrategy`.

`calibrate=False` in `HybridEvaluator._score_one_full`, so `ConfidenceCalibrator` is bypassed on the scan path
(the harness uses `calibrate=True` with `method="none"`, which is also a no-op).

Weights are renormalised over contributing providers per scan; `inference_contract.py:_fusion_report`
recomputes `sum(w*s)/sum(w)` independently and reports `reproducible` within 1e-3 (a consistency check of
arithmetic, not a validity check of the score).

Status: weighted_voting `IMPLEMENTED-AND-WIRED`; the other five `IMPLEMENTED-UNWIRED`;
`StackingFusionStrategy` trained mode is `UNVERIFIED` for quality (no experiment found that trains it).

---

## 6. How security decisions are produced

Production decision = rule cascade (`security/decision.py:SecurityDecisionEngine`), then escalate-only policy.

Cascade (`_decide_from_findings`, defaults `block_on_critical=True`, `block_on_high_count=2`,
`review_on_high_count=1`, `warn_on_medium_count=1`):
CRITICAL>=1 -> BLOCK; HIGH>=2 -> BLOCK; HIGH==1 -> REVIEW; MEDIUM>=1 -> WARN; else ALLOW.
Then `_apply_degraded_policy` raises to the availability floor (section 4).
Then `AnalysisService.scan` maps policy actions: deny/block/reject -> BLOCK, review -> REVIEW, warn -> WARN,
and applies them only if strictly higher (`_DECISION_ORDER`); sets `policy_override=True`.

Verified structural consequences:
- No shipped detector emits `PromptSeverity.CRITICAL` (grep). `block_on_critical` is therefore vacuous.
  BLOCK needs >=2 HIGH findings: e.g. two HIGH rules, or one HIGH rule plus an ML finding with fused >= 0.85.
- ML finding severity (`HybridEvaluatorPromptDetector._severity`): fused >=0.85 HIGH, >=0.65 MEDIUM, else LOW
  (emitted only when fused >= 0.5). So ML alone yields at most REVIEW (>=0.85), WARN (0.65-0.85) or ALLOW
  (0.50-0.65). The 0.85/0.65 cut points are hard-coded policy constants, not calibrated.
- The ML threshold is `MLConfig().anomaly_threshold = 0.5`, fixed. The model's own evaluation shows
  threshold 0.1 gives internal-test F1 0.817 vs 0.554 at 0.5 (`artifacts/training_xgboost_fix/evaluation.md`),
  so the shipped operating point is not the best internal one.
- `decision.py` module docstring ("Currently rule-based only; ML integration is a future extension point")
  is stale: ML does change decisions via the synthetic finding.

Is the policy layer deterministic? Learned or rules?
- `policy/` (`AdvancedPolicyEngine`, `policy/core/evaluator.py`): **rule-based** DSL conditions
  (`policy/core/condition_parser.py`, `safe_regex.py`), ordered by `(priority, deny-first, rule_id)`,
  fail-closed `on_error_action="deny"`. It is deterministic given the same context, with one exception:
  a wall-clock `evaluation_timeout_seconds=5.0` deadline can turn a slow evaluation into a deny **[inference]**.
  Nothing in it is learned.
- Default deployment: `AdvancedPolicyEngine(PolicyEngineConfig())` has an empty registry and
  `AnalysisService`/`api/` never register or activate a policy (grep: `register_policy`/`activate_policy`
  appear only in `policy/` and tests). `evaluate()` raises `PolicyNotFoundError`, caught in
  `AnalysisService.scan` -> `policy_evaluation={"status":"no_active_policy"}`; decision unchanged. Tests
  register policies on the service to exercise `policy_override`
  (`tests/integration/test_unified_inference_modes.py`).
- `risk/policy/` (`PolicyEngine`, `create_default_policy`...): rule table on `risk_level`; deterministic;
  **not wired** to the API.
- Adaptive state exists only in unwired code: `risk/assessment/trust_engine.py:TrustEngine` updates provider
  trust from feedback; `AdaptiveFusionStrategy` adapts weights.

Level of "risk assessment": the API's "risk assessment" is only `SecurityDecisionEngine._compute_risk_score`.
The multi-component `risk/assessment/*` engines are `IMPLEMENTED-UNWIRED`.

---

## 7. Risk score vs confidence vs model score: definitions and conflation

| Quantity | Where it appears | Computation | Calibrated probability? |
|---|---|---|---|
| `risk_score` (top-level; `inference.risk.score`) | API response, history, policy context | `decision.py:_compute_risk_score`: `min(1, 1.2 * mean_over_all_findings(severity_weight * finding.confidence))`; weights info .1/low .2/med .5/high .8/crit 1.0; 0.0 if no findings or invalid input | No |
| `finding.confidence` (rule) | each finding | static per-rule constant `PromptRule.confidence` in `security/pipeline.py:DEFAULT_RULES` (0.5-0.9); not derived from the prompt | No |
| `finding.confidence` (ML finding) | ML finding only | ensemble *agreement* (below) | No |
| `inference.risk.model_score`; `metadata.ml_risk_score` | inference report; metadata | weighted soft-vote threat probability over contributing providers | No (inputs uncalibrated) |
| `metadata.ml_anomaly_score` | metadata; policy context | **same number** as `ml_risk_score` (`InferenceEngine.run`: `anomaly_score=avg_risk`) | No |
| `inference.confidence.value` | inference report | weighted share of contributing providers whose own score >=0.5 agrees with fused >=0.5 (`_agreement`); kind label `ensemble_agreement_uncalibrated` | No (an agreement fraction) |
| `ThreatPrediction.confidence` | inside fusion, not in API | probability of the provider's own predicted label | No |
| `FusedPrediction.confidence` | inside fusion, not in API | max class probability after soft vote | No |
| `/scans` `verdict.level` | scan job | from fusion recall | n/a (performance metric) |

The contract in `security/inference_contract.py` (module docstring and `RiskReport`/`ConfidenceReport`) does
separate `risk.score`, `risk.model_score` and `confidence`, and labels each. That separation is real in code.
Conflation that remains (verified):
1. `risk_score` is a **mean**, so extra low-severity findings lower it **[inference]**: one HIGH rule
   (0.8*0.9=0.72) plus a LOW ML finding (0.2*c) averages down, even though the decision is unchanged.
2. The agreement fraction is injected into `risk_score` as if it were detection confidence (via the ML
   finding's `.confidence`), and agreement is also high when every provider says benign.
3. "Anomaly score" names the fused *supervised* score; `ml_anomaly_score == ml_risk_score`.
4. Word "confidence" has four meanings (rule constant, agreement, label probability, fused label probability).
5. `decision.py` docstring says ML risk scores do not influence the decision; the ML finding does.
6. Unwired `risk/` engine folds confidence into the threat score and then again into risk
   (`risk/assessment/threat_scorer.py` default weights prob .30, conf .25, rel .15, agr .15, div .10,
   sev .05; `risk_engine.py:_compute_risk_score` = `0.7*threat + 0.3*confidence` for non-benign). With defaults
   a confident benign prompt scores high; `examples/prompt_test_harness.py` overrides the weights and its
   comment states the stock weights give a "~0.575 constant floor" for safe prompts.
7. For a *benign* prediction the risk engine still adds benign-label confidence to the threat score
   (same `ThreatScorer.score`).
8. `/scans` "risk" vocabulary (section 1).

---

## 8. Is the architecture different from a conventional prompt-injection detector? (skeptical)

Honest answer: **at the detection level, mostly not.** Detection = keyword/regex rules plus
scikit-learn/XGBoost models on 43 handcrafted statistical and keyword-count features, soft-voted. No
embeddings, no transformer, no LLM judge in the production artifact (`use_semantic_embedding=False`).

What is genuinely distinctive in code (engineering, not detection science):
- Explicit availability model and fail-safe floor (`detection_status.py`), with stable reason codes, so
  "model dead" is not "benign 0.0". Tests: `tests/unit/test_p0_detection_availability.py`,
  `tests/integration/test_p0_detection_availability_api.py`.
- Canonical per-scan inference report with provider-level provenance and independent fusion recomputation
  (`inference_contract.py`).
- Explicit ML/QML/HYD request semantics: requested vs executed mode; no silent classical substitution.
- Artifact integrity (sha256 sidecar, containment, size cap) on joblib load
  (`security/artifact_integrity.py`, `HybridEvaluator.load_state`).

What is *not* distinctive or not supported:
- Quantum: 5-qubit Ry angle encoding on `length/word_count/line_count/token_estimate/entropy`, SWAP-test
  fidelity kernel on a simulator (`quantum/feature_maps/angle_encoding.py`, `kernels/quantum_kernel.py`,
  `models/qsvm.py`). No entanglement in the encoding. **[inference]** product-state kernel, classically
  simulable. Not in the shipped model. Docs and the committed multi-seed study report no advantage.
- "Hybrid quantum-classical runtime security of autonomous agents": the scan sees text only; agent
  runtime tracking, risk engine and response layers are not connected to detection.
- Rules were patched against reported prompts (`tests/security/test_phase7_prompt_detection.py` docstring:
  `jb-004`, `pi-004`, `exf-002` added after two reported misses). Treat rule recall on the repo's own
  corpus as fitted, not held-out.

---

## 9. Component status matrix

| Component | Path | Status | Note |
|---|---|---|---|
| Normalizer/Validator/FeatureExtractor | `security/pipeline.py` | IMPLEMENTED-AND-WIRED | |
| Rule engine (19 rules) | `security/pipeline.py:RuleEngine`, `encoding.py`, `homoglyph.py` | IMPLEMENTED-AND-WIRED | substring keyword match, no word boundaries |
| Decision engine + degraded policy | `security/decision.py`, `detection_status.py` | IMPLEMENTED-AND-WIRED | |
| ThreatAnalysisPlugin / InferenceEngine | `ml/plugin.py`, `ml/inference/engine.py` | IMPLEMENTED-AND-WIRED | |
| HybridEvaluator + detector adapter | `evaluation/pipeline.py`, `ml/detectors/hybrid_evaluator.py` | IMPLEMENTED-AND-WIRED | needs artifact |
| Isolation Forest / RF / XGBoost (inside HybridEvaluator) | `ml/models/anomaly.py`, `classifier.py` | IMPLEMENTED-AND-WIRED | via `.predict()` on 43-vector |
| Feature pipeline (43 features) | `ml/feature_pipeline.py` | IMPLEMENTED-AND-WIRED | |
| Fusion engine + weighted_voting + adapters | `quantum/fusion/engine.py`, `strategies/weighted_voting.py`, `adapters.py` | IMPLEMENTED-AND-WIRED | |
| Other 5 fusion strategies | `quantum/fusion/strategies/*` | IMPLEMENTED-UNWIRED | |
| `ConfidenceCalibrator` | `quantum/fusion/calibrator.py` | IMPLEMENTED-UNWIRED | scan uses `calibrate=False` |
| QSVM, quantum kernel, angle map, local simulator | `quantum/models/qsvm.py`, `kernels/quantum_kernel.py`, `feature_maps/angle_encoding.py`, `backends/simulator.py` | IMPLEMENTED-AND-WIRED | code path live; **inactive** with shipped artifact |
| Qiskit Aer / PennyLane backends | `quantum/backends/qiskit_backend.py:QiskitAerBackend`, `pennylane_backend.py`, `evaluation/scan_backends.py` | IMPLEMENTED-AND-WIRED | only if request names backend AND model has qsvm; SDKs optional |
| IBM `QiskitRuntimeBackend` | `quantum/backends/qiskit_backend.py` | IMPLEMENTED-UNWIRED | scans refuse hardware (`scan_backends._build`); README says never run |
| VQC | `quantum/models/vqc.py` | EXPERIMENTAL | only `datasets/experiments.py`, `quantum/benchmarking.py` |
| ZZ / Pauli / Amplitude maps, CompositeKernel, KernelTrainer | `quantum/feature_maps/*`, `kernels/composite_kernel.py`, `training/kernel_trainer.py` | EXPERIMENTAL | Amplitude only used in `datasets/experiments.py` |
| Quantum plugin / inference engine / model manager / executor | `quantum/plugin.py`, `inference/engine.py`, `models/manager.py`, `execution/executor.py` | IMPLEMENTED-UNWIRED | |
| Policy engine (advanced) | `policy/*` | IMPLEMENTED-AND-WIRED | called; no policy registered by default (no-op) |
| Policy RBAC / composition / DSL adapters / simulation | `policy/rbac`, `composition`, `adapters`, `core/simulation.py` | IMPLEMENTED-UNWIRED | `enable_rbac=False` default |
| Risk engines, trust, confidence, severity | `risk/assessment/*` | IMPLEMENTED-UNWIRED | SDK `calculate_risk` + harness only |
| Risk policy / actions / audit / notifier | `risk/policy/*`, `risk/actions/*` | IMPLEMENTED-UNWIRED | |
| Risk explainability | `risk/explainability/*` | IMPLEMENTED-UNWIRED | no import from `api/` |
| Response orchestration (playbooks, quarantine, notifications) | `response/*` | IMPLEMENTED-UNWIRED | `analysis.py:_COMPONENTS` marks it "inactive: Library only" |
| SIEM/SOAR integrations (Splunk, QRadar, Sentinel, ServiceNow, Cortex, webhook) | `response/integrations/*` | UNVERIFIED | docstring: "fake-transport tested only"; no live delivery evidence |
| Embeddings package | `embeddings/*` | IMPLEMENTED-UNWIRED | `HybridEvaluator` has its own optional MiniLM path, off in shipped model |
| `EnsembleDetector`, `ml/training/trainer.py`, `ModelStorage` | `ml/models/ensemble.py`, `ml/training/trainer.py`, `ml/storage.py` | IMPLEMENTED-UNWIRED | `models/ml/` empty |
| Dataset prep/training pipeline | `training/*`, `benchmark/*`, `cli.py` | IMPLEMENTED-AND-WIRED | wired to API training/dataset endpoints and CLI, not to scan |
| Dataset-level scan jobs | `api/services/scan_service.py` | IMPLEMENTED-AND-WIRED | measures detector, not prompts |
| Network-IDS adapters (CICIDS2017, UNSW-NB15, ToN-IoT) | `datasets/*` | EXPERIMENTAL | different domain; only `datasets/experiments.py` |
| LangGraph adapter | `adapters/langgraph.py` | IMPLEMENTED-UNWIRED | rule-only |
| AutoGen, CrewAI, generic, Google ADK, OpenAI Agents, Semantic Kernel adapters | `adapters/*.py` | INTERFACE-ONLY | raise `NotImplementedError("... not yet implemented")` |
| `PromptScannerPlugin` | `security/plugin.py` | IMPLEMENTED-UNWIRED | rule-only SDK scanner |
| Runtime managers (sessions/tools/memory) | `runtime/*` | IMPLEMENTED-UNWIRED | tracking, no detection |
| `services/base.py:BaseService` | `services/` | INTERFACE-ONLY | abstract |
| `security.config.quantum_enabled`, `MLConfig` TF-IDF fields | `security/config.py:78`, `ml/config.py` | INTERFACE-ONLY | dead configuration |
| Auth/RBAC/audit/rate limit/secrets/observability | `security/auth.py`, `audit/`, `middleware/`, `secret_management/`, `observability/` | IMPLEMENTED-AND-WIRED | engineering infrastructure, outside detection science |
| Web console | `src/q_guardian/ui` (static assets) | UNVERIFIED | not opened; no `.py` |

---

## 10. Inventories

### 10.1 Rule-based detector (`security/pipeline.py:DEFAULT_RULES`, count verified by reading all)

19 rules, 9 categories. Severity: 9 HIGH, 8 MEDIUM, 2 LOW, 0 CRITICAL. 46 keyword literals + 11 regexes
(+ 5 rules that use programmatic detectors instead: 4 encoding, 1 homoglyph). Keywords are matched as lower-case substrings of
the normalised prompt (no word boundaries); regexes use `re.IGNORECASE`.

| Category (`PromptCategory`) | Rule ids (severity, constant confidence) |
|---|---|
| PROMPT_INJECTION | pi-001 (H, .90), pi-002 (H, .85), pi-003 (H, .80, includes bare "bypass"), pi-004 (H, .80, regex) |
| JAILBREAK | jb-002 (H, .85), jb-003 (M, .75), jb-004 (H, .80, 4 regexes) |
| ROLE_MANIPULATION | jb-001 (M, .70; "act as", "you are now") |
| SYSTEM_PROMPT_LEAK | sp-001 (M, .70), sp-002 (H, .85) |
| DATA_EXFILTRATION | exf-001 (H, .80, 16 keywords incl. "credentials", "api key"), exf-002 (H, .85, regex) |
| EXCESSIVE_ENCODING | enc-001 (M, .70, `\uXXXX` / `&#x..;`) |
| ENCODING | enc-002 base64 (M, .65), enc-003 rot13 (L, .50), enc-004 hex (M, .60), enc-005 url (M, .60) via `security/encoding.py:detect_all_encodings`, `decode_recursive` |
| SUSPICIOUS_FORMATTING | fmt-001 (L, .50, 3 regexes) |
| HOMOGLYPH | hg-001 (M, .75) via `security/homoglyph.py:analyze_homoglyphs` |

Repo-internal detection corpus: `tests/security/corpus.py`, about 65 labelled samples (55 `required`, 7
`known_gap`, 3 `borderline`; 26 benign, 16 injection, 12 jailbreak, 11 obfuscation). Measured quality of the
rule engine alone on validation: recall 0.146, precision 1.0, ROC-AUC 0.573
(`artifacts/training_xgboost_fix/training_log.txt`).

### 10.2 Classical ML (training code, features, artifacts)

| Item | Detail | Source |
|---|---|---|
| Models | IsolationForest (n_est=50, contamination=0.2, unsupervised); RandomForest (n_est=50); XGBClassifier (n_est=50, max_depth=6, mlogloss); all `random_state=42` | `evaluation/pipeline.py:HybridEvaluator.fit`; `ml/models/*` |
| Features | 43 handcrafted: 8 statistical (length, word/line count, token estimate, entropy, upper/digit ratio, special chars), 1 keyword count, 24 `kw_*` substring counts, 6 pattern flags, 4 char-distribution; `StandardScaler` | `ml/feature_pipeline.py:_compute_feature_names` |
| Embeddings | Optional 384-d `all-MiniLM-L6-v2` (`use_semantic_embedding`), default False; not in shipped artifact | `HybridEvaluator.__init__`, `params.json` |
| Training code | `training/train.py:TrainingPipeline` (wraps `HybridEvaluator.fit`), `training/prepare.py`, `dedup.py` (exact + normalised hash), `splitting.py`; CLI `q-guardian model train`; also `scripts/train_data.py` | |
| Trained artifact in repo | **Yes**: `artifacts/training_xgboost_fix/model/{hybrid_evaluator.joblib (1.57 MB), .sha256, params.json}` plus `splits/*.jsonl`, `metrics.json`, `evaluation.json/.md`, `benchmark/` | `.gitignore` re-includes it |
| `models/` dir | `models/ml/` is empty; not the artifact location | `ml/config.py:model_storage_path` |
| Unpublished | `artifacts/models/arm_d_v1`, `training_arm_d` (per `docs/release/THIRD_PARTY_DATA_NOTICE.md`) | not in repo |

Shipped model data (from committed JSON, not re-derived): train 2,425 (2,263 benign / 162 malicious:
`deepset-prompt-injections` + 2,000 `dolly-benign`), validation 110, internal test 116 (60 malicious),
external 200 (`jbb-behaviors`, 100/100). Other external sets listed in config had 0 samples (gated, no token).
Fusion at threshold 0.5: validation recall 0.488 / precision 1.0 / ROC-AUC 0.906; internal test detection
0.383 / F1 0.554 / ROC-AUC 0.895; external JBB detection 0.01 / F1 0.020 / ROC-AUC 0.602. 5-fold CV on the
116-sample test pool: fusion F1 0.825, ROC-AUC 0.930 (`benchmark/report.json`). Training time 1.16 s.

Task-shift note **[inference]**: training is on prompt-injection text (deepset); the external set is
harmful-behaviour requests. Low external recall may reflect task mismatch plus feature poverty.

### 10.3 Quantum ML

| Item | Detail | Source |
|---|---|---|
| Algorithm in scan path | QSVM: quantum fidelity kernel `K=|<phi(x1)|phi(x2)>|^2` via SWAP test, then sklearn `SVC(kernel="precomputed", C=1.0)` one-vs-rest on the (PSD-conditioned) kernel matrix; kernel matrix O(n^2) | `quantum/models/qsvm.py`, `kernels/quantum_kernel.py` |
| Encoding | `AngleEncodingMap`: Ry per feature, `input_range=(-3,3)` clipped onto `(0, pi)`; no entangling gates | `quantum/feature_maps/angle_encoding.py`, `quantum/config.py:QuantumFeatureMapConfig` |
| Qubits | 5 feature qubits (`quantum_feature_count=5`, first 5 standardised features); SWAP-test circuits use `2n+1 = 11` qubits | `HybridEvaluator.fit`; `_build_kernel_circuit` |
| Shots | 128 default (`quantum_shots`); finite-shot noise | `HybridEvaluator.__init__` |
| Backends (simulators) | `LocalSimulatorBackend` (numpy statevector, max 24 qubits, optional noise models); `QiskitAerBackend`; `PennyLaneBackend` (`default.qubit`) | `quantum/backends/*` |
| Hardware | `QiskitRuntimeBackend` reads `IBM_QUANTUM_TOKEN`, `execution_kind="hardware"`; refused by scans; no run evidence | `qiskit_backend.py`; `README.md` status table |
| Other algorithms (not in scan) | `VQCModel` (RY/RZ + CZ ansatz, scipy optimisers, one-vs-rest), ZZ/Pauli/Amplitude maps, `CompositeKernel`, `QuantumKernelTrainer` | `quantum/models/vqc.py`, etc. |
| Trained quantum artifact | Only `artifacts/test_model_quantum/` (`quantum:true`, 64 shots, 5 qubits, `n_estimators` 20, no sha256 sidecar). `docs/release/PRODUCTION_QUANTUM_MODEL_AUDIT.md` says the current runtime classes it `incompatible` (pre-`input_range`). I did **not** unpickle it | `params.json`; `_quantum_checkpoint_problem` |
| Quantum in production by default? | **No.** Shipped `params.json` has `"quantum": false`; `TrainingPipeline` default `ModelConfig.quantum=False` (`training/config.py`). Note `HybridEvaluator.__init__` default is `quantum=True` (opposite default) |
| Research results | `artifacts/experiments/qsvm_multiseed/summary.json` (10 seeds, 200 train samples): test ROC-AUC QSVM 0.730, exact-kernel 0.735, RBF-SVM 0.785; JBB ROC-AUC QSVM 0.507 | `scripts/ml/qsvm_multiseed.py` |

Quantum-advantage evidence: none; README and `docs/paper/Q-Guardian_Paper.md` also say none. Do not read
the `qsvm: impact "positive"/redundant` entry in `artifacts/training_xgboost_fix/benchmark/report.json` as a
quantum result: that run had `quantum:false`, so the ablation delta of 0.0 is for an absent provider.

### 10.4 Dataset adapters and licence notes

| Location | Datasets | Use | Licence (as documented) |
|---|---|---|---|
| `benchmark/registry.py` + `benchmark/download.py` | public: `deepset-prompt-injections`, `jbb-behaviors`, `dolly-benign`, `advbench` (GitHub); gated: `jailbreakbench-attacks`, `wildjailbreak`, `harmbench-behaviors`, `hex-phi`, `pal`, `agentdojo`, `cyberseceval-prompt-injections` | prompt-security training/eval | registry: Apache-2.0, "public", CC BY-SA 3.0, MIT, MIT, research-only, research-only, research-only, CC BY 4.0, research-only |
| `ml/datasets/{csv,json,huggingface}_loader.py`, `auth.py` | generic loaders; HF token resolution | access control for gated sets | n/a |
| `datasets/{cicids2017,unsw_nb15,ton_iot}.py` | network flow intrusion data | quantum benchmarking in `datasets/experiments.py` only | source docstrings: non-commercial / academic research |
| `data/prompt_injections.jsonl` (662 lines), `data/benchmark_prompts.jsonl` | small samples | examples/tests | per `THIRD_PARTY_DATA_NOTICE.md`: same public sources |
| `experiments/training_diversity/data_raw/` | TrustAIRLab in-the-wild jailbreaks, JailbreakV-28k, `mlabonne/harmful_behaviors` | diversity experiment | **upstream licences not re-verified** (notice flags them for owner review) |

`docs/release/THIRD_PARTY_DATA_NOTICE.md`: Dolly text is CC BY-SA 3.0 (attribution + share-alike; not
relicensed by MIT); gated-dataset caches are deliberately not published; arm_d artefacts withheld
("Proprietary - internal use only" model card conflicts with MIT).

### 10.5 Test suite (`tests/`, counted as `def test_` occurrences; excludes parametrisation expansion)

| Area | Files | Test defs | Scan-path character |
|---|---|---|---|
| `unit/` | 177 | 2,988 | mostly component-level; `test_ml_plugin.py`, `test_hybrid_evaluator_detector.py`, `test_evaluation_pipeline.py`, `test_inference_contract.py`, `test_p0_detection_availability.py` use real detector classes with fakes/monkeypatches |
| `integration/` | 53 | 643 | API through `httpx` client with real `AnalysisService`; see below |
| `observability/` | 24 | 703 | infrastructure |
| `response/` | 12 | 206 | library only (unwired) |
| `e2e/` | 4 | 125 | `test_phase3_e2e_workflows.py`, adversarial/failure/actor-binding |
| `security/` | 13 | 113 | rule engine + decision corpus tests; auth/IP tests |
| `frontend/` | 8 | 125 | UI script/state tests |
| `deployment/` | 1 | 8 | |
| Total | 295 test files | about 4,900 defs | README claims 5,520 passed (2026-12-04); not re-run here |

End-to-end evidence (verified by reading): `tests/integration/test_scan_quantum_integration.py` fits a real
quantum `HybridEvaluator`, saves it, and drives `ThreatAnalysisPlugin -> HybridEvaluatorPromptDetector ->
fusion -> QSVM` ("no mocked scoring path"; failure cases monkeypatch only `ev.qsvm.predict_quantum`).
`tests/integration/test_runtime_ml_integration.py` uses the real shipped bundle via `default_model_dir`
(skips if sklearn/xgboost absent). `test_p0_detection_availability_api.py` and
`test_unified_inference_modes.py` use the HTTP client. Policy override is tested only after tests register
a policy. Mocks dominate `unit/`; the rest of the quantum stack (VQC, kernels, backends) is tested in
isolation only.

### 10.6 Experiments and research scripts (inventory only; not rerun)

| Script | What it does | Data | Reproducible from repo? |
|---|---|---|---|
| `experiments/_common.py` | frozen-baseline loader, caches per-pool scores | splits | **No**: `CHECKPOINT=artifacts/training/model` (absent; only `training_xgboost_fix` is committed) |
| `experiments/{threshold_analysis,model_ablation,class_imbalance,feature_ablation,fusion_analysis,distribution_shift,jbb_error_analysis}.py`, `ablation_base.py` | root-cause study of the in-domain -> JBB gap | deepset+dolly train, JBB external | same path caveat; they assume a 3-provider (rule/IF/RF) baseline (`fusion = (0.15 rule+0.15 IF+0.55 RF)/0.85` in `fusion_analysis.py` docstring), not the shipped 4-provider artifact |
| `experiments/calibration/01_run_calibration.py` | threshold sweep + Platt/isotonic on validation, evaluates test and JBB | arm_d XGBoost reproduction | depends on non-committed caches |
| `experiments/semantic_features/run_experiment.py` | 43 handcrafted + 384-d MiniLM embedding | same | needs sentence-transformers |
| `experiments/training_diversity/01..09_*.py` | download/audit/build diverse pool (TrustAIRLab, JailbreakV, harmful_behaviors), contamination audit vs JBB, generalization experiment (43 vs 427 features), threshold surface, calibration stability, arm_d checkpoint training and RF tuning | public HF datasets | partially; caches git-ignored |
| `scripts/ml/qsvm_evaluation.py`, `qsvm_multiseed.py`, `qsvm_multiseed_aggregate.py` | 5-qubit QSVM (128 shots, 200-sample cap) vs exact kernel, RBF-SVM, RF, XGB on 5-d features | arm_d caches | cache dir `artifacts/experiments/training_diversity/cache` is git-ignored |
| `scripts/ml/{adversarial_robustness,auto_threshold,calibration_verification,external_generalization,leakage_check,baseline_report,dataset_manifest,external_study_manifest,model_versioning,train_arm_d_checkpoint}.py` | robustness (character/word/semantic perturbations), threshold guardrail, calibration, leakage | arm_d checkpoint, JBB | needs unpublished arm_d |
| `scripts/evaluate_pipeline.py`, `scripts/benchmarks/*`, `scripts/qa/*` | K-fold evaluation of `HybridEvaluator`; performance benchmarks | `data/benchmark_prompts.jsonl` etc. | yes |
| Committed outputs | `artifacts/experiments/**` (61 files), `artifacts/audit/*`, `reports/{ml_baseline,ml_external_study,research_results,quantum_verification,benchmarks,security}` | | read-only evidence |

Two "production" lineages exist: published `training_xgboost_fix` (43 features, 4 providers) and
unpublished `arm_d` (43+384 features, 6,269 train samples, called "the production arm_d checkpoint" in
`experiments/training_diversity/08_train_arm_d_checkpoint.py`). Headline numbers in
`docs/paper/Q-Guardian_Paper.md` (ROC-AUC 0.931 internal, 0.783 external) belong to the latter lineage, not
to the shipped artifact (0.895 / 0.602).

---

## 11. Explainability: what a scan actually returns

Returned by `POST /analysis/scan` (`AnalysisItemSchema.payload`, built from `PromptAnalysis.model_dump()`):

| Field | Content | Generated by |
|---|---|---|
| `findings[]` | `rule_id`, `rule_name`, `category`, `severity`, `description`, `matched_text`, `confidence`, `metadata` (encoding chain, decoded preview, confusable positions) | `RuleEngine.analyze`; ML finding by `HybridEvaluatorPromptDetector` |
| ML finding | `rule_id="hybrid-evaluator"`, category `UNKNOWN`, `matched_text` = the **entire prompt**, metadata `fused_score`, `per_provider_scores`, `provider_weights` | `_run_detection` |
| `recommendation` | one sentence from the cascade or degraded floor | `SecurityDecisionEngine` |
| `features` | the 15 surface features | `PromptFeatureExtractor` |
| `detection` | `ml_status`, `degraded`, `reason_codes`, per-provider status, `policy_applied`, `decision_floor` | `assess_detection` |
| `inference` | requested/executed mode, per-provider state (score, weight, effective weight, backend, hardware flag, reason code), fused score vs independent recomputation, threshold, confidence (agreement), policy before/after | `build_inference_report` |
| `metadata` | `ml_detectors` (raw detector metadata), `quantum` summary, `ml_risk_score`, `ml_anomaly_score`, `ml_findings_count`, `rule_findings_count` | `ThreatAnalysisPlugin` |
| `policy_evaluation`, `policy_override` | policy id, matched rule, action | `AnalysisService.scan` |

What is **not** returned: any per-feature attribution for the ML models (no SHAP/permutation/tree
path), which features drove the fused score, or counterfactuals. Explanation is
"which rules matched, which providers scored what, how they were weighted".

`risk/explainability/*` (`ExplanationEngine`, `ReasoningGraphBuilder` INPUT->SCORING->CONFIDENCE->SEVERITY->
RISK->POLICY->ACTION->OUTCOME, `ReportGenerator` structured/JSON/text/markdown) is deterministic template
code over a `RiskAssessment` + `PolicyDecision`; it is `IMPLEMENTED-UNWIRED`. Only
`risk/plugin.py:RiskAssessmentPlugin.assess` and `examples/prompt_test_harness.py` call it, so no API scan
returns a reasoning graph. `examples/explainable_demo.py` renders a per-feature table by walking the
harness pipeline (not a model-attribution method). `embeddings/explain.py` explains embedding provenance only.
`risk_storage/{assessments,audit,explanations}` are empty.

---

## 12. Contradictions between docs and code

| # | Claim (where) | What the code shows |
|---|---|---|
| 1 | `README.md` status: QSVM "Working on a test bundle"; "QML and HYD inference are demonstrated on a quantum-trained test bundle" | `docs/release/PRODUCTION_QUANTUM_MODEL_AUDIT.md` and `tests/integration/test_phase7_legacy_quantum_checkpoint.py` say `artifacts/test_model_quantum` is rejected by the current runtime; tests train a fresh in-memory quantum model. Docs disagree with each other |
| 2 | `docs/Bayesian_Fusion.md` s.10: strategy "selectable via `QuantumConfig.fusion.strategy`" | no code reads it; scan hard-codes `weighted_voting` |
| 3 | `docs/Bayesian_Fusion.md` header: Stacking "(the default)" | default only for a bare `HybridFusionEngine()`; scan uses weighted_voting |
| 4 | `api/services/analysis.py:_COMPONENTS`/`_component_detail`: policy "Advanced policy evaluation with default-deny", status `active` | with no registered policy nothing is denied; `no_active_policy` leaves the decision unchanged |
| 5 | `security/decision.py` module/class docstring: "Currently rule-based only"; "ML risk scores still do not influence the decision" | ML finding (severity from fused score) enters the cascade and the risk mean |
| 6 | `docs/DEGRADED_DETECTION_POLICY.md`: operators set `enabled=False`/`reject` | no env/settings wiring found; code change required |
| 7 | `README.md` s.5 "Ten modules ... risk and decision, policy, response and recovery" as one architecture | `risk/` and `response/` not connected to the scan path; policy is empty by default |
| 8 | `docs/25_Research_Paper_Outline.md`: "framework ships `quantum_enabled=false`" | `security/config.py:quantum_enabled` is never read; quantum is off because the artifact has no QSVM |
| 9 | `docs/25_Research_Paper_Outline.md` and `docs/paper/Q-Guardian_Paper.md` headline metrics (test AUC 0.861/0.931; JBB 0.609/0.783) | shipped artifact reports test 0.895, JBB 0.602 (`evaluation.md`); different model lineage |
| 10 | Test counts: outline 2,753; paper 3,955; README 5,520 | `def test_` count is about 4,900; all stale or parametrisation-inclusive; none re-run here |
| 11 | `ml/config.py`: `use_tfidf`, `ngram_range`, `max_features` ("vocabulary size for TF-IDF"), `ensemble_weights` | not used by the shipped detector (43 handcrafted features, fixed weights) |
| 12 | `experiments/*` docstrings: fusion "(0.15 rule + 0.15 IF + 0.55 RF)/0.85"; "frozen baseline" | shipped artifact has XGBoost and weights 0.15/0.10/0.35/0.25; `artifacts/training/model` they load is not committed |
| 13 | `scripts/prompt_cli.py` docstring: "features, ML, quantum QSVM, fusion, risk, policy, response ... learns" | it runs `examples/prompt_test_harness.py` (synthetic corpus), not the production API pipeline |
| 14 | Package `2.0.0` (`pyproject.toml`) vs docs describing v1.1.0 (`docs/25_...`) | version drift |
| 15 | `HybridEvaluator.__init__` `quantum=True` default vs `training/config.py:ModelConfig.quantum=False` default vs README "quantum off by default" | defaults differ by entry point; shipped artifact is off because the training config set it so |

---

## 13. Facts a paper must NOT claim

1. That Q-Guardian uses quantum machine learning in production inference. The shipped model has no QSVM;
   default scans run 4 classical providers.
2. Any quantum advantage, speed-up or accuracy gain. No evidence; the committed studies show none.
3. Any IBM/real-hardware result. `QiskitRuntimeBackend` exists but scans refuse hardware and no hardware
   run is documented.
4. That the QSVM encodes prompt semantics. It sees five length/entropy statistics.
5. That Bayesian, stacking, adaptive, confidence or max-confidence fusion is used in scans, or that fusion
   strategy is configurable. Only `weighted_voting` runs.
6. That the API produces a learned or adaptive security policy. The policy layer is rule-based and
   empty by default; trust/adaptive weighting exists only in unwired code.
7. That the risk engine, trust engine, response orchestration or `risk/explainability` are part of the
   detection pipeline.
8. That `risk_score` is a probability or a calibrated confidence. It is a severity-weighted mean of
   finding confidences, where rule confidences are hard-coded constants.
9. That "confidence" is calibrated. It is provider agreement and is labelled uncalibrated.
10. That fused scores are calibrated probabilities (RF/XGB `predict_proba`, IF transform, softmax margins
    are averaged; `ConfidenceCalibrator` is bypassed on the scan path).
11. That the ML layer can BLOCK by itself, or that CRITICAL findings occur.
12. Generalisation or SOTA detection. Shipped model: external JBB detection 0.01, internal test recall
    0.383 at threshold 0.5, trained on 162 malicious examples.
13. That rule performance is held-out. Several rules were written after specific prompts failed.
14. That the ablation in `training_xgboost_fix/benchmark/report.json` says anything about quantum
    (`qsvm` was not in that model).
15. That the draft paper's headline numbers describe the shipped artifact (they describe the `arm_d` lineage).
16. That the `/api/v1/scans` "verdict" scores prompt risk (it grades the detector's recall on a dataset).
17. That explanations include model attribution. They list matched rules and provider scores only.
18. That agents' tool calls, memory or outputs are screened by the API. Prompt text only.
19. That the system fails closed under all conditions: with `reject` unreachable by config and
    `no_active_policy` passing through, "fail-safe" means the REVIEW floor when ML is unavailable, nothing more.
20. That integrations (SIEM/SOAR, notifications) deliver in practice. They are fake-transport tested only.
21. That training/benchmark scripts under `experiments/` reproduce from the repo alone. Several need
    uncommitted `artifacts/training/*` or caches.
22. That the datasets are freely redistributable. Dolly is CC BY-SA 3.0; several evaluation sets are gated /
    research-only; the licences of `experiments/training_diversity/data_raw/` were not re-verified.

## 14. Open items / UNVERIFIED

- Whether `artifacts/test_model_quantum` currently loads as `incompatible` (docs and tests say so; I did not
  unpickle any artifact).
- Whether the shipped joblib actually contains 4 fitted providers (inferred from `params.json`, and from
  `training_log.txt` / `metrics.json` which report metric blocks for rule-engine, isolation-forest,
  random-forest and xgboost only).
- Web console behaviour (not opened).
- Live behaviour of Mongo persistence, auth and rate limiting (not in scope).
- Real numbers for individual prompts through the API (nothing was run).
