# Horizontal Scaling Architecture (Phase 2, Task 6)

Companion to [PHASE_2_ENTERPRISE_ARCHITECTURE.md](PHASE_2_ENTERPRISE_ARCHITECTURE.md).
**Everything in this document is PLANNED unless it appears in section 2 as already shared.
No code for it is part of this change.**

## 1. Requirements and assumptions

- Run several identical API instances behind a load balancer with the same security
  behaviour as one.
- Losing an instance must not lose accepted jobs or weaken revocation or rate limits.
- The single-process, local deployment keeps working with no new infrastructure.

Assumptions, not measurements: a few API instances, low job volume (minutes-long CPU
jobs), request rates that one MongoDB deployment can serve. No load test has been run, so
this document gives no capacity figures.

## 2. State inventory

**The API must not be scaled beyond one process today.**

| State | Where | Effect with N instances | Plan |
|---|---|---|---|
| Token revocation | MongoDB, TTL index, fail-closed | correct | keep |
| Registered users | MongoDB | correct | keep |
| Analysis history | MongoDB repository | correct | add tenant scope (Task 2) |
| JWT signing key | configuration | correct only if identical everywhere | secrets provider |
| API and login rate limits | per-process memory | limits multiply by N, including login attempts | shared counter (section 4) |
| Jobs | memory, then `<id>.job.json` on local disk | status polls miss on other instances; running jobs lost on exit | shared job store (section 5) |
| API keys | memory, bootstrap from env | env keys agree; generated keys do not | Task 2 repository |
| Role assignments in `AuthorizationService` | memory | unused by the API | evaluate from `Principal.roles` |
| Datasets, models, reports, training output | local filesystem | instances see different files | shared volume (section 6) |
| Metrics | per process | each instance reports itself | scrape every instance and aggregate |
| Health cache (5 s) | memory | harmless | keep |

Related findings from reading the code:

- Jobs run on the event loop's **default** thread pool (`run_in_executor(None, ...)`),
  which `asyncio.to_thread` also uses. Enough long jobs can delay unrelated work.
- `JobRunner.get` and `list` look only at the top level of each artifact root. Jobs whose
  `output_dir` is a subdirectory (dataset preparation, evaluation) are likely not found
  after a restart. Found by reading the code; **not reproduced with a test**.
- A MongoDB failure at startup only logs a warning.
- `api/realtime` has no importer or endpoint, and refers to a `Job.owner` that does not
  exist. It must not be treated as a working event channel.

## 3. Target topology

```mermaid
flowchart LR
    LB[Load balancer / trusted proxy] --> A1[API 1]
    LB --> A2[API 2]
    A1 --> M[(MongoDB replica set<br/>users, history, revocations,<br/>api keys, rate counters, jobs)]
    A2 --> M
    W1[Worker 1] --> M
    W2[Worker N] --> M
    A1 --- V[(Shared artifact volume)]
    A2 --- V
    W1 --- V
    W2 --- V
    A1 -.-> SM[Secrets provider]
    W1 -.-> SM
```

API and workers are the same image with different commands. Local development runs the
worker inside the API process, which is today's behaviour behind the same job contract.

### Infrastructure: necessary and optional

| Component | Verdict | Reason |
|---|---|---|
| MongoDB (replica set in production) | **necessary**, already used | atomic single-document updates cover leases and counters; TTL indexes cover expiry |
| Shared artifact storage | **necessary** for more than one host | jobs write files other instances read |
| Redis | optional, not now | adopt if measured rate-limit latency or write load on MongoDB is a problem |
| Message broker (RabbitMQ, Kafka, cloud queue) | not justified | low job volume; polling a job collection is enough. Revisit for high throughput, fan-out or event streaming |
| Celery or similar | not justified | would require a broker and replace working job code |
| Object storage (S3-compatible) | optional, later | when a shared volume is unavailable or too costly |
| Kubernetes | future target | the design must not require it |

## 4. Distributed rate limiting

Keep `RateLimitService`'s call surface (`check_rate_limit`, `retry_after`) and the client
IP resolver. The in-memory implementation stays the default for a single process; a MongoDB
implementation is selected explicitly.

- One document per `(key, window_start)`, atomic upsert with `$inc`, TTL index for cleanup.
- Use a sliding-window counter (current window plus a weighted previous window). It is an
  approximation of today's exact log; a plain fixed window would allow about twice the limit
  at a boundary.
- Time comes from one source (the database server), so instance clock skew does not move
  windows.
- Store failure: **fail closed with 503** for both limiters, never a silent switch to local
  counters. The cost is that a database outage stops limited routes.
- Keys include the tenant or principal once those exist. Login keys keep IP and username.
- This also removes the current never-evicted empty buckets in shared mode (the in-memory
  eviction fix is a separate Task 5 item).

## 5. Background jobs

### Contract change

Today `submit` takes a Python closure, which cannot be moved to another process. Jobs
become data: a `kind` that maps to a registered handler, plus validated JSON parameters.
Parameters never contain secrets; a worker reads `HF_TOKEN` and similar through
`SecretManager`.

Record (collection `jobs`):

```text
job_id (full UUID), tenant_id, submitted_by, kind, params, status,
attempts, max_attempts, lease_owner, lease_expires_at, heartbeat_at, timeout_seconds,
idempotency_key, correlation_id, progress[], result, error_code, error_message,
created_at, started_at, finished_at
```

Existing API fields keep their names and status values (`queued`, `running`, `succeeded`,
`failed`).

### Flow

```mermaid
sequenceDiagram
    participant C as Client
    participant A as API
    participant J as jobs collection
    participant W as Worker
    C->>A: POST job (Idempotency-Key)
    A->>J: insert queued (unique per principal + key)
    A-->>C: job_id
    W->>J: atomic claim: queued, or running with expired lease
    loop while running
        W->>J: heartbeat, extend lease (where lease_owner = me)
    end
    W->>J: finish (where lease_owner = me)
    C->>A: GET job (any instance)
    A->>J: read, filtered by tenant
```

### Rules

- **Delivery is at least once.** A handler can run twice (a paused worker loses its lease
  and another takes over). Each attempt writes to its own directory, and the result is
  published only by the worker that still owns the lease. A heartbeat that finds the lease
  gone must stop the work.
- **Idempotency:** a unique index on `(submitted_by, idempotency_key)`. A repeat with the
  same parameters returns the first job; with different parameters it returns 409. Without a
  key, behaviour is as today.
- **Retries:** only for errors a handler marks retryable (network, storage), with capped
  exponential backoff and jitter. Validation and security errors never retry. Proposed
  maximum attempts: dataset preparation 3, scan 2, training and evaluation 1 until a retry
  is shown to be safe. Training uses the existing `--resume` checkpoint support only after
  that path is tested for this use.
- **Exhausted jobs** stay `failed` with attempts recorded; the collection serves as the
  dead-letter list.
- **Timeouts:** Python cannot stop a running thread. A real timeout or cancellation of a
  CPU job requires running it in a child process that can be terminated. Until then a
  timeout only marks the job and withholds its result.
- **Errors:** clients get a stable code and a sanitised message; today `str(exc)` is
  returned. Details stay in server logs.
- **Concurrency:** workers use their own bounded executor, with a per-kind limit.

## 6. Artifacts

First step: all instances and workers mount one shared volume at `QGUARDIAN_ARTIFACTS_DIR`.
Writes go to a temporary path and are renamed into place; check the chosen filesystem's
rename guarantees. Model files are loaded read-only and identified by version, so instances
can be checked for running the same model. Record the detector and model versions in each
analysis result so that mixed versions during a rollout are visible.

An object-storage adapter is introduced only when a second backend is actually needed.

## 7. Configuration and secrets

All instances get the same configuration. Secrets come from the
[secrets provider](SECRET_MANAGEMENT_ARCHITECTURE.md). During `SECRET_KEY` rotation, every
instance must accept the new key before any instance signs with it (needs the planned key
ring). Behind a load balancer, `RATE_LIMIT_TRUSTED_PROXIES` must list its addresses, or all
clients share one rate-limit identity. This has not been verified on a real deployment.

Planned settings: `RATE_LIMIT_BACKEND=memory|mongodb`, `JOBS_BACKEND=local|mongodb`.
Unknown values fail startup.

## 8. Health, readiness, shutdown

| Endpoint | Meaning | Checks |
|---|---|---|
| `GET /api/v1/health` | unchanged for compatibility (always 200) | as today; stop returning exception text (Task 5) |
| `GET /api/v1/health/live` (planned) | process can serve | none external, so a database outage does not restart every instance |
| `GET /api/v1/health/ready` (planned) | send traffic here | MongoDB ping with timeout, required secrets, indexes, not draining; 503 otherwise |

Readiness responses name failed components without error text.

Graceful shutdown, in order: mark draining (readiness 503) → stop claiming jobs → finish
in-flight requests within a grace period → let short jobs finish; for others, release the
lease so another worker may retry where attempts remain, otherwise mark failed → close the
secret manager and database. The grace period must exceed Uvicorn's graceful-shutdown
timeout and fit within the platform's kill timeout. Current shutdown behaviour with a
running job has not been tested.

## 9. Failure handling

| Failure | Behaviour |
|---|---|
| MongoDB down | JWT requests 503 (as today for revocation); limited routes 503; no new jobs; readiness fails; liveness passes |
| MongoDB primary election | bounded retry of idempotent operations only |
| API instance dies | load balancer removes it; jobs are unaffected once workers use leases |
| Worker dies | lease expires; job is retried or failed |
| Network partition of a worker | it cannot heartbeat, must stop, and cannot publish a result |
| Artifact volume down | readiness fails for components that need it |
| Secrets provider down | fails closed once the cache expires |

Production MongoDB needs authentication, TLS and a replica set with majority writes for
revocation, jobs and keys. The compose file is a development setup and provides none of
these.

## 10. Observability

Add an instance id to logs and metrics; propagate the correlation id into job records and
workers (bound the length of a client-supplied id first, a Task 5 item). Needed signals:
queue depth and oldest queued age, job duration and outcome by kind, lease takeovers,
rate-limit store latency and errors, readiness state. `/metrics` must not be publicly
reachable.

## 11. Blueprint

| Step | Change | Reuse / modify / create | Depends on |
|---|---|---|---|
| 1 | fix post-restart job lookup (test first) | modify `job_runner.py` | none |
| 2 | live and ready endpoints; production start-up checks | modify `health.py`, `app.py` | secrets wiring |
| 3 | MongoDB rate limiter | modify `RateLimitService` callers; create second implementation | none |
| 4 | job data contract and handler registry, still in process | modify `job_runner.py` and the three job services | job ownership from Task 2 |
| 5 | MongoDB job store with leases, heartbeat, idempotency | create repository next to existing ones | 4 |
| 6 | worker command and graceful drain | create worker entry point | 5 |
| 7 | shared artifact volume, deployment manifests | compose, guides | 6 |

No interface is added before step 3 or 5 supplies its second implementation.

Migration: old `.job.json` records stay readable in `local` mode; importing them into the
job collection is optional and one-way. New collections and indexes only; no change to
existing documents.

Tests: integration tests against a **disposable** MongoDB, with two app instances sharing
one database.

Security acceptance: the login limit holds across two instances; limiter store failure
returns 503; logout on one instance is rejected by the other; a stale worker cannot publish
a result; job reads are tenant filtered; job records and errors contain no secrets.

Integration acceptance: kill a worker mid-job and observe recovery or a clean failure;
submit on one instance and read on another; repeated idempotency key creates one job;
readiness fails and recovers with MongoDB; single-process local setup needs nothing new.

## 12. Trade-offs and what to revisit

| Choice | Gain | Cost | Revisit when |
|---|---|---|---|
| MongoDB for queue and counters | no new service | polling delay, extra write load | measured latency or load is too high |
| Fail-closed limiter | no unlimited login attempts | availability tied to MongoDB | an owner accepts a different policy for non-auth routes |
| At-least-once jobs | simple recovery | handlers must tolerate re-runs | never assume exactly once |
| Shared volume | no code change in artifact readers | ties deployment to a shared filesystem | multi-region or serverless deployment |
