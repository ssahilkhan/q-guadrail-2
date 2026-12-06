# SDK Authentication and Authorization Architecture (Phase 2, Task 2)

Companion to [PHASE_2_ENTERPRISE_ARCHITECTURE.md](PHASE_2_ENTERPRISE_ARCHITECTURE.md).
Section 14 states what is implemented and what is only designed.

## 1. Definitions

| Term | Question it answers | Decided by |
|---|---|---|
| Authentication | Who is calling? | `security/http_auth.get_current_principal` |
| Authorization | May this caller perform this operation? | `AuthorizationService`, consulted by `require_permission` on API routes; blocks only with `AUTHZ_MODE=enforce` |
| Tenant isolation | Whose data may the operation touch? | nothing today |

They stay separate. A valid credential grants no permission by itself, and a permission
never crosses a tenant boundary.

## 2. Current state (from the code)

> **Baseline before rollout step 2.** This section records what the audit found. Since then
> the API routes declare permissions, but the default `AUTHZ_MODE=report` only logs would-be
> denials, so authorization is still **not enforced** by default. See sections 7 and 14.

| Area | What exists | Gap |
|---|---|---|
| JWT | access and refresh tokens, `jti`, shared revocation list, fail-closed | roles are frozen into the token; `/auth/refresh` does not re-check that the user exists or still has them |
| API keys | `APIKeyService`: 256-bit random keys, SHA-256 digests, expiry, revoke; env bootstrap via `API_KEYS` | in memory only; no management route; no scopes, tenant or rotation; digest is unsalted (the docstring claimed "salted" at audit time; corrected in step 1, see section 14) |
| Authorization | `AuthorizationService` with role to permission map | **never called by any route or service** |
| Policy RBAC | `policy/rbac` `RBACManager` | separate system for policy objects only; unknown users default to `viewer` |
| Tenancy | none | the console is single-tenant, shared by design (docs/29) |

**Finding: authorization is not enforced.** Router-level authentication protects the API,
but no handler or service reads `Principal.roles`. Any authenticated caller, including a
self-registered `analyst` from the public `/auth/register` route and an API-key `service`
principal, can start training, evaluation, dataset preparation, scans and reports.

**Finding: subjects can collide.** An API key's subject is its `owner` string (for
bootstrap keys, `env-principal-<n>`). That string is also a legal username. Any ownership
or grant keyed on `subject` alone could be shared between a user and a key. Identity must be
`(auth_type, subject)`.

**Finding: `AuthorizationService.check_permission` reads its own in-memory assignments**,
not the roles carried by the authenticated principal. Wiring it as it stands would deny
every real caller.

## 3. Design rules

1. One authentication system. `get_current_principal` stays the only entry point; JWT and
   revocation behaviour do not change.
2. One authorization service for the platform API: extend `AuthorizationService`.
   `policy/rbac` keeps governing policy objects and gains no HTTP role. Merging the two is a
   later decision.
3. Deny by default: unknown role, unknown permission, or a route without a declared
   permission.
4. Scopes only narrow what roles grant.
5. A principal acts in exactly one tenant. `admin` means admin of that tenant.

## 4. Authentication flow

```mermaid
flowchart TD
    R[Request] --> H{Authorization header?}
    H -- yes --> B[Bearer: verify signature, exp, type, jti]
    B --> RV{revocation check}
    RV -- revoked or invalid --> U[401]
    RV -- cannot verify --> S[503, fail closed]
    RV -- ok --> P[Principal]
    H -- no --> K{API key header?}
    K -- no --> U
    K -- yes --> L[hash and look up key]
    L -- unknown, expired, revoked --> U
    L -- store unavailable, planned --> S
    L -- ok --> P
```

## 5. Authorization flow

```mermaid
sequenceDiagram
    participant C as Client
    participant A as get_current_principal
    participant G as require_permission
    participant Z as AuthorizationService
    participant H as Handler
    participant D as Repository
    C->>A: request + credential
    A->>G: Principal
    G->>Z: is_allowed(roles, permission, scopes)
    Z-->>G: allow or deny
    alt deny
        G-->>C: 403 (audited)
    else allow
        G->>H: principal
        H->>D: query filtered by principal.tenant_id (planned)
        D-->>C: only that tenant's records
    end
```

Evaluation:

```text
allowed = permission granted by any of principal.roles      (or "*")
          AND (scopes is None OR permission in scopes)
```

`scopes is None` means "not narrowed" (JWT users, existing keys). An empty collection means
"nothing". `*` is not a valid scope.

Interface (added to the existing class; `check_permission` keeps its behaviour):

```python
class AuthorizationService:
    def is_allowed(self, roles: Collection[str], permission: str,
                   *, scopes: Collection[str] | None = None) -> bool: ...
```

## 6. Enforcement boundary

The HTTP route is the enforcement point, through one dependency factory in `security/`:

```python
Depends(require_permission("training:run"))
```

`validate_route_permissions` runs when the application is built and stops startup if an API
route declares no permission; a test covers it. Plain Starlette routes (the docs pages) and
mounts (`/ui`, any sub-application) are outside this inventory.

Background jobs are authorized at submission. The job record stores `submitted_by` and
`tenant_id` (see the [scaling design](HORIZONTAL_SCALING_ARCHITECTURE.md)). If a second
submission path appears (CLI against shared state, scheduler, broker), the check must move
into the service that all paths call. Object-level checks (tenant, ownership) belong in
repository queries, so a missed handler check cannot return another tenant's data.

## 7. Permission matrix (implemented)

Mapping of the routes that exist today. A blank or denied cell blocks a request only with
`AUTHZ_MODE=enforce`. `scan:create` and `analysis:read` keep their present
names, so the existing `service` grant still means "submit prompts and read results".

| Route (under `/api/v1`) | Permission | admin | operator | analyst | service |
|---|---|:-:|:-:|:-:|:-:|
| `POST /analysis/scan` | `scan:create` | ✓ | ✓ | ✓ | ✓ |
| `GET /analysis`, `GET /analysis/{id}` | `analysis:read` | ✓ | ✓ | ✓ | ✓ |
| `GET /scans`, `GET /scans/{id}` | `evaluation:read` | ✓ | ✓ | ✓ | |
| `POST /scans` (evaluation job) | `evaluation:create` | ✓ | ✓ | | |
| `GET /datasets` and `GET` sub-routes | `dataset:read` | ✓ | ✓ | ✓ | |
| `POST /datasets/{id}/prepare` | `dataset:prepare` | ✓ | ✓ | | |
| `GET /training`, `GET /training/{name}` | `training:read` | ✓ | ✓ | ✓ | |
| `POST /training` | `training:run` | ✓ | ✓ | | |
| `POST /training/{name}/evaluate` | `training:evaluate` | ✓ | ✓ | | |
| `GET /reports`, `GET /reports/{id}/download` | `report:read` | ✓ | ✓ | ✓ | |
| `POST /reports` | `report:create` | ✓ | ✓ | ✓ | |
| `GET /analytics/summary`, `POST /analytics/cross` | `analytics:read` | ✓ | ✓ | ✓ | |
| `GET /console/*` | `console:read` | ✓ | ✓ | ✓ | |
| `GET /system/*` | `system:read` | ✓ | ✓ | ✓ | |
| key management (planned) | `apikey:manage` | ✓ | | | |
| `POST /auth/logout` | authentication only | ✓ | ✓ | ✓ | ✓ |
| `/auth/login`, `/refresh`, `/register`, `GET /health` | public | | | | |

`POST /analytics/cross` is classed as a read. No side effects were seen in the endpoint; the
internals of `generate_report` and `normalize` were not read. `GET /metrics` is public today and is tracked under Task 5.

`operator` is in `ALLOWED_ROLES`. Self-registration still grants only `analyst`.

### Decisions made by the project owner

- **D1:** the default is `AUTHZ_MODE=report`. `enforce` must be set explicitly and an
  unrecognised value fails startup. No startup warning is logged in report mode. Report mode
  is **not** enforcement.
- **D2:** `analyst` may not start evaluation jobs; `evaluation:create` needs `operator` or
  `admin`.

### Compatibility under `enforce`

- `analyst` loses `POST /scans`, `POST /datasets/{id}/prepare`, `POST /training` and
  `POST /training/{name}/evaluate`. The console buttons for these are not known to be hidden
  by role (not checked per view, not exercised in a browser).
- Keys from `API_KEYS` have role `service`: only `scan:create` and `analysis:read`.
- Unknown or empty roles are denied everything that needs a permission.
- `AUTH_USERS` roles are not filtered against `ALLOWED_ROLES`.
- Token refresh copies roles from the refresh token, so a role change is not seen until the
  user logs in again.
- No API path grants `operator` to a registered user.

## 8. Identity model

Planned additions to `Principal`, added only with the code that fills and checks them:

| Field | Source | Default for existing credentials |
|---|---|---|
| `tenant_id` | user record or API key record, then a signed JWT claim | `"default"` |
| `scopes` | API key record | `None` |
| `principal_id` (derived) | `f"{auth_type}:{subject}"`; for stored keys the subject is `key_id` | n/a |

`tenant_id` never comes from a request header, query or body.

Role freshness: access tokens may carry stale roles for at most their lifetime (30 minutes
by default). On refresh, registered users must be reloaded from the user store and the new
token built from current roles; an unreadable store fails the refresh. Environment users are
reloaded from configuration. This is a PLANNED change to refresh behaviour and needs
regression tests alongside the existing revocation tests.

## 9. API keys

Keep `APIKeyService` as the single key service; give it a repository, following the
Protocol + MongoDB + in-memory pattern of `token_blocklist`.

Collection `api_keys`:

```text
key_id (unique), key_hash (unique), key_prefix, name, tenant_id, roles, scopes,
created_at, created_by, expires_at, revoked_at, revoked_by, rotated_from, last_used_at
```

| Topic | Design |
|---|---|
| Generation | unchanged: `qg_` + 64 hex characters from `secrets`; shown once |
| Hashing | SHA-256. With 256 bits of randomness, offline guessing is infeasible, so no slow hash is needed. This does **not** hold for hand-chosen bootstrap values: production must require the `sha256:` form or a generated key |
| Lookup | indexed query by digest |
| Expiry | required for new keys, with a configured maximum lifetime |
| Rotation | create a successor, set the old key's expiry to now plus an overlap window |
| Revocation | write `revoked_at`; no positive cache at first, so it takes effect on all instances at the next request |
| Store failure | 503; never fall back to a cached or environment record |
| Management | admin with a JWT only; an API key cannot create or change keys |
| Escalation | a new key's roles, scopes and tenant must not exceed the creator's |
| Bootstrap keys | `API_KEYS` keeps working (`service` role, `default` tenant) |

## 10. Tenant isolation (PLANNED)

- Model: shared database, `tenant_id` on every tenant-owned document, compound indexes
  beginning with `tenant_id`. A database per tenant is an option for a customer that
  requires it, not the default.
- Tenant-owned: analysis history, users, API keys, jobs, reports, datasets and training
  artifacts (path prefix per tenant), future policies. Global: built-in rules, built-in
  model catalogue, platform configuration.
- Repository methods take `tenant_id` as a required argument. A lookup of another tenant's
  id returns 404, the same as a missing id.
- Isolation must also cover aggregates (`/analytics`, `/console/summary`), the
  `MAX_HISTORY` trim (today one noisy caller can evict everyone's history), job lists,
  report downloads, caches and rate-limit keys.
- There is no cross-tenant platform role in this design. Adding one is a separate review.

Migration: backfill `tenant_id="default"` on existing records before queries start
filtering; make the user's unique index `(tenant_id, username)` only if per-tenant usernames
are wanted (login would then need a tenant identifier). Until all of the above exists, the
product must be described as single-tenant.

## 11. SDK

| Surface | Authentication | Status |
|---|---|---|
| `q_guardian.Guardian` (in-process) | none: the host application is the trust boundary | exists, unchanged |
| REST API | JWT or API key | exists |
| Remote client for the REST API | API key | exists (`q_guardian.sdk.QGuardianAPIClient`) |

The framework stays usable with no account, tenant or server. Platform authorization is not
added to the in-process facade.

**Risk to resolve before the SDK is used for enforcement:** `Guardian` logs and swallows
plugin exceptions, so a failed detector can look like a clean result to the caller. A
strict mode, or a result field that reports failed components, is needed.

Remote client requirements (no code until the server side enforces permissions): calls
`POST /api/v1/analysis/scan`; HTTPS required except for loopback; explicit connect and read
timeouts; any transport, authentication or server error raises, and is never turned into an
"allow" result; no automatic replay of mutating requests after an authentication refresh,
even with an `Idempotency-Key`, because the server has no duplicate-request suppression
contract. A bearer client may refresh once and replay only safe `GET`/`HEAD` requests; a
mutation refreshes and then raises the original 401. General POST retry remains disabled;
the key is excluded from `repr` and logs.

## 12. Audit events (partly implemented)

**Implemented:** an `authz_decision` log event for denials and would-be denials only, with
`principal_id`, `permission`, `route`, `outcome`, `reason` and `mode`. It has no `tenant_id`,
client IP or explicit correlation id, and allowed state changes are not recorded. Key
lifecycle events and durable storage are **PLANNED**. The full target:

`authz_decision`: `principal_id`, `tenant_id`, `permission`, route, outcome, reason,
resolved client IP, correlation id. Every denial and every allowed state change is recorded.
Key lifecycle: `api_key_created`, `rotated`, `revoked`, with actor and `key_id`. Never the
raw key or its digest. Durable audit storage is Task 8.

## 13. Secrets consumed

Through [SecretManager](SECRET_MANAGEMENT_ARCHITECTURE.md): `auth.jwt` reads `SECRET_KEY`;
`auth.bootstrap` reads `AUTH_USERS` and `API_KEYS`. API key records are not "secrets" in
that sense: only digests are stored, in MongoDB.

## 14. Blueprint and status

| Step | Change | Files | Status |
|---|---|---|---|
| 1 | `is_allowed` evaluation with scope narrowing; correct the "salted" docstring | `security/auth.py`, `tests/unit/test_authorization_evaluation.py` | see [docs/historical/project_status/IMPLEMENTATION_STATUS.md](../historical/project_status/IMPLEMENTATION_STATUS.md) |
| 2 | full permission vocabulary, `operator` role, `require_permission`, route inventory test, `AUTHZ_MODE` (after D1, D2) | `security/`, `api/v1/endpoints/*`, `user_repository` | IMPLEMENTED, TESTED (`tests/unit/test_authorization_enforcement.py`), not independently verified; enforcement off by default except API-key management |
| 3 | refresh reloads roles | `security/auth.py` | PLANNED |
| 4 | API key repository, rotation, management routes | `security/api_keys*.py`, endpoint | IMPLEMENTED, TESTED, independently verified in Phase 5 closure (scopes persisted **and enforced** on every route, unknown scopes rejected with 422; atomic revoke and usage writes; UTC-normalized Mongo dates; Mongo round trip; report-mode enforcement) |
| 5 | `tenant_id`, repository filters, backfill | repositories, job records | PLANNED |
| 6 | remote SDK client | `sdk/client.py` | IMPLEMENTED, TESTED (mutation-refresh safety, Retry-After) |

**After step 2, authorization is still not enforced by default** (`report`); only
`AUTHZ_MODE=enforce` returns 403. Exceptions, enforced even under `report`:
API-key management routes (`apikey:manage`), and any permission outside an API
key's own `scopes` (scopes are an explicit restriction chosen by the key's
issuer, not part of the role rollout; logged with `reason=outside_key_scope`).

Order: 2 before 4 (management routes need `apikey:manage`); 4 and the shared job store
before 5 is complete; 6 after 2.

Security acceptance:

- Every protected route declares a permission; the inventory test fails otherwise.
- For each matrix row, one allowed and one denied role, for both JWT and API key.
- Scopes never add a permission; empty scopes deny everything; unknown role denies.
- An API key cannot manage keys; a creator cannot grant more than they hold.
- A revoked key fails on a second instance sharing the store.
- Tenant A receives 404 for tenant B's ids and never sees them in lists or aggregates.
- Existing JWT, revocation and fail-closed tests pass unchanged.

Integration acceptance: the web console works for an admin and an analyst, and shows a
clear message on 403.

## 15. Revisit when

An external identity provider (OIDC, SAML) is required: add it as another way to produce a
`Principal`, not a parallel system. Custom per-tenant roles or attribute rules are required:
reassess the static role map before adopting a policy engine.
