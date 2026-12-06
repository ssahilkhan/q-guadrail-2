# OpenCode handoff: `X-Forwarded-For` rate-limit bypass (finding 5-A)

- **Commit:** `dc3b30c` "fix(security): resolve client IP only through trusted proxies"
- **Parent:** `6bd22c6`. Branch `feature/auth-middleware-wiring`. Local only, not pushed.
- **State:** IMPLEMENTED and TESTED. Not VERIFIED.

## Changed files (20)

- Code: `src/q_guardian/security/client_ip.py` (new), `config/settings.py`,
  `middleware/rate_limit.py`, `api/v1/endpoints/auth.py`, `logging/middleware.py`
  (all under `src/q_guardian/`)
- Launch and config: `docker/Dockerfile`, `Makefile`, `run.py`, `render.yaml`, `.env.example`
- Tests: `tests/security/test_client_ip.py` (new),
  `tests/security/test_forwarded_for_bypass.py` (new), `tests/integration/test_rate_limiting.py`
- Docs: `README.md`, `docs/04_Configuration_File_Documentation.md`,
  `docs/10_Security_Overview.md`, `docs/11_Deployment_Guide.md`, `docs/21_Web_Console_UI.md`,
  `docs/deployment-guide.md`, `docs/server_running_UI.txt`

`docker-compose.yml` is unchanged: it sets no command, so it uses the Dockerfile `CMD`.

## Expected security behaviour

1. The application (`security/client_ip.py`) is the only reader of `X-Forwarded-For`. Uvicorn
   runs with proxy headers off.
2. `RATE_LIMIT_TRUSTED_PROXIES` (JSON list of IPs/CIDRs, default `[]`) is the only trust
   setting. Hostnames, `*`, CIDRs with host bits set, `0.0.0.0/0` and `::/0` are rejected.
   `trust_x_forwarded_for` no longer exists.
3. If the direct peer is not trusted, forwarded headers are ignored.
4. If it is trusted, all `X-Forwarded-For` lines are joined and read right to left. The first
   untrusted address is the client. If every hop is trusted, the leftmost is used.
5. A malformed hop reached during that walk (including empty, `ip:port`, bracketed IPv6 or a
   CIDR) makes the identity the peer. Anything left of the first untrusted address is not read.
6. IPv4-mapped IPv6 addresses are treated as IPv4. `X-Real-IP` and `Forwarded` are not read.
7. The API limiter, the login limiter and request logging use the same resolved address.

## Test commands (PowerShell, from the repository root)

Targeted, expected 48 passed:

```powershell
venv\Scripts\python.exe -m pytest tests/security/test_client_ip.py tests/security/test_forwarded_for_bypass.py tests/integration/test_rate_limiting.py -q -p no:cacheprovider --no-cov -o addopts="" --tb=short -rf
```

Unit and security regression, expected 3393 passed (one XGBoost pickle warning):

```powershell
venv\Scripts\python.exe -m pytest tests/unit tests/observability tests/response tests/security -q -p no:cacheprovider --no-cov -o addopts="" --tb=short -rf
```

Integration and manual, expected 266 passed with MongoDB on `127.0.0.1:27017` (about 1 minute).
Without MongoDB, expect failures and skips caused by the missing server.
**Warning:** some of these tests write to the `q_guardian` database, not only
`q_guardian_test`. Run them against a disposable MongoDB.

```powershell
venv\Scripts\python.exe -m pytest tests/integration tests/manual -v -p no:cacheprovider --no-cov -o addopts="" -rfEs --tb=short
```

To check that the tests detect the bypass, run the new tests against the parent commit in a
separate worktree: copy the two new test files there and expect failures.

## Live Uvicorn check

The test client does not run Uvicorn's proxy-header middleware, so check a real server. Run
`q_guardian.main:app` on `127.0.0.1:8765` with `RATE_LIMIT_ENABLED=true`,
`RATE_LIMIT_REQUESTS=3`, `RATE_LIMIT_WINDOW_SECONDS=60`, with `FORWARDED_ALLOW_IPS` unset.
Request `/openapi.json` once for readiness (it uses one slot), then request
`/api/v1/does-not-exist` six times with `X-Forwarded-For: 198.51.100.0` to `.5`. Restart the
server between cases.

| Uvicorn flag | `RATE_LIMIT_TRUSTED_PROXIES` | Result observed |
|---|---|---|
| `--no-proxy-headers` | `[]` | 404, 404, 429, 429, 429, 429 |
| `--no-proxy-headers` | `["127.0.0.1"]` | 404 six times |
| none (control) | `[]` | 404 six times: bypass returns |

## Outstanding issues

- The application cannot detect Uvicorn proxy headers being left on. Any other launcher must
  pass `--no-proxy-headers`.
- Turning them off also stops `X-Forwarded-Proto` handling.
- `render.yaml` lists no trusted proxy, so clients arriving through one proxy address share a
  bucket. Render's proxy addresses were not confirmed, so none were guessed.
- An IPv6 client can rotate addresses within its prefix.
- Limiter state is per process and in memory; empty buckets are not evicted.
- Not done: ruff and mypy (not installed), Docker build or run, a real reverse proxy, Render.
