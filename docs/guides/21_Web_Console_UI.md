# Web Console UI — Architecture & Implementation Plan

> Q-Guardian Console: a dependency-free web control plane that exposes the
> framework's *existing* detection pipeline, models, rules, and configuration
> through a single-page interface served by the existing FastAPI application.

---

## 1. Repository Understanding

The Q-Guardian core is a **hybrid quantum-classical security framework** for
runtime security of autonomous AI agents. The console UI reuses these existing
capabilities without duplicating any logic:

| Existing capability | Reused by the UI |
|---|---|
| `ThreatAnalysisPlugin` (`q_guardian/ml/plugin.py`) | The unified scan pipeline: Normalize → Validate → Features → Rules → optional ML → Decision. Constructible standalone; degrades to rule-only when no ML models are registered (backward-compatible by design). |
| `PromptNormalizer` / `PromptValidator` / `PromptFeatureExtractor` / `RuleEngine` / `SecurityDecisionEngine` (`q_guardian/security/`) | All pipeline stages run inside the plugin; the UI only reads the resulting `PromptAnalysis` payload. |
| `PromptAnalysis`, `PromptFinding`, `PromptFeatures` (`q_guardian/security/models.py`) | Result rendering: decision, risk score, findings, features, normalized text, timing. |
| `RuleEngine.list_rules()` | Read-only rules catalog page. |
| `ModelManager` / `InferenceEngine` (`q_guardian/ml/`) | Read-only ML model/health status. |
| Quantum backends `local-simulator`, `qiskit-aer`, `qiskit-runtime` (`q_guardian/quantum/backends/`) | Read-only provider availability status. |
| `get_settings()` + `PromptSecurityConfig` / `MLConfig` | Read-only, sanitized configuration page. |
| FastAPI app factory (`q_guardian/api/app.py`), `ResponseSchema`/`PaginatedResponseSchema` (`q_guardian/schemas/base.py`) | API envelope and app mounting for the UI. |

## 2. Architecture Decision

**Technology: vanilla HTML/CSS/JS single-page app served by FastAPI.**

Why:

- The project is Python/FastAPI with no existing frontend. Introducing Node,
  a build toolchain, or a framework like React would violate the project's
  "no large unnecessary technology stack" constraint and complicate the
  Docker/pip deployment story.
- The console is a **presentation/control layer**. Its only job is to call the
  v1 JSON API and render results — no framework is required for that.
- The static assets live inside the Python package
  (`src/q_guardian/ui/static/`) and are mounted by FastAPI at `/ui`, so the
  same `uvicorn src.q_guardian.main:app` invocation that runs the API also
  serves the UI. Docker and local dev both work unchanged.

### Integration layer (smallest clean layer)

The existing API exposed only health/version/status. To make the console a
control layer we add a thin, read-mostly API facade — no detection logic is
reimplemented:

1. **`AnalysisService`** (`q_guardian/api/services/analysis.py`) — a singleton
   facade over `ThreatAnalysisPlugin` (the existing orchestrator) plus a
   bounded in-memory scan history. This is the only new service code.
2. **`ResearchArtifactReader`** (`q_guardian/api/services/research.py`) — a
   bounded, read-only reader for on-disk research artifacts (JSONL datasets,
   trained model storage metadata, evaluation reports, benchmark suites and
   load-test results). Every read is size-capped and binary model files are
   listed by metadata only.
3. **New v1 endpoints** (registered in `api/v1/router.py`):
   - `POST /api/v1/analysis/scan` — run the existing pipeline on a prompt.
   - `GET /api/v1/analysis` / `GET /api/v1/analysis/{id}` — scan history.
   - `GET /api/v1/console/rules` — enabled detection rules.
   - `GET /api/v1/console/models` — ML + quantum provider status.
   - `GET /api/v1/console/components` — pipeline stage inventory.
   - `GET /api/v1/console/configuration` — sanitized configuration.
   - `GET /api/v1/console/summary` — overview aggregates for the landing page.
   - `GET /api/v1/console/research` — read-only research artifact snapshot
     (datasets, model artifacts, evaluation, benchmarks, loadtests).

## 3. Information Architecture

Professional **light enterprise** theme (white surfaces, blue accent,
traffic-light status colors). Single-page application with a hash router and
sidebar navigation grouped into four sections. The UI is a dependency-free
vanilla HTML/CSS/JS SPA:

| Section | Page | Purpose | Backing endpoint(s) |
|---|---|---|---|
| **Overview** | Dashboard | System status, stage/rule/model/quantum counts, decision distribution, recent scans, quick-scan entry, live **service-health cards** (System Health / Database / API Status with a `/health` ↔ `/system/status` cross-check) | `/api/v1/system/status`, `/api/v1/system/version`, `/api/v1/console/summary`, `/api/v1/analysis`, `/api/v1/health` |
| **Overview** | Scanner | Primary workflow: submit prompt → run pipeline → inspect verdict, findings, features, normalized text, timing | `POST /api/v1/analysis/scan` |
| **Analysis** | Detection | Browsable history list, drill into any scan record with full report (verdict banner, risk bar, findings, features, metadata, prompts) | `GET /api/v1/analysis`, `GET /api/v1/analysis/{id}` |
| **Analysis** | Historical Analytics (`#/historical`) | Historical analytics: timeline, volume/risk/latency trends, verdict/severity/category distributions, filters (range, verdict, text) computed client-side from the retained scan records | `GET /api/v1/analysis` |
| **Analysis** | Pipeline | Stage inventory with live availability + truthful execution order (quantum is a research layer, not in the default path) | `GET /api/v1/console/components` |
| **Analysis** | Rules | Read-only catalog of active detection rules | `GET /api/v1/console/rules` |
| **Analysis** | Models | Read-only classical ML registry and health | `GET /api/v1/console/models` |
| **Analysis** | Quantum | Fusion strategy status (implemented / interface only, and which one scans use) + backend availability | `GET /api/v1/console/models` |
| **Research** | Training | On-disk JSONL datasets + trained model storage (metadata only) | `GET /api/v1/console/research` |
| **Research** | Evaluation | Cross-validation report from `docs/output/evaluation/report.json` | `GET /api/v1/console/research` |
| **Research** | Benchmarks | Benchmark suites + load-test results saved by the scripts | `GET /api/v1/console/research` |
| **System** | Audit | Security posture (redacted config flags), decision distribution, pipeline health, recent activity trail | `/api/v1/console/summary`, `/api/v1/console/configuration`, `/api/v1/analysis` |
| **System** | Observability | Live in-process metrics from the response-timing middleware (per-route request counts/latency, error rate, scan decisions, uptime); polled, clearly labeled LIVE / STALE / UNAVAILABLE | `GET /api/v1/console/observability` |
| **System** | Configuration | Read-only, sanitized application + security configuration | `GET /api/v1/console/configuration` |
| **System** | API Keys (`#/api_keys`) | Administrators only: list, create (name, owner, one role, expiry, optional permission scopes), rotate and revoke API keys. The raw key is shown once in a panel and never stored by the browser; revoke/rotate need an explicit confirmation; keys from the `API_KEYS` secret are labelled and not actionable. Everyone else sees a permission-denied state | `/api/v1/api-keys` (list, create), `/api-keys/options`, `/api-keys/{id}/revoke`, `/api-keys/{id}/rotate` |
| **System** | Documentation | About + endpoint reference + research-data semantics | `/api/v1/system/version` |

### Primary user workflow

1. Open Q-Guardian Console → **Overview** shows system status and capability
   summary (component readiness, rule count, model count).
2. Enter a prompt in the quick scan box (or go to **Scanner**) and submit.
3. The console POSTs to the existing pipeline and renders:
   - the decision banner (ALLOW / WARN / REVIEW / BLOCK),
   - risk score, processing time, validation status,
   - each finding: category, severity, description, matched text, confidence,
   - the extracted feature grid and the normalized prompt.
4. **History** retains every scan for inspection; each row links back to the
   full result.
5. **Rules / Models / Configuration** pages make the system legible without
   exposing internals that must stay private.

## 4. Data Mapping

| UI feature | Source | Function | Transformation | New adapter/endpoint? |
|---|---|---|---|---|
| Scan a prompt | Detection pipeline | `ThreatAnalysisPlugin.scan_prompt()` | none (returns `PromptAnalysis.model_dump()`) | `POST /api/v1/analysis/scan` |
| Scan history | In-memory (bounded) | `AnalysisService.history()` | none | `GET /api/v1/analysis` |
| Rule catalog | `RuleEngine` | `rule_engine.list_rules()` | none | `GET /api/v1/console/rules` |
| Model status | `ModelManager` | `model_manager.health()` / `list_models()` | dict mapping | `GET /api/v1/console/models` |
| Quantum status | `q_guardian.quantum.backends` | backend class inventory + optional SDK import checks | availability flags | `GET /api/v1/console/models` |
| Config view | `get_settings()`, `PromptSecurityConfig`, `MLConfig` | `model_dump()` | **redaction** of secrets and `*_path` / `*_dir` values | `GET /api/v1/console/configuration` |
| Overview aggregates | all of the above | service summary() | counts + status | `GET /api/v1/console/summary` |
| Research datasets | `data/*.jsonl` | `_read_datasets()` | bounded row/field inventory (≤ 100 MB each) | `GET /api/v1/console/research` |
| Trained model storage | `models/ml/**` | `_read_model_artifacts()` | name/kind/size/modified metadata only; contents never deserialized | `GET /api/v1/console/research` |
| Evaluation report | `docs/output/evaluation/report.json` | `_read_evaluation()` | parsed report (≤ 4 MB) + `scores.csv`/`report.md` presence flags | `GET /api/v1/console/research` |
| Benchmark suites | `scripts/benchmarks/results_*.json` | `_read_benchmarks()` | summarised per-row timing keys | `GET /api/v1/console/research` |
| Load-test results | `scripts/loadtest/results/*.json` | `_read_loadtests()` | scenario summary keys | `GET /api/v1/console/research` |

No duplicate source of truth is created: the console reads live state from the
existing pipeline objects.

## 5. Security Review (what the UI must NOT expose)

- **Secrets**: the configuration endpoint never returns `security.secret_key`,
  `JWT` secrets, API keys, or the password portion of the MongoDB URL. It is
  explicitly redacted at the source.
- **Sensitive paths**: internal filesystem paths (log dirs, model storage
  paths) are surfaced only as present/absent flags where relevant, not as
  full absolute paths. The configuration redaction drops any `*_path` /
  `*_dir` key recursively, matching that documented promise. The research
  reader lists artifact file *names relative to their known directory*
  (never absolute paths) and never deserializes binary model files.
- **No arbitrary code execution / command execution**: the console exposes no
  shell, no eval, no file operations, no write endpoints except submitting a
  prompt to the existing scan pipeline.
- **Input bounds**: scan requests are length-limited at the API schema layer
  (consistent with `PromptValidator` limits), and the existing validator
  rejects oversized/malformed input before any processing.
- **Raw logs**: not exposed. Only structured analysis results are returned.
- **Read-only surface**: rules, models, configuration, and component pages are
  strictly read-only.
- **Auth**: the console's API is now authenticated. All `/api/v1/console/*`
  calls require a JWT access token (issued by `/api/v1/auth/login`) or an
  `X-API-Key`; the login view is served under `/ui` and `api.js` attaches the
  `Authorization` header automatically. Registration is public but
  rate-limited (5 per IP+username per 15 min) and grants only the standard
  `analyst` role. The static `/ui` assets, `/metrics` and interactive
  `/docs` remain public; the reverse proxy should still restrict them in
  production (see §9 and the deployment guide).

## 6. Serving Strategy

- `create_app()` mounts `StaticFiles(directory=ui/static, html=True)` at
  `/ui` and a redirect from `/ui` is **not** added — the existing `/` JSON
  root and its tests are preserved.
- Static assets are shipped as package data
  (`[tool.setuptools.package-data] q_guardian = ["ui/static/**"]`) so the
  wheel and the Docker image both include the console.
- The UI calls relative API paths (`/api/v1/...`) so it works behind a
  reverse proxy or prefix.

## 6.5 Console Authentication (frontend wiring)

The backend API is intentionally protected: `api_v1_router` declares
`Depends(get_current_principal)` (`src/q_guardian/api/v1/router.py`), which
accepts `Authorization: Bearer <JWT>` or the configured API key header. The
console UI participates in that existing authentication model:

| Role | File | Responsibility |
|---|---|---|
| Session state | `ui/static/js/auth.js` | `QG.auth` — stores access/refresh tokens (or pasted API key) in `sessionStorage`, builds `QG.auth.headers()`, silent refresh, logout. |
| API client | `ui/static/js/api.js` | `QG.api` — attaches `QG.auth.headers()` to every protected request, owns the `login`/`refresh` endpoint paths, centralized 401 handling (one silent retry after a successful refresh, then route to login). |
| Login view | `ui/static/js/views/login.js` | Username/password flow via `POST /api/v1/auth/login` plus an optional "paste credential" probe. |
| Router gate | `ui/static/js/console.js` | Redirects unauthenticated users to `#/login`, preserving the destination as the `next` query param; wires sign-out. |
| Entry HTML | `ui/static/index.html` | Loads `auth.js` before `login.js`/`console.js`; exposes the sign-out control. |

**Flow:** unauthenticated open of `/ui` → gate → login view → credentials →
`POST /api/v1/auth/login` → `{username, roles, tokens: {access, refresh}}` →
tokens stored in `sessionStorage` → dashboard → every `QG.api` call attaches
`Authorization: Bearer <access>` → protected endpoints return data. On 401 the
client attempts one silent refresh (`POST /api/v1/auth/refresh`), retries the
original request once with the rotated token, and falls back to the login view
if refresh fails. Bootstrap routes (`login`, `refresh`) never inherit stored
credentials and never trigger the refresh cycle.

**Local configuration.** The auth service reads users from the `AUTH_USERS`
environment variable (JSON mapping of username →
`{"password_hash": "<bcrypt>", "roles": [...]}`). `config/settings.py` loads
`.env` into the process environment at import (without overriding real
environment variables), so `AUTH_USERS` set in `.env` works locally and in
Docker. `.env` is gitignored; `.env.example` documents the format and how to
generate the bcrypt hash with the project itself. Never commit a `.env`
containing credentials.

## 6.6 Historical Analytics & Observability views

**Historical Analytics** (`ui/static/js/analytics.js` + `js/views/historical_analytics.js`, route `#/historical`; the cross-dataset **Analytics** view stays at `#/analytics`, `js/views/analytics.js`).
A pure, dependency-free module (`window.QG.analytics`, also `module.exports`
for the Node tests) derives every aggregate from the *real* scan records the
backend retains this session (`GET /api/v1/analysis`, bounded to 200 records).
The page renders: verdict / severity / category distributions (horizontal
bars), scan volume (hourly or daily buckets), risk and processing-time trends
(dependency-free SVG line charts), summary stat cards, and a day-grouped scan
timeline. Filters (time range, verdict, free-text search over prompts/findings)
run client-side over exactly what the API returned. The data-source scope
(“bounded in-memory history, 200 records”) is stated on the page so the charts
never imply database-wide history. If the history endpoint is unavailable
(e.g. MongoDB down → `503 DATABASE_ERROR`), the view renders the real error
instead of fabricated data.

Charts are built with plain SVG inside `js/ui.js` (`U.chart.bars`, `U.chart.line`,
`U.chart.horizBars`) — no chart library, no mocks. Event re-binding after each
re-render keeps the search input live, and the analytics view stays within the
existing hash-router/`QG.views` architecture.

**Observability** (`ui/static/js/views/observability.js`, wire-up in `api.js`
+ `console.js`). Consumes `GET /api/v1/console/observability` — the live
in-process registry fed by the response-timing middleware. Shows per-route
method/status/count/average-latency/max-latency, scan-decision bars, uptime,
total requests and error rate, each labeled LIVE / STALE / UNAVAILABLE from
fetch success and timestamp freshness. Polls every 15 s; the router invokes the
view's registered `_viewCleanup` handler before swapping views, so the polling
interval can never leak duplicate timers across navigations. No percentiles are
computed server-side or client-side; the notes on the page say so.

Both views respect the no-fabrication rule: everything rendered is either real
backend data or an explicit "Unavailable / Not configured / Not exposed by
backend" state — never a mock metric.

## 7. Testing Strategy

- New integration tests (`tests/integration/test_console_api.py`) cover:
  scan of a benign prompt, scan of a suspicious prompt, scan of invalid input
  (empty/oversized), history listing and lookup, rules catalog, models
  status, configuration redaction (including internal-path keys), the
  lowercase decision counts in the summary, the research artifact snapshot
  (datasets/load-tests/evaluation structure, model artifacts returned as
  metadata only), component inventory, summary, and static UI file serving.
- Frontend wiring is guarded by dependency-free static contract tests:
  `tests/frontend/test_ui_auth_wiring.py` (authentication wiring) and
  `tests/frontend/test_ui_views_wiring.py` (Analytics/Observability wiring,
  health/status dashboard probes, responsive CSS). The analytics computation
  module is unit-tested on plain Node, no packages:
  `node tests/frontend/analytics.test.js`.
- Existing `tests/integration/test_api.py` must continue to pass unchanged.
- `ruff check` / `ruff format --check` / `mypy` (strict) must pass for all new
  modules; `python -m build` + `twine check` must still pass.

## 8. Documentation

This document serves as both the plan and the implementation record. The
following are updated: this page, `docs/reference/04_Configuration_File_Documentation.md`,
`docs/deployment/11_Deployment_Guide.md`, and the README (UI section + roadmap note).

## 9. Known Limitations / Remaining Improvements

- Scan history is in-memory and bounded (200 entries); it resets on process
  restart. Persisting analyses via the existing MongoDB repositories is a
  natural follow-up. The Historical Analytics view documents this bound on the page.
- Per-endpoint rate limiting is still disabled by default
  (`RATE_LIMIT_ENABLED=false`); only the auth login/register routes are
  throttled. Enable the rate-limit middleware (or proxy-side limits) before
  public deployment. Behind a reverse proxy, set `RATE_LIMIT_TRUSTED_PROXIES`
  and start uvicorn with `--no-proxy-headers`, otherwise clients share the
  proxy's limit or uvicorn applies its own trust list
  (`docs/security/10_Security_Overview.md` §5).
- Console authentication is wired (see §6.5): the UI authenticates against
  the protected API instead of weakening it. The login view is reached from
  the gate; provision the local user via `AUTH_USERS` in `.env` (documented
  in `.env.example`). API-key login is supported through the paste-credential
  probe on the login screen.
- The console reports the framework's built-in model/quantum inventory but
  does not train models or retrain anything.
- **Live scan / WebSocket**: the current backend exposes **no WebSocket
  endpoint** (checked across `src/`), so scan execution remains a synchronous
  `POST /api/v1/analysis/scan` with real request/response timing. A live
  push-based scan dashboard is BACKEND-BLOCKED: it needs a server-side
  WebSocket route emitting pipeline events, which is outside the frontend-only
  scope of this console work. Nothing in the UI simulates scan progress.
- **Observability**: the endpoint
  (`GET /api/v1/console/observability`, `q_guardian.api.metrics.observability`)
  and the view are now wired; the earlier integration audit listed the metrics
  class as “BACKEND-ONLY” — it is now surfaced in the Console navigation.
