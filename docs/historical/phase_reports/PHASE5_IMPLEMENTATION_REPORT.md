# Phase 5 Implementation Report

> Branch: `feature/phase5-frontend-ops`
> Scope: remote SDK client, security dashboard surface, API-key contract
> Status: implemented and verified locally; no push performed.

---

## 1. Delivered

### 1.1 Remote SDK client (`src/q_guardian/sdk/client.py`)

`QGuardianAPIClient` is a new async HTTP client, separate from the in-process
`Guardian` facade (which remains local-only). It implements the requirements in
`docs/architecture/SDK_AUTHORIZATION_ARCHITECTURE.md` section 11:

- API-key auth (`X-API-Key`, configurable header) or JWT bearer auth, mutually
  exclusive, with `set_api_key`, `set_bearer_token`, `clear_credentials`;
- `login`, `refresh`, `logout`, and automatic one-shot refresh on 401 for bearer
  clients holding a refresh token. Only safe `GET`/`HEAD` requests are replayed
  after a successful refresh; a mutation refreshes the token but then raises the
  original authentication error without replaying;
- `scan_prompt`, `get_analysis`, `list_analyses`, `list_scans`, `get_scan`,
  `start_scan`, `health`, `system_status`, `system_version`,
  `security_dashboard`, `analytics_summary`, API-key CRUD;
- typed errors: `APIAuthenticationError`, `APIAuthorizationError`,
  `APINotFoundError`, `APIValidationError`, `APIRateLimitError`,
  `APIServerError`, `APINetworkError`, all deriving from
  `QGuardianAPIError`;
- GET/HEAD retry transient `429/502/503/504` and transport failures with
  exponential backoff, honouring `Retry-After` (seconds or HTTP-date) and
  bounding server-requested delays (`max_retry_delay`, default 30s);
- mutations are never auto-retried or replayed, including after a 401 refresh;
  `Idempotency-Key` is forwarded but does not authorize replay because the
  server does not implement duplicate-request suppression;
- HTTPS required except loopback or explicit `allow_insecure_http=True`;
  redirects are rejected rather than silently followed;
- credentials are excluded from `repr()` and from error messages/attributes.

Both `q_guardian.sdk` and the top-level `q_guardian` package export the client
and its error hierarchy.

### 1.2 API-key contract and lifecycle fixes

- `APIKeyResponse` now carries an optional `api_key` field populated **only** by
  create and rotate responses. This matches the documented "shown exactly once"
  behavior; list/get responses omit it.
- The duplicate route prefix was removed from the endpoint module. The effective
  path is now the single documented `/api/v1/api-keys` (previously the router
  produced `/api/v1/api-keys/api-keys`). Tests and the authorization route matrix
  were updated accordingly.
- The duplicate narrow `APIKeyRecord` was removed; the canonical record in
  `security/api_keys.py` is used everywhere. Scopes are persisted at creation,
  returned by list/get/rotate, and preserved by rotation; `last_used_at` is
  updated best-effort on authentication and `revoked_at` on revocation.
- `get_api_key_service()` selects the MongoDB-backed repository in production
  and calls `ensure_indexes()` at application startup. Non-production remains
  on the in-memory test repository. A configured production store that is
  unavailable fails closed with `DatabaseError` rather than silently falling
  back to memory.
- All five `/api/v1/api-keys` management routes enforce `apikey:manage` even
  when `AUTHZ_MODE=report`; other routes retain the audit-only report mode.

### 1.3 Security dashboard surface (from the earlier Phase 5 pass)

- `SecurityDashboardService` aggregates posture, threats, risk distribution,
  trends, system health, detection statistics and recent events from real
  backend sources.
- `GET /api/v1/security/dashboard` is guarded by `console:read`.
- Console views `security.js` and `threats.js` are wired into the shell, nav and
  API client.
- Fixed the Phase 5 view defects: zero-finding severity division produced a
  `NaN` CSS width; the security error state referenced a retry button that was
  never rendered; the threats search re-rendered the whole page and lost focus.
- Threat search now updates only the list, preserves query text and focus across
  sort/filter changes, and both initial and refresh failures render a working
  Retry action. Security dashboard failures likewise expose a working Retry.

---

## 2. Tests

New/updated suites:

- `tests/unit/test_sdk_client.py` - 65 tests: URL validation, credential modes,
  repr secrecy, retry policy, redirect rejection, typed error mapping, payload
  unwrapping, quoting, refresh flow, login, mutation-refresh safety and
  Retry-After/backoff handling.
- `tests/integration/test_phase5_sdk_client.py` - 9 tests against the real app
  via `ASGITransport`: public health, missing credentials fail closed, API-key
  scan/read, RBAC 403 under enforced authorization, full API-key lifecycle,
  security dashboard permission, login + automatic refresh, no double-prefixed
  paths, unreachable-server failure.
- `tests/integration/test_phase5_ui_wiring.py` - 14 source-contract tests for
  shell loading, navigation, API endpoint wiring, payload fields, guarded
  division, focus/search preservation and error Retry.
- `tests/integration/test_api_key_repository.py` - Mongo round trip for scopes,
  last-used and revocation timestamps.
- `tests/unit/test_auth.py` and `tests/unit/test_authorization_enforcement.py` -
  repository selection, fail-closed store behaviour, scopes/timestamps, and
  always-enforced API-key management in report mode.
- `tests/integration/test_phase5_security_dashboard.py` and
  `tests/integration/test_api_keys.py` - updated for the corrected route,
  raw-key contract, scopes and report-mode enforcement.

Verification commands (with MongoDB at `localhost:27017`):

```powershell
$env:PYTHONPATH="D:\Projects\Quantum\Q_Gaudrail_phase5\src"
python -m pytest tests/unit/test_sdk_client.py `
  tests/integration/test_phase5_sdk_client.py `
  tests/integration/test_phase5_security_dashboard.py `
  tests/integration/test_phase5_ui_wiring.py `
  tests/integration/test_api_keys.py `
  tests/integration/test_api_key_repository.py `
  tests/unit/test_auth.py `
  tests/unit/test_authorization_enforcement.py -q
# 190 passed
```

```powershell
python -m pytest -q
# 3975 passed, 12424 warnings (3:31)
```

```powershell
python -m ruff check src/q_guardian/sdk/client.py src/q_guardian/sdk/__init__.py `
  src/q_guardian/__init__.py src/q_guardian/api/v1/endpoints/api_keys.py `
  src/q_guardian/api/v1/router.py src/q_guardian/api/v1/endpoints/security.py `
  src/q_guardian/api/services/security_dashboard_service.py `
  tests/unit/test_sdk_client.py tests/integration/test_phase5_sdk_client.py `
  tests/integration/test_phase5_ui_wiring.py `
  tests/integration/test_phase5_security_dashboard.py `
  tests/integration/test_api_keys.py tests/unit/test_authorization_enforcement.py
# All checks passed
```

`mypy` reports no errors in the Phase 5 files. The repository still has
pre-existing mypy errors outside this scope (`evaluation/pipeline.py`,
`database/client.py`, `security/auth.py`, `api/services/*`).

**Environment note:** the full suite needs the ignored model bundle at
`artifacts/training_xgboost_fix/` (present in the sibling `Q_Gaudrail`
worktree). It was copied into this worktree's ignored `artifacts/` directory for
verification; it is not part of the change set.

---

## 3. Cross-phase dependencies

1. **Test database.** Integration tests require MongoDB on `localhost:27017`;
   the Windows service could not be started without elevation, so a user-level
   `mongod` was used during verification.
2. **Model artifacts.** Full-suite ML tests depend on the ignored trained model
   bundle described above.
3. **Mutation idempotency.** The server does not yet deduplicate
   `Idempotency-Key`. The SDK therefore refuses to replay mutations after a 401
   refresh; automatic mutation retry can only be reconsidered once a durable
   server-side deduplication contract exists.

---

## 4. Not done / follow-ups

- No commit or push was performed; the change set is staged only on disk for
  review.
- The console remains a dependency-free SPA; the new UI tests are source-contract
  tests rather than a browser-driven E2E suite.
- `AUTHZ_MODE=report` still leaves non-API-key routes in audit-only mode; API-key
  management is always enforced. Production roll-out of enforce mode for the
  remaining routes is a separate decision.
- Automatic replay of mutations after refresh remains deliberately disabled
  until the server provides idempotent request deduplication.
