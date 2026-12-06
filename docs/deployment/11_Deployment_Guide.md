# 11 - Deployment Guide

> Target: Q-Gaudrail v2.0.0 — Python ≥3.12, FastAPI/uvicorn, MongoDB (Motor).
> This guide covers local development, containerized deployment, CI/CD,
> packaging, and the operational scripts shipped with the repo.

---

## 1. Deployment Topology

```
                         +----------------------------+
   HTTP clients -------> | q-guardian-api (uvicorn)   |   :8000
                         |   src.q_guardian.main:app  |
                         +----------------------------+
                              | MONGODB_URL=mongodb://mongo:27017
                              v
                         +----------------------------+
                         | q-guardian-mongo (mongo:7) |   :27017
                         |   volume: mongo-data:/data/db
                         +----------------------------+

   Per-process local state (JSON, optional):
     risk_storage/            (RiskStorage)
     observability_storage/   (ObservabilityStorage)
     response_storage/        (ResponseStorage)
     models/ml/               (ML joblib artifacts)
     quantum model files      (model_metadata.json / model_state.json)
     logs/                    (structured logs)
```

The API is a single ASGI process (uvicorn). MongoDB is a single node in
development; for production, point `MONGODB_URL` at your managed replica set and
put the API behind a TLS-terminating reverse proxy (nginx/Caddy) or an ingress.

---

## 2. Configuration Surface

All runtime configuration is environment-driven (`.env` or shell env). See
`src\q_guardian\config\settings.py` and `docs/reference/04_Configuration_File_Documentation.md`
for the full reference. Critical knobs for deployment:

| Variable | Default | Production advice |
|----------|---------|-------------------|
| `APP_ENVIRONMENT` / `ENVIRONMENT` | `development` | set both to `production` |
| `APP_DEBUG` / `DEBUG` | `true` | set both to `false` |
| `APP_HOST` | `0.0.0.0` | keep for containers; use 127.0.0.1 behind a proxy |
| `PORT` | `8000` | �?" |
| `APP_LOG_LEVEL` | `INFO` | `WARNING` or `INFO` |
| `APP_LOG_DIR` | `logs` | persist to a volume |
| `MONGODB_URL` | `mongodb://localhost:27017` | use your replica-set URI |
| `MONGODB_DATABASE` | `q_guardian` | — |
| `SECRET_KEY` | placeholder | **must change**; validated at boot in production |
| `SECRETS_PROVIDER` | unset (= `env`) | **required** in production; `env` is the only implemented provider |
| `AUTHZ_MODE` | `report` | `report` logs would-be denials and **enforces nothing**; `enforce` returns 403; any other value fails startup |
| `CORS_ORIGINS` | localhost:3000/8080 | whitelist real origins |
| `RATE_LIMIT_TRUSTED_PROXIES` | `[]` | behind a reverse proxy, list its IPs/CIDRs (see `docs/security/10_Security_Overview.md` §5) |

**Forwarded headers**: the application alone interprets `X-Forwarded-For`, so
start uvicorn with `--no-proxy-headers` in every deployment. Without it,
uvicorn applies its own trust list and clients arriving from an address it
trusts can choose their rate-limit identity.

**Boot safety**: `SecuritySettings.validate_secret_key` refuses to start with the
default placeholder when `ENVIRONMENT=production`
(`ValueError("SECRET_KEY must be changed in production!")`). Rotate it with e.g.
`python -c "import secrets; print(secrets.token_urlsafe(64))"`.
Replacing `SECRET_KEY` invalidates every issued token; there is no key ring.

Production startup also fails unless `SECRETS_PROVIDER` is set and the
provider supplies both `SECRET_KEY` and `MONGODB_URL`. `SECRET_KEY`,
`MONGODB_URL`, `AUTH_USERS`, `API_KEYS` and `HF_TOKEN` are read through the
secret manager (process environment first, then `.env`). In production,
custom Hugging Face token variable names are rejected.

**Route authorization.** Every API route declares a permission, but the default
`AUTHZ_MODE=report` only logs `authz_decision` with `outcome=would_deny` and lets
the request through, so any authenticated caller can still use any route. Review
those logs before setting `enforce`: self-registered (`analyst`) accounts lose
evaluation job creation, dataset preparation and training run/evaluate; keys from
`API_KEYS` (role `service`) keep only scan creation and analysis reads; accounts
with no or unknown roles are denied everything. There is no API to grant
`operator`; set it in `AUTH_USERS` or in the user store. See
`docs/architecture/SDK_AUTHORIZATION_ARCHITECTURE.md`.

---

## 3. Local Development

Requires Python 3.12+.

```powershell
# from repo root D:\Projects\Quantum\Q_Gaudrail
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -e ".[dev]"          # editable + dev extras (ruff, mypy, pytest, pre-commit)
Copy-Item .env.example .env      # then edit values
make dev                         # (POSIX) also runs pre-commit install

# run the API with reload
uvicorn src.q_guardian.api.app:create_app --factory --reload --host 0.0.0.0 --port 8000 --no-proxy-headers
```

Verify:

```
GET http://localhost:8000/api/v1/health      -> HealthResponseSchema (status healthy/degraded)
GET http://localhost:8000/api/v1/system/version
GET http://localhost:8000/api/v1/system/status
```

The Makefile exposes equivalent targets: `install`, `dev`, `run`, `test`,
`test-cov`, `lint`, `format`, `typecheck`, `benchmark`, `loadtest-quick`,
`profile-snapshot`, `build`, `package-validate`, `docker-up`, `docker-down`,
`docker-build`, `clean`.

---

## 4. Containerized Deployment (Docker Compose)

### 4.1 Image — `docker\Dockerfile`

- Multi-stage build: a `python:3.12-slim` builder installs
  `requirements-runtime.txt` and the package wheel; the runtime stage copies the
  venv only, so `gcc`/`g++` never ship in the final image.
- Runtime dependencies come from `requirements-runtime.txt`; test and quality
  tooling stay out of the image.
- Runs as non-root user `appuser`; logs live under `/app/data/logs`, while
  artifacts and reports use `/app/artifacts` and `/app/reports`.
- Healthcheck every 30s (timeout 20s, start 15s, 3 retries):
  `httpx.get('http://localhost:8000/api/v1/health/ready').raise_for_status()`. A
  degraded database therefore fails readiness instead of routing traffic to a
  process that cannot serve requests.
- `EXPOSE 8000`; single-worker
  `uvicorn q_guardian.main:app --host 0.0.0.0 --port ${PORT:-8000}`.
- Single worker is intentional: rate limits, metrics and job state are
  process-local until they are externalized.

### 4.2 Compose stack — `docker-compose.yml`

| Service | Image / Build | Ports | Depends on |
|---------|---------------|-------|------------|
| `api` | `docker/Dockerfile` (context `.`) | `8000:8000` | `mongo` (condition: service_healthy) |
| `mongo` | `mongo:7` | `27017:27017` | — |

- API env wired by compose: `APP_ENVIRONMENT=development`, `APP_DEBUG=false`,
  `AUTHZ_MODE=enforce`, `MONGODB_URL=mongodb://mongo:27017`,
  `MONGODB_DATABASE=q_guardian`, `APP_LOG_LEVEL=INFO`, `AUTH_USERS` (see note
  below). The bare `ENVIRONMENT`/`DEBUG`/`LOG_LEVEL` aliases remain for legacy
  tooling; `APP_ENVIRONMENT` is the prefixed setting the application reads.
- `AUTH_USERS` bootstrap accounts: compose ships a pre-provisioned admin account
  (`{"admin": {"password_hash": "<bcrypt>", "roles": ["admin"]}}`). The hash is
  a **legacy demo credential: its plaintext is not stored anywhere** and the
  account cannot be used to log in. Do not rely on it — create real accounts
  via `POST /api/v1/auth/register` (persisted in Mongo `users`) or override
  `AUTH_USERS` with your own bcrypt hashes
  (`python -c "import bcrypt;print(bcrypt.hashpw(b'<pw>',bcrypt.gensalt()).decode())"`)
  in production environments.
- Volumes: `mongo-data:/data/db` plus bind mounts `./artifacts:/app/artifacts`
  and `./reports:/app/reports` for the disk-backed product workflow. The API
  image already bakes the source (`COPY src/` + `pip install --no-deps .`) and
  writes logs to stdout; inspect them with `docker compose logs api`.
- Mongo healthcheck: `mongosh --eval "db.adminCommand('ping')"`.

Commands:

```powershell
docker compose build
docker compose up -d
docker compose down
```

(Or `make docker-build` / `make docker-up` / `make docker-down`.)

### 4.3 Production reference stack — `docker-compose.prod.yml`

| Service | Image | Exposure | Notes |
|---------|-------|----------|-------|
| `api` | `docker/Dockerfile` | private backend network | `APP_ENVIRONMENT=production`, `AUTHZ_MODE=enforce`, readiness healthcheck |
| `mongo` | `mongo:7` | private backend network | `--auth`; no host port; app user comes from `deploy/mongo-init.js` |
| `caddy` | `caddy:2-alpine` | `80:80`, `443:443` | TLS termination, security headers, reverse proxy to `api:8000` |

```powershell
Copy-Item .env.production.example .env.production
# Fill every required value, then:
docker compose -f docker-compose.prod.yml up -d --build
docker compose -f docker-compose.prod.yml ps
```

Required production values include `SECRET_KEY`, `ALLOWED_HOSTS` (JSON list),
`CORS_ORIGINS` (JSON list), `QGUARDIAN_METRICS_TOKEN`, `QGUARDIAN_DOMAIN`,
`MONGO_ROOT_USERNAME`, `MONGO_ROOT_PASSWORD`, `MONGO_APP_USER` and
`MONGO_APP_PASSWORD`. `AUTHZ_MODE` must be `enforce`; `report` is diagnostic
only. The API refuses to start with a debug production profile, a placeholder or
short secret, an unsupported JWT algorithm, wildcard/missing trusted hosts, or
wildcard CORS with credentials.

### 4.4 Web Console UI

The API process also serves the Q-Guardian **Web Console** — a dependency-free
single-page app shipped as package data (`src/q_guardian/ui/static/`, mounted at
`/ui` by the FastAPI app factory):

- No build step, no Node toolchain, no extra service. The console is served by
  the same `uvicorn src.q_guardian.main:app` process as the API, in both the
  Docker image and local dev.
- Open `http://<host>:8000/ui/` for the console. It drives the existing v1 API
  only (`/api/v1/analysis/scan`, `/api/v1/console/*`, …). Interactive docs stay
  at `/docs` / `/redoc`.
- The console is **read-only** except for submitting prompts to the scan
  pipeline; secrets, internal paths and raw logs are never returned by the
  console endpoints (see `docs/guides/21_Web_Console_UI.md`).
- Deployment hardening: the app's built-in auth is now enforced on every
  `/api/v1/...` endpoint except `/health` (router-level
  `Depends(get_current_principal)`; JWT Bearer or `X-API-Key`). Public
  surfaces that remain unauthenticated are `/`, `/docs`, `/redoc`,
  `/openapi.json`, and the static `/ui` mount. `/metrics` requires
  `QGUARDIAN_METRICS_TOKEN` in production and returns `403` when it is unset;
  protect `/ui` behind a public reverse proxy and enable the rate-limit
  middleware (`RATE_LIMIT_ENABLED`) per `docs/security/10_Security_Overview.md` §5.

---

## 5. CI / CD Pipelines — `.github\workflows\`

| Workflow | Triggers | Jobs |
|----------|----------|------|
| `ci.yml` | push/PR to `main` | `lint` (ruff check + format check), `typecheck` (mypy), `test` (pytest + coverage XML, matrix 3.12/3.13, uploads `coverage.xml` artifact), `package` (needs lint+test; `python -m build` + `python -m scripts.packaging.validate`, uploads `dist/`). |
| `benchmark.yml` | push to `main`, manual | `benchmark` — `python -m scripts.benchmarks.run_benchmarks --iterations 10 --output-format json --output benchmark-results.json`, uploads results artifact. |
| `release.yml` | tags `v*` | `release` — builds + validates and creates the GitHub release with `dist/*` (`softprops/action-gh-release`); `publish` (needs `release`, environment `release`) publishes the `dist/` artifact to PyPI via `pypa/gh-action-pypi-publish` (trusted publishing, `id-token: write`). |

All jobs run on `ubuntu-latest` with Python 3.12 (`setup-python@v5`, pip cache).

---

## 6. Packaging & Release Process

```powershell
python -m build                          # build wheel + sdist into dist/
python -m scripts.packaging.validate     # verify metadata, version match, exports
```

`scripts\packaging\validate.py` checks:

1. Required `[project]` fields: `name`, `version`, `description`, `license`,
   `requires-python`.
2. Version consistency between `pyproject.toml` and `src/q_guardian/__init__.py`
   (`__version__`).
3. `LICENSE` and `README.md` exist and are non-empty.
4. Every `__all__` entry in `src/q_guardian/__init__.py` has a corresponding import.

Release flow (mirrors `release.yml`): tag `vX.Y.Z` → CI builds/validates →
GitHub Release with `dist/*` → publish to PyPI (trusted publishing; requires a
PyPI trusted publisher registered for `ssahilkhan/q-guardian`, workflow
`release.yml`, environment `release`).

---

## 7. Operational Scripts

| Tool | Module | Purpose |
|------|--------|---------|
| Prompt CLI | `scripts/prompt_cli.py` | interactive prompt scanning against the security pipeline |
| Dataset tooling | `scripts/train_data.py`, `scripts/build_dataset.py` | build labeled datasets for ML training |
| Benchmarks | `scripts/benchmarks/` (`benchmarks.py`, `benchmark_runner.py`, `run_benchmarks.py`) | smoke/iteration benchmarks of pipeline stages (uses `MetricsEngine` and `TraceEngine`); `--iterations`, `--output-format json`, `--output` |
| Load tests | `scripts/loadtest/` (`load_tester.py`, `reporter.py`, `scenarios.py`, `run_loadtest.py`) | session lifecycle / prompt scan / mixed / burst scenarios; JSON results under `scripts/loadtest/results/` (e.g. `prompt_scan_20260719_035029.json`) |
| Profiling | `scripts/profile/` (`memory_profiler.py`, `optimization_report.py`, `run_profiler.py`) | memory snapshots and optimization reports (`run_profiler snapshot`) |
| Packaging | `scripts/packaging/` (`build.py`, `validate.py`) | build and validate release artifacts |
| Mongo backup | `scripts/ops/mongodb_backup.py` | JSONL + manifest backup with SHA-256 verification and optional retention |
| Mongo restore | `scripts/ops/mongodb_restore.py` | verified restore into a target database; refuses non-empty targets unless `--drop` |

Run via `python -m scripts.<tool>.<entry>` (see the `Makefile` targets `benchmark`,
`loadtest-quick`, `profile-snapshot`, `package-validate`).

---

## 8. Production Runbook

### 8.1 Health & Readiness

- `GET /api/v1/health` is liveness plus diagnostics: it returns `200` with
  `status=healthy`, `degraded` or `unhealthy` so a broken database does not take
  a live process out of service.
- `GET /api/v1/health/ready` is readiness: it returns `503` while MongoDB is
  unavailable. Container and orchestrator healthchecks poll this endpoint; use
  `/api/v1/health` for incident diagnosis.
- Both are implemented by `src\q_guardian\database\health.py` and
  `src\q_guardian\api\v1\endpoints\health.py`.

### 8.2 Storage Directories to Persist

Beyond MongoDB data, module storage defaults to working-dir subdirectories. Mount
a persistent volume for: `risk_storage/`, `observability_storage/`,
`response_storage/`, `models/ml/`, and any quantum model artifacts — otherwise they
are lost on container recreation.

### 8.3 Logging

Structured JSON logs via structlog (see `src\q_guardian\logging\config.py`); the
app logs to `LOG_DIR` (default `logs/`) with rotation (10 MB × 30 backups, from
`LoggingSettings`). Sensitive keys, `SecretStr` values and credential-shaped
free text are redacted by `src\q_guardian\logging\redaction.py` before handlers
format events; `setup_logging()` is idempotent and does not stack handlers.
Every request carries a correlation ID (`X-Correlation-ID` header), echoed into
observability traces.

### 8.4 Scaling & Limits

- Run one API process per deployment. Rate limits, metrics and live job state are
  process-local; scale horizontally only after those are externalized to shared
  storage. Module JSON stores and quantum model artifacts also need a shared
  volume or Mongo collections before multi-replica use.
- Current limits are defaults in `PromptSecurityConfig` (max prompt 100k chars,
  10k lines) — tune per tenant.
- `TrustedHostMiddleware` is registered on every environment and validates
  `ALLOWED_HOSTS`; production rejects missing or wildcard hosts
  (see `src\q_guardian\api\app.py` and `src\q_guardian\config\settings.py`).

### 8.5 Backup and Restore

```powershell
python -m scripts.ops.mongodb_backup `
  --database q_guardian `
  --out backups/q_guardian_20261203 `
  --retain-days 30

python -m scripts.ops.mongodb_restore `
  --backup backups/q_guardian_20261203 `
  --database q_guardian_restore_check `
  --drop
```

The backup writes one JSONL file per collection plus `manifest.json` with
document counts and SHA-256 checksums. Restore verifies every checksum, refuses
to overwrite the source database unless `--allow-same-database` is passed, and
refuses non-empty target collections unless `--drop` is passed. Test the restore
into an isolated database, never directly over the live database.

### 8.6 Upgrades

- No DB migration framework exists yet — Mongo collections are currently undefined
  (`docs/architecture/09_Database_Schema_Documentation.md` §8), so upgrades are safe today.
- Re-run `scripts.packaging.validate` before tagging; CI blocks non-consistent
  versions (`release.yml` runs it).

---

## 9. Deployment Checklist

- [ ] `SECRET_KEY` rotated (>=32 chars, non-placeholder); `ENVIRONMENT=production`,
      `APP_DEBUG=false`
- [ ] `AUTHZ_MODE=enforce`; `report` is not access control
- [ ] `ALLOWED_HOSTS` explicit JSON list; `CORS_ORIGINS` explicit JSON list
- [ ] `QGUARDIAN_METRICS_TOKEN` set and stored as a secret
- [ ] `MONGODB_URL` points at HA Mongo; pools sized via `MONGODB_MIN/MAX_POOL_SIZE`
- [ ] Persistent volumes for `/app/data`, artifacts, reports and Mongo data
- [ ] TLS termination + `X-Correlation-ID` passthrough at the proxy
- [ ] `/api/v1/health/ready` reachable by orchestrator; container HEALTHCHECK passes
- [ ] Backup created with `scripts.ops.mongodb_backup` and a restore into an
      isolated database verified with `scripts.ops.mongodb_restore`
- [ ] Monitoring scrapes `/metrics` with the bearer token and loads
      `deploy/monitoring/prometheus-alerts.yml`
- [ ] `python -m scripts.packaging.validate` green; `dist/` artifacts reviewed
- [ ] Benchmarks + load tests recorded as baseline (artifacts in CI)
