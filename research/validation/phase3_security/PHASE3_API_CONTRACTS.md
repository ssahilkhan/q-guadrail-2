# Q-Guardian Phase 3 API Contracts

**Document Date**: 2026-12-02  
**Repository**: D:\Projects\Quantum\Q_Gaudrail  
**Branch**: feature/auth-middleware-wiring  
**HEAD**: 2c8b14fa8560b34bbc68dd729bdf8b3487a82028

---

## 1. Contract Overview

This document specifies the exact API contracts for all six Q-Guardian modules, enabling integration verification. Each contract defines:

- **Interface**: Public classes/functions with signatures
- **Data Contracts**: Request/response schemas (JSON)
- **Behavioral Contracts**: Preconditions, postconditions, error modes
- **Versioning**: Breaking vs non-breaking changes

---

## 2. Module A: SDK Authentication

### 2.1 Guardian SDK (Framework Facade)

**Location**: `src/q_guardian/sdk/guardian.py`  
**Exports**: `from q_guardian.sdk import Guardian`

```python
class Guardian:
    def __init__(self, config: FrameworkConfig | None = None) -> None
    
    # Framework lifecycle
    async def start(self) -> None
    async def shutdown(self) -> None
    
    # Plugin management
    def register_plugin(self, plugin: Plugin) -> None
    def unregister_plugin(self, name: str) -> None
    def enable_plugin(self, name: str) -> None
    def disable_plugin(self, name: str) -> None
    def list_plugins(self) -> list[PluginMetadata]
    def get_plugin(self, name: str) -> Plugin
    
    # Event system
    async def publish(self, event: Event) -> Event
    async def subscribe(self, event_type: str, handler: EventHandler, priority: int = 0) -> int
    async def unsubscribe(self, subscription_id: int) -> bool
    
    # Hook system
    async def register_hook(self, hook_name: str, handler: Callable[..., Any]) -> None
    async def execute_hook(self, hook_name: str, **kwargs: Any) -> dict[str, Any]
    
    # Adapter management
    def register_adapter(self, adapter: Adapter) -> None
    def get_adapter(self, name: str) -> Adapter
    
    # Plugin dispatch (convenience)
    async def scan_prompt(self, prompt: str, **kwargs: Any) -> dict[str, PluginResult]
    async def monitor(self, event_data: dict[str, Any]) -> dict[str, PluginResult]
    async def calculate_risk(self, data: dict[str, Any]) -> dict[str, PluginResult]
    async def enforce_policy(self, data: dict[str, Any]) -> dict[str, PluginResult]
    
    # Runtime management
    async def create_session(self, agent_id: str = "", conversation_id: str = "", 
                            user_id: str = "", metadata: dict | None = None) -> AgentSession
    async def close_session(self) -> bool
    def set_agent(self, agent: Agent) -> None
    def get_runtime_context(self) -> RuntimeContext | None
```

**Contract Notes**:
- **NOT an HTTP client** — no API communication capability
- Framework lifecycle: `INITIALIZING → STARTING → RUNNING → STOPPING → STOPPED`
- Plugin interfaces: `prompt_scanner`, `runtime_monitor`, `risk_engine`, `policy_engine`

### 2.2 JWT Service

**Location**: `src/q_guardian/security/auth.py:143`

```python
class JWTService:
    ACCESS_TOKEN_TYPE = "access"
    REFRESH_TOKEN_TYPE = "refresh"
    
    def __init__(
        self,
        secret_key: str | None = None,
        algorithm: str | None = None,
        access_expires_minutes: int | None = None,
        refresh_expires_days: int | None = None,
        secrets: SecretManager | None = None,
    ) -> None
    
    async def create_access_token(self, payload: dict[str, Any], 
                                  expires_minutes: int | None = None) -> str
    async def create_refresh_token(self, payload: dict[str, Any], 
                                   expires_days: int | None = None) -> str
    async def verify_token(self, token: str, expected_type: str | None = None) -> dict[str, Any]
```

**Token Claims**:
```json
{
  "sub": "username",
  "roles": ["admin"],
  "type": "access|refresh",
  "iat": 1234567890,
  "exp": 1234567890,
  "jti": "uuid4-hex"
}
```

**Error Contract**:
| Condition | Exception | Details |
|-----------|-----------|---------|
| Missing token | `AuthenticationError` | `{"reason": "token_missing"}` |
| Expired | `AuthenticationError` | `{"reason": "token_expired"}` |
| Invalid signature | `AuthenticationError` | `{"reason": "token_invalid"}` |
| Wrong type | `AuthenticationError` | `{"reason": "wrong_token_type", "expected": "...", "received": "..."}` |
| Missing JTI | `AuthenticationError` | `{"reason": "token_invalid"}` |

### 2.3 Authentication Service

**Location**: `src/q_guardian/security/auth.py:352`

```python
class AuthenticationService:
    MIN_PASSWORD_LENGTH = 8
    DEFAULT_REGISTRATION_ROLES = ("analyst",)
    
    def __init__(
        self,
        jwt_service: JWTService | None = None,
        user_repository: UserRepository | None = None,
        token_blocklist: TokenBlocklistService | None = None,
        secrets: SecretManager | None = None,
    ) -> None
    
    async def register_user(self, username: str, password: str) -> dict[str, Any]
    async def authenticate(self, username: str, password: str) -> dict[str, Any] | None
    async def refresh(self, refresh_token: str) -> dict[str, Any] | None
    async def revoke_tokens(self, access_token: str | None, 
                           refresh_token: str | None = None) -> int
```

**Register Response**:
```json
{ "username": "string", "roles": ["analyst"] }
```

**Authenticate Response**:
```json
{
  "username": "string",
  "roles": ["string"],
  "tokens": { "access": "jwt", "refresh": "jwt" }
}
```

**Refresh Response**: Same as authenticate (new access token, same refresh)

**Revocation Contract**: Revokes refresh first, then access. Raises `DatabaseError` if persist fails.

### 2.4 API Key Service

**Location**: `src/q_guardian/security/auth.py:826`

```python
class APIKeyService:
    KEY_PREFIX = "qg_"
    HASH_PREFIX = "sha256:"
    DISPLAY_PREFIX_LENGTH = 8
    
    def __init__(
        self,
        repository: APIKeyRepository | None = None,
        load_env_keys: bool = True,
        secrets: SecretManager | None = None,
    ) -> None
    
    @classmethod
    def create_production(cls, load_env_keys: bool = True, 
                          secrets: SecretManager | None = None) -> "APIKeyService"
    
    def generate_api_key(
        self,
        name: str = "default",
        owner: str = "unknown",
        roles: list[str] | None = None,
        ttl_days: int | None = None,
        *,
        scopes: list[str] | None = None,
        expires_at: datetime | None = None,
    ) -> tuple[str, APIKeyRecord]
    
    def validate_api_key(self, api_key: str) -> bool
    def authenticate_api_key(self, api_key: str) -> APIKeyRecord | None
    def revoke_api_key(self, key_id: str) -> bool
    def list_api_keys(self) -> list[dict[str, Any]]
    def get_api_key_by_id(self, key_id: str) -> APIKeyRecord | None
```

**Key Format**: `qg_<64-hex-chars>` (256 bits random)

**Hash**: Unsalted SHA-256 of raw key

**APIKeyRecord Contract**:
```python
@dataclass
class APIKeyRecord:
    key_id: str
    key_hash: str          # sha256 hex
    key_prefix: str        # first 8 chars for display
    name: str
    owner: str
    roles: list[str]
    scopes: list[str] | None
    created_at: datetime
    expires_at: datetime | None
    revoked: bool
    revoked_at: datetime | None
    last_used_at: datetime | None
```

---

## 3. Module B: SDK Authorization / RBAC

### 3.1 Authorization Service

**Location**: `src/q_guardian/security/auth.py:687`

```python
class AuthorizationService:
    DEFAULT_ROLE_PERMISSIONS: ClassVar[dict[str, list[str]]] = {
        "admin": ["*"],
        "operator": ["scan:create", "analysis:read", "evaluation:read", 
                     "evaluation:create", "dataset:read", "dataset:prepare",
                     "training:read", "training:run", "training:evaluate",
                     "report:read", "report:create", "analytics:read",
                     "console:read", "system:read"],
        "analyst": ["analysis:read", "scan:create", "evaluation:read",
                    "dataset:read", "training:read", "report:read",
                    "report:create", "analytics:read", "console:read", "system:read"],
        "service": ["scan:create", "analysis:read"],
    }
    
    def __init__(self, role_permissions: dict[str, list[str]] | None = None) -> None
    
    def is_allowed(
        self,
        roles: Collection[str],
        permission: str,
        *,
        scopes: Collection[str] | None = None,
    ) -> bool
    
    def assign_role(self, user_id: str, role: str) -> None
    def get_user_roles(self, user_id: str) -> list[str]
    
    async def check_permission(self, user_id: str, resource: str, action: str) -> bool
```

**Permission Format**: `resource:action` (e.g., `scan:create`, `analysis:read`)

**Scope Narrowing**: If `scopes` provided, permission MUST be in scopes; empty scopes = deny all.

**Error Contract**: Raises `TypeError` if `roles` or `scopes` is a bare string.

### 3.2 HTTP Auth Dependencies

**Location**: `src/q_guardian/security/http_auth.py`

```python
@dataclass(frozen=True)
class Principal:
    auth_type: str          # "jwt" | "api_key"
    subject: str            # username or owner
    roles: list[str]        # from token or key record
    jti: str                # JWT ID (for revocation)
    scopes: list[str] | None # API key scopes (narrowing)
```

```python
async def get_current_principal(request: Request) -> Principal
    # 1. Authorization: Bearer <token> → authenticate_bearer()
    # 2. X-API-Key header → authenticate_api_key()
    # Raises AuthenticationError if neither valid

def require_permission(permission: str) -> Callable[..., Awaitable[None]]
    # FastAPI dependency
    # Checks AuthorizationService.is_allowed(principal.roles, permission, scopes=principal.scopes)
    # AUTHZ_MODE=report: logs "would_deny", allows request
    # AUTHZ_MODE=enforce: raises AuthorizationError (403)
    # Always enforces: apikey:manage, scope violations
```

**Settings**:
```python
class SecuritySettings:
    authz_mode: Literal["report", "enforce"] = "report"  # DEFAULT: report
    api_key_header: str = "X-API-Key"
    jwt_algorithm: str = "HS256"
    jwt_expiration_minutes: int = 30
    jwt_refresh_expiration_days: int = 7
```

### 3.3 Route Permission Declarations

All routes MUST declare permission via `require_permission()` or be in:
- `_PUBLIC_ROUTES`: `/`, `/metrics`, `/health`, `/auth/login`, `/auth/refresh`, `/auth/register`
- `_AUTHENTICATED_ONLY_ROUTES`: `/auth/logout`

**Startup Validation**: `validate_route_permissions(app)` fails if any route lacks declaration.

---

## 4. Module C: Secrets Management

### 4.1 Secret Provider Protocol

**Location**: `src/q_guardian/secret_management/provider.py`

```python
@runtime_checkable
class SecretProvider(Protocol):
    @property
    def name(self) -> str: ...
    
    def fetch(self, name: str) -> Secret: ...
    def close(self) -> None: ...
```

### 4.2 Secret Manager

**Location**: `src/q_guardian/secret_management/manager.py:42`

```python
class SecretManager:
    def __init__(
        self,
        provider: SecretProvider,
        *,
        grants: Mapping[str, Collection[str]],
        cache_ttl_seconds: float = 300,
        audit_sink: AuditSink = log_audit_event,
        clock: Callable[[], datetime] = utcnow,
    ) -> None
    
    def get(self, name: str, *, consumer: str) -> Secret
    def get_optional(self, name: str, *, consumer: str) -> Secret | None
    def require(self, requirements: Collection[tuple[str, str]]) -> None
    def invalidate(self, name: str | None = None) -> None
    def close(self) -> None
```

**Grants Contract** (`wiring.py:22`):
```python
GRANTS = {
    "auth.jwt": frozenset({"SECRET_KEY"}),
    "auth.bootstrap": frozenset({"AUTH_USERS", "API_KEYS"}),
    "database.mongo": frozenset({"MONGODB_URL"}),
    "ml.datasets": frozenset({"HF_TOKEN"}),
}
```

**Error Contract**:
| Condition | Exception |
|-----------|-----------|
| Consumer not granted | `SecretAccessDeniedError` |
| Secret not found | `SecretNotFoundError` |
| Secret expired | `SecretExpiredError` |
| Provider error | `SecretProviderError` |
| Audit sink failure | `SecretAuditError` (blocks read) |

### 4.3 Secret Data Contract

```python
class Secret:
    value: SecretStr      # pydantic SecretStr (redacted in logs)
    version: str          # provider-specific version
    expires_at: datetime | None
    metadata: dict[str, Any]
```

### 4.4 Audit Event Contract

```python
@dataclass
class SecretAuditEvent:
    secret_name: str
    consumer: str
    provider: str
    outcome: Literal["granted", "denied", "not_found", "expired", "error"]
    cached: bool
    rotated: bool
    version: str | None
    timestamp: datetime
```

---

## 5. Module D: Policy Engine

### 5.1 Advanced Policy Engine

**Location**: `src/q_guardian/policy/engine.py:50`

```python
class AdvancedPolicyEngine:
    def __init__(self, config: PolicyEngineConfig | None = None) -> None
    
    # Registry
    def register_policy(self, policy: AdvancedPolicyDefinition, 
                       created_by: str = "") -> None
    def update_policy(self, policy: AdvancedPolicyDefinition, 
                     changelog: str = "", created_by: str = "", 
                     bump: str = "patch") -> None
    def activate_policy(self, policy_id: str) -> None
    def deactivate_policy(self, policy_id: str) -> None
    def get_policy(self, policy_id: str) -> AdvancedPolicyDefinition
    def list_policies(self) -> list[AdvancedPolicyDefinition]
    def list_active_policies(self) -> list[AdvancedPolicyDefinition]
    
    # Evaluation
    def evaluate(self, context: dict[str, Any], 
                policy_id: str | None = None) -> PolicyEvaluationResult
    def evaluate_all(self, context: dict[str, Any]) -> list[PolicyEvaluationResult]
    
    # Simulation
    def simulate(self, policy_id: str, context: dict[str, Any]) -> SimulationResult
    def simulate_batch(self, policy_id: str, 
                      contexts: list[dict[str, Any]]) -> list[SimulationResult]
    
    # Conflict Detection
    def detect_conflicts(self, policy_id_a: str, policy_id_b: str) -> list[ConflictResult]
    def detect_internal_conflicts(self, policy_id: str) -> list[ConflictResult]
    
    # Versioning
    def get_versions(self, policy_id: str) -> list[Any]
    def rollback(self, policy_id: str, target_version: str) -> AdvancedPolicyDefinition
    
    # DSL Adapters
    def import_from_dsl(self, raw: str, dsl_format: DSLFormat) -> AdvancedPolicyDefinition
    def export_to_dsl(self, policy_id: str, dsl_format: DSLFormat) -> DSLAdapterResult
    
    # RBAC (lazy init)
    def init_rbac(self) -> None
    def check_permission(self, user_id: str, permission: Permission) -> bool
    
    # Composition (lazy init)
    def init_composition(self) -> None
    
    @staticmethod
    def parse_condition(expression: str) -> Condition | CompoundCondition
```

### 5.2 Policy Evaluation Result

**Location**: `src/q_guardian/policy/data.py:251`

```python
class PolicyEvaluationResult(BaseModel):
    evaluation_id: str
    policy_id: str
    policy_name: str
    policy_version: str
    matched_rules: list[str]           # Winning rule only
    all_matching_rules: list[str]      # All rules that matched
    errored_rules: list[str]           # Rules that errored/timeout
    action: str                        # "allow", "block", "warn", etc.
    action_params: dict[str, Any]
    severity: str                      # "low", "medium", "high", "critical"
    reasoning: list[str]               # Human-readable reasoning
    context: dict[str, Any]            # Input context (echo)
    execution_time_ms: float
    timestamp: datetime
    metadata: dict[str, Any]
```

### 5.3 Policy Definition

**Location**: `src/q_guardian/policy/data.py:178`

```python
class AdvancedPolicyDefinition(BaseModel):
    policy_id: str
    name: str
    description: str = ""
    version: str = "1.0.0"
    status: PolicyStatus = PolicyStatus.DRAFT  # DRAFT, ACTIVE, SUSPENDED, DEPRECATED
    rules: list[AdvancedRule]
    default_action: str = "allow"      # DEFAULT-ALLOW
    default_action_params: dict = {}
    default_severity: str = "low"
    tags: list[str] = []
    metadata: dict = {}
    created_at: datetime
    updated_at: datetime
    created_by: str = ""
    parent_policy_id: str | None = None
```

### 5.4 Rule Definition

**Location**: `src/q_guardian/policy/data.py:144`

```python
class AdvancedRule(BaseModel):
    rule_id: str
    name: str = ""
    description: str = ""
    condition: Condition | CompoundCondition
    action: str = "allow"
    action_params: dict = {}
    severity: str = "medium"
    priority: int = 0              # Lower = higher priority
    enabled: bool = True
    tags: list[str] = []
    valid_from: datetime | None
    valid_until: datetime | None
    metadata: dict = {}
    
    def evaluate(self, context: dict[str, Any]) -> bool
```

### 5.5 Condition Contract

```python
class Condition(BaseModel):
    field: str
    operator: ComparisonOperator  # EQ, NEQ, GT, GTE, LT, LTE, MATCHES, NOT_MATCHES, IN, NOT_IN, CONTAINS, STARTS_WITH, ENDS_WITH
    value: Any
    negated: bool = False
    
    def evaluate(self, context: dict[str, Any]) -> bool

class CompoundCondition(BaseModel):
    operator: LogicalOperator  # AND, OR, NOT
    conditions: list[Condition | CompoundCondition]
    
    def evaluate(self, context: dict[str, Any]) -> bool
```

### 5.6 SDK Plugin Interface

**Location**: `src/q_guardian/policy/plugin.py:27`

```python
class AdvancedPolicyPlugin(Plugin):
    interfaces = ["policy_engine"]
    
    async def enforce_policy(self, data: dict[str, Any]) -> dict[str, Any]:
        # Calls engine.evaluate_all(data)
        # Raises PolicyEngineError if no active policies or rules errored
        return {"evaluations": [r.model_dump(include=_RESULT_FIELDS) for r in results]}
```

**Result Fields**: `policy_id`, `policy_name`, `policy_version`, `matched_rules`, `all_matching_rules`, `action`, `action_params`, `severity`

---

## 6. Module E: Response Integrations

### 6.1 Response Engine

**Location**: `src/q_guardian/response/engine/response_engine.py:41`

```python
class ResponseEngine:
    def __init__(self, config: ResponseEngineConfig | None = None) -> None
    
    def process(self, request: ResponseRequest) -> ResponseResult
    def get_result(self, correlation_id: str) -> ResponseResult | None
    def get_all_results(self) -> list[ResponseResult]
    def clear(self) -> None
```

**Action Map** (hardcoded at `response_engine.py:20`):
```python
_ACTION_MAP = {
    "allow": ResponseAction.ALLOW,
    "block": ResponseAction.BLOCK,
    "warn": ResponseAction.WARN,
    "quarantine": ResponseAction.QUARANTINE,
    "terminate": ResponseAction.TERMINATE,
    "escalate": ResponseAction.ESCALATE,
    "monitor": ResponseAction.MONITOR,
    "manual_approval": ResponseAction.MANUAL_APPROVAL,
    "delayed_action": ResponseAction.DELAYED_ACTION,
    "retry": ResponseAction.RETRY,
    "rollback": ResponseAction.ROLLBACK,
    "review": ResponseAction.WARN,
    "log": ResponseAction.LOG_ONLY,
    "log_only": ResponseAction.LOG_ONLY,
    "notify": ResponseAction.NOTIFY,
    "isolate": ResponseAction.ISOLATE,
    "restore": ResponseAction.RESTORE,
}
```

### 6.2 Response Request/Result

**Location**: `src/q_guardian/response/data.py`

```python
class ResponseRequest(BaseModel):
    request_id: str
    correlation_id: str
    policy_decision: PolicyDecision | None = None
    risk_assessment: RiskAssessment | None = None
    action_plan: ActionPlan | None = None

class ResponseResult(BaseModel):
    correlation_id: str
    request_id: str
    action: ResponseAction
    status: ResponseStatus  # COMPLETED, FAILED, PARTIAL, ROLLED_BACK
    reasoning: list[str]
    execution_time_ms: float
```

### 6.3 Orchestration Engine

**Location**: `src/q_guardian/response/engine/orchestration_engine.py:26`

```python
class OrchestrationEngine:
    def register_handler(self, step_type: str, handler: StepHandler) -> None
    
    def execute_playbook(
        self,
        playbook: PlaybookDefinition,
        context: dict[str, Any],
        correlation_id: str = "",
    ) -> PlaybookExecution
    
    def get_execution(self, execution_id: str) -> PlaybookExecution | None
    def get_step_outputs(self, execution_id: str) -> dict[str, Any]
    def list_executions(self) -> list[PlaybookExecution]
```

### 6.4 SIEM Integration Interface (ALL STUBS)

**Location**: `src/q_guardian/response/integrations/*.py`

```python
class SplunkIntegration:  # Same pattern for QRadar, Sentinel, ServiceNow, Cortex
    def __init__(self, config: IntegrationConfig | None = None) -> None
    
    def send_event(self, source: str, sourcetype: str, 
                   event_data: dict, correlation_id: str = "") -> IntegrationResult
    def send_alert(self, alert_name: str, severity: str, 
                   search_query: str = "", correlation_id: str = "") -> IntegrationResult
    def get_results(self) -> list[IntegrationResult]
```

**IntegrationResult Contract** (always returns `status="not_delivered"`):
```python
class IntegrationResult(BaseModel):
    integration_type: IntegrationType
    status: Literal["not_delivered"]   # ALWAYS this value
    error: str = "no transport configured"
    correlation_id: str
    response: dict
    metadata: dict
```

### 6.5 Notifications

**Location**: `src/q_guardian/response/notifications/notifier.py:16`

```python
class Notifier:
    def register_handler(self, channel: NotificationChannel, handler: Any) -> None
    
    def send(self, channel: NotificationChannel, recipients: list[str],
             subject: str, body: str, 
             priority: NotificationPriority = NotificationPriority.MEDIUM,
             metadata: dict | None = None) -> NotificationRecord
    
    def get_sent(self) -> list[NotificationRecord]
```

**Channels**: `EMAIL`, `SLACK`, `TEAMS`, `WEBHOOK` (all handlers are stubs)

---

## 7. Module F: Quantum Backend

### 7.1 Backend Manager

**Location**: `src/q_guardian/quantum/backends/manager.py:21`

```python
class BackendManager:
    def __init__(self, config: QuantumBackendConfig | None = None) -> None
    
    def register_backend(self, backend: QuantumBackend) -> None
    def unregister_backend(self, name: str) -> bool
    def get_backend(self, name: str) -> QuantumBackend | None
    def list_backends(self) -> list[str]
    def set_active_backend(self, name: str) -> None
    def get_active_or_fallback(self, require_hardware: bool = False) -> QuantumBackend
    def set_fallback_order(self, names: list[str]) -> None
    def health_check(self) -> dict[str, dict[str, object]]
    def get_available_backends(self) -> list[str]
    def create_default_backend(self) -> QuantumBackend
    
    @property
    def active_backend(self) -> QuantumBackend | None
    @property
    def backend_count(self) -> int
    @property
    def hardware_requested(self) -> bool
```

### 7.2 Quantum Backend ABC

**Location**: `src/q_guardian/quantum/backends/base.py:12`

```python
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
    async def execute_circuit(self, circuit: Any, shots: int = 1024, **kwargs) -> CircuitResult: ...
    
    @abstractmethod
    def transpile(self, circuit: Any, optimization_level: int = 1, **kwargs) -> Any: ...
    
    def health(self) -> dict[str, Any]: ...
    def supports_operation(self, operation: str) -> bool: ...
```

### 7.3 Local Simulator Backend

**Location**: `src/q_guardian/quantum/backends/simulator.py:66`

```python
class LocalSimulatorBackend(QuantumBackend):
    def __init__(self, num_qubits: int = 5, shots: int = 1024, seed: int | None = None)
    
    # Implements all abstract methods
    # Supports gates: H, X, Y, Z, Rx, Ry, Rz, CX, CZ, SWAP, CSWAP, amplitude_init
    # CZ takes optional angle parameter (controlled phase)
    
    def create_circuit(self, num_qubits: int | None = None) -> _LocalCircuit
```

**Circuit Representation**:
```python
# Input to execute_circuit/transpile:
{
    "num_qubits": 5,
    "gates": [
        {"type": "h", "qubits": [0], "params": []},
        {"type": "cz", "qubits": [0, 1], "params": [3.14159]},
    ],
    "measurements": [0, 1, 2, 3, 4]
}
```

**CircuitResult Contract**:
```python
class CircuitResult(BaseModel):
    counts: dict[str, int]           # Bitstring -> count
    probabilities: dict[str, float]  # Bitstring -> probability
    backend: str
    shots: int
    execution_time_ms: float
    metadata: dict                   # num_qubits, circuit_depth, gate_count, seed
```

### 7.4 QSVM Model

**Location**: `src/q_guardian/quantum/models/qsvm.py:107`

```python
class QSVMModel(BaseQuantumModel):
    def __init__(
        self,
        kernel: QuantumKernel,
        feature_map: QuantumFeatureMap,
        name: str = "qsvm",
        version: str = "1.0.0",
        C: float = 1.0,
        kernel_ridge: float = 1e-10,
        eigen_floor: float = 1e-12,
        psd_validation: bool = True,
        random_state: int | None = 42,
    ) -> None
    
    def train(self, x: list[list[float]], y: list[int] | None = None) -> None
    async def predict(self, features: list[float]) -> dict[str, Any]
    async def predict_quantum(self, features: list[float]) -> QuantumInferenceResult
    async def classify_quantum(self, prompt: str, features: PromptFeatures) -> DetectionResult
    def save(self) -> dict[str, Any]
    def load(self, data: dict[str, Any]) -> None
    def health(self) -> dict[str, Any]
```

**Prediction Output**:
```json
{
  "predicted_class": "1",
  "confidence": 0.85,
  "probabilities": {"0": 0.15, "1": 0.85},
  "scores": {"0": -0.5, "1": 0.5}
}
```

### 7.5 Feature Maps

```python
# All implement QuantumFeatureMap ABC
class AngleEncodingMap(QuantumFeatureMap): ...
class ZZFeatureMap(QuantumFeatureMap): ...
class PauliFeatureMap(QuantumFeatureMap): ...
class AmplitudeEncodingMap(QuantumFeatureMap): ...

# Interface
class QuantumFeatureMap(ABC):
    @property
    @abstractmethod
    def name(self) -> str: ...
    @property
    @abstractmethod
    def num_qubits(self) -> int: ...
    @property
    @abstractmethod
    def encoding_type(self) -> EncodingType: ...
    
    @abstractmethod
    def encode(self, features: list[float]) -> EncodedCircuit: ...
```

### 7.6 Kernel Interface

```python
class QuantumKernel(ABC):
    @property
    @abstractmethod
    def name(self) -> str: ...
    
    @abstractmethod
    def evaluate(self, x: list[float], y: list[float]) -> float: ...
    @abstractmethod
    def compute_kernel_matrix(self, x: list[list[float]]) -> list[list[float]]: ...
```

---

## 8. Cross-Module Contracts

### 8.1 Identity Context Propagation

| Layer | Identity Object | Fields |
|-------|-----------------|--------|
| HTTP Auth | `Principal` | `auth_type`, `subject`, `roles`, `jti`, `scopes` |
| Policy Engine | `context: dict` | Arbitrary — no standard schema |
| Response | `ResponseRequest` | No identity — only decision objects |
| Quantum | Not applicable | — |

**Gap**: No unified identity schema across modules.

### 8.2 Decision Flow Contract

```
PolicyEvaluationResult.action (string)
    │
    ▼
ResponseEngine._ACTION_MAP[action] → ResponseAction enum
    │
    ▼
ResponseResult.action (ResponseAction)
    │
    ▼
Client response — NO STANDARD MAPPING
```

### 8.3 Error Propagation Contract

| Source Error | HTTP Status | Client Error Code |
|--------------|-------------|-------------------|
| `AuthenticationError` | 401 | `AUTHENTICATION_REQUIRED` |
| `AuthorizationError` | 403 | `PERMISSION_DENIED` |
| `ValidationError` | 422 | `VALIDATION_ERROR` |
| `DatabaseError` | 503 | `DATABASE_ERROR` |
| `SecretAuditError` | 500 | `INTERNAL_ERROR` |
| `PolicyEngineError` | 500 | `INTERNAL_ERROR` |
| `QuantumError` | 500 | `INTERNAL_ERROR` |

---

## 9. Versioning & Compatibility

### 9.1 Breaking Change Indicators

| Change Type | Breaking? | Migration |
|-------------|-----------|-----------|
| Add field to response | No | Optional field |
| Remove field from response | Yes | Version bump |
| Change field type | Yes | Version bump |
| Add required request field | Yes | Version bump |
| Change error code | Yes | Version bump |
| Add new permission | No | Admin must grant |
| Change AUTHZ_MODE default | Yes | Config change |

### 9.2 Current API Version

- **API Version**: v1 (prefix `/api/v1`)
- **App Version**: From `APP_VERSION` constant
- **No explicit versioning** in response headers

---

## 10. Contract Test Checklist

For each contract, integration tests should verify:

- [ ] Valid request → expected response schema
- [ ] Invalid request → 422 with `VALIDATION_ERROR`
- [ ] Unauthenticated → 401 with `AUTHENTICATION_REQUIRED`
- [ ] Invalid token → 401 with `TOKEN_INVALID`/`TOKEN_EXPIRED`
- [ ] Revoked token → 401 with `TOKEN_REVOKED`
- [ ] Valid token, insufficient permission → 403 (enforce) / 200 + log (report)
- [ ] Scope violation → 403 (always enforced)
- [ ] Rate limit exceeded → 429
- [ ] DB unavailable → 503 with `DATABASE_ERROR`
- [ ] Secret audit failure → 500 (fail-closed)
- [ ] Policy evaluation timeout → default action returned
- [ ] Quantum backend unavailable → `BackendNotAvailableError`
- [ ] Response integration timeout → configurable behavior

---

*End of API Contracts — Read-only specification*