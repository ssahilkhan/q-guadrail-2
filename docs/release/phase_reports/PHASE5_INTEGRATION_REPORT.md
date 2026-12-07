# PHASE 5: Integration Report

## Scope

Documents how Q-Guardian integrates with a host application (FastAPI) and confirms that the framework's own API application still composes correctly. Distinguishes the framework core from the application layer and records a live integration smoke test.

## Framework vs. Application Boundary

- Framework core (host-agnostic): `core`, `detectors`, `fusion`, `pipelines`, `models`, `config`, `exceptions`, `risk`, `security`, `plugins`, `quantum` (optional), `responses`.
- Application layer (Q-Guardian's own service, not required by embedders): `q_guardian.api.*` (app factory, v1 router, endpoints), `middleware`, `database`, `secret_management`, `sdk`, `ui`, `events`, `hooks`, `training`.

External integrators use the framework core inside **their own** FastAPI app; they do not need `q_guardian.api`.

## Live Integration Test (main environment)

A minimal host app was built using `StandardPipeline` and FastAPI `TestClient`:

```python
from fastapi import FastAPI
from fastapi.testclient import TestClient
from q_guardian import StandardPipeline

pipeline = StandardPipeline(mode="rules-only")
app = FastAPI()

@app.get("/health")
def health(): return {"status": "ok"}

@app.post("/scan")
async def scan(payload: dict):
    result = await pipeline.run(payload.get("prompt", ""))
    if hasattr(result, "model_dump"): result = result.model_dump()
    return {"decision": result.get("decision"),
            "risk_score": result.get("risk_score"),
            "findings": len(result.get("findings", []))}
```

Result:

```
health: {'status': 'ok'}
scan: 200 {'decision': None, 'risk_score': 1.0, 'findings': 1}
INTEGRATION OK
```

This confirms the framework can be embedded in a host FastAPI service with a single import and an `await pipeline.run(...)` call.

## Framework Application (existing service) — composition

The repository's own service composes the framework via `q_guardian.api.app` (application factory) which:
- registers exception handlers (`register_exception_handlers` — now imported lazily at the exceptions package level, imported directly by `api/app.py`),
- exposes `/api/v1/scan` through `q_guardian.api.v1.endpoints.analysis` with auth dependency (`Depends(get_current_principal)`),
- keeps `/health` public.

The application imports `register_exception_handlers` from `q_guardian.exceptions.handlers` directly, so the Phase 5 lazy-import change to `q_guardian.exceptions.__init__` does **not** affect it (verified by `tests/unit/test_authorization_enforcement.py` passing).

## Regression signal for integration

`tests/unit/test_authorization_enforcement.py` (which registers exception handlers on a FastAPI app) and the auth/security suites pass after the changes (117 focused tests; 3369 across the full unit suite — see regression report).

## Known Limitations

- The framework API is async-first; synchronous hosts must bridge via an event loop.
- `decision` may be `None` from a bare pipeline run — hosts must run the decision stage or interpret `risk_score`/`findings`. (Observed in the smoke test.)
- MongoDB-backed features in the service are not part of the framework core and are not exercised by embedder integrations.

## Remaining Issues

- Orchestration-framework adapters (`q_guardian.adapters.*` for LangGraph/etc.) were not exercised end-to-end in this pass (require those frameworks) — **NOT VERIFIED**.

## Verdict

**INTEGRATION: PASS** — the framework core embeds cleanly in a host FastAPI application (verified live: 200 + correct risk score), and the existing service's exception-handler wiring remains intact after the lazy-import change.
