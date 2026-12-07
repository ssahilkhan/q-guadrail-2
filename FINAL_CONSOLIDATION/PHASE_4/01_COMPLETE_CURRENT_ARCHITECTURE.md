# 01 — Complete Current Architecture (Reconstructed, As Implemented)

Status: Phase 4 evidence report. Read-only reconstruction. No source was modified.
Subject: `D:\Projects\Quantum\Q_Gaudrail_main_candidate`
Git: HEAD `e1c4c8c5a788d9f6e9302e26751104a816852753`, branch `release/v2.0.0-publication`, 2026-12-06 23:26:14 +0530.
Working tree: 92 changes = 19 modified, 5 deleted, 68 untracked.

Convention used throughout Phase 4:
- **VERIFIED** = read directly from source / git in this phase.
- **UNCOMMITTED** = present in the working tree but not in HEAD.
- **RECOMMENDATION** = proposal, not present in code.

> Reconciliation note: Phase 3 report 11 named `b5c3f53` as HEAD. That is WRONG. `b5c3f535...` (2026-07-19, "feat: complete Module 7 - Risk & Decision Intelligence Engine") is an **ancestor / merge-base**, not HEAD. The true HEAD is `e1c4c8c5...`. Reachable commits from HEAD = **149** (141 since tag `v1.1.0`), not the 190 reported in Phase 3.

---

## 1.1 What the system is (VERIFIED)

Q-Guardian is a **single-process FastAPI monolith** with an embedded vanilla-JS single-page console, a MongoDB persistence layer, a classical detection/decision pipeline, an optional quantum research sub-stack (mostly simulator-only), and a **present-but-unwired** security-response / SDK / risk-policy layer.

It is NOT currently a microservice system, and the response/risk/policy/SDK packages are NOT routed into the live HTTP application (see §1.7).

```mermaid
flowchart TB
  subgraph Clients
    WEB[Web console /ui SPA]
    API[External API clients]
    SDKCL[Python SDK client]
  end
  subgraph App["FastAPI app (create_app)"]
    MW[Middleware chain]
    ROUTES[52 routes: 13 routers + health + auth]
    SVC[API services layer]
    PIPE[Detection pipeline plugin]
    DEC[Decision engine]
    QS[Quantum research sub-stack]
    RSP[Response/SDK/Risk/Policy packages]
  end
  DB[(MongoDB 127.0.0.1:27017)]
  FS[(artifacts / datasets / reports on disk)]
  IBM[[IBM Quantum runtime - hardware path, unvalidated]]
  WEB --> MW --> ROUTES --> SVC --> PIPE --> DEC
  API --> MW
  SDKCL -. HTTP .-> ROUTES
  SVC --> DB
  SVC --> FS
  PIPE --> QS
  QS -. optional .-> IBM
  RSP -. imported but not routed .-> SVC
  style RSP stroke-dasharray: 5 5
  style IBM stroke-dasharray: 5 5
```

---

## 1.2 Entry points and startup (VERIFIED)

| Concern | File | Fact |
|---|---|---|
| ASGI app | `asgi.py` | `app = create_app()` |
| App factory | `src/q_guardian/api/app.py` (10,129 B) | builds middleware, routers, lifespan, exception handlers, `/ui`, `/metrics` |
| Alt entry | `src/q_guardian/main.py` | `app = create_app()` |
| Dev runner | `run.py` | uvicorn, **port 8080** |
| Vercel | `api/index.py` | exports `main:app` |
| Container | `docker/Dockerfile` + compose | **port 8000** |
| CLI | console script `q-guardian` (`pyproject.toml`) | `q-guardian` v2.0.0, Python >= 3.12 |

**Startup order (lifespan, `app.py:52-138`)**: configure logging → initialise `SecretManager` → connect Mongo (`database/client.py`) → ensure indexes for analysis history, users, token blocklist, API keys → expose services on `app.state`.

**Middleware order** (outermost → innermost): TrustedHost → CORS → RateLimit → SecurityHeaders → ExceptionLogging → CorrelationID → ResponseTiming.

**Startup guard**: `validate_route_permissions()` (`security/http_auth.py`) runs at import/startup and **fails the app** if any route lacks a declared required-permission entry. (VERIFIED)

**Port fact**: dev = 8080 (`run.py`), container = 8000 (Docker). This mismatch is carried forward (G-17).

---

## 1.3 HTTP surface — 52 routes (VERIFIED)

13 endpoint modules under `src/q_guardian/api/v1/endpoints/`, wired by `api/v1/router.py` (3,076 B), plus health and the auth adapter.

| Module | Routes | Notes |
|---|---|---|
| analysis | 3 | detect/analyze, history (list/get) |
| analytics | 2 | summary/metrics |
| api_keys | 6 | create/list/get/revoke/rotate/verify |
| auth | 4 | login, refresh, register, logout |
| console | 7 | console UI data endpoints |
| datasets | 6 | upload/list/get/preview/stats/delete |
| health | 3 | `/`, `/health`, readiness |
| ibm_quantum | 8 | **UNCOMMITTED**, hardware runtime (see 05) |
| reports | 3 | generate/list/download |
| scans | 3 | start/status/cancel |
| security | 1 | security dashboard summary |
| system | 2 | system info/config |
| training | 4 | train/status/models/artifact |

Public (no JWT): root, `/metrics` (token-gated), health set, login, refresh, register. `logout` requires auth. All others require a permission (21-permission catalog).

Mounted statics: `/ui` (SPA, `html=True`), `/metrics` (Prometheus, token-gated).

---

## 1.4 Application/service layer (VERIFIED)

`src/q_guardian/api/services/`:

| Service | Role |
|---|---|
| `analysis.py` | facade: runs detection plugin, persists history; imports risk/policy layer |
| `scan_service.py` | background scan orchestration |
| `training_service.py` | model training orchestration |
| `dataset_service.py` | dataset upload/preview/stats |
| `reporting_service.py` | file-based report generation |
| `security_dashboard_service.py` | aggregates security posture for dashboard |
| `analytics_service.py` | aggregate metrics |
| `job_runner.py` | background job execution |
| `model_inventory.py` | artifact/model listing |
| `research.py` | research endpoints support |
| `artifacts.py` | artifact path handling |

Top-level package contains 38 subdirectories; see `02` for the full component map.

---

## 1.5 Detection → decision flow (VERIFIED)

```mermaid
sequenceDiagram
  participant C as Client
  participant R as analysis route
  participant S as analysis_service
  participant P as ThreatDetectionPlugin
  participant M as ML hybrid_evaluator
  participant D as DecisionEngine
  participant DB as MongoDB
  C->>R: POST /analysis
  R->>S: analyze(payload)
  S->>P: run(normalize→validate→features→rules→ml)
  P->>M: infer (campaign_model_v2 + optional QSVM)
  M-->>P: scores/labels + detection_status
  P->>D: decide(findings, status)
  D-->>P: ALLOW|WARN|REVIEW|BLOCK
  P-->>S: canonical report (inference_contract)
  S->>DB: persist analysis_history
  S-->>R: report
  R-->>C: JSON
```

Key facts:
- Decision engine is **rule-based only** (`security/decision.py`): CRITICAL→BLOCK; 2+ HIGH→BLOCK; 1 HIGH→REVIEW; MEDIUM→WARN; else ALLOW. `risk_score` does **not** drive the decision.
- Detection status degrades safely: model unavailable → REVIEW, degraded → WARN (`security/detection_status.py`).
- **No guardrail ENFORCEMENT layer is live**: the decision is returned as a verdict/label; it does not block traffic or mutate the scanned target. Enforcement exists inside the unwired `response/` package (see §1.7 and report 03).

---

## 1.6 Quantum sub-stack (VERIFIED summary; detail in 04)

- 6 fusion strategies implemented, `INTERFACE_ONLY_STRATEGIES = ()`; live scan uses `weighted_voting`.
- QSVM is a real kernel SVM (`sklearn SVC(kernel="precomputed")`); optional, gated by config; scan quantum path has **20 s timeout, 2 workers, first-N features**.
- VQC is implemented but **simulator-only and not wired into live scans**.
- Backends: local simulator, Qiskit Aer (simulated), PennyLane (optional SDK), IBM runtime (hardware path).
- IBM runtime path caps: `_MAX_SHOTS=65536`, `_MAX_AER_QUBITS=24`, `_MAX_GATES=100_000`; gate set h/x/y/z/rx/ry/rz/cx/cz/swap/cswap/amplitude_init with a `measurements` list (NOT a `measure` gate). `provenance()` always returns `execution_kind="hardware"`. **No real QPU job evidence exists anywhere.**

---

## 1.7 The unwired layer (critical architectural fact) (VERIFIED)

`src/q_guardian/api/app.py` contains **no references** to `response`, `sdk`, `risk`, or `policy`. The only importers of `q_guardian.{risk,response,sdk,policy}` are:

1. `src/q_guardian/__init__.py` (re-exports only),
2. `src/q_guardian/adapters/langgraph.py`,
3. `src/q_guardian/api/services/analysis.py` (risk/policy integration).

Implication: the full response engine (orchestration, playbooks, quarantine, rollback, approval, recovery, notifications, transports with SSRF guard, evidence), the programmatic SDK (`client.py`, `guardian.py`), and most of the policy engine are **standalone capabilities that are neither routed nor invoked by the running app**. This is the single most important input to the integration design (report 06) and the Phase 5 sequence (report 10).

---

## 1.8 Persistence and artifacts (VERIFIED)

- MongoDB `127.0.0.1:27017` (observed listener 9.0.8, **auth disabled**). `.env` points at `27117` which is **not listening**.
- Repositories: `analysis_history`, `api_keys`, `user_repository`; plus `security/token_blocklist`.
- Artifacts: `campaign_model_v2` (5 files incl. MODEL_CARD + PROVENANCE), `quantum_model_v2` (3 files), `quantum_model_v2_phase3` (7 files, layout mirrors the qv2 bundle), `research/` (418 files).
- IBM experiment history is **in-memory only** (no Mongo persistence).

---

## 1.9 Frontend (VERIFIED; detail in 03/06)

Vanilla-JS SPA, 36 static files, 28 views, hash router. `U.toast` exists (`ui.js:1123`); `U.flashMessage` is **undefined** yet used **9 times** in the UNCOMMITTED `ibm_quantum_dashboard.js`; that dashboard also sends `{"type":"measure"}` (**3 sites**) which the backend converter rejects as 400 (converter expects a `measurements` list).

---

## 1.10 Deployment/packaging state (VERIFIED)

- `pyproject.toml`: `q-guardian` v2.0.0, `requires-python >= 3.12`.
- Undeclared but imported: `qiskit_ibm_runtime`, `sentence_transformers`, `scipy` (appear only as coverage/ignore patterns, not dependencies).
- CHANGELOG newest entry = 1.1.0 (drift vs 2.0.0).
- 328 test files (unit 187, integration 55, observability 25, security 16, frontend 14, response 13, e2e 5, manual 4, deployment 1, db_guard 2, fixtures 2, root 4).
- CI Mongo port 27018 vs runtime 27017.

---

## 1.11 Summary of what is live vs not

| Capability | Live in app | Where |
|---|---|---|
| HTTP API (52 routes) | Yes | `api/` |
| Detection + decision | Yes | `ml/` + `security/` |
| Mongo persistence (3 domains) | Yes | `database/` |
| Quantum QSVM in ML (optional) | Conditional | `ml/` + `quantum/` |
| Qiskit/PennyLane backends | Yes (simulated) | `quantum/backends/` |
| IBM hardware endpoints | Yes (UNCOMMITTED, untested on QPU) | `api/v1/endpoints/ibm_quantum.py` |
| Response engine | **No** | `response/` |
| Programmatic SDK | **No** (client-side only) | `sdk/` |
| Risk/policy engine | Partial (via analysis) | `risk/`, `policy/` |
| LangGraph adapter | Partial | `adapters/langgraph.py` |

This is the verified "current architecture." The target architecture is NOT implemented and is described as recommendation in reports 05–08 and 12.
