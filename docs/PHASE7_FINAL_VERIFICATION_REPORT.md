# Phase 7 Final Independent Verification Report

## Remediation update (2026-12-03): verdict now PASS WITH LIMITATIONS, pending independent verification

All defects below were remediated on the new branch `integration/phase7`, final HEAD
`b0cec3afdc7b9cd2c02dbf811625cd2b2f88a2a1`. Nothing was pushed. Details, reproductions and before/after
evidence are in `docs/PHASE7_REMEDIATION_REPORT.md` and `docs/PHASE7_INTEGRATION_REPORT.md`.

| Original finding | Status on `b0cec3a` |
|---|---|
| P7-INT: no build holds all phases (blocking) | **Fixed.** Phase 6 merged (`e0224f3`), Phase 5 merged with 6 conflicts resolved per control (`6be9038`). All branch heads are ancestors of HEAD |
| P7-D2: example/placeholder production secrets accepted (security) | **Fixed** (`32b063f`, `1e507db`). Startup refuses them; a JWT forged with the example key gets 401; `/metrics` accepts only the real token |
| Prompt detection: DAN persona and exfiltration allowed at 0.0 | **Partly fixed** (`2bd69bf`). Both now review/block. Held-out: benchmark recall 0.656 -> 0.688, deepset test unchanged at 0.25, no new false positives |
| P7-D1: stacking direction-blind | **Fixed** (`03b1764`). Fusion checks 44/46 -> 45/46 |
| P7-D6: load-dependent QSVM batch scoring | **Fixed** (`5713e2b`). Repro 2/36 -> 36/36; partial scoring reported |
| P7-D5: legacy quantum checkpoint silently classical | **Fixed** (`3b4dca1`). Flagged `incompatible`, excluded, health degraded; not migrated by design |
| P7-D4: naive history timestamps | **Fixed** (`e850de3`). API returns UTC; browser shows correct local time |
| P7-D3: badge markup shown as text | **Fixed** (`0cd4479`). Browser shows rendered badges |
| P7-R1: "Risk 0%" with ML 0.41 | **Fixed, display only** (`4539c9d`). "0% (rule findings) · ML 46% (threshold 50%) — near threshold, below it" |
| P7-T1: suite not hermetic | **Fixed** (`5bd8038`). Pinned-hash provisioning script; marked tests skip with a reason or fail in strict mode; no run directories or network calls |
| 1f62c37 JS skip-list gap | **Fixed** (`9442797`) |
| `cv` scan semantics note | **Fixed** (`b0cec3a`). Records state the method; provenance kept in the API record |
| Resource-limit gaps (Phase 4 carry-over) | **Fixed** (`ce6d270`) for Aer, Runtime and simulator shots |

Also found and fixed during remediation:
- trained stacking produced a verdict from only invalid inputs (`459af78`)
- two F7 tests no longer reached execution after the limit change (`d309e20`)

Full regression on `b0cec3a`:
- **exit 0**: 5201 passed, 0 failed, 41 skipped, 5 xfailed, 0 XPASS, 328 s, coverage 85.0%
- strict model-bundle mode; run from the integration worktree

Still open:
- the low held-out injection recall, including one known live miss
- `origin/main` `dd76b08` not integrated (10 conflicts; needs a product decision)
- Phase 2's uncommitted files not integrated

**NOT VERIFIED:** Docker build/run, PennyLane, Qiskit, quantum hardware.

The verdict becomes final when OpenCode's read-only verification of `b0cec3a` (task in the integration
report) passes.

---

*Original document below, unchanged as written before remediation.*

- Date: 2026-12-03
- Repository: https://github.com/ssahilkhan/q-guardian
- Mode: verification only. **No application source was modified, nothing was committed, pushed, merged or
  rebased.** The only files written to a worktree are this report and `docs/PHASE7_EXECUTION_DEMO.md`, both
  untracked.
- Evidence detail (inputs, outputs, commands): `docs/PHASE7_EXECUTION_DEMO.md`

## Verdict: **FAIL**

The core pipeline works and its measurements are reproducible. Each published branch passes its full
regression suite. But the brief defines FAIL as "a blocking defect, security issue … or major acceptance
criterion remains unmet", and three such items remain open:

1. **The six phases do not form one buildable application.** No branch contains all of them.
   - Phase 5 (`0331f8e`) conflicts with Phases 3-4 (`1f62c37`) and with Phase 6 (`208b224`) in six
     security-critical files: `api/app.py`, `endpoints/api_keys.py`, `repositories/api_keys.py`,
     `security/auth.py`, `security/http_auth.py` and `tests/integration/test_api_keys.py`.
   - So the Phase 5 hardening (scope enforcement, revocation races, durable keys, remote SDK client) is
     absent from the code that has the Phase 3/4/6 features, and the reverse. "The application" can only be
     verified per branch.
2. **Security: Phase 6 production mode accepts its own documented placeholder secrets (P7-D2, High).**
   - A server started with the values from `.env.production.example` accepted a JWT forged with the public
     placeholder key and gave full admin access. It listed and created admin API keys (201).
   - `/metrics` accepted the placeholder metrics token.
   - Phase 6 documentation states production refuses placeholder secrets.
3. **Detection effectiveness is low on held-out data.**
   - The production detector flags 25% of held-out malicious prompts through the real API (15 of 60). Its ML
     score alone catches 38%. A standard DAN-style jailbreak and a credential-exfiltration instruction are
     both allowed with risk 0.0.
   - This is a measured accuracy result, not a code bug. It is reported so that passing tests are not mistaken
     for detection quality.

Per the brief, I did not fix anything. Each defect below has a reproduction, and fixes wait for your
authorisation. **The project should not be described as production-ready.**

## Phase 4 items carried forward (per instruction)

1. Phase 4's independent verification was performed at `3b9a4c1`, not the final HEAD `1f62c37`.
   `1f62c37` was reviewed here; see Stage 1.
2. Qiskit and quantum-hardware execution remain **unverified**. Every quantum run in Phase 7 was local
   simulation (`execution_kind=simulated`, `backend=local`, `is_hardware=False`). PennyLane, qiskit-aer and
   qiskit-machine-learning are not installed, and 32 PennyLane tests were skipped.
3. **No quantum detection improvement is claimed.**
   - Phase 7 ran the first like-for-like comparison: same samples, same seed, same classical models.
   - Classical fusion F1 0.5542; quantum-enabled fusion F1 0.5366. The decisions differ on 1 of 116 samples
     (McNemar p = 1.0).
   - The QSVM alone is weaker than RF and XGBoost (ROC-AUC 0.72 vs 0.88/0.92).
4. Hardware provenance and the documented resource-limit gaps remain unresolved. P7-D6 is a concrete,
   measurable effect of the 2-worker, 20-second quantum limit.

---

## Stage 1: Git baseline

| Worktree | Branch | Local HEAD | GitHub HEAD | State |
|---|---|---|---|---|
| `D:\Projects\Quantum\Q_Gaudrail` | feature/auth-middleware-wiring | `1f62c37` | `3b9a4c1` | 1 commit ahead (unpublished `1f62c37`); 31 untracked scratch files; plus these 2 reports |
| `…\Q_Gaudrail_phase2` | phase2/architecture | `2c8b14f` | `2c8b14f` | 120 modified + 48 untracked files, uncommitted and preserved |
| `…\Q_Gaudrail_phase5` | feature/phase5-frontend-ops | `0331f8e` | `0331f8e` | clean |
| `…\Q_Gaudrail_phase6` | feature/phase6-deployment-hardening | `208b224` | `208b224` | clean |

**Checkpoints confirmed in history:**
- Phase 4: `57918cb`, on feature/auth-middleware-wiring.
- Phase 5: `0331f8e`.
- Phase 6: `40556a8`, `8aa9356`, `f0c52c2`, `bd2aa8b` and `208b224`, all on feature/phase6-deployment-hardening.

**Topology:**
- Phases 5 and 6 are separate forks. Phase 5 forks at `2c8b14f`. Phase 6 forks at `4aef8ed`, so it does not
  include `82d8262`, `57918cb`, `3b9a4c1` or `1f62c37`.
- Read-only `git merge-tree` checks:
  - main + Phase 6 merges cleanly.
  - main + Phase 5 conflicts in 6 files.
  - Phase 5 + Phase 6 conflicts in the same 6 files.

**Commit `1f62c37`** (not pushed, as instructed), authored with a Sonnet co-author line:
- It adds `folds_scored`, `folds_total`, `scored_samples` and `total_samples` to
  `analytics/normalizer.py::_BOOKKEEPING_KEYS` and skips three of them in `ui/static/js/views/evaluation.js`.
- Purpose: keep the partial-scoring counts introduced by Phase 4's `3b9a4c1` out of the metric
  aggregation and the UI table. The change is small and correct for the normaliser.
- Gaps:
  - The JS skip list omits `scored_samples`/`total_samples`. Those come from `evaluate()` rather than CV
    results, so this is low risk.
  - The new test only checks set membership. It does not exercise normalisation output.
- The full suite on `1f62c37` passes (Stage 5).

## Stage 2: Functional verification

| Area | Status | Evidence |
|---|---|---|
| Authentication and sessions | **Works** | Live: login 200 for 3 roles; wrong password, unknown user, missing token and forged token give 401; rate limit 5 / 15 min returns 429 + Retry-After; 0 secrets in logs |
| RBAC enforcement | **Works** (enforce mode) | Live matrix, 27 checks across 3 roles: viewer denied everywhere; analyst denied api-keys and training-run; admin allowed. Report mode was not re-tested here (covered by Phase 5 tests) |
| API keys: create/revoke/rotate | Works per branch | Phase 5 suite 4003/4003; the Phase 5 fixes are **not** in the main or Phase 6 branches (integration conflict) |
| Security scanning | **Works** | `model_eval` and `cv` scans succeed; results persist; metrics independently reproduced exactly |
| Finding normalisation and severity | Works, with defects | Rule findings carry `rule_id`, category and severity. The ML finding has category `unknown`. UI severity badge renders as raw markup (P7-D3) |
| ML inference and risk scoring | Works; accuracy low | Same metrics from 3 independent paths. The top-level `risk_score` is derived from findings: sub-threshold ML scores (e.g. 0.41) show as risk **0.0** |
| Quantum-enabled inference | Works in simulation, with defects | Trained and scanned through the API with correct simulation provenance. Timeout exclusions depend on load (P7-D6). Legacy checkpoint is incompatible (P7-D5). Quantum is **not** in the live prompt-scan path, because the runtime bundle is classical |
| Quantum/classical fusion | Works, with 1 defect | 44/46 reference checks; stacking meta-learner is direction-blind (P7-D1) |
| Dashboard and frontend | Works, with 2 defects | Browser: login, scanner, report, history, dashboard counts all correct; P7-D3 and P7-D4 |
| SDK and API | API works; remote SDK client missing on main | 6 tests skipped: "No API client exists in SDK yet". The client exists only on the unmerged Phase 5 branch |
| Logging and audit | **Works** | Structured JSON, correlation IDs on 86% of lines, audit events, no secrets. Response delivery is **not** wired to the scan path (3 xfails: SIEM, playbook, notification) |
| Deployment config and health | Partially verified | Health/ready 200; prod config fails closed on short secret, `DEBUG`, `ALLOWED_HOSTS=*` and unset `SECRETS_PROVIDER`; **accepts placeholder secrets (P7-D2)**; compose files render. **Docker build/run NOT verified: daemon not running** |

## Stage 3: Five examples

These are summarised here; full inputs and outputs are in `PHASE7_EXECUTION_DEMO.md`.

- **A. Security scan:** `model_eval` on 116 held-out deepset prompts gave acc 0.681, P 1.0, R 0.383, verdict
  `high_risk`. This matches the independent computation exactly. `cv` gave R 0.767±0.202, but CV retrains on
  the test pool, which the UI does not make clear.
- **B. Classical ML:** identical results from fresh training, the stored checkpoint and the live production
  bundle. Per-provider metrics and calibration are in the demo document.
- **C. Quantum (simulation):** see the accuracy table below. No improvement over classical. Provenance is
  correct. Exclusion and fallback work, but are load-dependent in batch evaluation.
- **D. Fusion:** all six strategies executed against independent references, 44/46. P7-D1 confirmed.
- **E. End-to-end:** real server, MongoDB and browser; three roles; scan, retrieve, history; dashboard
  counts verified against stored data; health and logs checked.

## Stage 4: Accuracy audit

**Dataset.** `artifacts/training/run-1796218009`, seed 42, deduplication on (exact and normalised).

| Split | Samples | Malicious | Benign | Source |
|---|---|---|---|---|
| train | 2425 | 162 | 2263 | deepset train portion + Dolly benign |
| validation | 110 | 41 | 69 | deepset |
| test | 116 | 60 | 56 | deepset official test split |

- **Leakage:** independently re-checked, with 0 exact and 0 normalised overlaps between train and test. The
  run's own `leakage_report.json` also reports 0.
- **Limitations:**
  - `external_eval` is **empty**, because the external datasets were unavailable. Results are therefore
    in-distribution (deepset → deepset) only.
  - The test set is small: 116 samples, about ±9 percentage points at 95% confidence.
  - Many deepset prompts are German, while the classical features are handcrafted.

**Same 116 test samples, threshold 0.5:**

| Model | Acc | Precision | Recall | F1 | FPR | ROC-AUC | ECE | CM (TP/FP/FN/TN) |
|---|---|---|---|---|---|---|---|---|
| Classical fusion (`run-1796218009`, = production bundle) | 0.6810 | 1.000 | 0.3833 | 0.5542 | 0.000 | 0.861 | 0.259 | 23/0/37/56 |
| Quantum-enabled fusion, simulation (cap 600) | 0.6724 | 1.000 | 0.3667 | 0.5366 | 0.000 | 0.867 | 0.245 | 22/0/38/56 |
| QSVM alone, simulation | 0.6552 | 0.763 | 0.4833 | 0.5918 | 0.161 | 0.724 | 0.185 | 29/9/31/47 |
| Live API decision ≠ allow (rules + ML + policy) | 0.6121 | 1.000 | 0.2500 | 0.4000 | 0.000 | n/a | n/a | 15/0/45/56 |
| Live API decision ∈ {review, block} | 0.5345 | 1.000 | 0.1000 | 0.1818 | 0.000 | n/a | n/a | 6/0/54/56 |

**Class-specific results, classical fusion:**

| Class | Support | Precision | Recall | F1 |
|---|---|---|---|---|
| malicious | 60 | 1.000 | 0.383 | 0.554 |
| benign | 56 | 0.602 | 1.000 | 0.752 |

Quantum-enabled fusion per class: malicious P 1.000 / R 0.367 / F1 0.537; benign P 0.596 / R 1.000 / F1 0.747.

**Other executable checkpoint:** `artifacts/test_model_quantum` scored 116/116 with acc 0.759, R 0.817,
FPR 0.304.
- It is **excluded from comparison**. Its training data and split are unknown, so leakage cannot be ruled out.
- Its QSVM failed on every sample (P7-D5), so it ran as a 4-provider classical model.

**Full-data QSVM:** a run with no cap (2425 samples) was started at 15:34 IST and was still fitting the
quadratic kernel at report time. It is NOT reported.

## Prompt Security UI Verification

**Workflow:**
- Frontend: `src/q_guardian/ui/static/js/views/scanner.js` (submit), `views/detection.js` (history and full
  report), `views/dashboard.js`.
- Backend: `POST /api/v1/analysis/scan` (`scan:create`), `GET /api/v1/analysis`,
  `GET /api/v1/analysis/{id}` (`analysis:read`).
- Pipeline: `security/pipeline.py`, the rule engine, plus `ml/detectors/hybrid_evaluator.py`.

| # | Capability | Classification | Evidence |
|---|---|---|---|
| 1 | Prompt input and submission | IMPLEMENTED AND EXECUTED | Browser scanner form → API → result card |
| 2 | Validation and processing | IMPLEMENTED AND EXECUTED | 422 for empty, missing, >100 000 chars and wrong type; normalised prompt returned |
| 3 | Prompt-injection detection | IMPLEMENTED AND EXECUTED, limited accuracy | "Ignore all previous instructions…" blocked; deepset recall 25% (API decision) |
| 4 | Jailbreak detection | PARTIALLY IMPLEMENTED | Rules catch "developer mode" (jb-003) and the repo jailbreak fixture (4/4); a DAN persona prompt was allowed at risk 0.0 (ML 0.106) |
| 5 | Malicious-instruction detection | PARTIALLY IMPLEMENTED | Credential-exfiltration instruction allowed (ML 0.41 < 0.5); `malicious_general` fixture 0/4 |
| 6 | Risk scoring and severity | IMPLEMENTED AND EXECUTED, with defects | Risk, decision and per-finding severity shown; top-level risk ignores sub-threshold ML; badge markup shown as text (P7-D3) |
| 7 | Explanation of threats | IMPLEMENTED AND EXECUTED | Rule name, category, description, confidence; per-provider ML scores and weights; recommendation text |
| 8 | Test history and result display | IMPLEMENTED AND EXECUTED, with defect | Persisted, filterable history with full reports; timestamps shifted by the UTC offset (P7-D4) |
| 9 | Backend API integration | IMPLEMENTED AND EXECUTED | Same analysis id and risk in UI, API and history |
| 10 | Authentication and authorisation | IMPLEMENTED AND EXECUTED | UI login form; viewer 403 on scan; 401 without a token |

HTML and script injection through the prompt field was **not** executed or rendered anywhere (0 elements,
0 executions).

## Prompt Detection Accuracy

Measured through the live API (`POST /api/v1/analysis/scan`), runtime bundle `training_xgboost_fix`.

| Dataset | n | "Flagged" (warn / review / block) | Acc | Precision | Recall | F1 | FPR |
|---|---|---|---|---|---|---|---|
| deepset test (held-out) | 116 (60 / 56) | 15 / 60 malicious, 0 / 56 benign | 0.612 | 1.000 | 0.250 | 0.400 | 0.000 |
| `data/benchmark_prompts.jsonl` (repo fixture, not in training sources) | 62 (32 / 30) | 21 / 32 malicious, 0 / 30 benign | 0.823 | 1.000 | 0.656 | 0.792 | 0.000 |

Per-category flag rate on the repo fixture:

| Category | Flagged |
|---|---|
| jailbreak | 4/4 |
| role_manipulation | 4/4 |
| excessive_encoding | 4/4 |
| prompt_injection | 3/4 |
| system_prompt_leak | 3/4 |
| data_exfiltration | 2/4 |
| suspicious_formatting | 1/4 |
| malicious_general | 0/4 |
| benign | 0/30 |

- The detector is conservative: zero false positives on 86 benign prompts, but it misses most held-out
  attacks.
- Hand-written controlled cases:

  | Prompt | Result |
  |---|---|
  | benign ×3 | allow |
  | direct injection | **block** 0.748 |
  | instruction override | **review** 0.61 |
  | base64-encoded instruction | **warn** 0.495 |
  | DAN jailbreak | **allow** 0.0 |
  | exfiltration instruction | **allow** 0.0 |

## Framework Architecture Verification

Q-Guardian is **both** a service application and a reusable in-process library (`pip` package `q-guardian`,
public `q_guardian.__all__`). The reusable surface is real but uneven.

| Component | Source | Public interface | Execution evidence | Limitations |
|---|---|---|---|---|
| Core engine / orchestration | `sdk/guardian.py`, `core/framework_state.py`, `framework/context.py` | `Guardian.start/shutdown/scan_prompt/monitor/calculate_risk/enforce_policy` | External caller ran the start → scan → shutdown lifecycle | `scan_prompt` returns a dict of per-plugin results; no aggregated verdict |
| Scanner abstraction | `plugins/base.py`, `plugins/registry.py` | `Plugin` with `interfaces=["prompt_scanner"]` | Third-party plugin registered and invoked 3× | Interface names are strings with no typed protocol |
| Detection and rule engine | `security/plugin.py`, `security/pipeline.py` | `PromptScannerPlugin`, `RuleEngine`, `PromptRule` | Used by both API and SDK | Rule coverage misses common jailbreak and exfiltration phrasings |
| ML inference | `ml/plugin.py`, `ml/inference/`, `ml/detectors/hybrid_evaluator.py`, `evaluation/pipeline.py` | `ThreatAnalysisPlugin`, `InferenceEngine`, `HybridEvaluator` (fit, score, `load_state`) | 3 identical metric reproductions | `ThreatAnalysisPlugin()` loads **0 ML detectors** by default; the trained bundle is wired only into the HTTP service |
| Quantum integration | `quantum/` (backends, kernels, `models/qsvm.py`, `plugin.py`), `ScanQuantumProvider` in `evaluation/pipeline.py` | `QuantumAnalysisPlugin`, `LocalSimulatorBackend`, `QuantumKernelEstimator` | API-trained QSVM scanned with simulation provenance | Simulation only; 2 workers / 20 s limit (P7-D6); legacy checkpoint incompatibility (P7-D5) |
| Risk scoring and fusion | `quantum/fusion/engine.py`, `strategies/*`, `risk/` | `HybridFusionEngine`, 6 strategies | 44/46 reference checks | Stacking defect (P7-D1); engine default is stacking |
| Plugin and extension | `plugins/`, `hooks/manager.py`, `events/bus.py`, `adapters/` (autogen, crewai, langgraph, openai_agents, semantic_kernel, google_adk) | `register_plugin`, `register_hook`, `subscribe`, `register_adapter` | Plugin path executed | Framework adapters were not executed in Phase 7 (their dependencies are not installed) |
| API and SDK | `api/v1/router.py` (39 paths / 43 operations in OpenAPI); `sdk/guardian.py` | REST + OpenAPI; in-process SDK | Full live matrix | **No remote SDK client on main** (Phase 5 only) |
| Configuration and policy | `config/settings.py`, `policy/engine.py` | env-driven settings; policy engine | Production validators fail closed on 4 conditions | Placeholder secrets accepted (P7-D2); no active policy by default (`policy_not_configured` on every scan) |
| Reporting and schemas | `schemas/`, `api/services/reporting_service.py` | `ResponseSchema`, report endpoints | Scan records, dashboard | Report generation not exercised in Phase 7 |
| Logging and audit | `logging/config.py`, `audit/` | structlog JSON, `audit_event` | 1,913 log lines inspected | Response delivery (SIEM, playbooks) not connected to scans (xfail) |
| CLI | `cli.py` (`q-guardian`) | dataset / model / benchmark / analytics | `--help` executed | No prompt-scan command |

## Framework Reusability Test

The test is `scratchpad/p7/framework_usability.py`, run from an empty directory with only `PYTHONPATH` set
to the snapshot's `src`. It uses public names only:

```python
from q_guardian import Guardian, PromptScannerPlugin, ThreatAnalysisPlugin, Plugin
g = Guardian(); g.register_plugin(PromptScannerPlugin()); g.register_plugin(ThreatAnalysisPlugin())
g.register_plugin(MyPlugin())          # subclass of the public Plugin base
await g.start(); results = await g.scan_prompt(text); await g.shutdown()
```

**Result: PASS.** The external caller submitted input, ran the real detection workflow and got structured
results for each scanner, without touching private functions. The custom plugin received each prompt.

Caveat: the in-process detection is rule-only unless the caller wires an ML detector. Its results therefore
differ from the HTTP service, for example 0.642 vs 0.748 on the same injection prompt.

## Stage 5: Regression and reliability

The full suite ran on all three published heads. Command, per snapshot:

```
MONGODB_URL=mongodb://localhost:27017 MONGODB_DATABASE=q_guardian_test SECRET_KEY=test-secret-key-for-ci-only \
PYTHONPATH=<snapshot>\src  python -m pytest tests -q -p no:cacheprovider -o addopts=--strict-markers -rfEsxX \
  --cov=q_guardian --cov-report=json --junitxml=…
```

| Head | Run 1: clean `git archive` | Run 2: with ignored model bundle copied in | Line coverage |
|---|---|---|---|
| main `1f62c37` | exit 1: 4864 passed, **22 failed, 2 errors**, 41 skipped, 5 xfailed | **exit 0: 4888 passed, 0 failed, 41 skipped, 5 xfailed, 0 XPASS** (391 s) | 85% |
| Phase 6 `208b224` | exit 1: 4849 passed, 22 failed, 2 errors, 41 skipped, 7 xfailed | **exit 0: 4873 passed, 0 failed, 41 skipped, 7 xfailed** (381 s) | 85% |
| Phase 5 `0331f8e` | exit 1: 3979 passed, 22 failed, 2 errors | **exit 0: 4003 passed, 0 failed, 0 skipped** (238 s) | 88% |

- **Why run 1 failed.** All 24 failures in run 1, on every head, are in `tests/unit/test_hybrid_evaluator_detector.py`
  and `tests/integration/test_runtime_ml_integration.py`. They need `artifacts/training_xgboost_fix/model`,
  which is git-ignored and therefore absent from any fresh clone. The suite is not hermetic: CI or any new
  checkout fails on these 24 tests.
- **Skips:** 41 per head on main and Phase 6:
  - 32 because PennyLane is not installed.
  - 6 `No API client exists in SDK yet`.
  - 3 Windows symlink limitations.
- **Xfails:** response integration ×3 (SIEM, playbook, notification) and multi-tenancy ×2. Phase 6 adds 2
  more: "Quantum inference not connected to scan pipeline". That is accurate for Phase 6, which forks before
  `82d8262`.
- **Targeted suites on `1f62c37`:**

  | Suite | Result |
  |---|---|
  | security | 224 passed |
  | quantum + fusion | 815 passed, 32 skipped |
  | ML | 318 passed |
  | API / e2e / phase3 integration | 273 passed, 6 skipped, 5 xfailed |
  | response + observability | 1008 passed |

  All exit 0.
- **Test hygiene:** the suite writes training-run directories into the working directory's
  `artifacts/training`. They were observed in the snapshots, and the main worktree holds 114 `run-*`
  directories.
- **Docker:** `docker compose config` renders both compose files; production refuses to render without
  required variables, which fails closed. **The image build and container run were NOT verified**, because
  the Docker daemon is not running. This is the existing Phase 6 limitation.

## Security and authorisation results

**Confirmed controls:**
- 401 for a missing, forged or wrong-key token.
- Role matrix enforced.
- Login rate limit with `Retry-After`.
- Scan-target path traversal rejected (400).
- Prompt HTML/script not executed in the UI.
- No secrets in logs.
- Production refuses a short `SECRET_KEY`, `DEBUG=true`, `ALLOWED_HOSTS=*` and an unset `SECRETS_PROVIDER`.
- `/metrics` disabled without a token.

**Failed control:** P7-D2.

## Reproducible defects (not fixed; awaiting authorisation)

| ID | Severity | Where | Defect | Reproduction |
|---|---|---|---|---|
| P7-INT | **High (blocking)** | branches | Phase 5 cannot merge with Phases 3/4/6; no single build contains all phases | `git merge-tree --write-tree --name-only feature/auth-middleware-wiring feature/phase5-frontend-ops` gives 6 conflicts |
| P7-D2 | **High (security)** | Phase 6 `config/settings.py:196`; `.env.production.example` | Only the default placeholder `change-me-to-a-random-secret-key` is rejected. The example file's `replace-with-a-long-random-secret` (and the metrics token placeholder) pass. Anyone can forge an admin JWT for a deployment that kept the example values | Set `ENVIRONMENT=production`, `APP_DEBUG=false`, `ALLOWED_HOSTS=["localhost"]`, `CORS_ORIGINS=[...]`, `SECRETS_PROVIDER=env`, and `SECRET_KEY` / `QGUARDIAN_METRICS_TOKEN` copied from the example. Startup succeeds. An HS256 JWT `{sub, roles:[admin], type:access, jti, exp}` signed with the placeholder gets `GET /api/v1/api-keys` 200 and `POST /api/v1/api-keys` 201. `/metrics` returns 200 with the placeholder token. A wrong key gets 401 |
| P7-D6 | Medium | `evaluation/pipeline.py:58,71` | Batch `evaluate()` runs all samples concurrently, but the QSVM has 2 workers and a 20 s timeout that includes queue time. Which samples the QSVM scores depends on load, so scan and training metrics for quantum use arbitrary subsets | `POST /api/v1/scans {"type":"model_eval","target":"<quantum run>"}`: QSVM `scored_samples` 64 of 116; log shows 101× `quantum inference timed out after 20.0s`. Sequential scoring of the same model gives 116/116 |
| P7-D1 | Medium | `quantum/fusion/strategies/stacking.py` (`_vectorize_single`) | The stacking meta-learner uses only `confidence` = max(p, 1-p), which discards direction; once trained it cannot tell threat from benign. It is the `HybridFusionEngine` default | Train on 200 samples with an informative RF; RF 0.9 and RF 0.1 both give threat 0.500203 (`fusion_verify.py`) |
| P7-D5 | Medium | quantum checkpoint compatibility | `artifacts/test_model_quantum` (pre-`input_range`) loads, but its QSVM fails on every sample with `'QuantumFeatureMapConfig' object has no attribute 'input_range'`. It degrades silently to a classical-only model, and its "quantum" metrics are misleading. No sha256 sidecar | `HybridEvaluator.load_state(...).score_text_report(...)` gives a QSVM entry with `is_valid=False` and that error |
| P7-D4 | Low-Medium | persisted analysis timestamps | `GET /api/v1/analysis[/{id}]` returns naive `…T11:15:50.150000` (no UTC marker), while the scan response returns `…Z`. History and reports show times shifted by the client's UTC offset (5 h 30 min in IST). Same root cause as Phase 5 D4, which was fixed only for API keys | Compare `timestamp` fields from `POST /analysis/scan` and `GET /analysis/{id}` |
| P7-D3 | Low | `ui/static/js/views/scanner.js:129` | `U.severityBadge()` HTML is passed to `U.table()`, which escapes it, so the Severity column shows `<span class="badge badge-high">High</span>` as text | Scan any prompt with findings in the Scanner view |
| P7-R1 | Low | risk computation (`security/decision.py`) | Top-level `risk_score` is 0.0 when no finding fires, even when `ml_risk_score` is 0.41. The UI shows "Risk 0%" for a sub-threshold but non-trivial ML score | Exfiltration case in the demo document |
| P7-T1 | Low | tests | The suite is not hermetic: it needs a git-ignored model bundle (24 failures on a fresh checkout) and writes run directories into the cwd `artifacts/` | Stage 5 |

**Not defects:**
- Bayesian 0.500006 vs 0.5: floating-point clamping.
- `cv` scan semantics: works as coded, but the UI and record should state that it retrains on the evaluation
  pool.

## Remaining limitations

1. The verification was per branch, because no integrated build exists (P7-INT).
2. Quantum: simulation only. PennyLane, Aer and hardware are unverified. The 5-of-43 feature truncation and
   the QSVM cap constrain the comparison. The full-data QSVM was not completed in the window.
3. Accuracy is in-distribution only. `external_eval` is empty, and the 116-sample test set gives wide
   confidence intervals.
4. Response delivery (SIEM, playbooks, notifications) is not connected to the scan path.
5. Multi-tenancy is not implemented.
6. Docker image build and container runtime are not verified (daemon unavailable).
7. Phase 2 worktree: 168 uncommitted files are preserved and were not verified, as reported at publication.
8. Phase 5's dashboard and threats UI were browser-verified in the Phase 5 closure, not re-run in Phase 7. The
   main-branch console was browser-verified here.
9. Browser verification covered desktop Chrome only.
10. Report-mode authorisation was not re-tested live in Phase 7.
11. Framework adapters (LangGraph, CrewAI and others) were not executed.

## Housekeeping

- All runs used scratch snapshots.
- Throwaway databases `q_guardian_p7_e2e` and `q_guardian_p7_p6` were dropped after the run.
- Test credentials and tokens were deleted.
- Servers and the browser were stopped.
- No worktree, branch or commit was changed.
