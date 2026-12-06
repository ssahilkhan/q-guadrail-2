# Q-Guardian Implementation Status

*Last updated: 2026-11-29. In sections 2, 3 and 6, only Tasks 1, 2, 3 and 6 were re-checked against the code; the rest come from the first audit.*

Phase 2 architecture (design, not implementation) is in `docs/architecture/`:
`PHASE_2_ENTERPRISE_ARCHITECTURE.md`, `SECRET_MANAGEMENT_ARCHITECTURE.md`,
`SDK_AUTHORIZATION_ARCHITECTURE.md`, `HORIZONTAL_SCALING_ARCHITECTURE.md`,
`QUANTUM_ARCHITECTURE_INTEGRATION.md`.

States used for Phase 2: **PLANNED** (designed only), **IMPLEMENTED**, **TESTED**,
**VERIFIED** (independent OpenCode review only).

---

## 1. Existing Functionality

"Complete" below means the module's code is present. It does not mean each module was
verified end to end; see "Audit findings" for the limits.

### Core Framework (Modules 1-10) - code present
| Module | Name | Status | Key Components |
|--------|------|--------|----------------|
| 1 | Enterprise Foundation | ✅ Complete | FastAPI app factory, structured logging (structlog), DI, health checks, CORS |
| 2 | Framework Core | ✅ Complete | EventBus, PluginRegistry, HookManager, FrameworkStateMachine, FrameworkContext |
| 3 | Runtime Abstraction | ✅ Complete | Agent, AgentSession, SessionManager, RequestManager, ToolExecutionTracker, MemoryTracker |
| 4 | Prompt Security Engine | ✅ Complete | PromptNormalizer, PromptValidator, PromptFeatureExtractor, RuleEngine, SecurityDecisionEngine |
| 5 | Classical ML Security | ✅ Complete | IsolationForest, RandomForest, XGBoost, EnsembleDetector, ModelManager, InferenceEngine, ModelTrainer |
| 6 | Hybrid Quantum Intelligence | ✅ Complete | Phase 1: Backend mgmt, feature maps, kernel estimation; Phase 2: QSVM, kernel trainer, inference; Phase 3: HybridFusionEngine with 5 strategies |
| 7 | Risk & Decision Intelligence | ✅ Complete | RiskAssessmentEngine, ThreatScorer, TrustEngine, ConfidenceEngine, SeverityEngine, ExplanationEngine, ReasoningGraphBuilder |
| 8 | Advanced Policy Engine | ✅ Complete | AdvancedPolicyEngine, ConditionParser, PolicyRegistry, PolicyEvaluator, ConflictDetector, VersionManager, SimulationEngine, DSL Adapters (Rego, Cedar, YAML, JSON), RBACManager, PolicyComposer |
| 9 | Response & Recovery | ✅ Complete | ResponseEngine, OrchestrationEngine, RecoveryEngine, RollbackEngine, ApprovalEngine, PlaybookRegistry/Parser/Executor/Validator, QuarantineManager, EvidenceCollector, SOAR integrations |
| 10 | Observability & Operations | ✅ Complete | MetricsEngine, TraceEngine, AnalyticsEngine, AlertEngine, HealthEngine, Dashboard API, OpenTelemetry/Prometheus exporters |

### Additional Features (Verified)
| Feature | Status | Notes |
|---------|--------|-------|
| Embedding Pipeline (v1.1+) | ✅ Complete | Semantic embeddings (MiniLM/BGE/E5/hash), hybrid features, trainer adapters |
| Benchmark Platform (v1.1+) | ✅ Complete | Third-party datasets, K-fold CV, provider ablation, honest measurement |
| Training Pipeline (v1.2) | ✅ **Mostly Complete** | Dataset prep, leakage checks, reproducible training, CLI — **checkpoint recovery needs work** |
| Web Console UI | ✅ Complete | Dependency-free SPA at `/ui/` with Dashboard, Scanner, Detection, Pipeline, Rules, Models, Quantum, Training, Evaluation, Benchmarks, Audit, Config, Docs views |
| Explainable Demo | ✅ Complete | Terminal demo visualizing full pipeline (43 features → rule → ML → quantum → fusion) |
| Test suite | See section 4 | 3,587 tests collected (README says 2,755) |

### Audit findings

- The live API path (`api/services/analysis.py`) uses rules + features and an optional hybrid-evaluator model. `api/` and `sdk/` do not import the risk, policy, response, embeddings or observability packages.
- Framework adapters (generic, autogen, crewai, google_adk, openai_agents, semantic_kernel) raise `NotImplementedError` in their core methods.
- **Fake success in existing code:** `response/` notification channels and SOAR integrations report `sent` with no network I/O; `risk/actions/responders.py` `WebhookResponder` returns success as a placeholder.
- `embeddings/providers/cloud.py` is an explicit placeholder that raises.
- The Rego adapter is a regex parser of a simplified format, not OPA.
- Model artifacts are gitignored and excluded from the Docker image.
- No plugin entry points are declared in `pyproject.toml`, though the SDK `Guardian` relies on entry-point plugins.

---

## 2. Incomplete Functionality (Gap Analysis)

### TASK 1: Training Pipeline v1.2.0 - CHECKPOINT RECOVERY
| Component | Status | Gap |
|-----------|--------|-----|
| Dataset ingestion/validation | ✅ Done | |
| Dataset preprocessing | ✅ Done | |
| Dataset splitting | ✅ Done | |
| Train/val/test separation | ✅ Done | |
| Data leakage detection | ✅ Done | |
| Duplicate/contamination checks | ✅ Done | |
| Reproducible training config | ✅ Done | |
| Training orchestration | ✅ Done | |
| Model checkpoint saving | ✅ Done | |
| Checkpoint reload (`--resume`) | ✅ Implemented | Reloads a completed checkpoint and re-validates; committed `13ec804`; see section 4 |
| Training metrics | ✅ Done | |
| Evaluation metrics | ✅ Done | |
| Experiment metadata | ✅ Done | |
| Training logs | ✅ Done | |
| CLI integration | ✅ Done | |
| Mid-fit failure recovery | ❌ Not available | Checkpoints are written only after fitting |

### TASK 2: SDK Authentication & Authorization
| Component | Status | Gap |
|-----------|--------|-----|
| API key authentication | ❌ **Missing in SDK** | API has it; Guardian SDK trusts caller |
| Role-based access control | ❌ **Missing in SDK** | AuthService exists but not exposed in SDK |
| Permission checking | ❌ **Missing in SDK** | AuthorizationService exists but not in SDK |
| Secure token validation | ❌ **Missing in SDK** | JWTService exists but not in SDK |
| Configurable auth providers | ❌ **Missing in SDK** | |
| Identity/authorization interfaces | ❌ **Missing in SDK** | |
| Secure defaults | ❌ **Missing in SDK** | SDK has no auth concept |

Phase 2 state: IMPLEMENTED and TESTED, **not independently verified**.
`AuthorizationService.is_allowed(roles, permission, scopes=None)` (scopes only narrow; a bare
string raises `TypeError`) is now called by `require_permission` on the API routes, and
`validate_route_permissions` stops startup if an API route declares no permission. The default
`AUTHZ_MODE=report` only logs would-be denials: **it is not enforcement**. Only an explicit
`AUTHZ_MODE=enforce` returns 403. No startup warning is logged in report mode. The SDK still
has no authentication or authorization (table above). There is no tenant concept, no
production path to create or revoke API keys (only `API_KEYS`), and the API key digest is
unsalted SHA-256.

### TASK 3: Enterprise Secret Management
`src/q_guardian/secret_management/` is IMPLEMENTED and TESTED, **not independently
verified**, and is wired into the application (uncommitted): JWT signing, bootstrap
authentication (`AUTH_USERS`, `API_KEYS`), the MongoDB URL and `HF_TOKEN` read through it,
each with a default-deny grant (`secret_management/wiring.py`). Production startup requires
`SECRET_KEY` and `MONGODB_URL`; shutdown closes the provider and clears cached secrets,
although the pydantic settings cache still holds secret values. Only the environment provider
exists. Still read directly: `api/services/analysis.py` (status reporting) and
`scripts/ci_init_db.py`; the IBM token still comes from `provider_options`. There is no JWT
key ring, and log redaction is partial (`str(exc)` is still logged in repositories,
`token_blocklist` and `job_runner`).

| Component | State | Notes |
|-----------|-------|-------|
| Application consumers of environment secrets | IMPLEMENTED, TESTED | Four consumers read through the secret manager; direct reads remain (see above) |
| Provider contract | IMPLEMENTED, TESTED | Read-only `SecretProvider` protocol (`name`, `fetch`, `close`) |
| Environment provider | IMPLEMENTED, TESTED | Default outside production; production must select a provider explicitly |
| Access control | IMPLEMENTED, TESTED | Default-deny grants per consumer |
| Access and rotation audit events | IMPLEMENTED, TESTED | Default sink is the structured log; an audit failure fails the read |
| Expiry, cache refresh, rotation detection | IMPLEMENTED, TESTED | TTL cache, `invalidate`; no stale fallback |
| Provider selection config | IMPLEMENTED, TESTED | `SecretSettings` (`SECRETS_*`), not part of the composite settings; read when the secret manager is built; production startup checks use it |
| HashiCorp Vault, AWS, Azure, GCP | PLANNED | Selecting one fails with "planned but not implemented" |
| Rotation initiated by Q-Guardian, secret writes | Not designed in | The contract is read-only |

### TASK 4: Multi-Tenancy & Team Isolation
| Component | Status | Gap |
|-----------|--------|-----|
| Tenant identification | ❌ **Missing** | |
| Tenant-scoped authentication | ❌ **Missing** | |
| Tenant-scoped API resources | ❌ **Missing** | |
| Data isolation | ❌ **Missing** | |
| Team membership | ❌ **Missing** | |
| Role/permission isolation | ❌ **Missing** | |
| Tenant-aware audit logs | ❌ **Missing** | |
| Cross-tenant access prevention | ❌ **Missing** | |

### TASK 5: Production Deployment Hardening
| Component | Status | Gap |
|-----------|--------|-----|
| Structured logging | ✅ Done | structlog |
| Health endpoints | ✅ Done | `/api/v1/health` |
| Readiness endpoints | ⚠️ Partial | `/api/v1/health` covers both; no separate `/ready` |
| Liveness endpoints | ⚠️ Partial | Same as above |
| Graceful shutdown | ✅ Done | lifespan handler |
| Configuration validation | ✅ Done | pydantic-settings |
| Environment separation | ⚠️ Partial | settings.environment but no env-specific configs |
| Secure CORS | ✅ Done | security.cors module |
| Rate limiting | ✅ Done | RateLimitMiddleware |
| Request timeouts | ❌ **Missing** | No timeout middleware |
| Error handling | ✅ Done | Exception handlers |
| Database connection management | ✅ Done | MongoDB async client |
| Docker security improvements | ⚠️ Partial | Non-root user and HEALTHCHECK exist; no image scan |
| Production deployment config | ⚠️ Partial | render.yaml exists but incomplete |

### TASK 6: Horizontal Scaling & Worker Coordination
Design is PLANNED (`HORIZONTAL_SCALING_ARCHITECTURE.md`); no Task 6 code was written.
An earlier version of this table wrongly reported no job abstraction.

| Component | Status | Gap |
|-----------|--------|-----|
| Background worker abstraction | ⚠️ Partial | `api/services/job_runner.py` `JobRunner` runs jobs on the process's thread-pool executor; single process only |
| Distributed task execution | ❌ **Missing** | |
| Worker lifecycle management | ❌ **Missing** | |
| Job state tracking | ⚠️ Partial | Bounded in-memory records; finished jobs are written to `<job_id>.job.json` on local disk; running jobs are not recovered after a restart |
| Retry mechanisms | ❌ **Missing** | |
| Idempotency | ❌ **Missing** | |
| Failure recovery | ❌ **Missing** | |
| Task coordination | ❌ **Missing** | |
| Configurable queue backend | ❌ **Missing** | |

### TASK 7: Real Policy Engine Integration (OPA/Rego, Cedar)
| Component | Status | Gap |
|-----------|--------|-----|
| Policy loading | ✅ Done (format only) | DSL adapters convert formats |
| Policy validation | ✅ Done (format only) | |
| **Policy evaluation (OPA)** | ❌ **Missing** | No OPA engine integration; adapters only convert to internal format |
| **Policy evaluation (Cedar)** | ❌ **Missing** | No Cedar engine integration |
| Policy compilation | ❌ **Missing** | |
| Structured evaluation results | ✅ Done (internal) | |
| Error reporting | ✅ Done (internal) | |
| Policy versioning | ✅ Done (internal) | |
| Policy testing | ❌ **Missing** | |
| Secure execution | ❌ **Missing** | |

### TASK 8: Web Console Policy Authoring
| Component | Status | Gap |
|-----------|--------|-----|
| Policy creation | ❌ **Missing** | Console is read-only |
| Policy editing | ❌ **Missing** | |
| Policy validation | ❌ **Missing** | |
| Policy version management | ❌ **Missing** | |
| Playbook creation | ❌ **Missing** | |
| Playbook editing | ❌ **Missing** | |
| Playbook execution previews | ❌ **Missing** | |
| Permission-aware UI controls | ❌ **Missing** | |
| Audit history | ❌ **Missing** | |

### TASK 9: Automated Model Retraining & Drift Detection
| Component | Status | Gap |
|-----------|--------|-----|
| Model performance monitoring | ❌ **Missing** | |
| Data drift detection | ❌ **Missing** | |
| Prediction drift detection | ❌ **Missing** | |
| Configurable drift thresholds | ❌ **Missing** | |
| Evaluation scheduling | ❌ **Missing** | |
| Retraining triggers | ❌ **Missing** | |
| Training job orchestration | ❌ **Missing** | |
| Model version management | ⚠️ Partial | ModelManager exists but no promotion workflow |
| Model rollback | ❌ **Missing** | |
| Model promotion workflows | ❌ **Missing** | |

### TASK 10: Distributed Tracing
| Component | Status | Gap |
|-----------|--------|-----|
| OpenTelemetry integration | ⚠️ Partial | Hand-written `observability/exporters/opentelemetry.py`; no OTel SDK integration, not verified against a collector |
| Trace propagation | ❌ **Missing** | |
| Cross-framework correlation | ❌ **Missing** | |
| Distributed context propagation | ❌ **Missing** | |
| Agent execution spans | ⚠️ Partial | Basic tracing |
| Plugin execution spans | ⚠️ Partial | Basic tracing |
| Fusion engine spans | ⚠️ Partial | Basic tracing |
| Error/latency attribution | ⚠️ Partial | Basic tracing |
| Exporter configuration | ⚠️ Partial | Prometheus and hand-written OTel exporters exist; OTLP delivery unverified |

### TASK 11: Quantum Hardware Backend Integration
| Component | Status | Gap |
|-----------|--------|-----|
| Provider abstraction | ✅ Present | `QuantumBackend` ABC and `BackendManager` |
| Credential configuration | ⚠️ Partial | `token` argument or `provider_options`; no settings, no secrets provider |
| Backend discovery | ⚠️ Partial | Health/availability for registered backends only |
| Circuit execution | ✅ Done (simulator) | |
| Result normalization | ✅ Done (simulator) | |
| Timeout handling | ❌ **Missing** | |
| Retry behavior | ❌ **Missing** | |
| Simulator fallback | ⚠️ Restricted | Never substitutes for requested hardware (Q-F1, Q-F2, Q-F5); tested with fake hardware doubles |
| Hardware availability checks | ❌ **Missing** | |
| **Verified IBM Quantum execution** | ❌ **Not verified** | `QiskitRuntimeBackend` exists; no hardware run |
| **PennyLane execution** | ❌ **Not implemented** | Enum value and optional extra only; no backend class |

#### Quantum technology roadmap (core product requirement)

Task and dependency mapping is inferred; details and checklists are in `IMPLEMENTATION_TODO.md`.

| Capability | IMPLEMENTED | TESTED | VERIFIED | Depends on |
|------------|-------------|--------|----------|------------|
| Quantum computing integration (IBM, PennyLane, simulators, abstraction) | Partial: abstraction, simulators, unverified IBM code | Not assessed here | No hardware verification | Task 3 (credentials), Task 6, Task 10 |
| Quantum ML research (vs classical baselines) | Partial: kernel/QSVM code | Not assessed here | No advantage shown or claimed | Task 1, Task 12, Task 14 |
| Post-quantum security (NIST PQC, crypto agility) | No | No | No | Task 3, Task 2, Task 5 |

Hardware and simulator results must stay distinguishable. Q-F1 to Q-F6 (no silent
hardware-to-simulator fallback, hardware requirement enforced, invalid circuits rejected,
seeds respected, `backend_type` respected, provider options redacted) are IMPLEMENTED and
TESTED, **not independently verified**. **No quantum hardware was executed.** `qiskit` and
`pennylane` are not installed in the local venv, so Aer and Runtime paths did not run
against those libraries. Q-F7 to Q-F10 are open and not reproduced. The assessments in the
roadmap table above predate this work. Known limits:

- A measurement list is range-checked but not applied; the quantum kernel reads
  full-register probabilities, and its cache is keyed by `id()` (possible stale entries).
- The Pauli `cz` phase is ignored. Each call reseeds, so repeated circuits have correlated
  sampling noise; reproducibility assumes the same numpy version.
- The Runtime token still comes from `provider_options`; the live config `model_dump()`
  still holds values; a Runtime execution error still logs and includes `str(e)` (Q-F8).
- The executor's timeout-handling docstring claim is unchanged and its health is always
  "healthy". An Aer initialization error logs `exc_info`.

### TASK 12: Fusion Calibration & Real-World Threat Validation
| Component | Status | Gap |
|-----------|--------|-----|
| Calibration evaluation | ❌ **Missing** | |
| Confidence calibration | ⚠️ Partial | ConfidenceCalibrator exists |
| Threshold optimization | ❌ **Missing** | |
| False-positive analysis | ❌ **Missing** | |
| False-negative analysis | ❌ **Missing** | |
| Precision/recall evaluation | ⚠️ Partial | evaluation.py has metrics |
| ROC-AUC/PR-AUC | ⚠️ Partial | evaluation.py computes |
| Robustness evaluation | ❌ **Missing** | |
| Adversarial test cases | ❌ **Missing** | |
| Dataset provenance | ⚠️ Partial | Benchmark platform tracks |
| Reproducible benchmark configs | ✅ Done | |
| Reproducible evaluation reports | ⚠️ Partial | evaluation.md generated |

### TASK 13: Live-Service Integration Testing
| Component | Status | Gap |
|-----------|--------|-----|
| API endpoint tests | ⚠️ Partial | tests/integration/test_api.py exists |
| Authentication tests | ⚠️ Partial | `tests/unit/test_auth*.py`, `tests/integration/test_auth*.py`; no SDK auth to test |
| Authorization tests | ⚠️ Partial | `test_authorization_enforcement.py`, `test_authorization_evaluation.py` (uncommitted, not independently verified); no SDK tests |
| Plugin execution tests | ❌ **Missing** | |
| Fusion engine tests | ⚠️ Partial | Unit tests exist |
| Policy engine tests | ⚠️ Partial | Unit tests exist |
| Training pipeline tests | ✅ Done | Unit tests pass |
| Database interaction tests | ⚠️ Partial | Some repo tests |
| Background worker tests | ❌ **Missing** | No workers |
| Multi-tenant isolation tests | ❌ **Missing** | No multi-tenancy |
| Failure handling tests | ❌ **Missing** | |

### TASK 14: Research Paper & Technical Documentation
| Component | Status | Gap |
|-----------|--------|-----|
| Architecture documentation | ✅ Done | docs/06_Architecture_Documentation.md |
| System design documentation | ✅ Done | docs/ |
| Methodology documentation | ⚠️ Partial | Scattered in docs/ |
| Fusion approach documentation | ✅ Done | docs/12_Quantum_ML_Documentation.md |
| Experimental setup | ❌ **Missing** | |
| Benchmark datasets documentation | ✅ Done | docs/19_Benchmark_Platform_Documentation.md |
| Evaluation metrics documentation | ✅ Done | docs/ |
| Results documentation | ❌ **Missing** | No experimental results |
| Limitations documentation | ❌ **Missing** | |
| Reproducibility instructions | ⚠️ Partial | CLI docs |
| Future research documentation | ❌ **Missing** | |
| Publication-ready paper draft | ❌ **Missing** | |

---

## 3. Known Technical Debt

| Area | Issue | Severity |
|------|-------|----------|
| **Training Pipeline** | No mid-fit recovery; checkpoint check ignores training-data identity | LOW |
| **Response integrations** | Report `sent` without performing any I/O | HIGH |
| **Post-quantum security** | Not started | MEDIUM |
| **SDK** | No authentication/authorization - trusts all callers | CRITICAL |
| **API authorization** | Routes declare permissions, but the default `report` mode enforces nothing | CRITICAL |
| **Secret Management** | No external provider; no JWT key ring; partial redaction | HIGH |
| **Multi-tenancy** | Not designed for multi-tenant deployments | HIGH |
| **Policy Engine** | Adapters only convert formats; no OPA/Cedar execution | HIGH |
| **Web Console** | Read-only; no authoring capabilities | MEDIUM |
| **Model Lifecycle** | No drift detection, automated retraining, promotion | MEDIUM |
| **Tracing** | No OpenTelemetry; limited distributed tracing | MEDIUM |
| **Quantum** | Hardware backends untested; simulator-only in practice | MEDIUM |
| **Fusion** | No calibration on real threat datasets | HIGH |
| **Testing** | Integration tests minimal; no live-service tests | HIGH |
| **Docker** | No security scanning; model artifacts not shipped in image | MEDIUM |
| **Timeouts** | No request timeout middleware | MEDIUM |

---

## 4. Test Results (measured)

Environment: Windows, Python 3.14.6, pytest 9.1.1. Runs up to `041063a` had **no MongoDB
server**; the `dc3b30c` real-MongoDB row ran with a local MongoDB 9.0.8, and the last three
rows ran as described below the table. ruff and mypy are not installed,
so lint and type checks were **not run**. This replaces an earlier table that claimed every
suite passed; that claim was wrong.

All runs used `-p no:cacheprovider`; all but the last row also used `--no-cov -o addopts=""`.
None of them is an independent verification.

| Tree | Suites | Passed | Failed | Skipped |
|------|--------|--------|--------|---------|
| Task 1 (`13ec804`) | unit, observability, response, security | 3321 | 0 | 0 |
| Task 1 tree, before the revocation fix | integration, manual | 203 | 40 | 23 |
| Revocation fix (`041063a`) + untracked XFF tests | unit, observability, response, security | 3350 | 26 (expected: XFF fix not written) | 0 |
| Revocation fix (`041063a`) | integration, manual | 203 | 40 | 23 |
| Same tree, diagnostic in-memory scan history | integration, manual | 243 | 0 | 23 |
| XFF fix tree (committed as `dc3b30c`) | unit, observability, response, security | 3393 | 0 | 0 |
| XFF fix tree (committed as `dc3b30c`), real MongoDB | integration, manual | 266 | 0 | 0 |
| `dc3b30c` + uncommitted Phase 2 work, disposable MongoDB | unit, observability, response, security | 3449 | 0 | 0 |
| `dc3b30c` + uncommitted Phase 2 work, disposable MongoDB | integration, manual | 266 | 0 | 0 |
| `dc3b30c` + uncommitted Phase 2 stages 0–3, disposable MongoDB | full `tests` | 3855 | 0 | 0 |

- The last three rows ran against a throwaway MongoDB 9.0 instance (port 27018, temporary data
  directory). A test-only socket guard outside the repository redirected port 27017 lookups
  to it and refused direct connections to 27017. Setting `MONGODB_URL` alone is not enough,
  because `tests/conftest.py` overwrites it. In a later read-only count, the real `q_guardian`
  database matched its baseline: `analysis_history` 140, `users` 32, `token_blocklist` 8,
  `test_smoke_connection` 0. `q_guardian_test` on the same server did not: `analysis_history`
  went from 9 to 123, and it now holds `users` 24 and `token_blocklist` 6. By ObjectId time
  the 114 new history and 24 user records were written on 2026-11-29 at about 06:06,
  06:11–06:12 and 06:34–06:35 UTC (the blocklist records were not dated). The Claude session
  made no tool calls from 05:30:34 to 07:21:15 UTC. The writer is **not identified**; three
  external test runs are one possibility, not confirmed. Without the external shim, the
  repository's test settings use `q_guardian_test` on `localhost:27017`: the repository guard
  protects database names, not the server. Nothing was deleted or modified.
- Last row: `python -m pytest tests -q -p no:cacheprovider --tb=short`, 253.64s, 12431
  warnings (not triaged), source code unchanged since. It includes 122 new tests:
  `test_secret_wiring.py` (41), `test_quantum_correctness.py` (52) and
  `test_authorization_enforcement.py` (29). Earlier targeted runs (621 and 504 tests) overlap
  it and are not added. Failing first: quantum 46 failed, 6 passed; authorization 24 failed,
  5 passed (controls); test isolation 14 failed, 4 passed. The CI command with coverage
  (`pytest-ci.ini`, `--cov-fail-under=80`), ruff and mypy were **not run**.
- 3449 is the earlier 3393 plus the 56 tests in `test_authorization_evaluation.py` and
  `test_secret_management.py`. Targeted reruns: those 56 passed; the 48 XFF tests passed;
  the 31 revocation and console-logout tests passed.
- The two full runs reported 6875 and 5559 warnings (they include `DeprecationWarning`s and
  the XGBoost pickle `UserWarning`); the warnings were not triaged.

- XFF targeted files (`test_client_ip.py`, `test_forwarded_for_bypass.py`,
  `test_rate_limiting.py`): 48 passed, including the 26 acceptance tests that failed before
  the fix. The unit-set run has one warning (XGBoost pickle `UserWarning`).
- Live check with real Uvicorn 0.52.3, limit 3, six requests rotating `X-Forwarded-For`
  (the readiness probe used one slot): `--no-proxy-headers` with nothing trusted returned
  404, 404, then four 429; trusting `127.0.0.1` returned six 404; the control with Uvicorn's
  defaults returned six 404, so the bypass returns without the flag.
- With MongoDB running, the integration set has no failures and no skips, which confirms the
  earlier 40 failures and 23 skips were the missing server.
- A rerun of the in-memory scan-history diagnostic with MongoDB running had 1 failure
  (`test_api_scan_persists_to_mongodb`): the diagnostic itself replaces the persistence that
  test checks. The diagnostic is no longer needed.
- All 40 integration failures in the no-MongoDB runs are **MongoDB/environment unavailable**,
  judged from each traceback (connection refused on 27017, then 503 from the scan-history
  repository). None carried a revocation or timeout marker.
- The 23 skips are the MongoDB-dependent tests in `test_auth_e2e.py` (1),
  `test_history_persistence.py` (13) and `test_p29_multi_user_isolation.py` (9).
- The diagnostic run replaces scan history with the in-memory double. It is evidence about
  the cause of the 40 failures, **not** a substitute for a run against real MongoDB.
- Before the fix, JWT integration tests passed authentication only because the revocation
  check failed open. Eleven modules now opt into an in-memory revocation store.
- A clean checkout of `041063a` (without the untracked XFF tests) was not run separately.

### Completion states

| Item | IMPLEMENTED | TESTED | VERIFIED |
|------|-------------|--------|----------|
| Task 1 checkpoint reload (`13ec804`) | Yes | Yes | **Yes** (OpenCode, as reported by the project owner) |
| Finding 5-B revocation fail-closed (`041063a`) | Yes | Yes; outage and timeout paths with test doubles | **Yes**, for the 29 targeted tests and the regression checks OpenCode reviewed (as reported by the project owner) |
| Console warning on failed logout (`6bd22c6`) | Yes | Yes, `auth.js` under Node | **Yes** (independent review, as reported by the project owner); **not** checked in a browser |
| Finding 5-A `X-Forwarded-For` bypass (`dc3b30c`) | Yes | Yes | **Yes** (independent review, as reported by the project owner); trusted-proxy setup **not** checked in a real deployment |
| Test database isolation (uncommitted) | Yes | Yes | No |
| Secret management and wiring (uncommitted) | Yes; environment provider only | Yes | No |
| Quantum corrections Q-F1 to Q-F6 (uncommitted) | Yes | Yes, simulator and test doubles; no hardware | No |
| Route authorization (uncommitted) | Yes; default `report`, not enforcing | Yes | No |

- Task 5 as a whole stays in progress.
- With real MongoDB, `test_auth_e2e.py::test_full_auth_lifecycle` passed: logout revoked 2
  tokens and a revoked token was rejected with `token_revoked`. This ran after OpenCode's
  review; outage and timeout paths have not been run against a real MongoDB.

### Test isolation finding (fix IMPLEMENTED and TESTED, not independently verified)

The first five bullets record the finding as it was before the fix.

- Some tests connect to the default `q_guardian` database, not `q_guardian_test` (log line
  `mongodb_connected database=q_guardian`).
- Read-only count after the runs: `q_guardian` held `analysis_history` 105, `users` 24,
  `token_blocklist` 6, `test_smoke_connection` 0; `q_guardian_test` held
  `analysis_history` 6.
- The ObjectId times of all 105 history and 24 user records fall between 2026-11-29 03:19:37
  and 03:26:16 UTC, overlapping the test runs. This does not prove every record came from a
  test; the blocklist records were not dated this way. Nothing was deleted.
- Reproduced on an empty disposable instance: after the full run above, `q_guardian` held
  `analysis_history` 35, `users` 8, `token_blocklist` 2, and `q_guardian_test` held
  `analysis_history` 3. A normal test run therefore writes to the default database.
- The real database later held `q_guardian` `analysis_history` 140, `users` 32,
  `token_blocklist` 8 and `q_guardian_test` `analysis_history` 9: the same increase as one
  such run. By ObjectId time the new history and user records were written 2026-11-29
  09:08–09:09 local. No test command in the Claude session ran at that time; an external
  run is the likely source, not confirmed. Nothing was deleted or modified.
- Root cause (from the old `tests/conftest.py`): environment variables were set only by a
  function-scoped fixture, which also popped them after each test; nothing set them at
  import or cleared the cached `get_settings`. The session-scoped `app` fixture and
  module-level probes ran earlier, so settings could resolve to the default database.
- Fix: the test environment is applied at conftest import and the settings cache cleared;
  pytest exits if the configured database is not an isolated test name; a guard
  (`tests/db_guard/`) refuses other database names, in Python subprocesses too.
- Guard limits: not covered are `MongoClient.bulk_write` raw namespaces, `python -I`/`-S`
  children and non-Python tools, and it applies only when `tests/conftest.py` is loaded. A
  MongoDB user restricted to test databases would be the server-side control.
- Until independently verified, run integration tests only against a disposable MongoDB
  instance.

---

## 5. Dependencies Between Implementation Tasks

```
Task 1 (Training Pipeline - checkpoint recovery)
    └─ Independent

Task 2 (SDK Auth/Authorization)
    └─ Depends on: Auth infrastructure exists (✅), needs SDK exposure

Task 3 (Secret Management)
    └─ Independent provider abstraction needed first
    └─ Task 2 (auth uses secrets)

Task 4 (Multi-tenancy)
    └─ Depends on: Task 2 (auth), Task 3 (secrets)
    └─ Requires data model changes

Task 5 (Production Hardening)
    └─ Partially done
    └─ Task 3 (secrets), Task 6 (scaling) enhance this

Task 6 (Horizontal Scaling)
    └─ Depends on: Task 5 (graceful shutdown, health checks)
    └─ Task 3 (secrets for queue credentials)

Task 7 (Policy Engine Integration)
    └─ Depends on: Task 3 (secrets for OPA/Cedar credentials)
    └─ Uses existing DSL adapters (✅)

Task 8 (Web Console Authoring)
    └─ Depends on: Task 2 (auth), Task 4 (multi-tenancy), Task 7 (policy engine)
    └─ Requires new frontend code

Task 9 (Model Retraining/Drift)
    └─ Depends on: Task 1 (training pipeline complete), Task 6 (job orchestration)
    └─ Task 5 (monitoring endpoints)

Task 10 (Distributed Tracing)
    └─ Depends on: Task 5 (observability), Task 6 (worker coordination)
    └─ OpenTelemetry integration

Task 11 (Quantum Hardware)
    └─ Independent (but needs credentials from Task 3)
    └─ Requires external account verification

Task 12 (Fusion Calibration)
    └─ Depends on: Task 1 (training), Task 13 (live tests)
    └─ Requires real datasets

Task 13 (Live Integration Tests)
    └─ Depends on: Task 2, Task 4, Task 5, Task 6
    └─ Needs test infrastructure

Task 14 (Research Paper)
    └─ Depends on: Task 12 (validated results), all tasks for completeness
    └─ Final deliverable
```

---

## 6. Priority Order for Implementation

1. **CRITICAL**: Task 1 (Training checkpoint recovery) + Task 2 (SDK Auth) + Task 3 (Secret Management)
2. **HIGH**: Task 4 (Multi-tenancy) + Task 5 (Prod hardening) + Task 6 (Scaling) + Task 7 (Policy Engine) + Task 12 (Fusion calibration)
3. **MEDIUM**: Task 8 (Console authoring) + Task 9 (Model retraining) + Task 10 (Tracing) + Task 11 (Quantum hardware) + Task 13 (Live tests)
4. **MEDIUM**: Task 14 (Research paper)
---

## 7. Completion update — 2026-11-30

Nothing below is VERIFIED; independent OpenCode review has not happened.

| Area | Status | Evidence |
|------|--------|----------|
| Full automated suite | TESTED: 3955 passed, 0 failed (one run, ~4 min, disposable MongoDB on 27018) | pytest run of 2026-11-30 |
| Security audit fixes (path traversal, login timing, env-username registration, CSP/HSTS, correlation-ID, compose/CI config) | IMPLEMENTED, TESTED | `docs/SECURITY_AUDIT_2026-11-30.md` |
| Component benchmarks | TESTED (in-process microbenchmarks only; no HTTP, load or end-to-end numbers) | `reports/benchmarks/` |
| Research paper draft | IMPLEMENTED (editable Markdown) | `docs/paper/Q-Guardian_Paper.md` |
| Module 9 Response & Recovery | **PARTIALLY COMPLETE**: library only, not wired into the API/request path | see Core Framework note above |
| Embedding pipeline | **PARTIALLY COMPLETE**: library plus offline study use; not in the default request path; `cloud.py` provider is a placeholder | |
| QSVM | IMPLEMENTED, TESTED on a simulator only; no quantum advantage over 10 seeds (test AUC 0.730, 95% CI 0.709-0.750; JBB AUC 0.507, CI 0.470-0.544; equal to its exact classical kernel, below RBF-SVM) | single split: `artifacts/experiments/qsvm_evaluation/qsvm_evaluation_2026-11-30_fixed.json`; 10 seeds: `artifacts/experiments/qsvm_multiseed/` |
| Dependency vulnerability scan | DONE 2026-11-30: 46 advisories / 10 packages in the dev venv; production pins unchanged; `pyjwt`/`pymongo` bumps await approval | `docs/DEPENDENCY_AUDIT_2026-11-30.md` |
| `/metrics` access control, training parameter bounds | IMPLEMENTED, TESTED (awaiting OpenCode) | `docs/SECURITY_AUDIT_2026-11-30.md` #9, #10 |
| Test registry, OpenCode checklist | written | `docs/TEST_REGISTRY.md`, `docs/OPENCODE_VERIFICATION_CHECKLIST.md` |
| Authorization enforcement | `AUTHZ_MODE=report` stays default; enforcement not the default | |

### Invalid artifacts — do not cite
- The earlier QSVM artifact (AUC 0.499–0.500, JBB F1 0.000) came from a defective simulator (CZ ignored its phase and
  used an integer array index as a mask), an `id()`-keyed kernel cache, a placeholder SVM and an inverted risk score.
  All four were fixed this mandate; the corrected experiment is the `_fixed.json` artifact.
- In `reports/ml_external_study/final_report.md`, the QSVM numbers and the fusion-ablation rows derived from that
  artifact are INVALID. The classical arm_d sections agree with `external_generalization.json`.
- `docs/25_Research_Paper_Outline.md` mixes the old baseline with arm_d numbers and uses the invalid QSVM figures;
  the paper draft supersedes it.

### Known limits
Single external corpus (JBB, 200 prompts); WildJailbreak not evaluated (needs HF_TOKEN); external FPR 0.42 at t=0.5;
quantum results are 10 seeds over fixed test and JBB pools, 5 qubits, 200 training samples, 128 shots, simulator only; `artifacts/experiments/` is git-ignored.
