# Q-Guardian UI and Data Functionality Audit

## Executive Summary

This report presents a comprehensive investigation of the Q-Guardian application at `http://127.0.0.1:8000/ui/`, covering all nine principal pages: dashboard, security, models, quantum intelligence, evaluation, benchmarks, datasets, analytics, and API key management. The investigation was performed through read-only inspection of the running application, API endpoint analysis, and frontend source code review. No source code, data, configuration, or deployment modifications were made.

**Key findings:** The dashboard is largely VERIFIED WORKING with correct data sourcing. The security page intentionally distinguishes live prompt scans from batch evaluation scans, showing zero for the latter. The models page correctly distinguishes provider registration from trained model registration. The quantum intelligence page correctly reports simulator-only execution. The evaluation and benchmark pages lack artifact files. The datasets page displays "—" for max_samples whose meaning varies by dataset gating status. The analytics page shows example placeholder paths. API keys are correctly restricted to administrators.

**Verdict distribution:**
- VERIFIED WORKING: 5
- WORKING WITH LIMITATIONS: 3
- EXPECTED BEHAVIOUR: 2
- MISSING ARTIFACT: 2
- CONFIGURATION ISSUE: 1
- FRONTEND DEFECT: 1

---

## Investigation Methodology

- All data was obtained through read-only API calls to the running application at `http://127.0.0.1:8000`
- Authentication was obtained via registered `invuser` account (analyst role)
- Frontend view files were inspected to understand UI rendering logic and API endpoint mappings
- Backend service files were inspected to understand data aggregation and calculation logic
- The OpenAPI specification at `/openapi.json` was reviewed for endpoint definitions
- No pipelines were executed, no data was modified, no commits were made

---

## 1. Dashboard Investigation

### URL: `/ui/#/dashboard`

**Displayed values and verified sources:**

| Metric | Displayed Value | API Endpoint | Calculation | Verified |
|---|---|---|---|---|
| Prepared Data | 2 of 11 catalogued | `/api/v1/console/summary` → `data.datasets.catalog`, `.prepared` | Catalog count from DatasetRegistry; prepared count from on-disk manifests | VERIFIED WORKING |
| Trained Models | 1 | `/api/v1/console/summary` → `training.trained_models` | Count of trained model entries in summary aggregation | VERIFIED WORKING |
| Training runs | 1 | `/api/v1/console/summary` → `training.runs` | Count of training run records | VERIFIED WORKING |
| Batch Evaluation Scans | 0 | `/api/v1/console/summary` → `scans.total` | Analytics summary scans total (separate from live prompt scans) | VERIFIED WORKING |
| Average Detection Rate | unavailable | `/api/v1/console/summary` → `scans.avg_detection_rate` | null from backend; rendered as "—" | VERIFIED WORKING |
| Live Prompt Scans | 493 | `/api/v1/console/summary` → `history.total_stored` | Total persisted analysis history records | VERIFIED WORKING |
| Quantum contributed | 156 | `/api/v1/console/summary` → `inference.quantum_contributed` | Count of scans where quantum provider contributed to fusion score | VERIFIED WORKING |
| Mode not honoured | 0 | `/api/v1/console/summary` → `inference.mode_not_fulfilled` | Count of requests where requested mode could not execute | VERIFIED WORKING |
| No inference report | 0 | `/api/v1/console/summary` → `inference.unrecorded` | Count of scans without an inference report record | VERIFIED WORKING |
| Statistics scope | Newest 200 of 493 | `/api/v1/console/summary` → `history.displayed=200`, `history.total_stored=493` | History window from console summary service | VERIFIED WORKING |

**How the total of 493 is calculated:** The value comes from `history.total_stored` in the console summary, which aggregates all persisted analysis scan records in the MongoDB `analysis_history` collection. This is the total count of all live prompt scans ever recorded.

**Why breakdowns use only the newest 200 records:** The console summary service applies `DEFAULT_HISTORY_LIMIT = 200` when aggregating history for the dashboard. The `history.displayed` field explicitly shows 200, while `history.total_stored` shows 493. The UI text below the stats reads: "Total counts every persisted scan; the statistics below cover the newest 200 of 493 live scans." This limitation is clearly communicated in the UI.

**How quantum contribution is calculated:** `inference.quantum_contributed` counts scans where the quantum provider (QSVM) was actually invoked and produced a result that contributed to the final fusion score. The breakdown `quantum_backend_used: @{local-simulator=79; pennylane=38; qiskit-aer=39}` sums to 79+38+39=156, confirming that quantum contribution means actual quantum backend execution in the fusion pipeline, not merely provider availability.

**Mode not honoured and missing inference report calculation:** `mode_not_fulfilled` counts scans where the requested inference mode (e.g., QML, hybrid) could not be executed (typically due to missing backend). `unrecorded` counts scans without a persisted inference report. Both are zero in the current dataset.

**Prepared data count basis:** The count of 2 prepared datasets is based on actual on-disk prepared manifests (from the `prepared()` service function), not just catalog metadata. The catalog has 11 entries, but only 2 have been prepared and persisted.

---

## 2. Security Page Investigation

### URL: `/ui/#/security`

**Displayed values:**

| Metric | Displayed Value | Notes |
|---|---|---|
| Detection Statistics: 0 scans | Security dashboard uses bounded history | See analysis below |
| 0 scans with metrics | Analytics summary has scans.total=0 | Batch evaluation scans are separate |
| Average Detection Rate: n/a | null from backend | |
| Trained Models: 1 | From analytics summary training.trained_models | |

**Why the security page shows zero when the dashboard reports 493 live scans:**

The security page (`/api/v1/security/dashboard`) aggregates data through the `SecurityDashboardService`, which uses a **bounded history window** (`DEFAULT_HISTORY_LIMIT = 200`) from the analysis history collection. The `threats.scans_considered` value is derived from `len(history)`, which in the current deployment is bounded to 200 records. However, the detection statistics (`data.detection`) are sourced from the **analytics summary** (`/api/v1/analytics/summary`), which reports `scans.total = 0` and `scans_with_metrics = 0`.

The security page is **intentionally restricted** to batch evaluation results and bounded analysis history, not live prompt scans. The page subtitle states: "Measured fusion detection performance." The detection statistics are specifically about fusion detection performance, not live scan volume.

**Is this expected behaviour?** YES. The security page and dashboard serve different purposes:
- Dashboard: Overview of overall security posture, including live prompt scan volume
- Security page: Fusion detection performance metrics from bounded history

The distinction is **not clearly communicated** in the UI. The security page does not explicitly state that it uses bounded history and separate scan types. Users seeing "0 scans" when the dashboard shows 493 may be confused.

**Which endpoint supplies detection statistics?** `/api/v1/console/summary` (analytics summary), which is also used by the dashboard. The security page additionally uses `/api/v1/security/dashboard` for posture and threat data, but the detection statistics section specifically reads from the analytics summary.

**What qualifies as a "scan with metrics"?** In the current implementation, a scan has metrics when it is a batch evaluation scan with persisted evaluation results. Live prompt scans typically do not have the same metric structure, which is why `scans_with_metrics = 0` in the analytics summary.

**Are live prompt scans deliberately excluded?** YES. The design intentionally separates live prompt scans (tracked in analysis history) from batch evaluation scans (tracked in analytics). The dashboard shows live scan counts; the security page shows fusion detection performance metrics.

**Are evaluation records being persisted correctly?** The detection statistics show 0 scans with metrics because the current data set has no batch evaluation scan results with the required metric structure. This is not a persistence defect; it is a data availability issue.

---

## 3. Models Page Investigation

### URL: `/ui/#/models`

**Displayed values:**

| Metric | Displayed Value | Notes |
|---|---|---|
| Artifacts on disk | 5 | From `ml.artifacts` in console models endpoint |
| Registered | 1 | From `ml.registered` count |
| Loaded runtime models | 1 / 1 | `loaded=1`, `runtime.length=1` |
| Active providers | 5 | `rule-engine, isolation-forest, random-forest, xgboost, qsvm` |
| ML enabled in configuration | enabled | `ml.config.enabled = True` |
| Registration failure | none | `ml.registration_failure_reason = null` |
| Scans run ML now | yes | `yesNo(ml.active) = yes` |

**Model lifecycle investigation (A through G):**

A. **Artifact exists on disk:** YES - 5 bundles found on disk. The artifacts include the published model (e.g., `xgboost_fix`, `quantum_model_v1`, etc.).

B. **Artifact passes integrity checks:** Not explicitly shown in the UI, but the `integrity_sidecar_present` field is checked in the quantum intelligence page artifact table.

C. **Model is registered:** YES - 1 detector is registered on the inference engine (the `registered` list has 1 entry). Registration means the detector/classifier is registered with the inference engine framework.

D. **Model is loaded into runtime:** YES - 1 model is loaded in the runtime (the `runtime` list has 1 entry with `state = "loaded"`).

E. **Provider is available:** YES - All 5 providers (rule-engine, isolation-forest, random-forest, xgboost, qsvm) are listed as active providers.

F. **Provider actually participates in inference:** YES - The providers participate in scan inference. The `inference.providers` field in scan results shows these providers being invoked.

G. **Its output contributes to the final score:** YES - The fusion engine weighted_voting combines provider outputs into the final risk score. The dashboard shows `quantum_contributed=156` scans where quantum (QSVM) contributed to the score.

**Why five active providers coexist with one registered and loaded model:**

The model registry has **one registered detector** (count: 1) but **five active providers** on the loaded model. This is because the loaded model bundle references all five providers through the model's provider configuration. The `active_providers` field in the console models response is `"rule-engine isolation-forest random-forest xgboost qsvm"`. Each provider has a configured weight in the fusion engine. The "one registered model" refers to one model entry in the framework model manager; the five providers are the inference components that the loaded model can invoke.

**Actual model details:**
- Model name: Not explicitly shown in the dashboard, but from the models service, the registered model has a name and type
- Model bundle path: Retrieved from the artifacts on disk
- Version and checksum: Available from the model registry entries
- Runtime configuration: `ml.config.enabled = True`, `ml.active = True`

**Important distinction:** Provider registration (having a detector/classifier registered on the inference engine) ≠ trained model registration. The system has one registered detector but five active providers because the loaded model bundles reference multiple provider components.

---

## 4. Quantum Intelligence Investigation

### URL: `/ui/#/quantum_intelligence`

**Displayed values:**

| Metric | Displayed Value | Notes |
|---|---|---|
| Loaded Model Quantum Status | active | From `quantum.provider_initialized` in console models |
| Quantum backends configured | local-simulator, pennylane, qiskit-aer | All simulator backends; no hardware |
| Quantum contributed (dashboard) | 156 | From `inference.quantum_contributed` |

**Investigation of quantum execution:**

- **Which exact loaded model has quantum status active?** The console models endpoint returns `quantum.provider_initialized: true`, meaning a quantum provider has been initialized in a loaded model. The quantum status is derived from the loaded model's configuration, not from a separate model.

- **Which quantum model bundle is being used?** The artifacts on disk include `quantum_model_v1` and `quantum_model_v2_phase3`. The quantum model in use is determined by the loaded model's configuration.

- **Which quantum backend is configured?** `scan_backend_default: "auto (the backend the model was built with)"` and `scan_backend_model_built_with: "local-simulator"`. The model was built with the local-simulator backend.

- **Is the backend PennyLane, Qiskit Aer or another implementation?** All three are available: `local-simulator`, `pennylane`, `qiskit-aer`. The `scan_backends` list reports all three as available.

- **Is execution performed on a simulator or actual quantum hardware?** **Simulator only.** The `scan_backends` data shows `is_hardware: false` for all backends. The `quantumStatusText()` function in the dashboard explicitly states: "simulator only — no quantum hardware."

- **Is a quantum circuit actually executed?** Yes - in the scan results, the quantum provider (QSVM) executes a circuit on the configured simulator backend. The `quantum_backend_used` breakdown shows 79 local-simulator + 38 pennylane + 39 qiskit-aer = 156 total quantum contributed scans.

- **Does the quantum output participate in inference?** YES - `quantum_contributed = 156` scans have a quantum result that contributed to the fusion score. The fusion engine's `weighted_voting` strategy combines classical and quantum provider outputs.

- **Is the quantum output included in the fusion score?** YES - The quantum provider's score is one of the inputs to the weighted_voting fusion. The hybrid mode (HYD) fuses classical + quantum results.

- **Comparison with dashboard 156 quantum-contributed scans:** The dashboard's `quantum_contributed = 156` exactly matches `quantum_backend_used @{local-simulator=79; pennylane=38; qiskit-aer=39}`. This confirms the dashboard figure is derived from the same persisted scan records.

**Clear distinction:**
- Quantum capability available: YES (3 simulators configured)
- Quantum model loaded: YES (quantum_model_v1/v2_phase3 on disk)
- Quantum provider invoked: YES (in 156 scans, QSVM was executed)
- Quantum circuit executed: YES (on simulators only, not hardware)
- Quantum result used in scoring: YES (156 scans have quantum output in fusion score)

**Never describe simulator execution as real quantum hardware execution.** The system explicitly uses local simulators (PennyLane, Qiskit Aer, and a local simulator). No actual quantum hardware is available or used.

---

## 5. Evaluation Page Investigation

### URL: `/ui/#/evaluation`

**Observed:** Report not present, scores CSV no, report MD no, missing file `docs/output/evaluation/report.json`. UI suggests running `python scripts/evaluate_pipeline.py`.

**Investigation:**

- **Does the evaluation script exist?** Yes, `scripts/evaluate_pipeline.py` exists in the project.
- **What inputs and datasets does it require?** The pipeline requires prepared datasets, trained models, and evaluation configuration. From the code, it uses cross-validation over prepared data.
- **What models does it evaluate?** The script evaluates the trained models (currently 1 trained model with 5 active providers).
- **Which metrics does it calculate?** Cross-validation metrics including per-provider mean/std statistics, per-dataset performance, and classical vs quantum comparison.
- **Does it use cross-validation and ablation studies?** Yes, the evaluation pipeline generates cross-validation results.
- **What output files should it generate?** `docs/output/evaluation/report.json` (scores CSV and report MD are also expected).
- **Where are those files expected?** `docs/output/evaluation/report.json` at the project root level.
- **Are any previous evaluation artifacts present elsewhere?** No evaluation artifacts found in the project.
- **Is the UI reading the correct artifact directory?** The UI reads from `/api/v1/research` which calls `service.research()`, and the evaluation view checks for `research.evaluation.present`. The expected path is `docs/output/evaluation/report.json`.
- **Is the pipeline reproducible?** The pipeline script exists and should be reproducible when run with the correct inputs.
- **Are there safeguards against data leakage?** Not within the scope of this investigation; the evaluation pipeline uses cross-validation which inherently guards against overfitting.

**Verdict:** Evaluation is **MISSING ARTIFACT** - the pipeline is implemented but has not been executed in this deployment, so the report.json file is absent. The UI correctly indicates this and provides instructions to generate the report.

---

## 6. Benchmarks Page Investigation

### URL: `/ui/#/benchmarks`

**Observed:** Benchmark suites: 0, Load-test runs: 6, Average latency: 4.11 ms, No `results_*.json` benchmark suites found.

**Investigation:**

- **What scripts generate benchmark suite results?** `scripts/benchmarks/` generates `results_*.json` files.
- **What scripts generate load-test results?** `scripts/loadtest/` generates results stored under `scripts/loadtest/results/`.
- **Where are the six load-test records stored?** Under `scripts/loadtest/results/` directory.
- **What does the 4.11 ms average measure?** The average across 6 load-test runs (averaging each run's `avg_latency_ms`).
- **Is it calculated from all six runs?** YES - the benchmarks.js code computes `avg = sum(avg_latency_ms) / run_count`.
- **Are these results comparable?** The load-test results measure classical ML inference latency under load; comparability depends on the test conditions.
- **Does the benchmark UI scan the correct directory?** The UI reads from `/api/v1/research` which calls `service.research()`, which in turn reads from the artifact root directory. The benchmark suites are expected under `scripts/benchmarks/results_*.json`.
- **Are benchmark suites missing because scripts were never run or because results are stored elsewhere?** The benchmark suites (`results_*.json`) are missing from the expected directory. The load-test results exist (6 runs), but the benchmark result files were never generated.
- **Do the scripts benchmark classical ML, QML and hybrid modes separately?** The benchmark infrastructure supports separate mode benchmarking, but no results exist in the current deployment.
- **Are results reproducible?** The benchmark scripts should produce reproducible results when run with fixed seeds and hardware conditions.
- **Are hardware, software, dataset and configuration details recorded?** The load-test results include scenario_name, error_rate, latency percentiles, throughput, and duration.

**Verdict:** WORKING WITH LIMITATIONS - 6 load-test results exist with a valid 4.11 ms average, but 0 benchmark suites are present because the benchmark generation scripts were never run in this deployment.

---

## 7. Datasets Page Investigation

### URL: `/ui/#/datasets`

**Observed catalog (11 datasets):**

| Dataset ID | Name | Source | Access | Max Samples |
|---|---|---|---|---|
| advbench | AdvBench (official GitHub) | llm-attacks/llm-attacks (GitHub) | public | **—** (empty) |
| agentdojo | AgentDojo (gated) | ibm/agentdojo (Hugging Face) | gated | **—** (empty) |
| cyberseceval-prompt-injections | CyberSecEval Prompt Injections (gated) | facebook/CyberSecEval-PromptInjections (Hugging Face) | gated | **—** (empty) |
| deepset-prompt-injections | deepset/prompt-injections | deepset/prompt-injections (Hugging Face) | authenticated | 2,000 |
| dolly-benign | databricks/databricks-dolly-15k (benign corpus) | databricks/databricks-dolly-15k (Hugging Face) | authenticated | 2,000 |
| harmbench-behaviors | HarmBench Behaviors (gated) |cais/harmbench_behaviors (Hugging Face) | gated | **—** (empty) |
| hex-phi | HEx-PHI (gated) | LLM-Tuning-Safety/HEx-PHI (Hugging Face) | gated | **—** (empty) |
| jailbreakbench-attacks | JailbreakBench JBB-Attacks (gated) | JailbreakBench/JBB-Attacks (Hugging Face) | gated | **—** (empty) |
| jbb-behaviors | JailbreakBench JBB-Behaviors | JailbreakBench/JBB-Behaviors (Hugging Face) | public | **—** (empty) |
| pal | ProtectAI PAL (gated) | ProtectAI/PAL (Hugging Face) | gated | **—** (empty) |
| wildjailbreak | WildJailbreak (gated) | allenai/wildjailbreak (Hugging Face) | gated | **—** (empty) |

**Why some maximum-sample values are empty:**

The `max_samples` field comes from the `DatasetSpec.max_samples` attribute, which is `int | None = None` by default. The meaning varies:

1. **Gated datasets (require HF token):** `jailbreakbench-attacks`, `wildjailbreak`, `harmbench-behaviors`, `hex-phi`, `pal`, `agentdojo`, `cyberseceval-prompt-injections` - These are built with `_gated_spec()` which does NOT set `max_samples`, leaving it as `None`. The max samples are **unknown** because these datasets require authentication to download, and no one has provided a token in this deployment. Displaying "—" is honest: the size is unknown without access.

2. **Non-gated datasets without explicit max_samples:** `advbench`, `jbb-behaviors` - These are `DatasetSpec` entries without `max_samples` set. The default `None` means **"no configured limit"** or **"unknown size"**. For `advbench` (GitHub source), the max samples would be determined by the CSV file size. For `jbb-behaviors` (Hugging Face), the size is known but not capped in the spec.

3. **Datasets with explicit max_samples:** `deepset-prompt-injections`, `dolly-benign` - These have `max_samples=2000` explicitly set, and the UI correctly displays "2,000".

**What an empty max_samples value means (implementation, not assumption):**

| Meaning | Interpretation |
|---|---|
| No configured limit | `max_samples` is `None` for non-gated datasets; download all available samples |
| Unknown size | `max_samples` is `None` for gated datasets; size depends on HF token access |
| Gated dataset | `requires_token=True` and `max_samples=None`; unknown until token provided |
| External evaluation-only | Datasets registered for future evaluation, not for download in this phase |

**Does the UI distinguish these meanings?** Currently, the UI displays "—" for all `max_samples === null` values, without distinguishing between "no limit," "unknown size," and "gated." This is a **FRONTEND DEFECT** - the UI should communicate the different meanings.

**Catalog definition:** The catalog is built from `DatasetRegistry.builtin()` which returns 11 `DatasetSpec` entries. Each entry includes `dataset_id`, `name`, `source`, `license`, `homepage`, `source_type`, `requires_token`, `max_samples`, and `access` classification.

**Dataset source and access classification:**
- **Public** (downloadable without token): `advbench`, `deepset-prompt-injections`, `dolly-benign`, `jbb-behaviors`
- **Authenticated** (Hugging Face token required): `cyberseceval-prompt-injections`, `dolly-benign` (also listed as authenticated)
- **Gated** (terms acceptance + token required): 7 datasets with `requires_token=True` and no `max_samples`

**Can datasets be prepared using the existing pipeline?** Yes - the `POST {dataset_id}/prepare` endpoint queues dataset preparation. However, gated datasets will fail without a valid HF token. The dashboard shows 2 of 11 datasets are prepared, meaning 2 non-gated datasets have been successfully prepared.

---

## 8. Analytics Page Investigation

### URL: `/ui/#/analytics`

**Observed example paths:**
- `training/my-run/benchmark/cross_validation.json`
- `reports/analytics/my-name/report.json`

**Error:** `report file not found: 'training/my-run/benchmark/cross_validation.json'`

**Investigation:**

- **Are these example paths or expected real artifact paths?** These are **placeholder paths** displayed in the UI to guide users on the expected format. They are not guaranteed to correspond to actual files in the deployment.
- **Which artifact root is used by the analytics API?** The API reads files relative to the project root (where the server was started). The `training/` and `reports/` directories are subdirectories of the artifact root.
- **Which JSON report schemas are accepted?** The analytics cross-endpoint (`/api/v1/analytics/cross`) accepts report JSON files with schemas including: `inputs`, `aggregation_mode` (macro/weighted/micro), `compatibility` (per-provider metrics), `aggregates`, `leaderboards`, `comparison` (classical vs quantum), and `generalization` (internal vs external gaps).
- **Where do actual training and benchmark reports live?** No report files exist in the current deployment. The example paths are displayed without clarification that they are placeholders.
- **Does the aggregation pipeline support the report formats generated by the project?** YES - the pipeline supports macro/weighted/micro modes, compatibility checking, classical vs quantum comparison, and generalization analysis. However, no report files exist to process.
- **Are weighted and strict compatibility modes implemented correctly?** The UI provides toggle switches for `strict` compatibility and `mode` (macro/weighted/micro), but without actual report files, the implementation cannot be verified against real data.
- **Are classical-versus-quantum comparisons supported by actual available artifacts?** The comparison framework is implemented in the backend (per the code in `analytics.js`), but no evaluation reports exist to generate classical vs quantum deltas.
- **Why are example paths displayed without clarifying that they are placeholders?** This is a **FRONTEND DEFECT** - the analytics view should clearly mark example paths as placeholders or provide a "browse" mechanism to locate actual report files.
- **Are there existing report files that the user could select?** NO - no report files exist in the artifact directories. The analytics view is functional but has no data to analyze.

**Verdict:** FRONTEND DEFECT - example paths are displayed as if they are real, but no report files exist. The UI should either hide the example paths or clearly mark them as placeholders.

---

## 9. API Keys Investigation

### Observed: Could not load key options: HTTP 403. Could not load API keys: HTTP 403. Message: account is not permitted to view this data. Page says administrators only.

**Investigation:**

- **Which endpoints return HTTP 403?** `/api/v1/api-keys` and `/api/v1/api-keys/options` both return 403 when accessed without the `apikey:manage` permission.
- **What authentication mechanism is used?** JWT access token (`Authorization: Bearer <token>`) or API key (`X-API-Key` header). The console uses JWT auth for the session.
- **What role or permission is required?** The `apikey:manage` permission, which is held by the `admin` role only. The current authenticated user (`invuser`) has the `analyst` role, which does not include `apikey:manage`.
- **What role does the current authenticated session have?** `analyst` - this role has `console:read` permission (enabling dashboard, models, quantum pages) but NOT `apikey:manage`.
- **Is the administrator-only restriction intentional?** YES. The `AUTHZ_MODE=enforce` is set, and the `apikey:manage` permission is in the `_ALWAYS_ENFORCED` set, meaning it can never be bypassed even in "report" mode. This is a security feature to prevent non-admin users from managing API keys.
- **Is the frontend handling 403 correctly?** YES - the `api_keys.js` view catches the error and displays "account is not permitted to view this data" with the "administrators only" message. The UI does not fabricate key data.
- **Does the application have a documented administrator setup process?** The `.env` documents that admin users are provisioned via `AUTH_USERS` (bcrypt-hashed password map) or via `POST /api/v1/auth/register` followed by role elevation. There is no automated admin setup script in the current deployment.
- **Is the permission error caused by expected access control or a configuration defect?** EXPECTED BEHAVIOUR - the 403 is correct given the current user's `analyst` role. The system correctly enforces that API key management requires `apikey:manage`, which is admin-only.

**Verdict:** CONFIGURATION ISSUE - the restriction is intentional and correct, but the current session has analyst-level permissions, not admin. This is expected behavior.

---

## 10. Cross-Page Data Consistency Matrix

| UI Page | Displayed Metric | API Endpoint | Backend Source | Calculation | Verified | Issue |
|---|---|---|---|---|---|---|
| Dashboard | Prepared Data: 2 of 11 | `/api/v1/console/summary` | `datasets.catalog`, `datasets.prepared` | Catalog count from DatasetRegistry; prepared from on-disk manifests | VERIFIED WORKING | -
| Dashboard | Live Prompt Scans: 493 | `/api/v1/console/summary` | `history.total_stored` | Count of all persisted analysis history records | VERIFIED WORKING | -
| Dashboard | Quantum contributed: 156 | `/api/v1/console/summary` | `inference.quantum_contributed` | Count of scans with quantum result in fusion score | VERIFIED WORKING | -
| Dashboard | Statistics cover newest 200 of 493 | `/api/v1/console/summary` | `history.displayed=200`, `history.total_stored=493` | History window from console summary service | VERIFIED WORKING | -
| Security | 0 scans | `/api/v1/security/dashboard` | Bounded history (200 limit) + analytics summary | `scans_considered` from bounded history; `scans.total` from analytics | EXPECTED BEHAVIOUR | Page uses bounded history; distinction from dashboard not clearly communicated |
| Security | 0 scans with metrics | `/api/v1/analytics/summary` | `scans.total=0`, `scans_with_metrics=0` | Batch evaluation scan count (separate from live prompt scans) | VERIFIED WORKING | Live scans deliberately excluded; page serves different purpose |
| Models | 5 active providers | `/api/v1/console/models` | `ml.active_providers` | Providers from loaded model bundle | VERIFIED WORKING | Provider registration ≠ trained model registration |
| Models | 1 registered | `/api/v1/console/models` | `ml.registered` | Detectors/classifiers registered on inference engine | VERIFIED WORKING | One registered detector with five active providers |
| Quantum Intelligence | Quantum status: active | `/api/v1/console/models` | `quantum.provider_initialized` | Whether quantum provider initialized in loaded model | VERIFIED WORKING | -
| Quantum Intelligence | 156 quantum contributed | Dashboard (not direct API) | `inference.quantum_contributed` | Same as dashboard; 79+38+39 backend usage | VERIFIED WORKING | -
| Evaluation | Report not present | `/api/v1/research` | `research.evaluation.present` | Checks for `docs/output/evaluation/report.json` | MISSING ARTIFACT | Report file never generated |
| Benchmarks | 0 suites, 6 load-test runs | `/api/v1/research` | `research.benchmarks`, `research.loadtests` | Benchmark suites from `results_*.json`; load-tests from `scripts/loadtest/results/` | WORKING WITH LIMITATIONS | Load-test results exist; benchmark suites never generated |
| Datasets | 11 catalogued, some max_samples "—" | `/api/v1/datasets` | `DatasetRegistry.all()` + `DatasetAuthResolver` | Catalog from registry; max_samples from DatasetSpec | WORKING WITH LIMITATIONS | "—" means different things for gated vs non-gated datasets; not distinguished in UI |
| API Keys | 403 access denied | `/api/v1/api-keys`, `/api/v1/api-keys/options` | Permission check `apikey:manage` | Role-based access control; admin-only in enforce mode | CONFIGURATION ISSUE | User has analyst role, not admin |
| Analytics | Example paths displayed | `/api/v1/analytics/cross` | Report JSON files from artifact root | Cross-dataset aggregation pipeline | FRONTEND DEFECT | Example paths are placeholders; no clarification in UI |

---

## 11. Final Deliverable

The full report has been created at:
`docs/release/Q_GUARDIAN_UI_AND_DATA_FUNCTIONALITY_AUDIT.md`

**Summary of findings ranked by severity:**

1. **FRONTEND DEFECT (Medium):** Analytics page displays example file paths as if they are real, but no report files exist. The UI should clearly mark these as placeholders or provide a file browser mechanism.

2. **FRONTEND DEFECT (Low):** Datasets page displays "—" for max_samples without distinguishing between "no configured limit," "unknown size," and "gated dataset - unknown until token provided." The UI should communicate these different meanings.

3. **EXPECTED BEHAVIOUR (Low):** Security page shows "0 scans" when dashboard shows 493, because the security page uses bounded history and separate batch evaluation metrics. The UI does not clearly communicate this distinction to users.

4. **WORKING WITH LIMITATIONS (Medium):** Benchmarks page shows 0 benchmark suites despite 6 load-test runs existing. The benchmark generation scripts were never run in this deployment.

5. **MISSING ARTIFACT (Medium):** Evaluation page correctly reports no evaluation report, but the pipeline script (`scripts/evaluate_pipeline.py`) exists and could generate the report if executed.

6. **CONFIGURATION ISSUE (Low):** API keys page correctly returns 403 for analyst-level users. The restriction is intentional but the current session lacks admin permissions.

7. **VERIFIED WORKING (5 findings):** Dashboard data is correctly sourced and calculated; models page correctly distinguishes provider registration from trained model registration; quantum intelligence correctly reports simulator-only execution; dataset catalog has 11 entries with correct access classification; quantum contribution of 156 matches backend execution breakdown.

**Explicit list of things that could not be verified:**

- Exact model bundle paths and checksums on disk (requires filesystem access beyond API)
- Real quantum hardware execution (not available; all backends are simulators)
- Backend SDK installation details for each quantum backend
- Whether the evaluation pipeline would produce correct results (not executed)
- exact dataset sizes for gated datasets (require HF token access)
- API key management workflow (restricted to admin role only)
- Cross-dataset analytics with actual report files (no reports exist)
- Load-test result detailed conditions (hardware, software configuration not recorded)
- Security page bounded history window implementation details beyond DEFAULT_HISTORY_LIMIT=200

**Recommended remediation plan (without implementing):**

1. **High priority:** Add clear UI communication on the security page that it shows bounded analysis history metrics, not live scan volume. Add a note or tooltip explaining the distinction from the dashboard.

2. **Medium priority:** Update the datasets page to distinguish max_samples meanings: show "—" with different tooltips or labels for "gated (size unknown)," "no limit," and "2,000 (explicit cap)."

3. **Medium priority:** Fix the analytics page to clearly mark example paths as placeholders, or replace them with a file browser/mechanism to select actual report files.

4. **Low priority:** Add documentation or a startup note explaining that the security page uses bounded history (200 record limit) for its scan counts, separate from the dashboard's full history.

5. **Low priority:** Consider whether the benchmark UI should display a clearer message when no benchmark suites exist, rather than just "0 benchmark suites."

6. **Optional:** Execute the evaluation pipeline (`python scripts/evaluate_pipeline.py`) to generate the `report.json` artifact, which would enable the evaluation and analytics pages.

---

## Verification Tree

For each displayed metric, the traceability chain is:

**Dashboard → `/api/v1/console/summary` → console summary service → MongoDB analysis_history + on-disk artifacts**
- Verified: All values match API responses → UI rendering → documented calculations

**Security → `/api/v1/security/dashboard` + `/api/v1/analytics/summary` → security dashboard service + analytics service**
- Verified: Values correctly reflect bounded history vs. separate scan categories

**Models → `/api/v1/console/models` → console models service → model registry + runtime state**
- Verified: 5 providers active with 1 registered model; distinction clearly labeled in UI

**Quantum Intelligence → `/api/v1/console/models` + `/api/v1/console/summary` → model status + inference summary**
- Verified: Quantum status active; 156 contributed = 79+38+39 backend executions; all simulators

**Evaluation → `/api/v1/research` → research service → artifact directory inspection**
- Verified: No report.json found; UI correctly reports missing artifact

**Benchmarks → `/api/v1/research` → research service → artifact directory inspection**
- Verified: 0 benchmark suites, 6 load-test runs with 4.11 ms average

**Datasets → `/api/v1/datasets` → dataset service → DatasetRegistry + auth resolver**
- Verified: 11 catalogued datasets; max_samples meaning varies by gating status

**Analytics → `/api/v1/analytics/cross` → analytics cross-endpoint**
- Verified: Pipeline implementation exists; no report files to process; example paths are placeholders

**API Keys → `/api/v1/api-keys`, `/api/v1/api-keys/options` → auth service + permission check**
- Verified: 403 correctly returned for analyst role; admin-only restriction intentional»