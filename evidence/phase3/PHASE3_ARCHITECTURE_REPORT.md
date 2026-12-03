# Q-Guardian Phase 3 Architecture Report

**Report Date**: 2026-12-02  
**Repository**: D:\Projects\Quantum\Q_Gaudrail  
**Branch**: feature/auth-middleware-wiring  
**HEAD**: 2c8b14fa8560b34bbc68dd729bdf8b3487a82028

---

## 1. System Architecture Overview

### 1.1 High-Level Component Diagram

```
┌─────────────────────────────────────────────────────────────────────────────┐
│                           Q-GUARDIAN PLATFORM                                 │
├─────────────────────────────────────────────────────────────────────────────┤
│                                                                             │
│  ┌──────────────┐    ┌──────────────┐    ┌──────────────┐    ┌──────────┐  │
│  │   CLIENT     │───▶│  FASTAPI     │───▶│  ANALYSIS    │───▶│ RESPONSE │  │
│  │  (External)  │    │   APP        │    │  SERVICE     │    │ ENGINE   │  │
│  └──────────────┘    └──────┬───────┘    └──────┬───────┘    └────┬─────┘  │
│                             │                   │                 │        │
│                    ┌────────┴────────┐          │                 │        │
│                    │  MIDDLEWARE     │          ▼                 ▼        │
│                    │ • Correlation   │   ┌──────────┐         ┌────────┐  │
│                    │ • Rate Limit    │   │ THREAT   │         │ SIEM/   │  │
│                    │ • Security Hdrs │   │ ANALYSIS │         │ NOTIF   │  │
│                    │ • Exception     │   │ PLUGIN   │         │ (stubs) │  │
│                    │ • Timing        │   └────┬─────┘         └────────┘  │
│                    └────────┬────────┘        │                          │
│                             │         ┌───────┴───────┐                   │
│                    ┌────────┴─────┐    │               │                   │
│                    │    AUTH      │    ▼               ▼                   │
│                    │ • JWT        │ ┌───────┐   ┌───────────┐             │
│                    │ • API Key    │ │ RULE  │   │   ML      │             │
│                    │ • Revocation │ │ ENGINE│   │ INFERENCE │             │
│                    │ • RBAC       │ └───────┘   └─────┬─────┘             │
│                    └──────┬───────┘                  │                     │
│                           │                    ┌─────┴─────┐              │
│                    ┌──────┴───────┐         │  QUANTUM  │              │
│                    │  SECRETS     │         │ (status   │              │
│                    │  MANAGER     │         │  only)    │              │
│                    │ • Grants     │         └───────────┘              │
│                    │ • Audit      │                                  │
│                    └──────────────┘                                  │
│                                                                       │
│  ┌──────────────┐                                                    │
│  │    SDK       │  (Separate process - framework facade)             │
│  │  Guardian    │  - Plugin/Event/Hook management                    │
│  │              │  - NO HTTP client to API                           │
│  └──────────────┘                                                    │
│                                                                       │
│  ┌──────────────┐                                                    │
│  │   POLICY     │  (Library - NOT connected to API path)            │
│  │   ENGINE     │  - AdvancedPolicyEngine                           │
│  │              │  - Default-allow semantics                        │
│  └──────────────┘                                                    │
│                                                                       │
└─────────────────────────────────────────────────────────────────────────────┘
```

### 1.2 Data Flow: Authenticated Request (Current State)

```
Client Request
     │
     ▼
┌──────────────────────────────────────┐
│ Middleware Stack (outer→inner)       │
│ 1. ResponseTimingMiddleware          │
│ 2. CorrelationIDMiddleware           │
│ 3. ExceptionLoggingMiddleware        │
│ 4. SecurityHeadersMiddleware         │
│ 5. RateLimitMiddleware               │
│ 6. CORS                              │
│ 7. TrustedHost (dev only)            │
└──────────────────────────────────────┘
     │
     ▼
┌──────────────────────────────────────┐
│ Router-Level Dependency              │
│ get_current_principal()              │
│   ├─ Authorization: Bearer <JWT>     │
│   │   └─ verify_unrevoked_token()    │
│   │       ├─ JWTService.verify_token()│
│   │       └─ TokenBlocklist.is_blocked() (fail-closed)
│   │
│   └─ X-API-Key header               │
│       └─ APIKeyService.authenticate()│
└──────────────────────────────────────┘
     │
     ▼ (Principal attached to request.state)
┌──────────────────────────────────────┐
│ Route-Level Dependency               │
│ require_permission("scan:create")    │
│   ├─ AuthorizationService.is_allowed()│
│   ├─ AUTHZ_MODE=report → log only    │
│   └─ AUTHZ_MODE=enforce → 403        │
└──────────────────────────────────────┘
     │
     ▼
┌──────────────────────────────────────┐
│ Endpoint Handler                     │
│ POST /api/v1/analysis/scan           │
│   └─ AnalysisService.scan(prompt)    │
│       └─ ThreatAnalysisPlugin.scan() │
│           1. Normalize               │
│           2. Validate                │
│           3. Extract Features        │
│           4. RuleEngine.analyze()    │
│           5. ML Inference (optional) │
│           6. SecurityDecisionEngine  │
│           7. Persist to MongoDB      │
│           8. Return AnalysisResult   │
└──────────────────────────────────────┘
     │
     ▼
Client Response (AnalysisItemSchema)
```

**Critical Gap**: Policy Engine, Response Engine, Quantum Backend are **NOT** in this flow.

---

## 2. Module Initialization & Service Lifecycle

### 2.1 Application Startup Sequence (`api/app.py:51`)

```python
@asynccontextmanager
async def lifespan(app: FastAPI):
    # 1. Setup logging
    setup_logging(...)
    
    # 2. Build and install SecretManager
    secret_manager = build_secret_manager()  # Reads GRANTS, creates provider
    set_secret_manager(secret_manager)
    
    # 3. Production secret validation
    if is_production_environment():
        secret_manager.require([("SECRET_KEY", "auth.jwt"), ("MONGODB_URL", "database.mongo")])
        ensure_production_secret(...)  # Fails if placeholder
    
    # 4. Connect MongoDB
    db_client = get_db_client()
    await db_client.connect()
    
    # 5. Ensure indexes (users, api_keys, token_blocklist, analysis_history)
    await repositories.ensure_indexes()
    
    # 6. Yield (application runs)
    try:
        yield
    finally:
        # 7. Shutdown
        await db_client.disconnect()
        reset_auth_singletons()      # Clears JWTService, AuthService, etc.
        close_secret_manager()       # Closes provider, clears cache
```

### 2.2 Singleton Pattern Usage

| Singleton | Location | Reset Point |
|-----------|----------|-------------|
| `JWTService` | `auth.py:1145` | `reset_auth_singletons()` |
| `AuthenticationService` | `auth.py:1157` | `reset_auth_singletons()` |
| `AuthorizationService` | `auth.py:1181` | `reset_auth_singletons()` |
| `APIKeyService` | `auth.py:1193` | `reset_auth_singletons()` |
| `TokenBlocklistService` | `token_blocklist.py:244` | `reset_auth_singletons()` |
| `RateLimitService` | `auth.py:1205` | `reset_auth_singletons()` |
| `SecretManager` | `wiring.py:49` | `close_secret_manager()` |
| `AnalysisService` | `analysis.py:351` | LRU cache (never reset) |
| `BackendManager` | `quantum/__init__.py` exports | Never reset |

### 2.3 Dependency Injection Pattern

- **Settings**: `get_settings()` (pydantic-settings, cached)
- **Database**: `get_db_client()` (singleton Motor client)
- **Auth Services**: Module-level singletons in `auth.py`
- **Secret Manager**: `get_secret_manager()` (lazy singleton)
- **Analysis Service**: `@lru_cache` singleton in `analysis.py:351`
- **Policy Engine**: No DI — instantiated directly where used
- **Quantum Backends**: `BackendManager.create_default_backend()` on demand

---

## 3. API Endpoint Inventory

### 3.1 Public Routes (No Auth Required)

| Method | Path | Handler | Notes |
|--------|------|---------|-------|
| GET | `/` | `root()` | App info |
| GET | `/metrics` | `metrics()` | Prometheus; token-gated in prod |
| GET | `/api/v1/health` | `health.router` | Liveness/readiness |
| GET | `/api/v1/health/` | `health.router` | Trailing slash variant |

### 3.2 Authenticated-Only Routes (No Permission Required)

| Method | Path | Handler | Notes |
|--------|------|---------|-------|
| POST | `/api/v1/auth/logout` | `auth.router` | Requires valid token |

### 3.3 Protected Routes (Auth + Permission Required)

All under `/api/v1` with router-level `Depends(get_current_principal)`:

| Method | Path | Permission | Endpoint Module |
|--------|------|------------|-----------------|
| POST | `/api/v1/analysis/scan` | `scan:create` | `analysis.py` |
| GET | `/api/v1/analysis/{id}` | `analysis:read` | `analysis.py` |
| GET | `/api/v1/analysis` | `analysis:read` | `analysis.py` |
| POST | `/api/v1/scans` | `evaluation:create` | `scans.py` |
| POST | `/api/v1/training` | `training:run` | `training.py` |
| GET | `/api/v1/training/{id}` | `training:read` | `training.py` |
| POST | `/api/v1/datasets` | `dataset:prepare` | `datasets.py` |
| GET | `/api/v1/reports` | `report:read` | `reports.py` |
| GET | `/api/v1/analytics` | `analytics:read` | `analytics.py` |
| * | `/api/v1/api-keys/*` | `apikey:manage` | `api_keys.py` |
| * | `/api/v1/console/*` | `console:read` | `console.py` |
| * | `/api/v1/system/*` | `system:read` | `system.py` |

**Startup Validation**: `validate_route_permissions(app)` at `app.py:162` fails if any route lacks permission declaration.

---

## 4. Request/Response Schemas

### 4.1 Authentication Schemas

**Login Request** (`auth.py` endpoint):
```json
{
  "username": "string",
  "password": "string"
}
```

**Login Response**:
```json
{
  "username": "string",
  "roles": ["string"],
  "tokens": {
    "access": "jwt-string",
    "refresh": "jwt-string"
  }
}
```

**API Key Create Request** (`api_keys.py:39`):
```json
{
  "name": "string (1-128)",
  "owner": "string (max 128)",
  "roles": ["admin"|"operator"|"analyst"|"service"],
  "scopes": ["permission-string"] or null,
  "ttl_days": "int (1-365) or null"
}
```

**API Key Create Response** (only time raw key shown):
```json
{
  "success": true,
  "message": "API key created successfully",
  "data": {
    "key_id": "string",
    "key_prefix": "string",
    "name": "string",
    "owner": "string",
    "roles": ["string"],
    "scopes": ["string"] or null,
    "created_at": "ISO8601",
    "expires_at": "ISO8601 or null",
    "revoked": false,
    "revoked_at": null,
    "last_used_at": null,
    "api_key": "qg_<64-hex-chars>"
  }
}
```

### 4.2 Analysis Schemas

**Scan Request** (`schemas/console.py`):
```json
{
  "prompt": "string"
}
```

**Scan Response** (`AnalysisItemSchema`):
```json
{
  "success": true,
  "message": "Analysis completed with decision BLOCK",
  "data": {
    "analysis_id": "uuid",
    "decision": "ALLOW|WARN|REVIEW|BLOCK",
    "risk_score": 0.85,
    "is_valid": true,
    "finding_count": 3,
    "high_severity_count": 1,
    "processing_time_ms": 42.5,
    "timestamp": "ISO8601",
    "payload": { ...full analysis... }
  }
}
```

### 4.3 Error Response Schema (Global)

All errors via `exceptions/handlers.py`:
```json
{
  "success": false,
  "message": "Human-readable message",
  "error": {
    "code": "ERROR_CODE",
    "details": { ... }
  }
}
```

Common codes: `AUTHENTICATION_REQUIRED`, `TOKEN_EXPIRED`, `TOKEN_REVOKED`, `INVALID_API_KEY`, `PERMISSION_DENIED`, `VALIDATION_ERROR`, `DATABASE_ERROR`, `INTERNAL_ERROR`

---

## 5. Authentication & Authorization Dependencies

### 5.1 Credential Flow

```
┌─────────────┐     ┌──────────────────┐     ┌─────────────────┐
│  Client     │────▶│  get_current_    │────▶│  Principal      │
│  Credentials│     │  principal()     │     │  (request.state)│
└─────────────┘     └────────┬─────────┘     └────────┬────────┘
                             │                       │
              ┌──────────────┴──────────────┐        │
              ▼                             ▼        ▼
      ┌───────────────┐             ┌──────────────┐
      │ JWT Bearer    │             │ API Key      │
      │ Token         │             │ Header       │
      └───────┬───────┘             └──────┬───────┘
              │                            │
              ▼                            ▼
      ┌─────────────────┐         ┌─────────────────┐
      │ verify_unrevoked│         │ authenticate_   │
      │ _token()        │         │ _api_key()      │
      │                 │         │                 │
      │ • JWT decode    │         │ • SHA-256 hash  │
      │ • exp/sub check │         │ • Lookup in     │
      │ • type=access   │         │   env + MongoDB │
      │ • jti present   │         │ • Check revoked │
      │ • blocklist chk │         │ • Check expiry  │
      └───────┬─────────┘         └───────┬─────────┘
              │                            │
              ▼                            ▼
      ┌─────────────────────────────────────────────┐
      │ Principal(auth_type, subject, roles, jti,  │
      │             scopes)                         │
      └─────────────────────────────────────────────┘
```

### 5.2 Authorization Decision Flow

```
require_permission("scan:create")
        │
        ▼
AuthorizationService.is_allowed(roles, "scan:create", scopes=principal.scopes)
        │
        ├─▶ scopes check: if scopes provided, permission MUST be in scopes
        │
        ├─▶ For each role: check DEFAULT_ROLE_PERMISSIONS[role]
        │       ├─ "*" (admin) → ALLOW
        │       └─ permission in list → ALLOW
        │
        └─▶ No match → DENY
                │
                ▼
         AUTHZ_MODE check:
         ├─ "enforce" → raise AuthorizationError (403)
         ├─ "report"  → log "would_deny", ALLOW request
         └─ Always enforce: apikey:manage + scope violations
```

---

## 6. Database & Storage Interactions

### 6.1 Collections Used

| Collection | Purpose | Repository |
|------------|---------|------------|
| `users` | Registered user accounts | `UserRepository` |
| `api_keys` | Generated API key records | `APIKeyRepository` |
| `token_blocklist` | Revoked JWT JTI with TTL | `MongoTokenBlocklistRepository` |
| `analysis_history` | Bounded scan history | `AnalysisHistoryRepository` |
| `datasets` | Training datasets metadata | `DatasetRepository` |
| `model_artifacts` | Trained model metadata | `ModelRepository` |
| `training_runs` | Training job tracking | `TrainingRunRepository` |

### 6.2 Connection Management

- Single `AsyncIOMotorClient` singleton via `database/client.py`
- Connected in `lifespan()` startup, disconnected in shutdown
- Test fixtures create per-test client bound to event loop
- `MONGODB_TIMEOUT_MS` bounds all operations (default 5000ms)

---

## 7. Logging & Audit Mechanisms

### 7.1 Structured Logging

- **Library**: `structlog` with JSON output
- **Configuration**: `logging/config.py` — level, format, file rotation
- **Loggers**: Per-module (e.g., `security.auth`, `api.analysis`, `quantum.local_simulator`)

### 7.2 Audit Events

| Event | Source | Sink |
|-------|--------|------|
| Secret access | `SecretManager._audit()` | Structured log (default) |
| Token revocation | `TokenBlocklistService.block_token()` | Structured log |
| AuthZ decision | `http_auth.py:227` | Structured log (`authz_decision`) |
| API key ops | `api_keys.py` endpoints | Structured log |
| Policy evaluation | `PolicyEvaluator.evaluate()` | Structured log (`policy_evaluated`) |
| Scan decisions | `api/metrics.py:record_scan_decision()` | Prometheus metrics |

### 7.3 Audit Gap

- **No unified audit trail** correlating auth → authz → policy → response
- **No tamper-evident storage** (only structured logs)
- **Response integration failures** (`not_delivered`) not audited as security events

---

## 8. Quantum Backend Integration Interfaces

### 8.1 Backend Abstraction

```python
# quantum/backends/base.py
class QuantumBackend(ABC):
    @property
    @abstractmethod
    def name(self) -> str: ...
    
    @property
    @abstractmethod
    def backend_info(self) -> BackendInfo: ...
    
    @abstractmethod
    def is_available(self) -> bool: ...
    
    @abstractmethod
    async def execute_circuit(self, circuit: Any, shots: int=1024, **kwargs) -> CircuitResult: ...
    
    @abstractmethod
    def transpile(self, circuit: Any, optimization_level: int=1, **kwargs) -> Any: ...
```

### 8.2 Model Interface

```python
# quantum/models/base.py
class BaseQuantumModel(ABC):
    @property
    @abstractmethod
    def name(self) -> str: ...
    
    @abstractmethod
    def train(self, x: list[list[float]], y: list[int] | None=None) -> None: ...
    
    @abstractmethod
    async def predict(self, features: list[float]) -> dict[str, Any]: ...
    
    @abstractmethod
    async def predict_quantum(self, features: list[float]) -> QuantumInferenceResult: ...
    
    @abstractmethod
    async def classify_quantum(self, prompt: str, features: PromptFeatures) -> DetectionResult: ...
    
    @abstractmethod
    def save(self) -> dict[str, Any]: ...
    
    @abstractmethod
    def load(self, data: dict[str, Any]) -> None: ...
```

### 8.3 Current Integration Points

| Integration | Status | Location |
|-------------|--------|----------|
| Backend status in `/system` | ✅ Status only | `analysis.py:233` |
| Fusion strategies listed | ✅ Status only | `analysis.py:253` |
| QSVM in model registry | ⚠️ Manual only | Not auto-registered |
| Quantum inference in scan | ❌ Not connected | `ml/plugin.py` has no quantum step |

---

## 9. Error & Exception Propagation

### 9.1 Exception Hierarchy

```
QGuardianError (base)
├── AuthenticationError (401)
│   ├── TokenExpired
│   ├── TokenInvalid
│   ├── TokenRevoked
│   └── MissingCredentials
├── AuthorizationError (403)
├── ValidationError (422)
├── DatabaseError (503)
├── SecurityError (500)
├── PolicyEngineError
│   ├── PolicyNotFoundError
│   ├── PolicyConflictError
│   └── DSLAdapterError
├── QuantumError
│   ├── BackendError
│   ├── BackendNotAvailableError
│   ├── CircuitExecutionError
│   ├── ModelNotTrainedError
│   └── TrainingError
└── SecretError
    ├── SecretNotFoundError
    ├── SecretAccessDeniedError
    ├── SecretExpiredError
    ├── SecretProviderError
    ├── SecretConfigurationError
    └── SecretAuditError
```

### 9.2 Global Handlers (`exceptions/handlers.py`)

- All exceptions → structured JSON response with `success: false`
- `AuthenticationError` → 401 with `WWW-Authenticate: Bearer`
- `AuthorizationError` → 403
- `ValidationError` → 422
- `DatabaseError` → 503
- Unhandled → 500 with correlation ID

### 9.3 Fail-Closed Points

| Check | Fail-Closed? | Evidence |
|-------|--------------|----------|
| Token revocation DB error | ✅ Yes | `token_blocklist.py:238` raises `DatabaseError` |
| Secret audit failure | ✅ Yes | `manager.py:182` raises `SecretAuditError` |
| Production secret placeholder | ✅ Yes | `auth.py:1128` raises `SecurityError` |
| AuthZ in enforce mode | ✅ Yes | `http_auth.py:237` raises `AuthorizationError` |
| AuthZ in report mode | ❌ No (allows) | `http_auth.py:220` allows through |
| Policy evaluation timeout | ❌ No (default-allow) | `evaluator.py:76` returns default action |
| Response integration failure | ❌ No (reports not_delivered) | `splunk.py:35` returns success-like result |

---

## 10. Phase 2 / Phase 4 Boundary Analysis

### 10.1 Files Modified in Both Worktrees (68 files)

These files have uncommitted changes in BOTH `Q_Gaudrail` (Phase 3 main) and `Q_Gaudrail_phase2` worktrees. **Phase 3 must not modify these without approval:**

```
.github/workflows/ci.yml
IMPLEMENTATION_STATUS.md
IMPLEMENTATION_TODO.md
docker-compose.yml
examples/explainable_demo.py
pyproject.toml
requirements.txt
scripts/benchmarks/benchmarks.py
scripts/ml/qsvm_evaluation.py
src/q_guardian/api/app.py
src/q_guardian/api/services/analysis.py
src/q_guardian/api/services/artifacts.py
src/q_guardian/api/services/reporting_service.py
src/q_guardian/api/services/scan_service.py
src/q_guardian/api/services/training_service.py
src/q_guardian/api/v1/endpoints/api_keys.py
src/q_guardian/api/v1/router.py
src/q_guardian/database/repositories/__init__.py
src/q_guardian/database/repositories/api_keys.py
src/q_guardian/middleware/correlation.py
src/q_guardian/observability/alerts/notifier.py
src/q_guardian/policy/core/evaluator.py
src/q_guardian/policy/data.py
src/q_guardian/quantum/backends/manager.py
src/q_guardian/quantum/backends/simulator.py
src/q_guardian/quantum/kernels/quantum_kernel.py
src/q_guardian/quantum/models/qsvm.py
src/q_guardian/response/integrations/cortex.py
src/q_guardian/response/integrations/qradar.py
src/q_guardian/response/integrations/sentinel.py
src/q_guardian/response/integrations/servicenow.py
src/q_guardian/response/integrations/splunk.py
src/q_guardian/response/notifications/email.py
src/q_guardian/response/notifications/notifier.py
src/q_guardian/response/notifications/slack.py
src/q_guardian/response/notifications/teams.py
src/q_guardian/response/notifications/webhook.py
src/q_guardian/risk/actions/notifier.py
src/q_guardian/risk/actions/responders.py
src/q_guardian/risk/plugin.py
src/q_guardian/security/headers.py
tests/integration/test_api_keys.py
tests/observability/test_alert_helpers.py
tests/response/test_notifications.py
tests/security/test_revocation_fail_closed.py
tests/unit/test_authorization_enforcement.py
tests/unit/test_quantum_correctness.py
tests/unit/test_quantum_feature_maps.py
tests/unit/test_quantum_kernels.py
tests/unit/test_quantum_models_training.py
tests/unit/test_quantum_qsvm.py
tests/unit/test_risk_actions.py
```

### 10.2 Phase 4 Quantum Files (Uncommitted in Main Worktree)

These appear to be Phase 4 research work. **Do not modify:**

```
?? reports/quantum_verification/
?? src/q_guardian/quantum/backends/pennylane_backend.py
?? src/q_guardian/quantum/benchmarking.py
?? src/q_guardian/quantum/feature_maps/amplitude_encoding.py
?? src/q_guardian/quantum/fusion/strategies/max_confidence.py
?? src/q_guardian/quantum/kernels/composite_kernel.py
?? src/q_guardian/quantum/models/vqc.py
?? tests/unit/test_quantum_amplitude_encoding.py
?? tests/unit/test_quantum_benchmarking.py
?? tests/unit/test_quantum_composite_kernel.py
?? tests/unit/test_quantum_evaluator.py
?? tests/unit/test_quantum_pennylane_backend.py
?? tests/unit/test_quantum_vqc.py
```

---

## 11. Phase 3 Implementation Recommendations

### 11.1 Minimal Integration Wire-Up (Priority Order)

1. **Policy Engine → Scan Path**
   - Add `AdvancedPolicyEngine` to `AnalysisService`
   - Call `evaluate(context)` after ML inference
   - Map `PolicyEvaluationResult.action` → `ResponseAction`
   - Behind feature flag: `POLICY_ENGINE_ENABLED`

2. **Response Engine → Policy Decision**
   - Wire `ResponseEngine.process()` after policy evaluation
   - Implement at least one real transport (webhook)
   - Add timeout/retry config

3. **Quantum → Scan Path**
   - Add optional `QuantumInferenceEngine` step in `ThreatAnalysisPlugin`
   - Use `HybridFusionEngine` to combine rule + ML + quantum
   - Behind feature flag: `QUANTUM_INFERENCE_ENABLED`

4. **SDK → API Client**
   - Create new `QGuardianAPIClient` class (separate from `Guardian`)
   - Implement auth header injection, retry, timeout
   - This is a NEW module, not modification of existing SDK

5. **Unified Audit Trail**
   - Correlation ID propagation through all layers
   - Single audit event per request with all decisions

### 11.2 Test Infrastructure Needed

- `tests/integration/phase3/conftest.py` — full stack fixtures
- Authenticated client with roles (admin, operator, analyst, service)
- Policy engine test fixtures (sample policies)
- Mock SIEM/webhook server for response tests
- Failure injection fixtures (DB down, timeout, etc.)

---

*End of Architecture Report — Read-only assessment*