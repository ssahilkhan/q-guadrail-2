# Secret Management Architecture (Phase 2, Task 3)

Companion to [PHASE_2_ENTERPRISE_ARCHITECTURE.md](PHASE_2_ENTERPRISE_ARCHITECTURE.md).
Section 12 states what is implemented and what is only designed.

## 1. Requirements

- One interface through which platform code obtains secrets.
- An environment provider for local development and simple deployments.
- Room for Vault, AWS Secrets Manager, Azure Key Vault and Google Secret Manager as
  optional adapters. None of these is integrated today.
- Expiry, refresh and rotation; per-consumer access rules; an audit record for each access.
- Errors and logs never contain secret values. No insecure fallback.
- Provider selection is explicit and injectable.

Constraints from the code: `JWTService` is built synchronously; Hugging Face downloads run
in worker threads; `HF_TOKEN` is optional; `SecuritySettings` already rejects the placeholder
`SECRET_KEY` in production.

## 2. State before the wiring (design baseline)

`SECRET_KEY`, `MONGODB_URL`, `AUTH_USERS`, `API_KEYS` and `HF_TOKEN` consumers now go
through the manager (section 12). Two direct settings reads remain:
`api/services/analysis.py` status output (redacted URL, boolean for the key) and
`scripts/ci_init_db.py` (`AUTH_USERS`). The table below is the earlier state.

| Secret | Read then by | Mechanism |
|---|---|---|
| `SECRET_KEY` | `security/auth.py` (`JWTService`), `ensure_production_secret` | `SecuritySettings.secret_key`, plain `str` |
| `MONGODB_URL` (may embed a password) | `database/client.py` | `DatabaseSettings`; redacted in connect logs |
| `AUTH_USERS` (bcrypt hashes) | `AuthenticationService._load_users_from_env` | `os.getenv` |
| `API_KEYS` (raw or `sha256:` form; absent from `.env.example`) | `APIKeyService` | `os.getenv` |
| `HF_TOKEN` | `api/services/dataset_service.py`, `api/services/training_service.py`, `ml/datasets/auth.py`, `ml/datasets/huggingface_loader.py`, `cli.py` | `os.environ`; `--hf-token` in the CLI |
| Prometheus basic-auth password | `observability/integrations/prometheus.py` | constructor argument |
| IBM Quantum token | `quantum/backends/qiskit_backend.py` | `provider_options["token"]` or argument |

There is no shared secret interface, no expiry or rotation, no access audit and no log
redaction processor. No secret is stored in MongoDB in plaintext.

`SECRET_KEY`, `MONGODB_URL` and other settings can come from `.env` (pydantic-settings
reads it). Consumers using `os.environ` do not see `.env`. A migration must keep each
secret's current sources.

## 3. Components

```mermaid
flowchart LR
    subgraph Consumers
        JWT[auth.jwt]
        DB[database.mongo]
        HF[ml.datasets]
        QC["quantum.ibm (PLANNED)"]
    end
    subgraph secret_management
        M[SecretManager<br/>grants, cache, expiry, audit]
        F[build_secret_provider]
        P{{SecretProvider protocol}}
        E[EnvironmentSecretProvider]
    end
    V[Vault / AWS / Azure / GCP adapters<br/>PLANNED]
    A[(audit sink: structlog by default)]
    Consumers -->|get name, consumer| M
    M --> P
    P --> E
    P -.-> V
    F --> P
    M --> A
```

| Module (`src/q_guardian/secret_management/`) | Responsibility |
|---|---|
| `types.py` | `Secret` (value held as pydantic `SecretStr`), `SecretAuditEvent` |
| `errors.py` | Error hierarchy built on `ApplicationError` |
| `provider.py` | `SecretProvider` protocol |
| `env.py` | `EnvironmentSecretProvider` |
| `manager.py` | `SecretManager`: access rules, cache, expiry, audit, startup check |
| `factory.py` | Explicit provider selection from `SecretSettings` |

The package is not named `secrets`, which would shadow the standard library when
`src/q_guardian` is on `sys.path`. It imports only `exceptions`, `config`, Pydantic and
structlog, so any layer can use it without a cycle.

## 4. Interfaces

```python
@dataclass(frozen=True)
class Secret:
    name: str
    value: SecretStr
    version: str | None = None
    expires_at: datetime | None = None   # timezone-aware

class SecretProvider(Protocol):
    name: str
    def fetch(self, name: str) -> Secret: ...   # SecretNotFoundError / SecretProviderError
    def close(self) -> None: ...

class SecretManager:
    def __init__(self, provider, *, grants: Mapping[str, Collection[str]],
                 cache_ttl_seconds: float = 300, audit_sink=log_audit_event, clock=utcnow): ...
    def get(self, name: str, *, consumer: str) -> Secret: ...
    def get_optional(self, name: str, *, consumer: str) -> Secret | None: ...
    def require(self, requirements: Collection[tuple[str, str]]) -> None: ...  # (name, consumer)
    def invalidate(self, name: str | None = None) -> None: ...
    def close(self) -> None: ...
```

Decisions:

- **Synchronous contract.** Existing consumers are synchronous and the common vendor SDKs
  are blocking. Async callers use `await asyncio.to_thread(manager.get, ...)`. Cost: an
  async-native adapter needs a wrapper. Revisit if a provider is called per request.
- **Read-only.** There is no `set_secret` or `list_secrets` (the earlier TODO sketch had
  both). The application only consumes secrets; creating and rotating them belongs to the
  vendor's tooling and IAM. This removes write permission from the application identity.
- **`SecretStr` instead of a new wrapper.** It already redacts `repr` and serialisation.
  Callers unwrap with `get_secret_value()` at the point of use and do not keep copies.

## 5. Retrieval flow

```mermaid
sequenceDiagram
    participant C as Consumer
    participant M as SecretManager
    participant P as Provider
    participant A as Audit sink
    C->>M: get(name, consumer)
    alt consumer not granted name
        M->>A: denied
        M-->>C: SecretAccessDeniedError
    else granted
        alt cache fresh and secret not expired
            M->>A: granted (cached)
            M-->>C: Secret
        else
            M->>P: fetch(name)
            alt not found / provider failure / expired
                M->>A: not_found / error / expired
                M-->>C: typed error, no value, no vendor message
            else
                M->>A: granted (rotated=true if value or version changed)
                M-->>C: Secret
            end
        end
    end
```

## 6. Access control

`grants` maps a consumer label to the secret names it may read. Anything not listed is
denied. This limits mistakes and makes audit records attributable. **It is not a security
boundary between pieces of code in the same process**: any in-process code, including a
plugin, can read `os.environ`. The real boundary is the vendor IAM policy on the process's
workload identity, plus separate processes for components that must not share secrets.

Grants. `auth.jwt`, `auth.bootstrap`, `database.mongo` and `ml.datasets` are implemented in
`secret_management/wiring.py` (`GRANTS`); the `quantum.ibm` and `coordination` rows are
**PLANNED**:

| Consumer | Secrets |
|---|---|
| `auth.jwt` | `SECRET_KEY` |
| `auth.bootstrap` | `AUTH_USERS`, `API_KEYS` |
| `database.mongo` | `MONGODB_URL` |
| `ml.datasets` | `HF_TOKEN` (optional) |
| `quantum.ibm` | `IBM_QUANTUM_TOKEN` (optional) |
| `coordination` | `REDIS_URL` (only if Redis is adopted) |

## 7. Audit logging

Each `get` and `require` check emits one `SecretAuditEvent`: `secret_name`, `consumer`,
`provider`, `outcome` (`granted`, `denied`, `not_found`, `expired`, `error`), `cached`,
`rotated`, `version`, timestamp. No value, length or hash is recorded (a hash of a
low-entropy secret can be brute-forced).

If the audit sink raises, the secret is **not** released (`SecretAuditError`): sensitive
access must be recorded. The default sink writes to structlog. Durable, tamper-evident
audit storage is planned with the platform audit trail (Task 8); stdout logs are not that.

A log redaction processor (keys matching `secret|token|password|api_key|authorization`,
and URL userinfo) is **planned** as defence in depth. It does not replace "never pass a
value to a logger".

## 8. Expiry, refresh, rotation

- A cached entry is served only while it is younger than `cache_ttl_seconds` **and** before
  `expires_at`. `cache_ttl_seconds = 0` disables caching.
- If a refresh fails, the call fails. A stale value is never served: a revoked credential
  must not survive because the provider is unreachable. Cost: a provider outage longer than
  the TTL stops operations that need a refresh. A bounded stale window, if ever needed,
  must be an explicit per-secret setting.
- A provider response that is already expired raises `SecretExpiredError`.
- `invalidate(name)` forces the next read to refetch, for an operator action or after a
  downstream authentication failure.
- `rotated=true` in the audit event reports a changed value or version at refresh.

Rotation only takes effect where the consumer re-reads the secret:

| Secret | What rotation needs | Status |
|---|---|---|
| `HF_TOKEN` | read through the secret manager (migrated) | follows from migration |
| IBM token | not migrated: still taken from `provider_options` | **PLANNED** |
| `MONGODB_URL` | new client, drain the old one; or restart | restart for now |
| `SECRET_KEY` | `kid` header plus a key ring: sign with current, verify with current and previous until the longest refresh lifetime has passed | PLANNED. Replacing the key today invalidates every issued token |
| API keys | overlapping keys with expiry | see the SDK authorization design |

The environment provider cannot observe external rotation: a process's environment is
fixed once started. Rotating with it means restarting.

## 9. Failure handling and errors

| Error | HTTP | When |
|---|---|---|
| `SecretNotFoundError` | 503 | provider has no value (empty counts as missing) |
| `SecretAccessDeniedError` | 403 | no grant |
| `SecretExpiredError` | 503 | returned secret is expired |
| `SecretProviderError` | 503 | backend failure; vendor exception suppressed with `from None` |
| `SecretAuditError` | 503 | audit sink failed |
| `SecretConfigurationError` | 500 | bad or planned provider name, or startup check failed |

`get_optional` returns `None` **only** for not-found. Outage, denial and expiry still raise,
so an unreachable vault is never mistaken for "no token configured". Vendor exception text
is discarded because SDK errors can quote request bodies. Adapters must set their own
connect and read timeouts and a bounded retry count.

## 10. Configuration and startup checks

| Variable | Default | Meaning |
|---|---|---|
| `SECRETS_PROVIDER` | unset | `env`. Unset means `env` outside production; **production must set it** |
| `SECRETS_CACHE_TTL_SECONDS` | 300 | 0 disables caching |

`vault`, `aws-secrets-manager`, `azure-key-vault` and `gcp-secret-manager` are recognised as
planned names and fail with "not implemented". Unknown names fail. There is no fallback to
another provider.

At startup the composition root calls `require()` with the secrets this deployment needs.
All missing names are reported in one error. The application must then refuse to start in
production. The existing placeholder rule for `SECRET_KEY` stays.

**Migration:** wiring this into startup makes `SECRETS_PROVIDER=env` mandatory in
production, so `render.yaml` and the deployment guides must change in the same commit.

Local development keeps `.env` (git-ignored). The composition root passes the environment
provider `{**dotenv_values(".env"), **os.environ}` so that the process environment wins and
`.env` keeps working (`python-dotenv` arrives with pydantic-settings). The provider reads
only the mapping it is given.

## 11. Future adapters

| Adapter | Optional extra | Identity | Notes |
|---|---|---|---|
| Vault | `hvac` | Kubernetes or AppRole auth | lease renewal; KV v2 versions |
| AWS Secrets Manager | `boto3` | IAM role | `VersionId`; rotation by Lambda |
| Azure Key Vault | `azure-keyvault-secrets`, `azure-identity` | managed identity | `expires_on` maps to `expires_at` |
| Google Secret Manager | `google-cloud-secret-manager` | workload identity | numbered versions |

Bootstrap credentials must come from workload identity, not from another stored secret.
An adapter is done only after tests against the real service or the vendor's official
emulator. Container-mounted secret files (Docker, Kubernetes, Vault Agent) would need a
small file provider; it is the cheapest first production adapter and needs no vendor SDK.

## 12. Implementation blueprint and status

Dependency order:

1. **Package and tests:** the files in section 3, `SecretSettings`.

   Steps 1-4 are IMPLEMENTED and TESTED, **not independently verified**. The log redaction
   processor, JWT key ring and external provider adapter are still PLANNED.
2. Composition root: build one manager in the FastAPI lifespan and the CLI; `require()`;
   `close()` on shutdown. Update `render.yaml`, `.env.example`, compose file, guides.
3. Migrate `ml.datasets` (lowest risk): one resolver replaces the five `HF_TOKEN` reads.
   `--hf-token` and its present precedence must keep working.
4. Migrate `database.mongo`, then `auth.bootstrap`, then `auth.jwt`, each with regression
   tests. `JWTService(secret_key=...)` is already injectable, so no auth logic changes.
5. Redaction processor.
6. JWT key ring. 7. First real external adapter, when a deployment needs one.

No database change or data migration.

Tests: `tests/unit/test_secret_management.py`.

Security acceptance:

- No secret value appears in `repr`, `str`, error messages, exception chains or audit events.
- Ungranted consumer is denied, and the denial is audited.
- Provider failure after TTL does not return the cached value.
- Audit sink failure withholds the secret.
- Planned and unknown providers fail; production without `SECRETS_PROVIDER` fails.
- `get_optional` raises on provider failure.

Integration acceptance (steps 2-4): existing auth, revocation and dataset tests pass
unchanged; startup with a missing required secret exits non-zero in production; `.env`-only
local setup still works.

| Item | Status |
|---|---|
| Interface, env provider, manager, factory, settings, errors | see [docs/historical/project_status/IMPLEMENTATION_STATUS.md](../historical/project_status/IMPLEMENTATION_STATUS.md) |
| Startup wiring (lifespan, CLI) and consumer migration, steps 2-4 | IMPLEMENTED and tested (`tests/unit/test_secret_wiring.py`); not independently verified. The env provider's cache TTL is forced to 0, and it does not observe rotation made outside the process |
| Redaction | PARTIAL: targeted (settings `repr` and validation errors, database health, startup logs). The general log processor of step 5 is PLANNED; other `str(exc)` log sites are not scrubbed |
| JWT key ring, durable audit store | PLANNED |
| Vault, AWS, Azure, Google adapters, file provider | PLANNED, not integrated |

## 13. Revisit when

A provider is read on a request path (consider async and single-flight refresh); multiple
tenants need their own credentials (names must become tenant-scoped and grants must check
the tenant); a compliance requirement needs tamper-evident audit.
