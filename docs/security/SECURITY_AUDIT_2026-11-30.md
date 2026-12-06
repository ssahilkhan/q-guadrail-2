# Q-Guardian Security Audit — 2026-11-30

Status words: **FIXED+TESTED** (reproduced by a failing test, then fixed), **FIXED** (changed, covered by existing tests only),
**DOCUMENTED** (risk accepted or deployment responsibility), **NOT REVIEWED**. Nothing here is "VERIFIED"; that word is reserved for
independent OpenCode review.

## Fixed

| # | Finding | Status | Test |
|---|---------|--------|------|
| 1 | Path traversal: training run name, scan `target` (reaches `joblib.load`) and analytics report name could resolve outside their artifact root. | FIXED+TESTED | `tests/unit/test_artifact_path_safety.py` (6 failed before the fix) |
| 2 | `_safe_name` returned `..` for dots-only input. | FIXED+TESTED | same file |
| 3 | Self-registration accepted env-provisioned usernames (e.g. `admin`), creating a shadow account. | FIXED+TESTED | `tests/unit/test_auth_hardening.py` |
| 4 | Login for an unknown user skipped bcrypt, so response time revealed which usernames exist. Now burns one bcrypt verification. | FIXED+TESTED | same file |
| 5 | No `Content-Security-Policy` or `Strict-Transport-Security`. CSP added (same-origin scripts, no framing, `/docs` and `/redoc` excluded); HSTS only on HTTPS requests. | FIXED+TESTED | `tests/integration/test_api_security.py` |
| 6 | `X-Correlation-ID` was echoed unbounded and unvalidated into logs and responses. Now `[A-Za-z0-9._-]{1,64}` or replaced. | FIXED+TESTED | same file |
| 7 | `docker-compose.yml` ran `DEBUG=true` and published MongoDB on every interface. Now `DEBUG=false`, Mongo bound to `127.0.0.1`. | FIXED | none (config) |
| 8 | CI exported `MONGODB_URI`, but the app reads `MONGODB_URL`. | FIXED | none (config) |
| 9 | `/metrics` was unauthenticated. Now requires `Authorization: Bearer $QGUARDIAN_METRICS_TOKEN` when set (constant-time compare; non-ASCII header returns 401, not 500); when unset it is open outside production and returns 403 in production (fail closed). Route stays in the `UNGUARDED` set because the check is in the handler. | FIXED+TESTED | `tests/integration/test_metrics_endpoint.py::TestMetricsAccessControl` (3 tests) |
| 10 | Training/scan job parameters lacked upper bounds (`quantum_cap`, `quantum_shots` up to 1e6, `n_estimators`, `max_samples_per_class`, `seed`; `contamination` accepted 0 and 1). Now bounded in `schemas/product.py`: cap 1000, shots 100000, estimators 1000, samples/class 50000, seed 2^31-1, contamination in (0, 0.5]. Unknown request fields (e.g. `hf_token`, `provider_weights`) are ignored by the schema. | FIXED+TESTED | `tests/unit/test_product_schema_bounds.py` |

## Reviewed, no change needed

- Passwords over 72 bytes: `register_user` returns a 422 `ValidationError`; `verify_password` fails closed.
- Dataset ids come from a fixed registry and the endpoint 404s unknown ids before use.
- Console JavaScript: data-bearing fields go through `U.esc`/`U.text`; remaining concatenations in the sampled views are numeric or static. Sampled, not exhaustive (112 `innerHTML` sites).

## Documented / accepted

- `/metrics` is open outside production when `QGUARDIAN_METRICS_TOKEN` is unset (see fixed #9). Still prefer a network-level restriction.
- Job failure messages (`job.error`, HTTP 400 `detail`) carry `str(exc)` from service-raised `ValueError`s. Reviewed paths raise messages chosen by the service, not raw library errors. Not exhaustively traced.
- Register rate limit is keyed per username as well as client; a distributed attacker can create many accounts. Accounts are `analyst` only.
- Unique index on usernames is best-effort at startup.
- `joblib.load` remains pickle-based. It now only reads from directories under the artifact root selected by a validated name. Do not point `QGUARDIAN_ARTIFACTS_DIR` at untrusted storage.
- `X-Forwarded-Proto` is trusted for HSTS only; a spoofed header only adds a harmless header.

## Not done

- Dependency scan done 2026-11-30: see `docs/security/DEPENDENCY_AUDIT_2026-11-30.md`. No production pins changed; `pyjwt` and `pymongo` bumps are recommended and await approval.
- No penetration test, no independent review.

## Preserved invariants

JWT issue and revocation unchanged. `AUTHZ_MODE=report` remains the default and is not enforcement. Analyst has no `evaluation:create`. No custom crypto added; bcrypt is the existing primitive.

## Reviewed 2026-11-30 (closure pass)

- `secret_management/manager.py`: provider exceptions are contained and replaced by generic messages; audit events carry no values. No change.
- `api/services/research.py`: read-only, size-bounded, no deserialization. No change.
- `sdk/guardian.py` (lines ~512, 564, 604, 644): `PluginError(message=str(exc))` forwards plugin exception text to in-process SDK callers, not to HTTP clients. DOCUMENTED, not changed.
- Analytics report paths already resolve inside the artifact root (`analytics_service._resolve_within_root`).
- Still not done: penetration test, independent review, `hf_token`/WildJailbreak path.
## Follow-up (2026-11-30)
- Bound enforcement is now also tested through the real endpoint: `tests/integration/test_training_endpoint_bounds.py` (39 tests). `POST /api/v1/scans` is still tested at schema level only.
- `pyjwt` 2.15.0 and `pymongo` 4.18.3 applied; see `docs/security/DEPENDENCY_AUDIT_2026-11-30.md`. Status remains IMPLEMENTED/TESTED, not VERIFIED.
