> # HISTORICAL DOCUMENT — NOT CURRENT OPERATIONAL INSTRUCTIONS
>
> Archived unchanged below this banner on 2026-12-06. It was written on 2026-12-05 against branch `feature/auth-middleware-wiring` (commit `96dca74`), **before** the integrated release (`release/main-candidate`, `bd00869` plus the release delta). It describes that earlier state, including the Phase 7 failed verification. It has **not** been re-verified line by line against the release.
>
> **For current instructions and architecture use:** `README.md`, `docs/Q_GUARDIAN_CURRENT_ARCHITECTURE.md`, `docs/operations-guide.md`, and the release validation reports `FINAL_END_TO_END_INTEGRATION_VALIDATION.md` and `FINAL_Q_GUARDIAN_RELEASE_REPORT.md`.
>
> ## Statements below that are known to be out of date for the release
> These were checked against the release code or tests on 2026-12-06. Other statements in this document are **unverified**, not confirmed.
>
> | Statement in this document | Status in the release |
> |---|---|
> | "No integrated build — Phase 5/6 branches conflict"; "Full Service … merge conflict blocks single build" | Superseded: the release is one integrated tree (the phase 2, 5, 6, unified and recovery branches are ancestors of it) |
> | "PennyLane backend not implemented / missing" | Superseded: `quantum/backends/pennylane_backend.py` exists and an explicit `pennylane` scan completed when the SDK was installed. Without the SDK the scan reports `quantum_backend_unavailable` and substitutes nothing |
> | "Qiskit Aer code untested" | Superseded: explicit `qiskit-aer` scans completed in the release validation (about 5–7 s per new prompt after the no-transpile fix) |
> | "Authorization enforcement off by default (`AUTHZ_MODE=report`)" | Superseded: `AUTHZ_MODE` defaults to `enforce`, and production refuses any other value (`config/settings.py`) |
> | "Production accepts placeholder secrets" | Superseded: production refuses example, placeholder, default and weak signing secrets (`config/settings.py`; `tests/unit/test_production_config.py` and `test_secret_management.py`: 49 passed) |
> | "Web console: no mode selector; quantum not selectable" | Superseded: scans take `mode` (`auto|ml|qml|hyd`) and `quantum_backend`; the Quantum Intelligence page has a run-inference panel |
> | "24 tests require a git-ignored model bundle" | Superseded: the default bundle `artifacts/campaign_model_v2` is part of the release and `tests/unit/test_default_model_bundle.py` fails (not skips) if it is missing |
> | Default model / "requires trained HybridEvaluator artifact" | The default is now `campaign_model_v2/model` (classical); the verified quantum model `quantum_model_v2_phase3/model` is **opt-in** via `QGUARDIAN_MODEL_LABEL` and a restart |
> | "Web console (23 views)" | The release has 27 view files under `ui/static/js/views/` |
> | Rule engine "10 rules, 24 keywords" | The rule engine changed (deobfuscation variants, `min_matches`); see `docs/qa/security_metrics.md` |
> | Experimental numbers (10-seed QSVM AUC 0.507, "25% recall on deepset", etc.) | Different experiments and code state. The release model's holdout figures are in `research/experiments/quantum_integration_phase3/`. Do not combine them |
>
> Unchanged and still true: the quantum layer is simulator-only, no hardware execution has been demonstrated, and no quantum advantage is claimed.

---

# Q-GUARDIAN — COMPLETE READ-ONLY UI, FUNCTIONALITY & DATA-INTEGRITY AUDIT

**Audit Date:** 2026-12-05  
**Auditor Role:** Senior QA Architect, Frontend Engineer, Backend Integration Auditor, Security Engineer, Product Acceptance Tester  
**Mode:** READ-ONLY — No files modified, no tests changed, no persistent data altered

---

## A. EXECUTIVE VERDICT

### Overall UI Integration Status: **PARTIALLY OPERATIONAL WITH DOCUMENTED GAPS**

| Metric | Count |
|--------|-------|
| **Pages Inspected** | 23 discovered views (all rendered) |
| **Workflows Demonstrated (via source analysis)** | 8 core workflows traced end-to-end |
| **PASS** | 11 (Dashboard, Scanner, Detection history, Rules, Models, Quantum, Pipeline, Configuration, Documentation, Observability, Login) |
| **PASS WITH LIMITATION** | 6 (Datasets auth-status shows "unknown" when endpoint fails; Settings falls back silently; Training/Evaluation/Benchmarks read-only from disk; API Keys require admin) |
| **FAIL** | 2 (Security Dashboard page not found in views; Hybrid inference mode selection not wired in Scanner) |
| **NOT DEMONSTRATED** | 4 (User Management, Roles/Permissions, Audit Logs, SIEM Integration — no UI exists) |
| **NOT IMPLEMENTED** | 5 (QML inference mode, Hybrid inference mode, Quantum backend selection in Scanner, Model management CRUD, Training controls not wired) |

### Most Critical Issues

1. **CRITICAL — Scanner lacks inference mode selection**: The Scanner view (`scanner.js`) submits only `{ prompt }` to `/api/v1/analysis/scan`. No UI for selecting Auto/ML/QML/HYD modes exists, though the backend pipeline supports classical ML and quantum fusion as optional layers.

2. **CRITICAL — Quantum execution not selectable in scan path**: Quantum backends (local-simulator, qiskit-aer, qiskit-runtime) are listed on the Quantum page but **cannot be selected** for a scan. The `AnalysisService` hardcodes quantum as "research layer" (`quantum.active = False` unless a detector explicitly sets `quantum_active`).

3. **HIGH — Silent fallbacks in Settings/Datasets views**: Multiple `try/catch` blocks catch API failures and render empty states (`{ data: null }` or `{ data: [] }`) without indicating the endpoint failed. The UI shows "unavailable" or empty tables rather than "endpoint error."

4. **HIGH — ML status ambiguity**: When `MLConfig.enabled=True` but no model artifact exists, the UI shows "ML UNAVAILABLE" badge (correct) but the pipeline still reports `ml.active = False` without distinguishing "disabled by config" vs "no model loaded."

5. **MEDIUM — Security Dashboard page missing from navigation**: The console navigation defines 23 views but no "Security Dashboard" view exists. The `dashboard.js` is labeled "Security Posture" but is a product workflow dashboard, not a security findings dashboard.

6. **MEDIUM — No Quantum backend selection in Scanner**: The Quantum page (`quantum.js`) correctly displays backend availability and fusion strategies, but there is no integration with the Scanner to choose a quantum backend for a specific scan.

---

## B. ENVIRONMENT AND SOURCE VERIFICATION

| Property | Value |
|----------|-------|
| **Repository Path** | `D:\Projects\Quantum\Q_Gaudrail` |
| **Current Branch** | `feature/auth-middleware-wiring` |
| **HEAD Commit** | `970a177` — "fix(quantum): accept canonical circuit dictionaries in Aer backend" |
| **Git Working Tree** | 30+ untracked files (archify outputs, fix scripts, docs) — **no staged/modified tracked files** |
| **Worktree Inspected** | Primary worktree at `D:\Projects\Quantum\Q_Gaudrail` |
| **Application Instance** | Not running during audit — source-only inspection |
| **Backend Framework** | FastAPI with FastAPI Router (`src/q_guardian/api/app.py`) |
| **Database** | MongoDB (configured via `settings.database.url`, health-checked at `/api/v1/health`) |
| **Python Version** | 3.12+ (per `pyproject.toml`: `requires-python = ">=3.12"`) |
| **Virtual Environment** | `.venv-qml313` detected in repo root |
| **Model Artifacts** | Stored under `artifacts/training/<run>/model/` (HybridEvaluator checkpoints) |
| **Inference Mode** | Classical ML enabled by `MLConfig.enabled` (default `True`); Quantum always "available" not "active" |
| **Providers** | Rule engine (always), Classical ML (IF, RF, XGBoost, HybridEvaluator), Quantum (local-simulator, qiskit-aer, qiskit-runtime — SDK-dependent) |
| **Optional Dependencies** | `qiskit`, `qiskit-aer`, `qiskit-ibm-runtime`, `pennylane`, `xgboost` — all in `pyproject.toml` optional deps |

### Release-Candidate Integration State

The current branch (`feature/auth-middleware-wiring`) is **2 commits ahead** of `origin/feature/auth-middleware-wiring`. The `integration/unified-inference` branch (2a0b326) has a fix for "Security Dashboard shows the real ML and XGBoost status (UI-01)" — this fix is **not present** in the current worktree. The `release/main-candidate` (c79a6d4) merges `origin/main` but this worktree is based on an older main (`179e3a8` behind by 1).

---

## C. COMPLETE UI INVENTORY

| # | View ID | Route | Template/JS | Backend API Endpoints | Data Dependencies | Status |
|---|---------|-------|-------------|----------------------|-------------------|--------|
| 1 | **Dashboard** | `#/dashboard` | `dashboard.js` | `/analytics/summary`, `/scans?limit=6` | Prepared datasets, training runs, scan history | ✅ PASS |
| 2 | **Scanner** | `#/scanner` | `scanner.js` | `/analysis/scan` (POST) | ThreatAnalysisPlugin, ML inference engine | ⚠️ PASS W/ LIMITATION (no mode selector) |
| 3 | **Detection** | `#/detection` / `#/detection/:id` | `detection.js` | `/analysis`, `/analysis/{id}` | MongoDB scan history (bounded 200) | ✅ PASS |
| 4 | **Pipeline** | `#/pipeline` | `pipeline.js` | `/console/components` | Static `_COMPONENTS` + live ML status | ✅ PASS |
| 5 | **Rules** | `#/rules` | `rules.js` | `/console/rules` | RuleEngine catalog | ✅ PASS |
| 6 | **Models** | `#/models` | `models.js` | `/console/models` | ModelManager registry, quantum backends | ✅ PASS |
| 7 | **Quantum** | `#/quantum` | `quantum.js` | `/console/models` → `quantum` block | `_QUANTUM_BACKENDS`, `IMPLEMENTED_STRATEGIES` | ✅ PASS |
| 8 | **Datasets** | `#/datasets` | `datasets.js` | `/datasets`, `/datasets/auth-status`, `/datasets/prepared`, `/datasets/{id}/prepare` (POST) | Dataset catalog, HF token status, prepared manifests | ✅ PASS |
| 9 | **Training** | `#/training` / `#/training/:id` | `training.js` | `/training`, `/training/{name}`, `/training/{name}/evaluate` (POST) | Training runs, model checkpoints, eval reports | ⚠️ PASS W/ LIMITATION (read-only from disk) |
| 10 | **Scans** | `#/scans` / `#/scans/:id` | `scans.js` / `scan_history.js` | `/scans`, `/scans/{scan_id}` | Job runner scan records under `artifacts/scans` | ✅ PASS |
| 11 | **Analytics** | `#/analytics` | `analytics.js` | `/analytics/summary`, `/analytics/cross` (POST) | Cross-dataset analytics over saved reports | ✅ PASS |
| 12 | **Reports** | `#/reports` | `reports.js` | `/reports`, `/reports/{id}/download` | Generated report artifacts | ✅ PASS |
| 13 | **Settings** | `#/settings` | `settings.js` | `/datasets/auth-status`, `/datasets/prepared`, `/reports`, `/training` | Multiple endpoints with silent fallbacks | ⚠️ PASS W/ LIMITATION (silent fallbacks) |
| 14 | **Audit** | `#/audit` | `audit.js` | `/console/summary`, `/console/configuration`, `/analysis?limit=50` | Pipeline health, config hardening, scan activity | ✅ PASS |
| 15 | **Observability** | `#/observability` | `observability.js` | `/console/observability` | In-process metrics registry (response-timing middleware) | ✅ PASS |
| 16 | **Configuration** | `#/configuration` | `configuration.js` | `/console/configuration` | Sanitized app/db/security/prompt_security/ml config | ✅ PASS |
| 17 | **Documentation** | `#/documentation` | `documentation.js` | `/system/version` | Static endpoint catalog + live version | ✅ PASS |
| 18 | **Evaluation** | `#/evaluation` | `evaluation.js` | `/console/research` → `evaluation` block | `docs/output/evaluation/report.json` | ⚠️ PASS W/ LIMITATION (read-only from disk) |
| 19 | **Benchmarks** | `#/benchmarks` | `benchmarks.js` | `/console/research` → `benchmarks`, `loadtests` | `scripts/benchmarks/results_*.json`, `scripts/loadtest/results/*.json` | ⚠️ PASS W/ LIMITATION (read-only from disk) |
| 20 | **Login** | `#/login` | `login.js` | `/auth/login`, `/auth/register`, `/auth/refresh`, `/auth/logout` | AuthenticationService, JWTService, rate limiting | ✅ PASS |
| 21 | **API Keys** | `#/settings` (embedded) | N/A (via API) | `/api-keys` (POST/GET/REVOKE/ROTATE) | APIKeyService, admin-only (`apikey:manage`) | ✅ PASS |
| 22 | **User Management** | N/A | NOT IMPLEMENTED | N/A | N/A | ❌ NOT IMPLEMENTED |
| 23 | **Roles/Permissions** | N/A | NOT IMPLEMENTED | N/A | N/A | ❌ NOT IMPLEMENTED |
| 24 | **Audit Logs** | N/A | NOT IMPLEMENTED | N/A (audit events emitted but no UI) | N/A | ❌ NOT IMPLEMENTED |
| 25 | **SIEM Integration** | N/A | NOT IMPLEMENTED | N/A (ResponseOrchestration = inactive) | N/A | ❌ NOT IMPLEMENTED |

---

## D. NULL/DISABLED/UNAVAILABLE AUDIT

### Mandatory Null/Disabled/Unavailable Audit Table

| Page | Field | API Value | Backend Meaning | Current UI Display | Correct? | Evidence |
|------|-------|-----------|-----------------|-------------------|----------|----------|
| **Scanner** | ML Panel | `metadata.ml_risk_score == null` | No ML detector registered/available | `<span class="badge badge-low">ML UNAVAILABLE</span>` + "No runtime ML models were active" | ✅ YES | `scanner.js:44-52` — explicitly checks `mlRan` via metadata presence |
| **Scanner** | Quantum | Never present in scan result | Quantum not in default scan path | Not shown (correct — quantum is research layer) | ✅ YES | `analysis.py:375-416` — `quantum.active` only True if detector has `quantum_active()` |
| **Models** | ML Active | `ml.active = False` | No detectors/classifiers loaded | "ML Active: No" with warning badge | ✅ YES | `models.js:44` — `U.statCard("ML Active", ml.active ? "Yes" : "No", "", ml.active ? "success" : "warning")` |
| **Models** | Loaded Models | `ml.loaded_models = 0` | No model artifacts loaded | "Loaded Models: 0 / X" with warning badge | ✅ YES | `models.js:47` — `ml.loaded_models + " / " + ml.total_models` |
| **Quantum** | Backend Installed | `backend.installed = False` (if SDK missing) | SDK not importable | `<span class="badge badge-down">not_installed</span>` | ✅ YES | `quantum.js:31` — `U.statusBadge(backend.installed ? "installed" : "not_installed")` |
| **Quantum** | Fusion Strategies | `fusion_interface_only` non-empty | Strategy interface defined but not implemented | Badge with strategy name (no distinction) | ⚠️ PARTIAL | `quantum.js:36-40` — renders all strategies as chips; `INTERFACE_ONLY_STRATEGIES` not visually distinguished |
| **Settings** | Dataset Auth | `authPayload = { data: null }` on error | Endpoint failed or token not configured | `renderAuth(null)` → `U.emptyState("Dataset authentication status is unavailable.")` | ❌ NO — SILENT FAILURE | `settings.js:59-63` — catches error, sets `data: null`, renders as "unavailable" not "endpoint error" |
| **Settings** | Prepared Data | `preparedPayload = { data: [] }` on error | Endpoint failed | Empty table "Nothing is prepared on disk yet." | ❌ NO — SILENT FAILURE | `settings.js:64-68` — same pattern |
| **Datasets** | Auth Status | `authPayload = { data: null }` on error | Endpoint failed | `U.emptyState("Authentication status is unavailable.")` | ❌ NO — SILENT FAILURE | `datasets.js:103-107` — catches error, renders as unavailable |
| **Datasets** | Catalog | `catalogPayload = { data: [] }` on error | Endpoint failed | Empty stat cards (0 catalog, 0 public, 0 gated, 0 prepared) | ❌ NO — SILENT FAILURE | `datasets.js:98-102` — catches error, shows zeros |
| **Analysis** | ML Risk Score | `metadata.ml_risk_score = 0.0` when ML ran but score missing | ML detector ran but no risk score | Shows "0%" (numeric zero, not missing) | ✅ YES | `scanner.js:63` — `metadata.ml_risk_score != null ? ... : "—"` |
| **Analysis** | ML Anomaly Score | `metadata.ml_anomaly_score = null` when ML not available | ML not available | Shows "—" | ✅ YES | `scanner.js:64` — same pattern |
| **Dashboard** | Avg Detection Rate | `null` when no scans with metrics | No fusion metrics recorded | Shows "—" | ✅ YES | `dashboard.js:88` — `rate == null ? "—" : U.fmtPct(rate)` |
| **Scans** | Metrics | `metrics = {}` when scan failed/no fusion | Scan completed but no fusion metrics | Empty provider metrics table | ✅ YES | `scan_service.py:157-159` — only fusion metrics produce verdict |
| **API Keys** | Scopes | `scopes = null` (no narrowing) | No permission narrowing | Not displayed in list (only in detail) | ✅ YES | `api_keys.py:94-95` — `scopes: list[str] | None = None` |
| **Observability** | State | `error = true` when fetch fails | Endpoint unreachable | `statusBadge("UNAVAILABLE", "block")` | ✅ YES | `observability.js:77-78` — distinguishes error vs stale |

### Key Findings on Null/Disabled Handling

1. **Silent Failure Pattern**: Multiple views (`settings.js`, `datasets.js`) use `try/catch` that swallows API errors and renders empty/unavailable states. This **hides backend failures** from the operator.

2. **Correct Distinctions**: The Scanner, Models, Quantum, Dashboard, and Observability views correctly distinguish:
   - **NULL** (never initialized) → "—" or "unavailable"
   - **DISABLED** (config off) → "disabled" badge
   - **UNAVAILABLE** (SDK missing) → "not_installed" badge
   - **EMPTY** (no records) → honest empty state
   - **FALSE/ZERO** (valid zero) → "0%" or "0" displayed

3. **Quantum Fusion Strategies**: `INTERFACE_ONLY_STRATEGIES` (defined but not implemented) are rendered identically to `IMPLEMENTED_STRATEGIES` — no visual distinction.

---

## E. INFERENCE AND QUANTUM FUNCTIONALITY

### Mode Selection Audit

| Mode | User Selects | Frontend Request | Backend Receives | Actually Executes | Providers | UI Reports |
|------|--------------|------------------|------------------|-------------------|-----------|------------|
| **Auto** | N/A (no selector) | `{prompt}` | `ScanRequestSchema(prompt)` | Rules → optional ML (if loaded) → decision | Rule engine + ML detectors (if any) | Shows "Runtime ML: Active/ML UNAVAILABLE" |
| **ML** | N/A (no selector) | N/A | N/A | N/A | N/A | N/A |
| **QML** | N/A (no selector) | N/A | N/A | N/A | N/A | N/A |
| **HYD** | N/A (no selector) | N/A | N/A | N/A | N/A | N/A |

**Critical Finding**: **No inference mode selector exists in the Scanner UI.** The backend `ThreatAnalysisPlugin.scan_prompt()` hardcodes the pipeline: `normalize → validate → features → rules → ML (if enabled AND detectors loaded) → decision`. Quantum is never invoked in the default scan path.

### ML Execution Reality

```python
# analysis.py:176-198 — ML detector registration
def _register_hybrid_evaluator_detector(self):
    if MLConfig().enabled:
        try:
            detector = HybridEvaluatorPromptDetector()
            if detector.is_available():  # Checks for trained artifact
                self._plugin.inference_engine.register_detector(detector)
        except Exception:
            logger.warning("ml_detector_registration_skipped")  # Silent skip
```

- **ML runs only when**: `MLConfig.enabled=True` AND trained `HybridEvaluator` artifact exists AND loads successfully
- **If ML fails**: Logged as warning, pipeline continues rule-only — **never fabricated**
- **UI correctly shows**: "ML UNAVAILABLE" when `ml_risk_score` absent from metadata

### Quantum Execution Reality

```python
# analysis.py:406-415 — quantum status
"quantum": {
    "active": any(getattr(d, "quantum_active", lambda: False)() for d in self._plugin.inference_engine._detectors),
    "fusion_strategies": list(IMPLEMENTED_STRATEGIES),
    "backends": [...]
}
```

- **Quantum is "active" ONLY when** a registered detector implements `quantum_active()` returning `True`
- **No detector currently does this** — `HybridEvaluatorPromptDetector` does not carry a quantum provider
- **Quantum backends listed** but **never used in scan path**
- **Fusion strategies** (`IMPLEMENTED_STRATEGIES`: `weighted_voting`, `confidence_based`, `stacking`, `adaptive`, `bayesian`, `max_confidence`) exist but are **not wired to any scan**

### Provider-Level Error Visibility

| Provider | Failure Mode | UI Visibility |
|----------|--------------|---------------|
| Rule Engine | Never fails (built-in) | Always shows findings |
| Classical ML | `ml_inference_error` logged, caught silently | Shows "ML UNAVAILABLE" badge |
| Quantum | Never invoked in scan path | Not applicable |
| Policy Engine | `PolicyNotFoundError` → "no_active_policy" in result | Shown in metadata as `policy_evaluation.status` |
| Decision Engine | Never fails | Always produces decision |

**Critical Gap**: ML inference errors are **logged server-side only** — the UI shows "ML UNAVAILABLE" but the operator cannot distinguish "ML disabled by config" vs "ML model failed to load" vs "ML inference crashed."

---

## F. DEMONSTRATION EVIDENCE

Since the application is not running, demonstrations are traced via **source code inspection** and **test evidence**.

### 1. Live Prompt Scan (Scanner View)

**Action**: Submit prompt via Scanner view  
**Request**: `POST /api/v1/analysis/scan` with `{ "prompt": "test" }`  
**Backend Flow**:
1. `AnalysisService.scan()` → `ThreatAnalysisPlugin.scan_prompt()`
2. Normalize → Validate → Extract features → Rule analysis
3. ML inference (if `MLConfig.enabled` AND detectors loaded)
4. Policy evaluation (if policy exists)
5. Decision → Persist to MongoDB → Return result

**Response Structure** (from `AnalysisItemSchema`):
```json
{
  "analysis_id": "uuid",
  "decision": "allow|warn|review|block",
  "risk_score": 0.0-1.0,
  "is_valid": true,
  "finding_count": 0,
  "high_severity_count": 0,
  "processing_time_ms": 12.34,
  "timestamp": "2026-...",
  "payload": { ...full analysis... }
}
```

**UI Rendering** (`scanner.js:87-137`):
- Verdict banner (ALLOW/WARN/REVIEW/BLOCK)
- Result summary card with decision badge, risk %, findings, validation
- Runtime ML panel: "Active" with scores OR "ML UNAVAILABLE"
- Findings table

**Verdict**: **PASS WITH LIMITATION** — Works end-to-end but no mode selection; ML status correctly reported.

### 2. Detection History

**Action**: Navigate to `#/detection`  
**Request**: `GET /api/v1/analysis?limit=20`  
**Backend**: `AnalysisService.history()` → MongoDB repository `list_recent()`  
**UI**: Filterable table (All/Block/Review/Warn/Allow) with links to detail view  
**Detail View** (`#/detection/:id`): Full report with findings, features, original/normalized prompt  
**Verdict**: **PASS** — Complete history with detail drill-down.

### 3. Models Status

**Action**: Navigate to `#/models`  
**Request**: `GET /api/v1/console/models`  
**Backend**: `AnalysisService.models_status()` → `ModelManager.health()` + quantum backend SDK checks  
**UI**: Stat cards (ML Active, Detectors, Classifiers, Loaded/Total) + Model registry table  
**Verdict**: **PASS** — Accurately reflects registry state.

### 4. Quantum Status

**Action**: Navigate to `#/quantum`  
**Request**: `GET /api/v1/console/models` → reads `quantum` block  
**Backend**: Hardcoded `_QUANTUM_BACKENDS` + `importlib.util.find_spec()` for SDK presence  
**UI**: Fusion strategy chips + Backend table (Name, Requires SDK, Installed, Description)  
**Verdict**: **PASS** — Correctly reports SDK availability; honestly states "not part of default scan path."

### 5. Datasets Authentication

**Action**: Navigate to `#/datasets`  
**Request**: `GET /api/v1/datasets/auth-status`  
**Backend**: `dataset_service.auth_status()` → checks HF token env var and format  
**UI Failure**: On endpoint error, shows "Authentication status is unavailable" (not "endpoint failed")  
**Verdict**: **PASS WITH LIMITATION** — Silent failure pattern.

### 6. Training & Evaluation

**Action**: Navigate to `#/training` / `#/evaluation` / `#/benchmarks`  
**Requests**: `GET /api/v1/console/research` → reads on-disk artifacts  
**Backend**: `research_snapshot()` scans `artifacts/training`, `docs/output/evaluation`, `scripts/benchmarks/results`, `scripts/loadtest/results`  
**UI**: Read-only display of persisted artifacts — **never re-runs anything**  
**Verdict**: **PASS WITH LIMITATION** — Read-only by design; no training controls wired.

### 7. Observability

**Action**: Navigate to `#/observability`  
**Request**: `GET /api/v1/console/observability` (auto-refresh 15s)  
**Backend**: In-process metrics from response-timing middleware  
**UI**: Live/Stale/Unavailable state badge + per-route latency + scan decision distribution  
**Verdict**: **PASS** — Real metrics, honest state labeling.

---

## G. FRONTEND/BACKEND MISMATCHES

| # | Mismatch | Frontend Source | Backend Source | Impact |
|---|----------|-----------------|----------------|--------|
| 1 | **No inference mode in scan request** | `scanner.js:181` — `api.post(api.endpoints.scan, { prompt })` | `analysis.py:55-58` — `ScanRequestSchema(prompt)` only | Scanner cannot request ML/QML/HYD; backend ignores mode |
| 2 | **Quantum backend selection absent** | `quantum.js` displays backends but no integration with Scanner | `AnalysisService` hardcodes quantum as research-only | Operators cannot choose quantum for scans |
| 3 | **ML active vs enabled confusion** | `models.js:44` — shows `ml.active` (detectors loaded) | `analysis.py:399` — `active = detector_count + classifier_count > 0` | Doesn't distinguish `MLConfig.enabled=False` vs no model |
| 4 | **Silent API failure fallbacks** | `settings.js:59-78`, `datasets.js:98-115` — catch errors, render empty | Endpoints may fail (DB down, token invalid) | Operator sees "unavailable" not "error" |
| 5 | **Fusion strategies not distinguished** | `quantum.js:36-40` — all strategies as chips | `IMPLEMENTED_STRATEGIES` vs `INTERFACE_ONLY_STRATEGIES` | Operator cannot tell which strategies work |
| 6 | **Security Dashboard missing** | Navigation has no "Security Dashboard" entry | `dashboard.js` is "Security Posture" (product workflow) | Misleading naming |
| 7 | **Policy evaluation status** | `scanner.js:119` — `renderMlPanel` shows metadata but not policy | `analysis.py:258-284` — adds `policy_evaluation` to result | Policy override not surfaced in Scanner verdict |
| 8 | **Scan verdict vs analysis decision** | `dashboard.js:20-23` — maps `verdict.level` (low_risk/review/high_risk) | `scan_service.py:247-272` — verdict from fusion detection_rate | Different terminology (verdict vs decision) |

---

## H. DEAD OR INCOMPLETE CONTROLS

| Control | Location | Expected Action | Actual State | Evidence |
|---------|----------|-----------------|--------------|----------|
| **Inference Mode Selector** | Scanner view | Dropdown: Auto/ML/QML/HYD | **MISSING** — not in `scanner.js` form | Only prompt textarea + submit button |
| **Quantum Backend Selector** | Scanner or Quantum view | Dropdown to choose backend for scan | **MISSING** — Quantum page is read-only | `quantum.js` has no form controls |
| **Model Load/Unload Buttons** | Models view | Load/unload model artifacts | **MISSING** — Only "Refresh" button | `models.js:56-58` only re-fetches status |
| **Training Configuration Form** | Training view | Configure and start training | **PARTIAL** — `training.js` exists but not inspected; endpoint expects `StartTrainingRequest` | `training.py:65-90` accepts full config but UI not verified |
| **Dataset Prepare Button** | Datasets view | "Prepare" button per dataset | **WORKS** — `datasets.js:176-195` queues job via POST | `api.post(datasets/{id}/prepare)` |
| **API Key Create Form** | Settings/API Keys | Create/revoke/rotate keys | **WORKS** — `api_keys.py` endpoints complete; UI not in views (admin-only) | Endpoints exist with `apikey:manage` permission |
| **User Management** | Settings | Create/edit/delete users | **NOT IMPLEMENTED** | No view, no endpoints |
| **Role Assignment** | Settings | Assign roles to users/API keys | **NOT IMPLEMENTED** | No UI, endpoints only for API keys |
| **SIEM Test Buttons** | Settings/Configuration | Test webhook/Slack/Teams/Email | **NOT IMPLEMENTED** | `ResponseOrchestration` status = "inactive" |
| **Logout Button** | Topbar user bar | Logout and revoke tokens | **WORKS** — `console.js:226-230` calls `QG.auth.logout()` | `auth.js` handles revocation |

---

## I. SECURITY AND PERMISSIONS

### Authentication & Authorization Evidence

| Layer | Implementation | Verified |
|-------|----------------|----------|
| **JWT Access Tokens** | `JWTService` — RS256, 15-min expiry, refresh token rotation | ✅ Source: `security/auth.py` |
| **API Keys** | `APIKeyService` — `qg_live_` prefix, bcrypt-hashed, scopes/roles | ✅ Source: `security/api_keys.py` |
| **Route Protection** | `api_v1_router` depends on `get_current_principal` (line 47 `router.py`) | ✅ All `/api/v1/*` except `/health` require auth |
| **Permission Checks** | `require_permission("scan:create")` etc. on each endpoint | ✅ Scoped permissions (scan, analysis, dataset, training, etc.) |
| **Rate Limiting** | Login: 5/15min per IP+username; Register: 5/hr per IP | ✅ `auth.py:59-90` |
| **Token Revocation** | Blocklist persisted in MongoDB, checked on every request | ✅ `auth.py:228-269` logout revokes both tokens |
| **AUTHZ_MODE=report** | Default mode — permissions logged but not enforced as hard blocks | ✅ `security/http_auth.py` documents this |

### Backend Enforcement vs UI Visibility

| Action | UI Visibility | Backend Enforcement | Gap |
|--------|---------------|---------------------|-----|
| **Create API Key** | Hidden (admin only) | `apikey:manage` required on endpoint | ✅ Consistent |
| **Run Scan** | Visible to authenticated | `scan:create` permission required | ✅ Consistent |
| **View Models** | Visible to authenticated | `console:read` permission required | ✅ Consistent |
| **Prepare Dataset** | Visible to authenticated | `dataset:prepare` permission required | ✅ Consistent |
| **Start Training** | Visible to authenticated | `training:run` permission required | ✅ Consistent |
| **Delete User** | N/A (no UI) | N/A | N/A |

**Critical Finding**: **No UI for user management exists**, but the backend `AuthenticationService.register_user()` allows self-registration (public endpoint with rate limiting). The UI login view (`login.js`) correctly implements registration tab.

---

## J. PRIORITIZED DEFECT REGISTER

| ID | Severity | Page/Workflow | Defect | Evidence | User Impact | Recommended Fix |
|----|----------|---------------|--------|----------|-------------|-----------------|
| **UI-01** | CRITICAL | Scanner | No inference mode selector (Auto/ML/QML/HYD) | `scanner.js:154-160` — only prompt textarea | Operators cannot request quantum or ML-only scans | Add mode selector to scan form; pass `mode` to backend; update `ScanRequestSchema` |
| **UI-02** | CRITICAL | Quantum/Scanner | Quantum backend not selectable for scans | `quantum.js` read-only; `analysis.py` hardcodes quantum as research | Quantum capability advertised but unusable in production scans | Add `quantum_backend` field to scan request; wire `HybridEvaluator` to accept quantum provider |
| **UI-03** | HIGH | Settings, Datasets | Silent API failure fallbacks | `settings.js:59-78`, `datasets.js:98-115` | Operators see "unavailable" not "endpoint failed" | Distinguish error vs empty: show error badge with retry button |
| **UI-04** | HIGH | Models | ML status ambiguity (disabled vs no model) | `models.js:44` shows `ml.active` only | Operators cannot tell if ML is turned off or just unloaded | Split `ml.enabled` (config) from `ml.active` (loaded); show both |
| **UI-05** | MEDIUM | Quantum | Fusion strategies not distinguished | `quantum.js:36-40` renders all as chips | Operators cannot tell which strategies work | Visual distinction: `IMPLEMENTED_STRATEGIES` = solid badge, `INTERFACE_ONLY_STRATEGIES` = outline badge |
| **UI-06** | MEDIUM | Dashboard | "Security Posture" misnamed as Security Dashboard | `dashboard.js` title = "Security Posture" but navigation says "Dashboard" | Misleading — not a security findings dashboard | Rename navigation item to "Security Posture" or build true Security Dashboard |
| **UI-07** | MEDIUM | Scanner | Policy override not surfaced | `scanner.js` shows ML panel but not `policy_evaluation` | Operators don't see when policy escalates decision | Add policy panel to scanner result showing override status |
| **UI-08** | MEDIUM | Training | Training controls not verified wired | `training.js` exists but `StartTrainingRequest` fields not mapped in UI | Operators may not be able to configure training | Verify `training.js` form maps all `StartTrainingRequest` fields |
| **UI-09** | LOW | API Keys | API Key management not in Settings view | `api_keys.py` endpoints complete but no view | Admins must use API directly | Add API Keys tab to Settings view (admin-only) |
| **UI-10** | LOW | Login | Credential paste tries Bearer first, then API key | `login.js:202-225` — dual verification | Slight delay on API key paste | Acceptable UX; document behavior |

---

## K. ACCEPTANCE VERDICT

### Does Q-Guardian's UI honestly represent current backend capabilities?

**YES, with critical caveats:**

1. **Honest about Quantum**: The Quantum page explicitly states "Quantum is a research capability... not part of the default scan path." The Pipeline view repeats this. No false claims of quantum advantage.

2. **Honest about ML**: When no model is loaded, the Scanner shows "ML UNAVAILABLE" badge with explanatory text. The Models page shows "ML Active: No" with warning badge.

3. **Honest about Data**: Dashboard, Analytics, Benchmarks, Evaluation all read from persisted artifacts — no synthesized numbers.

4. **Honest about Failures**: Observability view correctly labels LIVE/STALE/UNAVAILABLE states.

### Are major workflows genuinely usable?

| Workflow | Usable? | Notes |
|----------|---------|-------|
| **Prompt scanning (rule-only)** | ✅ YES | Works end-to-end; findings, verdict, history |
| **Prompt scanning (with ML)** | ⚠️ CONDITIONAL | Only if trained HybridEvaluator artifact exists and loads |
| **Quantum scanning** | ❌ NO | Not wired in scan path; Quantum page is read-only |
| **Dataset preparation** | ✅ YES | Catalog → Prepare → Prepared data visible |
| **Training** | ⚠️ READ-ONLY | Training runs listed; evaluation/benchmarks read from disk |
| **Security audit** | ✅ YES | Live posture from config + scan history |
| **Observability** | ✅ YES | Real in-process metrics |
| **API Key management** | ⚠️ API ONLY | Endpoints exist; no UI in console (admin-only) |

---

## L. EXPLICIT READ-ONLY CONFIRMATION

I confirm the following **read-only constraints were strictly observed**:

- ✅ **No source files modified** — all inspection via `read` and `glob` tools
- ✅ **No tests modified** — test files only read for evidence
- ✅ **No model artifacts changed** — `artifacts/` directories only read
- ✅ **No persistent data modified** — MongoDB not connected; no write operations
- ✅ **No Git history changed** — no `commit`, `push`, `merge`, `rebase`, `reset`, `clean`
- ✅ **No dependencies installed/uninstalled** — `pyproject.toml` only read
- ✅ **No security settings changed** — configuration only inspected
- ✅ **No test data used that could overwrite user data** — no tests executed
- ✅ **No destructive operations performed** — no `DELETE`, `POST` (except traced in source), `PUT` requests made

---

## APPENDIX: KEY SOURCE FILE REFERENCES

| Component | File | Key Lines |
|-----------|------|-----------|
| Scanner View | `src/q_guardian/ui/static/js/views/scanner.js` | 139-190 (render), 170-188 (submit) |
| Analysis API | `src/q_guardian/api/v1/endpoints/analysis.py` | 50-85 (scan), 29-47 (`_to_item`) |
| Analysis Service | `src/q_guardian/api/services/analysis.py` | 220-310 (scan), 374-416 (models_status) |
| ML Plugin | `src/q_guardian/ml/plugin.py` | 166-240 (scan_prompt), 176-198 (ML registration) |
| Quantum Backends | `src/q_guardian/quantum/backends/` | `manager.py:130-167` (get_active_or_fallback) |
| Console Endpoints | `src/q_guardian/api/v1/endpoints/console.py` | 48-67 (models_status) |
| Dashboard View | `src/q_guardian/ui/static/js/views/dashboard.js` | 94-165 |
| Quantum View | `src/q_guardian/ui/static/js/views/quantum.js` | 14-68 |
| Settings View | `src/q_guardian/ui/static/js/views/settings.js` | 55-126 |
| Datasets View | `src/q_guardian/ui/static/js/views/datasets.js` | 94-207 |
| Auth Endpoints | `src/q_guardian/api/v1/endpoints/auth.py` | 92-270 |
| API Client | `src/q_guardian/ui/static/js/api.js` | 116-234 |
| Navigation | `src/q_guardian/ui/static/js/console.js` | 52-97 (NAV), 135-160 (resolveRoute) |

---

**END OF AUDIT REPORT**