# Phase 3 — 09 Security, Authentication and Authorization Audit

Status: COMPLETE (read-only, static review; no exploitation performed).

## 1. Authentication

- **JWT**: HS256; access token 30 min, refresh 7 days (`security/auth.py`). Secret from settings/env. Access tokens carry role; server re-checks the user still exists and is active.
- **API keys**: `qg_` prefix; only SHA-256 hash stored (`api_keys` collection); `key_prefix` retained for display; per-key scopes + expiry + revocation.
- **Passwords**: bcrypt cost factor 12 (`security/auth.py`).
- **Token revocation**: `token_blocklist` (Mongo, TTL) checked on every authenticated request, **fail-closed** if DB unreachable.
- **API-key revocation/expiry**: fail-closed lookup.

## 2. Roles and permissions

`DEFAULT_ROLE_PERMISSIONS` (`security/auth.py:697-737`):

| Role | Count | Notes |
|---|---|---|
| admin | `*` | wildcard |
| operator | 20 | full scan/training/datasets/reports/analytics/console/system + all 6 `quantum:hardware:*` |
| analyst | 12 | read-oriented + scan:create + report:create + `quantum:hardware:read/results` |
| service | 3 | scan:create, analysis:read, quantum:hardware:read |

Unique permissions = 21 (operator's 20 + `apikey:manage`). API-key scopes can only narrow role perms (`None` unnarrowed, `[]` deny-all).

## 3. Authorization enforcement

- Per-route `require_permission("resource:action")`; router-level `get_current_principal`.
- `AUTHZ_MODE` **default `enforce`** (`settings.py:170-175`); production validator rejects non-`enforce` (`:186-188`). `security/http_auth.py:4` docstring saying "report default" is **stale/misleading**, not behavior.
- `apikey:manage` is **always** enforced.
- `validate_route_permissions(app)` at startup fails the app if any route lacks a declared permission — strong guardrail.
- Public routes: root, `/metrics`, `GET /health*`, `POST /auth/login`, `/auth/refresh`, `/auth/register`. `logout` requires authentication only.

## 4. Secrets

- `SecretManager` provider `env`: `management_token -> Q_GUARDIAN_MANAGEMENT_TOKEN`, `jwt.secret`/`auth.secret_key -> Q_GUARDIAN_SECRET_KEY`, `ibm.runtime -> IBM_QUANTUM_TOKEN` (`secret_management/providers.py`).
- IBM token rule F3: runtime backend resolves only from explicit arg or `SecretManager` grant `quantum.runtime`; never from `provider_options`.
- Bootstrapping: six APIs inject narrow grants via FastAPI `Depends` rather than a shared secret manager arg.

## 5. Findings (severity-ranked)

**High**
1. **Global analysis-history exposure**: `GET /api/v1/analysis` (and detail) require only `analysis:read`; any analyst/service can read all users' scan history; no per-user scoping (`api/v1/endpoints/analysis.py`).

**Medium**
2. **Legacy unsafe artifact loader**: `models/loading.py` `validate_artifact`/`load_state` do not hash or reject symlinks and call `joblib.load()` (unsafe unpickle); exported via `src/q_guardian/__init__.py:68,155-156`. Runtime paths use hardened `security/artifact_integrity.py`; risk is latent if the legacy path is reachable.
3. **Durable token persistence**: IBM credentials saved to `os.environ` and best-effort `.env`; long-lived plaintext secret on disk/process env.
4. **Env-key revocation gap**: rotating `Q_GUARDIAN_SECRET_KEY` invalidates all JWTs (good) but has no explicit operator runbook/endpoint to rotate; stale keys could persist in env.
5. **Secret bypasses**: direct reads of `os.environ`/settings in some providers bypass SecretManager grants.

**Low**
6. JWT `iss`/`aud` not strictly validated.
7. Refresh tokens not rotated on use.
8. Rate limiting present but keyed broadly; login brute-force protection limited.

## 6. Positive controls

- Startup route-permission validation.
- Authz enforce default + production validator.
- bcrypt 12, sha256 API keys, `is_active` checks, token blocklist fail-closed.
- `apikey:manage` always enforced; one-time secret shown only in memory (UI).
- Security-header middleware and CORS allowlist.
- Security dashboard does not expose secrets/tokens/password hashes.

## 7. Assessment

The authentication/authorization design is coherent and defaults to secure (`enforce`). The material open issues are the unscoped global history read (High) and the latent legacy unsafe loader (Medium). None of these were modified in Phase 3.

Evidence: `security_permission_inventory.csv`.
