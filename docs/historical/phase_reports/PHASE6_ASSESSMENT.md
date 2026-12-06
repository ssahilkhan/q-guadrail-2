# Phase 6 - Deployment and Production Hardening Assessment

- **Worktree:** `D:\Projects\Quantum\Q_Gaudrail_phase6`
- **Branch:** `feature/phase6-deployment-hardening`
- **Base commit:** `4aef8edc28a871577a22f900c38e5746133051c5`
- **Date:** 2026-12-03
- **Status:** Assessment complete; Phase 6 implementation complete. See
  `docs/PHASE6_REPORT.md` for verification evidence and remaining limitations.

This assessment covers deployment configuration, security controls, observability,
backup/recovery, load/resilience, and release automation. It deliberately separates
confirmed repository facts from proposed changes.

---

## 1. Current-State Assessment

### 1.1 Application runtime

- The API is a FastAPI application created by `create_app()` in
  `src/q_guardian/api/app.py`.
- Startup runs through the lifespan handler:
  - configures logging;
  - installs the secret manager;
  - in production, requires `SECRET_KEY` and `MONGODB_URL`;
  - connects to MongoDB and ensures repository indexes;
  - logs startup success.
- MongoDB connection/index failures are caught and logged as a warning. The
  process continues in degraded mode; `/api/v1/health/ready` is the traffic gate.
- The production signing secret is checked for the known placeholder only.
  There is no minimum-length or entropy validation.
- `JWT_ALGORITHM` is configurable but not validated against an allowlist.
- `AppSettings.debug` defaults to `true`; production relies on deployment
  configuration to set it to `false`.

### 1.2 Deployment assets present

- `render.yaml`: Render Docker web service.
- `docker/Dockerfile`: single-stage Python 3.12 slim image.
- `docker-compose.yml`: local API + MongoDB stack.
- `.env.example`: configuration surface and local instructions.
- `.github/workflows/ci.yml`: lint, typecheck, tests, security tests,
  dependency scan, secret scan, package build, and Docker build.
- `.github/workflows/release.yml`: tagged release build and PyPI trusted publish.
- `scripts/loadtest/`: load-test scenarios and older result JSON.
- `docs/11_Deployment_Guide.md`, `docs/deployment-guide.md`,
  `docs/operations-guide.md`, and
  `docs/17_Observability_Operations_Documentation.md`: existing operational
  documentation.

### 1.3 Confirmed deployment and production gaps

| ID | Severity | Finding | Evidence |
|---|---|---|---|
| P6-01 | Critical | `render.yaml` sets `AUTHZ_MODE=report`. Production settings reject report mode, so the service would fail startup. | `render.yaml:46-47`, `src/q_guardian/config/settings.py:162-172` |
| P6-02 | High | Render and Docker health checks probe `/api/v1/health`, which returns HTTP 200 while degraded, instead of `/api/v1/health/ready`, which returns 503 when MongoDB is unavailable. | `render.yaml:8`, `docker/Dockerfile:29-30`, `src/q_guardian/api/v1/endpoints/health.py:48-75` |
| P6-03 | High | The Docker image installs `gcc`, keeps it in the runtime layer, and installs test/quality dependencies from `requirements.txt`. | `docker/Dockerfile:6-13`, `requirements.txt:52-60` |
| P6-04 | High | The production image runs one `uvicorn` process. In-process rate limiting, metrics, and job state are not shared across workers. Horizontal scaling is unsafe without externalizing that state. | `docker/Dockerfile:34`, `src/q_guardian/api/metrics.py`, `src/q_guardian/middleware/rate_limit.py`, `src/q_guardian/api/services/job_runner.py` |
| P6-05 | High | No production trusted-host validation. `TrustedHostMiddleware` is only registered outside production, with `allowed_hosts=["*"]`. | `src/q_guardian/api/app.py:176-177` |
| P6-06 | High | CORS accepts the configured origins without production validation. Defaults include localhost and `allow_credentials=true`; a wildcard origin with credentials is unsafe. | `src/q_guardian/config/settings.py:214-231`, `src/q_guardian/security/cors.py` |
| P6-07 | High | No minimum secret length, JWT algorithm allowlist, or production `DEBUG=false` validation. | `src/q_guardian/config/settings.py:144-187` |
| P6-08 | High | General structured logs have no redaction processor. Audit events redact their own free-text fields, but request/exception logs can still contain credentials or tokens. | `src/q_guardian/logging/config.py`, `src/q_guardian/middleware/exception.py:49-54`, `src/q_guardian/audit/emitter.py:34-48` |
| P6-09 | High | `setup_logging()` adds file and console handlers to the root logger on every call without removing prior handlers. Repeated calls duplicate log lines and file handles. | `src/q_guardian/logging/config.py:63-105` |
| P6-10 | High | No backup/restore tooling or restore test exists. The operations guide documents `mongodump`/`mongorestore`, but no script, manifest, retention, or verification is implemented. | `docs/operations-guide.md:387-451` |
| P6-11 | High | `docker-compose.yml` is development-oriented: `ENVIRONMENT=development`, a demo admin hash, no API healthcheck, no resource limits, no secrets management, and MongoDB has no authentication/TLS. | `docker-compose.yml:14-37` |
| P6-12 | Medium | The Docker image is single-stage and not reproducible at the base-image digest level. | `docker/Dockerfile:1` |
| P6-13 | Medium | Metrics are in-process, token-gated, and per worker. No alert rules or scrape configuration are shipped. | `src/q_guardian/api/metrics.py`, `src/q_guardian/api/app.py:218-238` |
| P6-14 | Medium | Background jobs are in-memory for live jobs and JSON-file-backed only after completion. Running jobs are not recovered; there is no scheduler or queue. | `src/q_guardian/api/services/job_runner.py:1-17` |
| P6-15 | Medium | No Phase 6 load/resilience evidence. Existing load-test results are dated 2026-07-19 and predate this baseline. | `scripts/loadtest/results/` |
| P6-16 | Medium | `release.yml` builds and publishes Python packages but does not build, sign, scan, or deploy the container image. | `.github/workflows/release.yml` |
| P6-17 | Medium | No database migration framework is present. Current schema/index changes are applied by startup code. | `src/q_guardian/api/app.py:100-114`, `docs/11_Deployment_Guide.md:277-281` |
| P6-18 | Low | `.env.example` documents `AUTHZ_MODE=report` as a default, which is safe only because production rejects it; the example is still easy to copy into production by mistake. | `.env.example:43-47` |
| P6-19 | Low | The operations guide's recovery commands reference `docker compose stop q-guardian`, but the compose service is named `api`. | `docs/operations-guide.md:414-424`, `docker-compose.yml:2` |

### 1.4 Existing strengths to preserve

- Production refuses the placeholder `SECRET_KEY`.
- Production refuses `AUTHZ_MODE=report`.
- Production requires an explicit `SECRETS_PROVIDER`.
- Secret consumers are deny-by-default through explicit grants.
- `/api/v1/health/ready` already returns 503 when MongoDB is unhealthy.
- Database health results are cached briefly to keep probes fast.
- Security headers, correlation IDs, rate limiting, request timing, and
  exception logging middleware already exist.
- The metrics endpoint requires `QGUARDIAN_METRICS_TOKEN`; it is not public by
  default.
- CI already runs lint, type checks, tests, security regression tests,
  dependency audit, secret scanning, package build, and Docker build.
- Release artifacts are validated before publishing.

---

## 2. Deployment Architecture Proposal

### 2.1 Recommended managed reference architecture

Use this when the platform provides TLS and managed MongoDB:

```
Internet
  |
  v
TLS-terminating managed edge / reverse proxy
  |
  v
Q-Guardian API container (single instance initially)
  |-- MongoDB Atlas replica set (TLS + auth + managed backups)
  |-- platform secret injection -> environment variables
  |-- persistent artifact volume or object storage
  |-- log/metrics collector scraping /metrics with bearer token
  |-- scheduled backup job + restore verification
```

- Keep the API at one instance until rate limiting, metrics, and job state are
  externalized. Do not claim horizontal scalability from the current code.
- Use `/api/v1/health/ready` for readiness and load-balancer routing.
- Use `/api/v1/health` only for liveness/process diagnostics.
- Inject `SECRET_KEY`, `MONGODB_URL`, `QGUARDIAN_METRICS_TOKEN`, and bootstrap
  credentials through the platform secret store, not the image or repository.
- Set `AUTHZ_MODE=enforce`, `APP_DEBUG=false`, and an explicit CORS allowlist.
- Terminate TLS at the managed edge and forward only confirmed proxy addresses
  through `RATE_LIMIT_TRUSTED_PROXIES`.

### 2.2 Self-hosted reference architecture

Use this for Docker Compose or VM deployments:

```
Internet
  |
  v
Caddy/NGINX (TLS, request limits, trusted proxy)
  |
  v
Q-Guardian API container
  |
  v
MongoDB 7 with authentication, TLS, and a replica set
  |
  +-- persistent data volume
  +-- scheduled mongodump/backup job
  +-- restore verification job
```

- Do not publish MongoDB to the public interface.
- Use Docker secrets, a mounted secret file, or the platform secret store.
- Add container health checks and resource limits.
- Mount persistent storage for MongoDB and artifact directories.
- Back up MongoDB and artifact/configuration data separately.
- Keep the application single-instance until shared state is implemented.

### 2.3 Production deployment rules

- `AUTHZ_MODE` must be `enforce`.
- `APP_ENVIRONMENT`/`ENVIRONMENT` must be `production`.
- `APP_DEBUG`/`DEBUG` must be `false`.
- `SECRET_KEY` must be non-placeholder and meet a documented minimum length.
- `JWT_ALGORITHM` must be in an explicit allowlist.
- CORS must not use `*` with credentials.
- Trusted hosts must be explicit in production.
- MongoDB must require authentication and TLS outside local development.
- Metrics must require a bearer token and be scraped only from the monitoring
  network.
- Backups must be restore-tested, not only produced.
- Deployment must remain single-instance unless the shared-state limitation is
  addressed.

---

## 3. Gap and Risk Register

| Risk | Likelihood | Impact | Mitigation in Phase 6 |
|---|---|---|---|
| Render deploy fails on startup because of `AUTHZ_MODE=report` | Certain today | High | Change Render config to `enforce`; add config regression test |
| Traffic routed to API with no database | Medium | High | Probe `/ready` in Render/Docker; keep `/health` for liveness |
| Credentials leak through logs | Medium | High | Add recursive redaction processor and tests |
| Duplicate handlers after repeated startup | Medium | Medium | Make logging setup idempotent and test it |
| Unsafe production config passes startup | Medium | High | Add production validators for authz, debug, CORS, hosts, JWT, secret length |
| Data loss with no tested restore | Medium | Critical | Add backup/restore scripts, manifest, checksum, and restore test |
| Rate limits/metrics/jobs split across workers | Medium | High | Keep single-worker deployment; document scaling blocker |
| Container runs unnecessary build/test dependencies | High | Medium | Multi-stage image with runtime-only dependencies |
| No alerting on 5xx/readiness/latency | Medium | Medium | Ship Prometheus alert rules and runbook |
| Load behavior unknown | Medium | Medium | Run a bounded load test and record results/limits |
| Running jobs lost on restart | Medium | Medium | Document explicitly; do not claim durable job execution |
| No migration framework | Low today | Medium | Document schema-change procedure and startup index behavior |
| Cloud deployment not reproducible from repository alone | Medium | Medium | Document required env/secrets and deployment checklist |

---

## 4. Phase 6 Implementation Plan

### 6.1 Deployment configuration correctness

- Change `render.yaml` to `AUTHZ_MODE=enforce`.
- Change Render and Docker health checks to `/api/v1/health/ready`.
- Add explicit production trusted-host/CORS/secret settings.
- Update `.env.example` to make `enforce` the production path and mark
  `report` as diagnostic-only.
- Add a production Compose reference with API healthcheck, resource limits,
  no public MongoDB port, secret injection, and no demo credentials.
- Add tests that assert the deployment files contain the required settings.

### 6.2 Container hardening

- Convert the Dockerfile to a multi-stage build.
- Keep compilers/build tools out of the runtime image.
- Install runtime-only dependencies in the final image.
- Run as a non-root user.
- Keep a single worker and document the shared-state limitation.
- Add a container build/validation check to CI where available.
- Pin the Python base image to a specific patch version at minimum; document
  digest pinning as the next supply-chain step.

### 6.3 Production configuration validation

- Add a `TrustedHostSettings` or equivalent production setting.
- Validate in production:
  - `AUTHZ_MODE == "enforce"`;
  - `DEBUG`/`APP_DEBUG` false;
  - `SECRET_KEY` non-placeholder and at least 32 characters;
  - `JWT_ALGORITHM` in `{"HS256", "HS384", "HS512"}`;
  - CORS origins are explicit and do not contain `*` when credentials are on;
  - trusted hosts are explicit and do not contain `*`.
- Add unit tests for accepted and rejected production configurations.
- Keep development/testing defaults unchanged.

### 6.4 Logging safety

- Add a structlog processor that recursively redacts:
  - bearer tokens;
  - JWTs;
  - `qg_` API keys;
  - password/secret/token/authorization fields.
- Apply it to structured event dictionaries and exception text.
- Make `setup_logging()` remove or reuse its own handlers before adding new
  ones.
- Add tests for redaction and idempotency.

### 6.5 Observability

- Add readiness/database gauges to the metrics output.
- Ship Prometheus alert rules for:
  - readiness failures;
  - high 5xx rate;
  - high latency;
  - process restarts;
  - missing scrape.
- Document scrape configuration and token handling.
- Do not claim metrics aggregation across workers.

### 6.6 Backup and disaster recovery

- Add a backup script that:
  - records database/collection counts;
  - writes a manifest with timestamps, source database, and SHA-256 checksums;
  - supports retention cleanup;
  - refuses unsafe targets by default.
- Add a restore script that:
  - validates the manifest/checksums;
  - restores into an isolated target database;
  - supports `--drop` only with an explicit flag.
- Add an integration test that backs up a seeded test database, restores it into
  a separate test database, and verifies counts/documents.
- Update the operations runbook with exact commands and limitations.

### 6.7 Load and resilience validation

- Run a bounded local load test against the current single-worker service.
- Record throughput, latency, error rate, and resource assumptions.
- Add a documented failure-mode test for MongoDB unavailability and readiness.
- State explicitly that results are not a production capacity guarantee.

### 6.8 Release and documentation

- Add deployment configuration checks to CI.
- Update deployment, operations, and security docs.
- Record commit hashes and test evidence.
- Produce the final Phase 6 report with `PASS`, `PASS WITH LIMITATIONS`, or
  `FAIL`.

---

## 5. Acceptance Criteria

### 5.1 Deployment correctness

- `render.yaml` contains `AUTHZ_MODE=enforce`.
- Render and Docker health checks use `/api/v1/health/ready`.
- Production Compose reference has an API healthcheck, resource limits, no
  public MongoDB port, and no demo credentials.
- `.env.example` no longer presents `report` as the production default.

### 5.2 Security configuration

- Production settings reject:
  - report authorization mode;
  - debug mode enabled;
  - placeholder or short secret keys;
  - unsupported JWT algorithms;
  - wildcard CORS with credentials;
  - wildcard/missing trusted hosts.
- Development/testing behavior remains compatible with existing tests.

### 5.3 Logging

- Secrets, bearer tokens, JWTs, and API keys are redacted from structured logs.
- Calling `setup_logging()` repeatedly does not duplicate handlers.
- Existing audit redaction tests continue to pass.

### 5.4 Backup/recovery

- Backup produces a manifest and checksums.
- Restore into an isolated database succeeds.
- Restore verification confirms collection counts and sampled documents.
- A test exercises the full backup -> restore -> verify path.

### 5.5 Observability

- `/metrics` exposes readiness/database state.
- Alert rules are present and documented.
- The metrics token remains required.

### 5.6 Regression and evidence

- Targeted Phase 6 tests pass.
- Relevant existing unit/integration tests pass.
- Ruff passes on changed files.
- Mypy results are recorded; pre-existing errors are not hidden.
- Docker build/config checks are attempted and reported honestly.
- Load results and limitations are recorded.
- No claim of production readiness is made beyond what was actually verified.

---

## 6. Recommended Topology and Dependencies

### 6.1 Topology

| Layer | Recommended component | Notes |
|---|---|---|
| Edge/TLS | Managed platform edge or Caddy/NGINX | TLS termination, request size limits, trusted proxy addresses |
| Application | Q-Guardian API container | Single instance until shared state exists |
| Database | MongoDB 7 replica set | Authentication + TLS; managed backups preferred |
| Secrets | Platform secret store | Only `env` provider is implemented; inject values as env vars |
| Artifacts | Persistent volume or object storage | Models, reports, job records, logs |
| Metrics | Prometheus-compatible scraper | Scrape `/metrics` with bearer token |
| Logs | stdout collector | JSON logs; central retention outside the container |
| Backup | Scheduled job + restore verification | MongoDB + artifacts + configuration |
| CI/CD | GitHub Actions | Build/test/scan; deploy remains explicit/manual until authorized |

### 6.2 Dependencies

- Python 3.12 runtime.
- FastAPI, Uvicorn, Pydantic, Motor/PyMongo, structlog, httpx.
- MongoDB 7 with authentication and TLS for production.
- Docker 24+ for container deployment.
- Optional: Caddy/NGINX for self-hosted TLS.
- Optional: Prometheus/Alertmanager for monitoring.
- Backup tooling: `mongodump`/`mongorestore` or a tested Python/PyMongo
  implementation; either path must be restore-tested.
- Secret providers other than `env` are not implemented; production must use
  platform-injected environment variables today.

### 6.3 Explicit limitations

- No cloud deployment will be executed without credentials and authorization.
- No claim of horizontal scalability is made.
- No claim of durable running-job recovery is made.
- No claim of full disaster recovery is made until restore tests pass.
- Phase 5 changes are not part of this baseline and are not merged here.
- Quantum hardware and scan-to-quantum integration remain outside Phase 6.
