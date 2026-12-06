# Phase 2 Enterprise Architecture

The umbrella design for secret management (Task 3), SDK authentication and authorization
(Task 2), horizontal scaling (Task 6) and the quantum tracks.

| Document | Covers |
|---|---|
| [SECRET_MANAGEMENT_ARCHITECTURE.md](SECRET_MANAGEMENT_ARCHITECTURE.md) | secret provider contracts, retrieval, rotation, audit |
| [SDK_AUTHORIZATION_ARCHITECTURE.md](SDK_AUTHORIZATION_ARCHITECTURE.md) | identity, permissions, API keys, tenant isolation, SDK |
| [HORIZONTAL_SCALING_ARCHITECTURE.md](HORIZONTAL_SCALING_ARCHITECTURE.md) | shared state, rate limiting, jobs, health, shutdown |
| [QUANTUM_ARCHITECTURE_INTEGRATION.md](QUANTUM_ARCHITECTURE_INTEGRATION.md) | quantum backends, QML research, post-quantum cryptography |

**Status labels.** A design in these documents is PLANNED unless
[docs/historical/project_status/IMPLEMENTATION_STATUS.md](../historical/project_status/IMPLEMENTATION_STATUS.md) says otherwise. That file is the
only record of what is implemented, tested or verified. The findings below come from
reading the code; they were not all reproduced with tests.

## 1. Requirements, constraints and assumptions

Functional: two products on one security engine; provider-based secrets; one identity system
with enforced, tenant-aware authorization; several API instances that behave like one;
quantum capabilities kept as optional, honest components.

Non-functional: fail closed on security decisions; no plaintext secrets in storage or logs;
existing REST API, JWT, revocation and single-process local setup keep working.

Constraints: FastAPI, Pydantic v2, MongoDB, Python 3.12 or later. The four security commits
(`13ec804`, `041063a`, `6bd22c6`, `dc3b30c`) are not to be weakened. No new infrastructure
without a stated need.

Assumptions, not measurements: a few API instances, low volume of CPU-bound jobs, one
MongoDB deployment. No load test has been run.

## 2. What exists today

The design starts from these facts.

- **The live detection path** is `api/services/analysis.py` (`AnalysisService`): rules and
  extracted features, an optional ML plugin or hybrid-evaluator model, then a decision. The
  optional quantum signal arrives through `evaluation/pipeline.py` and uses a local
  simulator.
- **`sdk/guardian.py` (`Guardian`)** is an in-process plugin facade. It imports no detection,
  ML or quantum module; those arrive as plugins. `pyproject.toml` declares no plugin entry
  points. Plugin exceptions in `scan_prompt`, `monitor`, `calculate_risk` and
  `enforce_policy` are logged and dropped from the result, so a failed check can look like
  "no finding". Treat this as a fail-open risk until results report failures.
- **Risk, policy and response packages** exist, but `api/` and `sdk/` do not import them.
- **Some existing code reports success without doing anything:** notification channels and
  SOAR integrations in `response/` report `sent` with no network I/O, and
  `WebhookResponder` in `risk/actions/` is a placeholder that returns success. None of these
  may be presented as working enforcement.
- **Framework adapters** raise `NotImplementedError` in their core methods.
- **Authentication works** (JWT with fail-closed revocation, API keys from configuration).
  **Authorization is not enforced on any route**, and there is no tenant concept.
- **The API cannot yet run as more than one process**; see the
  [state inventory](HORIZONTAL_SCALING_ARCHITECTURE.md#2-state-inventory).

## 3. Two products, one engine

```mermaid
flowchart TB
    subgraph OSS[Open-source framework]
        SDKL[Python SDK, in process]
        SDKR[Remote SDK client, planned]
        REST[REST API]
    end
    subgraph ENT[Enterprise platform, mostly planned]
        DASH[Central dashboard]
        TEN[Tenants and policy management]
        OPS[Audit, monitoring, distributed deployment]
    end
    subgraph CORE[Shared security engine]
        DET[Detection: rules, features, ML]
        FUS[Fusion]
        DEC[Risk and decision]
        ENF[Enforcement]
    end
    SDKR --> REST
    DASH --> REST
    TEN --> REST
    OPS --> REST
    REST --> CORE
    SDKL -.plugins.-> CORE
```

Rules:

1. There is one implementation each of detection, fusion, risk scoring and enforcement.
2. Enterprise features add identity, scope, persistence, management and operations around
   the engine. They do not branch the engine by edition.
3. Open-source use must not require MongoDB-backed enterprise features, a cloud vendor, or a
   quantum SDK to import.

### The gap to "one engine"

The engine's composition currently lives in `api/services/analysis.py`, which also imports
`api/services/research.py`. The in-process SDK therefore cannot reuse it without depending
on the API layer. The planned fix is to **move** that composition, not copy it, into a
module below both callers, with `AnalysisService` keeping persistence and API concerns. Do
this when the first second caller is built, with the current analysis tests passing before
and after. Until then the REST API is the supported route to the full engine, and the remote
SDK client reaches it that way.

Wiring the risk, policy and response packages into that path is separate work. It needs the
placeholder success paths removed or made to fail first.

## 4. Component responsibilities and module boundaries

| Component | Location | Responsibility | State |
|---|---|---|---|
| Transport | `api/` | HTTP, validation, wiring, error mapping | exists |
| Identity | `security/` | authentication, revocation, rate limits, client IP; authorization evaluation | exists; authorization not enforced |
| Secrets | `secret_management/` | fetch, cache, grant and audit secrets | see status file |
| Engine | rules and pipeline in `security/`, `ml/`, `quantum/fusion/`, `evaluation/pipeline.py` | detect, fuse, decide | exists |
| Risk, policy, response | `risk/`, `policy/`, `response/` | assessment, policy, actions | code present, not wired |
| Persistence | `database/` | repositories | exists; tenant scope planned |
| Jobs | `api/services/job_runner.py` | background work | in-process only |
| Observability | `logging/`, `observability/` | logs, metrics, traces | per process |
| SDK | `sdk/` | developer interface | in-process facade; remote client planned |

Dependency rules for new and changed code. These are targets; the whole repository has not
been checked against them.

- Domain and engine modules do not import `api/`.
- `secret_management/` imports only exceptions, configuration, Pydantic and structlog.
  Consumers receive a `SecretManager`; it never imports its consumers.
- `quantum/` may use secret management, never the reverse.
- Authorization rules are decided in `security/`; routes declare what they need and do not
  re-implement the rules.
- Infrastructure choices (MongoDB, a vendor secret store) sit behind an interface only once
  a second implementation or a test boundary needs it.

## 5. Data and control flow

Target for one request. Today the flow has authentication and rate limiting, then the
engine and history; the authorization and tenant steps are planned.

```mermaid
sequenceDiagram
    participant C as Client or SDK
    participant M as Middleware
    participant R as Route
    participant S as AnalysisService
    participant H as History repository
    C->>M: request with JWT or API key
    M->>M: resolve client IP, apply rate limit
    M->>R: forward
    R->>R: authenticate, check revocation (fail closed)
    R->>R: planned: require_permission(roles, scopes)
    R->>S: analyse (planned: with tenant from Principal)
    S->>S: rules, features, optional ML and quantum, decision
    S->>H: store (planned: tenant scoped)
    S-->>C: result
```

### Flow summaries

| Flow | Rule | Detail |
|---|---|---|
| Authentication | one system producing a `Principal` from a JWT or an API key; revocation that cannot be checked is a 503 | [authorization](SDK_AUTHORIZATION_ARCHITECTURE.md) |
| Authorization | permission granted by a role **and** within the credential's scopes; unknown denies; enforced at the route dependency | [authorization](SDK_AUTHORIZATION_ARCHITECTURE.md) |
| Tenant isolation | tenant comes from the authenticated identity, never from request input; every repository query filters by it; another tenant's id returns 404 | [authorization](SDK_AUTHORIZATION_ARCHITECTURE.md) |
| Secret retrieval | consumer asks by name; grant checked, cached within TTL and expiry, audited; no fallback | [secrets](SECRET_MANAGEMENT_ARCHITECTURE.md#5-retrieval-flow) |
| Distributed execution | jobs are data, claimed by lease, at-least-once, only the lease owner publishes | [scaling](HORIZONTAL_SCALING_ARCHITECTURE.md#5-background-jobs) |
| Quantum | optional signal; a quantum failure never lowers a classical finding; results say simulator or hardware | [quantum](QUANTUM_ARCHITECTURE_INTEGRATION.md) |

**Tenant isolation is not implemented. Describe the product as single-tenant until the
filters, backfill and cross-tenant tests exist.**

## 6. Security boundaries and decisions

Boundaries:

1. **Client to API:** untrusted. Authentication, rate limiting and validation apply.
   Forwarded headers count only from explicitly trusted proxies.
2. **API and workers to MongoDB, artifact volume and secrets provider:** production needs
   authentication and TLS. The compose file provides neither.
3. **Tenant to tenant:** an application-level boundary (planned), enforced in repositories.
4. **Inside one process:** not a boundary. Plugins and loaded model files run with the
   process's rights. Secret grants limit mistakes; they do not contain hostile code. Load
   only trusted plugins and model artifacts, since pickle-based models can execute code.

| Decision | Reason |
|---|---|
| Extend the existing JWT and API key services | a second identity system would diverge |
| Secrets are read-only through the application | writing and rotation belong to the secret store |
| No silent fallback for providers, limiters or hardware backends | a fallback hides loss of a security property |
| MongoDB first for shared counters and jobs | already required; see scaling trade-offs |
| Abstractions arrive with working code | an interface alone is not a capability |
| No custom cryptography | use standardised algorithms through maintained libraries |

## 7. Failure handling

| Failure | Required behaviour | Today |
|---|---|---|
| Revocation store unavailable | 503 | implemented |
| Secret provider or audit sink fails | secret withheld, 503 | see status file |
| Unknown role, permission or scope | deny | routes do not check permissions |
| Shared rate limiter unavailable | 503 | limiter is per process |
| Worker dies | lease expires, retry or fail | job is lost with the process |
| Optional ML or quantum component fails | classical result stands and the gap is visible | not verified in every path |
| `Guardian` plugin raises | the caller can see that the check failed | exception is logged and dropped |

## 8. Configuration, compatibility and migration

- New settings are optional locally and explicit in production. An unrecognised value fails
  startup.
- Planned settings: `SECRETS_PROVIDER`, `SECRETS_CACHE_TTL_SECONDS`, `AUTHZ_MODE`,
  `RATE_LIMIT_BACKEND`, `JOBS_BACKEND`, and the quantum backend limits.
- Secrets move one consumer at a time. `.env` keeps working locally because the composition
  root passes it to the environment provider.
- REST paths and response fields are preserved. New fields are additive.
- Existing credentials map to tenant `default` through a repeatable backfill, run before
  filters are enforced.
- Enforcing authorization **is** a breaking change; see decision D1.

### Decisions for the project owner

| Id | Question | Recommendation |
|---|---|---|
| D1 | How is authorization enforcement rolled out? | `AUTHZ_MODE`, default `enforce`, explicit `report` for one release |
| D2 | May `analyst` start evaluation jobs? | no |

Details are in the
[authorization document](SDK_AUTHORIZATION_ARCHITECTURE.md#7-permission-matrix-proposed). Neither
blocks secret management or the authorization evaluation function.

## 9. Dependency graph and sequence

"S", "A", "H" and "Q" are step numbers in the secrets, authorization, scaling and quantum
blueprints.

```mermaid
flowchart LR
    S1[S1 secret package] --> S24[S2-S4 wire consumers]
    S24 --> S57[S5-S7 redaction, key ring,<br/>first external provider]
    A1[A1 permission evaluation] --> A2[A2 enforce on routes<br/>needs D1, D2]
    A2 --> A4[A4 API key repository]
    A2 --> A6[A6 remote SDK client]
    S24 --> A4
    H13[H1-H3 job lookup, probes,<br/>shared limiter]
    S24 -->|probes only| H13
    A2 --> H4[H4 job data contract<br/>with job ownership]
    H4 --> H57[H5-H7 job store, workers,<br/>shared artifacts]
    A4 --> A5[A5 tenant isolation]
    H57 --> A5
    S24 --> Q6[Q A6 vendor token]
    Q15[Q A1-A5 correctness fixes] --> Q7[Q A7 IBM adapter]
    Q6 --> Q7
    H57 --> Q7
```

Recommended order:

1. Secret package (S1) and permission evaluation (A1): small, unwired, testable alone.
2. Quantum correctness fixes (Q A1-A5): independent, no external account.
3. Secret consumers (S2-S4).
4. Route enforcement (A2, A3), after D1 and D2.
5. Scaling steps H1-H3. H1 and H3 do not depend on the other tracks; H2 needs the secrets
   wiring (S2).
6. API keys (A4), job contract and shared jobs (H4-H7), then tenant isolation (A5).
7. Remote SDK client (A6), external secret provider (S7), IBM adapter (Q A7), PennyLane
   (Q A8).

Task-level order is therefore 3, then 2, then 6, with the independent steps above allowed
earlier. Task 6 also depends on open Task 5 items (limiter eviction, health error text,
public metrics, correlation id bounds, startup checks).

## 10. Implementation blueprint

Per-task files, database changes, tests and acceptance criteria are in each companion
document. New locations only:

```text
src/q_guardian/secret_management/   S1: types, errors, provider, env, manager, factory
src/q_guardian/security/            A1-A4: extend auth.py; API key repository (planned)
src/q_guardian/sdk/client.py        A6 (planned)
src/q_guardian/database/            H3, H5: limiter and job repositories (planned)
src/q_guardian/quantum/backends/    Q A1-A8: extend existing backends
```

A directory or file is created only by the step that gives it working behaviour.

Database changes (all PLANNED): collections `api_keys`, `jobs` and rate-limit counters;
`tenant_id` on tenant-owned documents with indexes. Secret management stores nothing.

## 11. Platform acceptance criteria

- The open-source setup starts with no new required service or vendor account.
- The REST API and the remote SDK reach the same engine; no detection, fusion, scoring or
  enforcement logic is duplicated.
- Every protected route declares a permission, checked by an inventory test.
- Cross-tenant tests cover reads, lists, aggregates, jobs and artifacts.
- No secret value appears in logs, errors, job records, configuration output or health
  responses, shown by tests with marker values.
- With two instances: login limits, logout and job status behave as with one.
- Tests that need MongoDB run against a disposable database and leave `q_guardian`
  unchanged.
- No result is labelled hardware, delivered or enforced unless that happened.
- A step is VERIFIED only after independent review.

## 12. Quantum preservation

Quantum stays part of the architecture in three separate tracks: backend adapters, QML
research and post-quantum cryptography. The existing simulator, feature maps, kernels, QSVM
and fusion code are kept. Phase 2 gives them their dependencies: vendor tokens through
secret management, long-running provider jobs through the shared job store, and audit
events. Research comparisons stay in Phase 5. No quantum advantage, hardware execution,
PennyLane support or post-quantum protection is claimed.

## 13. Trade-offs and what to revisit

| Choice | Gain | Cost | Revisit when |
|---|---|---|---|
| Design all tracks, build in small steps | no placeholder code | the platform stays single-tenant and single-process for now | each blueprint step lands |
| Move engine composition later | no churn before a second caller exists | in-process SDK lacks the full engine | SDK local mode is built |
| Modular monolith with a worker command | one codebase and image | components scale together | measured load needs separate services |
| Application-level tenant isolation | one database | a missed filter leaks data | a customer requires physical separation |
