# Phase 3 — 02 Application Startup and Backend Architecture

Status: COMPLETE (read-only). No startup scripts were executed; conclusions are from static reading.

## 1. Entry points and how the app is built

| Entry | File | Behavior |
|---|---|---|
| ASGI (generic) | `asgi.py` | inserts `src/` on `sys.path`; `from q_guardian.api.app import create_app`; `app = create_app()` |
| Module ASGI | `src/q_guardian/main.py` | 8 lines; `app = create_app()` |
| Dev runner | `run.py` | `uvicorn.run("src.q_guardian.main:app", host="0.0.0.0", port=8080, reload=True, proxy_headers=False)` |
| Vercel | `api/index.py` | exports `q_guardian.main:app` |
| Docker | `docker/Dockerfile` | `uvicorn q_guardian.main:app --host 0.0.0.0 --port ${PORT:-8000} --no-proxy-headers` |
| Makefile | `Makefile:29` | uvicorn on **8000** |

`create_app()` (`src/q_guardian/api/app.py`) is the single factory. It registers exception handlers, CORS/security-header/rate-limit middleware, mounts UI static files at `/ui` (`StaticFiles(..., html=True)`), a token-protected `/metrics`, and the API routers.

## 2. Routing and auth layering

- `src/q_guardian/api/v1/router.py` composes the v1 surface.
- **Public** (`public_router`): `GET /api/v1/health`, `/health/`, `/health/ready`; plus the auth router's `login`, `refresh`, `register` are treated as public. `logout` is authenticated-only (no permission).
- **Authenticated** (`api_v1_router`): every other router is included with router-level `Depends(get_current_principal)`, and each route additionally declares `require_permission("resource:action")`.
- `validate_route_permissions(app)` runs at startup and **fails startup** if any FastAPI APIRoute/WebSocket route lacks a declared permission (plain Starlette routes such as docs are not inventoried).
- Authorization mode: `AUTHZ_MODE` defaults to and is read as **`enforce`** (`settings.py:170-175`; `security/http_auth.py:227`), rejecting non-`enforce` in production. `apikey:manage` is always enforced. (The `http_auth.py` module docstring still says `report` default — stale, not behavior.)

## 3. Layered backend architecture

```
HTTP request
  -> middleware (CORS, security headers, rate limit, correlation/logging)
  -> router dependency: get_current_principal (JWT or X-API-Key) + require_permission
  -> endpoint (api/v1/endpoints/*)
  -> service (api/services/*: analysis, scan, training, dataset, reports, security dashboard, job runner)
  -> ThreatAnalysisPlugin (ml/plugin.py)
       -> PromptNormalizer / PromptValidator / PromptFeatureExtractor (security/pipeline.py)
       -> RuleEngine (security/pipeline.py)
       -> optional ML/quantum: HybridEvaluatorPromptDetector -> HybridEvaluator (evaluation/pipeline.py)
       -> SecurityDecisionEngine (security/decision.py) + degraded floor
       -> canonical inference report (security/inference_contract.py)
  -> repositories (database/repositories/* -> MongoDB via motor/pymongo)
  -> response schemas (schemas/*)
```

Supporting registries:
- `BackendManager` (`quantum/backends/manager.py`): thread-safe lazy registry; hardware types `QISKIT_RUNTIME`, `IBM_QUANTUM`; auto-registers local simulator; used by the IBM endpoints through `get_backend_manager()`.
- `SecretManager` (`secret_management/`): `env` provider only; grants include `quantum.runtime -> IBM_QUANTUM_TOKEN`; injected into `QiskitRuntimeBackend`.

## 4. Startup ordering (observed from code)

1. Settings loaded / validated (`config/settings.py`), production secret policy checked (`security/secret_policy.py`).
2. Middleware + exception handlers registered.
3. Routers included; `validate_route_permissions` executed.
4. UI static mount + `/metrics` registration.
5. No IBM/quantum provider is constructed at import time; `QiskitRuntimeBackend` is created lazily on first IBM request (`api/v1/endpoints/ibm_quantum.py:_get_ibm_quantum_backend`).
6. ML artifact loading is lazy on first scan (`HybridEvaluatorPromptDetector._ensure_loaded`), integrity-checked.

## 5. Ports and entry-point inconsistencies (material)

- Canonical API port is **8000** (Docker, Makefile, render.yaml, settings, healthchecks).
- `run.py` uses **8080** and `reload=True`; CORS defaults also list `localhost:8080`.
- `.env` sets `PORT=8000`.
- Compose override publishes `8792:8000` and `127.0.0.1:27118:27017`; base compose `8000:8000` and `127.0.0.1:27017:27017`; prod publishes only Caddy `80/443`.
- Phase 2 confirmed live Mongo is `127.0.0.1:27017`; `.env` `MONGODB_URL` points at `27117` (not listening). This is a configuration conflict, not resolved in Phase 3.

## 6. Architecture observations

- The factory + router layering is coherent and enforces declared permissions at startup.
- The workspace contains an **in-progress package-consolidation refactor** (new `backends/__init__.py`, `detectors/__init__.py`, `fusion/__init__.py`, `pipelines/__init__.py`; earlier `_init__.py` deleted; modified managers). The tree is not a clean committed state.
- IBM/hardware paths are isolated behind `qiskit_backend.py` (all Qiskit imports contained there), preserving the "no other package imports Qiskit directly" rule.
- No evidence of a second, conflicting application architecture; Phase 5/6/7 branches are integrated into HEAD.

Evidence: `source_file_inventory.csv`, `api_endpoint_inventory.csv`.
