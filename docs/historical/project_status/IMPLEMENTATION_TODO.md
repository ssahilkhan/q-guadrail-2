# Q-Guardian Implementation TODO

**Format**: `- [ ] Task N: Description`
**Status values**: `NOT_STARTED` / `IN_PROGRESS` / `BLOCKED` / `COMPLETE` / `VERIFIED` (independently reviewed)

---

## Dependency Map

| Task | Dependencies | Phase |
|------|-------------|-------|
| Task 1: Training Pipeline | Independent | 1 |
| Task 2: SDK Authentication | Existing auth infra, Task 3 (secrets) | 2 |
| Task 3: Secret Management | Independent (provider abstraction first) | 2 |
| Task 4: Multi-tenancy | Tasks 2, 3 | 3 |
| Task 5: Production Hardening | Audit existing, integrates with Tasks 3, 6 | 1 |
| Task 6: Horizontal Scaling | Tasks 5, 3 | 2 |
| Task 7: Policy Engine | Task 3, existing DSL adapters | 3 |
| Task 8: Web Console Authoring | Tasks 2, 4, 7 | 3 |
| Task 9: Model Retraining/Drift | Tasks 1, 5, 6 | 4 |
| Task 10: Distributed Tracing | Tasks 5, 6 | 3 |
| Task 11: Quantum Hardware | Independent (Task 3 for creds), external verification | 5 |
| Task 12: Fusion Calibration | Tasks 1, 13, real datasets | 4 |
| Task 13: Live Integration Tests | Tasks 2, 4, 5, 6 | 4 |
| Task 14: Research Paper | Task 12, all tasks for evidence | 5 |

---

## Execution Phases

### Phase 1: Core Completion (Tasks 1, 5)
- [x] **Task 1**: Complete Training Pipeline v1.2.0 (Checkpoint Recovery) - **VERIFIED** (`13ec804`; OpenCode review, as reported by the project owner; limitations listed below)
- [ ] **Task 5**: Production Deployment Hardening (audit + complete missing) - **IN_PROGRESS**

### Phase 2: Enterprise Security (Tasks 3, 2, 6)
- [ ] **Task 3**: Enterprise Secret Management (provider abstraction) - **IN_PROGRESS** (wired and tested, environment provider only; not independently verified)
- [ ] **Task 2**: SDK Authentication and Authorization - **IN_PROGRESS** (API route permissions tested, default `report` does not enforce; SDK has none; not independently verified)
- [ ] **Task 6**: Horizontal Scaling and Worker Coordination - **NOT_STARTED** (design only)

### Phase 3: Enterprise Functionality (Tasks 4, 7, 8, 10)
- [ ] **Task 4**: Multi-Tenancy and Team Isolation
- [ ] **Task 7**: Real Policy Engine Integration (OPA/Rego, Cedar)
- [ ] **Task 8**: Web Console Policy Authoring
- [ ] **Task 10**: Distributed Tracing (OpenTelemetry)

### Phase 4: Intelligence Validation (Tasks 9, 13, 12)
- [ ] **Task 9**: Automated Model Retraining and Drift Detection
- [ ] **Task 13**: Live-Service Integration Testing
- [ ] **Task 12**: Fusion Calibration and Real-World Threat Validation

### Phase 5: Research and Ecosystem (Tasks 11, 14)
- [ ] **Task 11**: Quantum Hardware Backend Integration (external verification)
- [ ] **Task 14**: Research Paper and Reproducibility Package

---

## Quantum Technology Roadmap (core product requirement)

Quantum technology is an explicit part of the final product. It must not delay the
training, security or hardening work. The requirements below are the owner's. The
task/dependency mapping is **inferred** (not stated by the owner) and may be revised.

Standing rules: keep the existing simulator working; do not replace working classical
security with unverified quantum approaches; keep quantum code modular; label hardware
and simulator results distinctly; never fabricate hardware results; claim no quantum
advantage without experimental evidence; quantum experiments stay in Phase 5.

### Q1. Quantum computing integration (inferred: Task 11, depends on Task 3)
- [ ] Unified backend abstraction: extend the existing `QuantumBackend` / `BackendManager` (`quantum/backends/`), do not add a second one
- [ ] IBM Quantum backend: `QiskitRuntimeBackend` code exists, **never verified**; check it against the current `qiskit-ibm-runtime` API (may use removed `backend.run`, unverified); add the dependency to an extra
- [ ] PennyLane backend: **not implemented** (only the `QuantumBackendType.PENNYLANE` enum and an optional extra)
- [ ] Simulators: `LocalSimulatorBackend` and `QiskitAerBackend` exist; keep them
- [ ] Circuit execution and result normalization (`CircuitResult`), with an explicit simulator-vs-hardware marker
- [x] Make fallback explicit: requested hardware is never replaced by a simulator (Q-F1; IMPLEMENTED, TESTED, not independently verified)
- [ ] Timeout/retry and non-blocking execution (`job.result()` currently blocks inside async)
- [ ] Credentials through the Task 3 secrets provider (today: `token` argument or `provider_options`)
- Dependencies: Task 3 (credentials), Task 6 (long-running jobs), Task 10 (spans). External: IBM Quantum account, hardware access; `qiskit` and `pennylane` are not installed in the local venv.

### Q2. Quantum machine learning research (inferred: Phase 4/5, Tasks 12 and 14)
- [ ] QML for security classification and anomaly detection
- [ ] Hybrid quantum-classical models
- [ ] Comparison against classical baselines on the same splits
- [ ] Report accuracy, latency, computational cost and reproducibility (seeds, configs, dataset provenance)
- [ ] No advantage claim without experimental evidence
- Dependencies: Task 1 (reproducible training), Task 12 (datasets, evaluation protocol), Q1 (hardware runs), Task 14 (write-up).

### Q3. Post-quantum security (inferred: new roadmap item, relates to Tasks 3, 2, 5)
- [ ] Survey NIST-standardized PQC (FIPS 203 ML-KEM, FIPS 204 ML-DSA, FIPS 205 SLH-DSA); confirm current status when the work starts
- [ ] Secure-communication and key-management requirements (TLS termination, JWT signing, secret storage)
- [ ] Crypto agility: configurable algorithms and key identifiers (JWT algorithm is already configurable, HS256 default)
- [ ] Compatibility and migration document
- Current state: no PQC code, dependency or documentation found by repository search.
- Dependencies: Task 3 (provider interface must allow key rotation and algorithm metadata), Task 2 (token formats), Task 5 (deployment TLS).

---

## Task Tracking (Detailed)

### TASK 1: Complete Training Pipeline v1.2.0 (Checkpoint Recovery)
- [x] **Status**: VERIFIED (`13ec804`, within the limitations below)
- [x] **Implementation Notes**: 
  - `--resume` / `train(resume=True)` reloads a **completed** checkpoint and re-validates without fitting. A checkpoint is only written after fitting, so an interrupted fit cannot be continued
  - Config compatibility compares effective values (including `HybridEvaluator` defaults) and runs **before** the checkpoint is unpickled
  - Resumed runs report the checkpoint's recorded training sample count (0 = not recorded) and append to the training log
  - Removed duplicated copies of `_cap_train`, `_validation_metrics`, `_write_log`
- [x] **Files Modified**: 
  - `src/q_guardian/training/train.py`
  - `src/q_guardian/cli.py`
  - `tests/unit/test_training_train.py`
  - `tests/unit/test_training_cli.py`
- [x] **Tests Added**: mismatch rejection (including params the config does not set), older checkpoints, reject-before-unpickle, sample-count reporting, resume with a real `HybridEvaluator`, CLI resume output
- [x] **Tests Passed**: committed `13ec804`. unit, observability, response, security: 3321/3321. The CLI regression test failed without the fix and passed with it. Integration results in `IMPLEMENTATION_STATUS.md` section 4
- [ ] **Outstanding Issues**: 
  - `--resume` only reloads a completed checkpoint
  - No mid-fit recovery
  - The checkpoint check does not compare training-data identity
  - ruff and mypy not run (not installed)

### TASK 2: SDK Authentication and Authorization
- [ ] **Status**: IN_PROGRESS
- [ ] **Implementation Notes**: 
  - Design and ordered blueprint: `docs/architecture/SDK_AUTHORIZATION_ARCHITECTURE.md`
  - Extend the existing `security.auth` services; no second authentication system
  - Done (blueprint step 1): `AuthorizationService.is_allowed` with scope narrowing; unsalted-digest docstring correction
  - Done: permission vocabulary, `operator` role, `require_permission`, route inventory check at startup, `AUTHZ_MODE`
  - Owner decisions: D1 default `report` (not enforcement); D2 `analyst` may not start evaluations
- [x] **Files Modified**: `security/auth.py`, `security/http_auth.py`, `config/settings.py`, `exceptions/base.py`, `database/repositories/user_repository.py`, `api/v1/endpoints/*`, `api/app.py`, `pyproject.toml` (`fastapi>=0.141.1`)
- [x] **Tests Added**: `tests/unit/test_authorization_evaluation.py`, `tests/unit/test_authorization_enforcement.py`
- [ ] **Tests Passed**: see `IMPLEMENTATION_STATUS.md` section 4. Not VERIFIED
- [ ] **Outstanding Issues**:
  - Enforcement is off by default; no startup warning in `report` mode; the SDK has no authentication or authorization
  - Under `enforce`: `analyst` loses `evaluation:create`, `dataset:prepare`, `training:run`, `training:evaluate`; `API_KEYS` keys (role `service`) get only `scan:create` and `analysis:read`; unknown or empty roles are denied
  - `AUTH_USERS` roles are not filtered; refresh copies roles from the refresh token; no API path grants `operator`
  - Console under `enforce` (code read, no browser): analysts get "Permission denied" on dataset prepare, scan job creation, training run and evaluate
  - No tenant identity; no production path to create or revoke API keys; API key revocation is per process
  - `AuthorizationService({})` falls back to the default role mapping (existing behavior, unchanged)

### TASK 3: Enterprise Secret Management
- [ ] **Status**: IN_PROGRESS
- [ ] **Implementation Notes**: 
  - Design and ordered blueprint: `docs/architecture/SECRET_MANAGEMENT_ARCHITECTURE.md`
  - Read-only `SecretProvider` protocol (`name`, `fetch`, `close`); `SecretManager` does grants, caching, expiry, rotation detection and audit
  - Done (blueprint step 1): package, environment provider, `SecretSettings`
  - Done: JWT, bootstrap auth, MongoDB URL and `HF_TOKEN` wired; production startup checks; cleanup at shutdown
  - PLANNED: Vault, AWS, Azure and GCP providers; JWT key ring; log redaction processor
- [x] **Files Modified**: `secret_management/` (new, incl. `wiring.py`), `config/settings.py`, `api/app.py`, `cli.py`, `database/`, `security/`, `ml/datasets/`, `.env.example`, `render.yaml`, deployment guide
- [x] **Tests Added**: `tests/unit/test_secret_management.py`, `tests/unit/test_secret_wiring.py`
- [ ] **Tests Passed**: see `IMPLEMENTATION_STATUS.md` section 4. Not VERIFIED
- [ ] **Outstanding Issues**:
  - Direct reads remain (`api/services/analysis.py`, `scripts/ci_init_db.py`); the IBM token is not migrated; the settings cache still holds secrets; `str(exc)` is still logged in some modules
  - `.env` is now seen for `AUTH_USERS`, `API_KEYS`, `HF_TOKEN`; custom HF token variable names are rejected in production
  - No external provider is implemented or integrated
  - ruff and mypy not run

### TASK 4: Multi-Tenancy and Team Isolation
- [ ] **Status**: NOT_STARTED
- [ ] **Implementation Notes**: 
  - Add `Tenant` model and `TenantContext` to runtime
  - Tenant-scoped repositories (analysis history, users, policies)
  - Tenant-aware authentication (API keys, JWT claims include tenant_id)
  - Cross-tenant access prevention in all data access layers
  - Team membership model with roles per tenant
- [ ] **Files Modified**: (to be filled)
- [ ] **Tests Added**: (to be filled)
- [ ] **Tests Passed**: (to be filled)
- [ ] **Outstanding Issues**: (to be filled)

### TASK 5: Production Deployment Hardening
- [ ] **Status**: IN_PROGRESS
- [ ] **Implementation Notes**: 
  - Add separate `/ready` and `/live` health endpoints
  - Add request timeout middleware (configurable)
  - Dockerfile already runs non-root with a HEALTHCHECK; consider base-image hardening and security scanning
  - Model artifacts are gitignored and not copied into the image; no production model supply found in render.yaml
  - Public `/metrics`; Mongo connection failure at startup is only a warning; TrustedHostMiddleware is off in production
  - docker-compose is a demo setup (DEBUG=true, published Mongo port, committed admin hash)
  - Add production deployment documentation
  - Validate all config at startup (fail fast)
  - Add circuit breaker for external dependencies
- **Audit findings (code read, not yet exploited or fixed)**:
  - Fixed in `dc3b30c` (finding 5-A): `middleware/rate_limit.py` keyed on the first `X-Forwarded-For` entry and never read `trust_x_forwarded_for`, so a new header value per request avoided the limit
  - `RateLimitService` keeps one in-memory bucket per identifier and never evicts empty ones, so spoofed identifiers grow memory; limits are per process (Task 6)
  - Public `/api/v1/health` returned `str(exception)` from the database check: fixed in Task 3 work (uncommitted, not independently verified)
  - `/api/v1/health` is the only probe; it reports `degraded` in the body when MongoDB is down (HTTP status not set by the handler)
  - `CorrelationIDMiddleware` accepts a client-supplied ID with no length or character check

#### Security finding 5-A: `X-Forwarded-For` rate-limit bypass (high priority)
- **State**: **VERIFIED** in `dc3b30c` (independent review, as reported by the project owner). Real reverse-proxy deployment verification is still open
- Before the fix, a second copy of the logic in `api/v1/endpoints/auth.py` (login limiter) read `trust_x_forwarded_for`, which defaulted to `true`
- Reproduced first on both limiters (`tests/security/test_forwarded_for_bypass.py`); 26 acceptance tests failed before the fix
- Behavior now: `security/client_ip.py` is the only reader of `X-Forwarded-For`, used by both limiters and request logging. One setting, `RATE_LIMIT_TRUSTED_PROXIES` (default empty; IPs/CIDRs; `/0` rejected). `trust_x_forwarded_for` is removed. Untrusted peers keep their own address; trusted chains are read right to left; a malformed entry falls back to the peer
- Uvicorn proxy headers are off in the Dockerfile, Makefile and `run.py`
- [x] **Tests**: 48 passed in the three XFF files; 3393 passed in unit, observability, response, security; 266 passed, 0 failed, 0 skipped in integration and manual with MongoDB 9.0.8
- [ ] **Outstanding Issues**:
  - ruff and mypy not run; Docker image not built or run; no real reverse proxy or Render deployment tested
  - The application cannot detect a launch with Uvicorn proxy headers left on, which restores the bypass
  - Disabling Uvicorn proxy headers also stops `X-Forwarded-Proto` handling
  - With no listed proxy (`render.yaml` sets none), clients arriving through one proxy address share a bucket
  - Entries with ports or brackets count as malformed; an IPv6 client can rotate addresses within its prefix
  - Limiter state is in memory per process (Task 6)

#### Security finding 5-B: token revocation fails open (high priority)
- **State**: **VERIFIED** for the 29 targeted tests and the regression checks OpenCode reviewed (as reported by the project owner). Committed `041063a`
- Caller check: the only production caller of `block_token()` is `revoke_tokens`, which raises on `False` (refresh token first); its only production caller, the logout endpoint, does not catch that. The `in_memory_token_blocklist` fixture is not autouse and is opted into by 11 modules
- The web console hid a failed server logout; fixed separately in `6bd22c6` (`tests/security/test_console_logout.py`, 2 tests under Node). VERIFIED by independent review (as reported by the project owner); **not** checked in a browser
- Real MongoDB (after the review): `test_full_auth_lifecycle` passed, logout revoked 2 tokens and a revoked token was rejected
- Original flow (before the fix): Bearer token → `JWTService.verify_token` → `get_current_principal` → `TokenBlocklistService.is_token_blocked`, which returns `False` ("not revoked") on any exception
- (a) A revoked access token is accepted while the blocklist store is unavailable
- (b) `/auth/refresh` issues a new access token, including for a revoked refresh token
- (c) `/auth/logout` returns 200 "Logged out successfully" when revocation was not written
- (d) A validly signed token with no `jti`, or an empty one, skips the revocation check (creating one requires the signing key)
- (e) The revocation read and write have no explicit timeout; only `serverSelectionTimeoutMS` is set
- Reproduction: `tests/security/test_revocation_fail_closed.py`, 2026-11-28, before any fix: 17 failed, 6 passed. The 6 passing are controls: valid token, revoked token with a healthy store, expired token, `jti: null` (access and refresh, already rejected by PyJWT), API key
- Other paths checked by code read: registered-user login and registration return 503 or 401 on database failure (not fail-open); password verification and `AuthorizationService` (deny by default) have no fail-open path; API keys are checked in memory, so a database outage does not affect them
- Separate limitation, not part of this fix: API key revocation is held in memory per process and is not durable
- Behavior now: invalid or expired token → 401 before any revocation lookup; revoked → 401 `token_revoked` (`/auth/refresh`: 401 `invalid_refresh_token`); status unverifiable → 503; no token issued on refresh; logout does not report success unless revocation was persisted (refresh token is revoked first)
- [x] **Files Modified**: `security/auth.py`, `security/http_auth.py`, `security/token_blocklist.py`
- [x] **Tests Added**: `tests/security/test_revocation_fail_closed.py`; opt-in `in_memory_token_blocklist` fixture in `tests/conftest.py`, used by 11 integration modules; one unit test now injects the in-memory store with unchanged assertions
- [x] **Tests Passed**: revocation file 29/29 (19 failed, 10 passed before the fix); suite totals in `IMPLEMENTATION_STATUS.md` section 4
- [ ] **Outstanding Issues**:
  - Outage and timeout paths run only with test doubles; ruff and mypy not run
  - Test isolation (all tasks): tests wrote to the `q_guardian` database instead of `q_guardian_test`: fix IMPLEMENTED and TESTED, not independently verified; see `IMPLEMENTATION_STATUS.md` section 4
  - `asyncio.wait_for` stops waiting but does not stop the motor worker thread
  - Startup `ensure_indexes` is not covered by this timeout and stays best-effort
  - The timeout reuses `MONGODB_TIMEOUT_MS` (also the server selection timeout); the field has no bounds, and 0 would reject every revocation check
  - `/auth/refresh` does not re-check that the user still exists or is enabled

### TASK 6: Horizontal Scaling and Worker Coordination
- [ ] **Status**: NOT_STARTED
- [ ] **Implementation Notes**: 
  - Design and ordered blueprint (all PLANNED): `docs/architecture/HORIZONTAL_SCALING_ARCHITECTURE.md`. It supersedes the earlier Redis/RabbitMQ sketch; add infrastructure only where that design justifies it
  - Existing: in-process `JobRunner` and `Job` (`api/services/job_runner.py`); extend, do not replace blindly
  - Missing: shared job state, worker coordination, retry, idempotency, recovery of running jobs, shared rate limiting
- [ ] **Files Modified**: (to be filled)
- [ ] **Tests Added**: (to be filled)
- [ ] **Tests Passed**: (to be filled)
- [ ] **Outstanding Issues**: (to be filled)

### TASK 7: Real Policy Engine Integration (OPA/Rego, Cedar)
- [ ] **Status**: NOT_STARTED
- [ ] **Implementation Notes**: 
  - Current DSL adapters only convert formats to internal representation
  - Need `OPAEngine` class that shells out to `opa eval` or uses OPA Go library via bindings
  - Need `CedarEngine` class that uses Cedar Rust library via bindings
  - Both should implement `PolicyEvaluator` interface
  - Add policy compilation step for OPA (Rego → bundle)
  - Secure execution: timeouts, resource limits, sandboxing
- [ ] **Files Modified**: (to be filled)
- [ ] **Tests Added**: (to be filled)
- [ ] **Tests Passed**: (to be filled)
- [ ] **Outstanding Issues**: (to be filled)

### TASK 8: Web Console Policy Authoring
- [ ] **Status**: NOT_STARTED
- [ ] **Implementation Notes**: 
  - Console is currently read-only (HTML/CSS/JS in `src/q_guardian/ui/static/`)
  - Add policy editor view with syntax highlighting (CodeMirror/Monaco)
  - Add policy validation endpoint (POST /api/v1/policies/validate)
  - Add policy CRUD endpoints
  - Add version history UI
  - Add playbook editor with visual DAG builder
  - Permission-aware UI (hide edit buttons for unauthorized roles)
- [ ] **Files Modified**: (to be filled)
- [ ] **Tests Added**: (to be filled)
- [ ] **Tests Passed**: (to be filled)
- [ ] **Outstanding Issues**: (to be filled)

### TASK 9: Automated Model Retraining and Drift Detection
- [ ] **Status**: NOT_STARTED
- [ ] **Implementation Notes**: 
  - Add `DriftDetector` class (population stability index, KS test, chi-square)
  - Add `ModelMonitor` that schedules evaluations and checks drift
  - Add `RetrainingOrchestrator` that triggers training jobs via worker queue (Task 6)
  - Add model promotion workflow: candidate → evaluation → approval → promotion
  - Add rollback capability
  - Prevent training on contaminated/unapproved datasets
- [ ] **Files Modified**: (to be filled)
- [ ] **Tests Added**: (to be filled)
- [ ] **Tests Passed**: (to be filled)
- [ ] **Outstanding Issues**: (to be filled)

### TASK 10: Distributed Tracing
- [ ] **Status**: NOT_STARTED
- [ ] **Implementation Notes**: 
  - Current `TraceEngine` is basic; needs OpenTelemetry integration
  - Add `opentelemetry-api`, `opentelemetry-sdk`, `opentelemetry-exporter-otlp` dependencies
  - Instrument: HTTP middleware, plugin execution, fusion engine, policy evaluation
  - Add trace context propagation via headers (W3C traceparent)
  - Configure exporters: OTLP (Jaeger, Tempo, DataDog), Prometheus
- [ ] **Files Modified**: (to be filled)
- [ ] **Tests Added**: (to be filled)
- [ ] **Tests Passed**: (to be filled)
- [ ] **Outstanding Issues**: (to be filled)

### TASK 11: Quantum Hardware Backend Integration
- [ ] **Status**: IN_PROGRESS (correctness fixes only; no hardware integration verified)
- [ ] **Implementation Notes**:
  - See Quantum Technology Roadmap Q1. `QiskitAerBackend` and `QiskitRuntimeBackend` exist; no PennyLane backend exists; no hardware run verified
  - Done: Q-F1 to Q-F6 (no silent simulator fallback, hardware requirement enforced, invalid circuits rejected, seeds, `backend_type`, redaction)
  - Need IBM Quantum credentials through the secrets provider, PennyLane backend, backend discovery, timeout/retry
  - **Must verify actual hardware execution** (not just code paths)
- [x] **Files Modified**: `quantum/` (backends, config, exceptions, plugin, executor), `evaluation/pipeline.py` (passes the seed; no dedicated test)
- [x] **Tests Added**: `tests/unit/test_quantum_correctness.py` (52; fake hardware doubles)
- [ ] **Tests Passed**: see `IMPLEMENTATION_STATUS.md` section 4. Not VERIFIED
- [ ] **Outstanding Issues**:
  - Q-F7 to Q-F10 open, not reproduced; further limits under TASK 11 in `IMPLEMENTATION_STATUS.md`
  - `qiskit` and `pennylane` not installed; no run against those libraries or hardware

### TASK 12: Fusion Calibration and Real-World Threat Validation
- [ ] **Status**: NOT_STARTED
- [ ] **Implementation Notes**: 
  - `ConfidenceCalibrator` exists but not evaluated on real data
  - Need calibration evaluation (reliability diagrams, ECE, MCE)
  - Need threshold optimization per fusion strategy
  - Need false-positive/false-negative analysis on benchmark datasets
  - Need adversarial test cases (obfuscated injections, encoding attacks)
  - Use legally licensed datasets only (deepset, JBB, WildJailbreak, etc.)
  - Produce reproducible evaluation reports (JSON + Markdown)
- [ ] **Files Modified**: (to be filled)
- [ ] **Tests Added**: (to be filled)
- [ ] **Tests Passed**: (to be filled)
- [ ] **Outstanding Issues**: (to be filled)

### TASK 13: Live-Service Integration Testing
- [ ] **Status**: NOT_STARTED
- [ ] **Implementation Notes**: 
  - 19 tracked integration test files, 264 collected tests; some need a real MongoDB. Audit coverage before adding
  - Need full API endpoint test coverage with auth
  - Need multi-tenant isolation tests (when Task 4 done)
  - Need failure injection tests (DB down, external service down)
  - Need test fixtures for controlled environments
  - Use testcontainers for MongoDB, Redis
- [ ] **Files Modified**: (to be filled)
- [ ] **Tests Added**: (to be filled)
- [ ] **Tests Passed**: (to be filled)
- [ ] **Outstanding Issues**: (to be filled)

### TASK 14: Research Paper and Technical Documentation
- [ ] **Status**: NOT_STARTED
- [ ] **Implementation Notes**: 
  - Collect verified results from Task 12
  - Write publication-ready paper draft (LaTeX or Markdown)
  - Include: architecture, methodology, fusion approach, experiments, results, limitations
  - Ensure all claims are backed by reproducible evidence
  - Create reproducibility package (configs, datasets, scripts)
- [ ] **Files Modified**: (to be filled)
- [ ] **Tests Added**: N/A
- [ ] **Tests Passed**: N/A
- [ ] **Outstanding Issues**: (to be filled)

---

## Completion Criteria

A task is **COMPLETE** only when:
1. Implementation code written and reviewed
2. Unit tests added and passing
3. Integration tests added and passing (where applicable)
4. No regressions in existing test suite
5. Documentation updated
6. `IMPLEMENTATION_STATUS.md` updated
7. Roadmap (README "Roadmap" table; there is no ROADMAP.md) updated to reflect verified progress

Each task is tracked in three states: **IMPLEMENTED**, **TESTED**, **VERIFIED**.

---

## Progress Log

| Date | Task | Action |
|------|------|--------|
| 2026-11-28 | All | Initial repository audit completed. IMPLEMENTATION_STATUS.md and IMPLEMENTATION_TODO.md created. |
| 2026-11-28 | Task 1 | Implemented checkpoint recovery/resumption in training pipeline. Added `resume` parameter, `_resume_training()`, config validation, resume logging. Added `--resume` CLI flag. |
| 2026-11-28 | Task 1 | Fixed duplicate definitions, unpickle-before-validation, incomplete config comparison and resume sample count; added tests. Regression pending. |
| 2026-11-28 | Quantum | Recorded quantum computing, QML research and post-quantum security roadmap. |
| 2026-11-28 | 5 | Reproduced the `X-Forwarded-For` bypass (5-A) and token-revocation fail-open (5-B) with failing tests. Neither is fixed. |
| 2026-11-29 | Task 1 | Regression reviewed; committed `13ec804`. |
| 2026-11-29 | 5 | Fixed 5-B (revocation fails closed), committed `041063a`. 5-A still open. |
| 2026-11-29 | 1, 5 | OpenCode review reported by the project owner: `13ec804` verified; revocation fix passed 29 targeted tests and reviewed regression checks. |
| 2026-11-29 | 5 | Console logout warning committed `6bd22c6`. |
| 2026-11-29 | 5 | Fixed 5-A (trusted-proxy client IP), committed `dc3b30c`; awaiting OpenCode. Nothing pushed. |
| 2026-11-29 | All | Found tests writing to the `q_guardian` database (open). |
| 2026-11-29 | 2, 3, 6 | Phase 2 audit and five design documents in `docs/architecture/`; secret management package (not wired) and `is_allowed` (not enforced) added, uncommitted. Task 6 is design only. |
| 2026-11-29 | All | On a disposable MongoDB: 3449 unit-set and 266 integration/manual tests passed. Reproduced the test isolation leak (open). Awaiting OpenCode review. |
| 2026-11-29 | 2, 3, 11, tests | Fixed test isolation, wired secrets, fixed Q-F1 to Q-F6, added route permissions (default `report`). Full suite: 3855 passed, disposable MongoDB. Uncommitted; awaiting OpenCode. No quantum hardware run. |
| 2026-11-30 | All | Security audit fixes (path traversal, login timing, env-username registration, CSP/HSTS, correlation-ID, compose/CI), benchmark fix, paper draft. Full suite: 3955 passed. Paper at `docs/paper/Q-Guardian_Paper.md`; audit at `docs/SECURITY_AUDIT_2026-11-30.md`. Uncommitted; awaiting OpenCode. No quantum hardware run; QSVM simulator-only, no advantage. Open: pip-audit, load test, secret_management/SDK review, WildJailbreak. |
| 2026-11-30 | All | Security closure (`/metrics` token gate, training parameter bounds, secret_management and research.py reviewed), pip-audit (46 advisories in dev venv, no production pin changes), QSVM 10-seed validation (no advantage; paper updated), `docs/TEST_REGISTRY.md`, `docs/OPENCODE_VERIFICATION_CHECKLIST.md`. Uncommitted; awaiting OpenCode. Open: approve `pyjwt`/`pymongo` bumps, final full-suite run, load test, WildJailbreak. |
