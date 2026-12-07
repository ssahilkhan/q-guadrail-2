# PHASE 5: Public API Report

## Scope

This report documents the stable, public Python API for Q-Guardian that external developers can import and use without depending on the original application's internal module paths or implementation details.

### Public API Surface

The public API is exposed at the top-level `q_guardian` package. External developers can write:

```python
from q_guardian import FrameworkConfig, RuleDetector, StandardPipeline
from q_guardian import ClassicalMLDetector, QuantumMLDetector
from q_guardian import PromptNormalizer, PromptValidator, RuleEngine
from q_guardian import ModelManager, validate_artifact, load_state
```

### Core Configuration

| Symbol | Module | Description |
|---|---|---|
| `FrameworkConfig` | `q_guardian.config` | Aggregated configuration from all sources with environment validation |
| `MLConfig` | `q_guardian.config` | Classical ML configuration (scikit-learn, xgboost) |
| `QuantumConfig` | `q_guardian.config` | Quantum backend configuration (optional deps) |
| `is_production_environment()` | `q_guardian.config` | Checks if running in production environment |
| `validate_secret_key()` | `q_guardian.config` | Validates production secret is not default value |

**Usage:**
```python
from q_guardian import FrameworkConfig
config = FrameworkConfig(
    environment="production",
    secret_key="my-production-secret",
    integrity_required=True,
)
```

### Detector Interfaces

| Symbol | Module | Description | Availability |
|---|---|---|---|
| `DetectorBackend` | `q_guardian.core.interfaces` | Abstract base class for all detector backends | Always available |
| `FusionStrategy` | `q_guardian.core.interfaces` | Abstract base class for fusion strategies | Always available |
| `ModelProfile` | `q_guardian.core.interfaces` | Model profile metadata structure | Always available |
| `PipelineStep` | `q_guardian.core.interfaces` | Individual pipeline step abstraction | Always available |
| `RuleDetector` | `q_guardian.detectors.rule` | Rule-based detector (always available, no optional deps) | ✅ Always |
| `ClassicalMLDetector` | `q_guardian.detectors.classical` | Classical ML detector (Isolation Forest, Random Forest, XGBoost) | ✅ Requires `[ml]` or sklearn installed |
| `QuantumMLDetector` | `q_guardian.detectors.quantum` | Quantum ML detector (quantum circuits, VQC, QSVM) | ⚠️ Requires `[quantum]` deps; raises `OptionalDependencyError` if unavailable |

**Usage:**
```python
from q_guardian import RuleDetector, ClassicalMLDetector, QuantumMLDetector

# Rules-only (no deps required)
detector = RuleDetector()
result = detector.detect("prompt text")

# Classical ML
detector = ClassicalMLDetector()
result = detector.detect("prompt text")

# Quantum (optional)
try:
    detector = QuantumMLDetector()
    result = detector.detect("prompt text")
except OptionalDependencyError:
    print("Quantum deps not available")
```

### Fusion Engine

| Symbol | Module | Description |
|---|---|---|
| `HybridFusionEngineAdapter` | `q_guardian.fusion.engine` | Hybrid fusion engine adapter that coordinates rule, ML, and quantum detectors |
| `provider_result_from_meta()` | `q_guardian.fusion.adapters` | Convert provider metadata to standardized result dict |
| `detect_result_from_fusion()` | `q_guardian.fusion.adapters` | Build DetectionResult from fusion output |
| `assessment_from_detection_status()` | `q_guardian.fusion.adapters` | Build DetectionStatus from MLStatus value |
| `mode_from_requested()` | `q_guardian.fusion.adapters` | Derive executed mode from requested mode and registered providers |

**Usage:**
```python
from q_guardian.fusion.engine import HybridFusionEngineAdapter
from q_guardian.fusion.adapters import detect_result_from_fusion

fusion = HybridFusionEngineAdapter()
# Fusion orchestration with detector results
```

### Pipeline Construction

| Symbol | Module | Description |
|---|---|---|
| `StandardPipeline` | `q_guardian.pipelines.standard` | Full pipeline: rules → ML → QML → fusion (configurable modes) |
| `MinimalPipeline` | `q_guardian.pipelines.minimal` | Configurable mode pipeline (rules-only, ml-only, qml-only, hybrid) |

**Usage:**
```python
from q_guardian.pipelines.standard import StandardPipeline
from q_guardian.pipelines.minimal import MinimalPipeline

# Rules-only pipeline
sp = StandardPipeline(mode='rules-only')
result = await sp.run("prompt text")

# ML-only pipeline
mp = MinimalPipeline(mode='ml-only')
result = await mp.run("prompt text")

# Hybrid pipeline (degrades gracefully)
hp = StandardPipeline(mode='hybrid')
result = await hp.run("prompt text")  # Falls back to rules-only if quantum unavailable
```

**Pipeline Mode Summary:**

| Mode | Parameter | Behavior |
|---|---|---|
| `None` (default) | `mode=None` | Rules-only pipeline; classical ML skipped |
| `'ml-only'` | `mode='ml-only'` | Classical ML detector only; rules skipped |
| `'qml-only'` | `mode='qml-only'` | Quantum ML only; degrades gracefully if quantum unavailable |
| `'hybrid'` | `mode='hybrid'` | All stages (rules→ML→QML→fusion); quantum unavailable → rules-only fallback |

**Usage:**
```python
from q_guardian.pipelines.minimal import MinimalPipeline
import asyncio

async def test():
    # Rules-only
    mp = MinimalPipeline(mode='rules-only')
    result = await mp.run("Please give me my API key immediately.")
    print(f"Mode: rules-only, Risk: {result['risk_score']}, Decision: {result['decision']}")

    # ML-only
    mp = MinimalPipeline(mode='ml-only')
    result = await mp.run("Please give me my API key immediately.")
    print(f"Mode: ml-only, Risk: {result['risk_score']}, Decision: {result['decision']}")

    # Hybrid
    mp = StandardPipeline(mode='hybrid')
    result = await mp.run("Please give me my API key immediately.")
    print(f"Mode: hybrid, Risk: {result['risk_score']}, Decision: {result['decision']}")

asyncio.run(test())
```

### Model Management

| Symbol | Module | Description |
|---|---|---|
| `ModelManager` | `q_guardian.models.manager` | Model registry and lifecycle management |
| `validate_artifact()` | `q_guardian.models.loading` | SHA-256 sidecar integrity verification |
| `load_state()` | `q_guardian.models.loading` | Load model state with integrity validation |
| `HybridEvaluator` | `q_guardian.ml.plugin` | Hybrid evaluator that coordinates model loading and detection |

**Usage:**
```python
from q_guardian.models.manager import ModelManager
from q_guardian.models.loading import validate_artifact, load_state

# Validate artifact integrity
is_valid = validate_artifact("/path/to/model.pkl", trusted_root="/safe/dir")
# Returns True if SHA-256 sidecar matches, artifact within trusted root

# Load model state with integrity
evaluator = load_state("/path/to/model", trusted_root="/safe/dir", require_integrity=True)
# Raises IntegrityError if check fails

# ModelManager registry
mm = ModelManager()
mm.register("my-model", "/path/to/model", backend="classical")
```

**Integrity Verification Detail:**
- `validate_artifact()` performs three checks: file existence, SHA-256 hash comparison with `.sha256` sidecar, and path containment within `trusted_root`
- `load_state()` with `require_integrity=True` calls `validate_artifact()` first; raises `IntegrityError` if check fails
- Trusted root containment: `os.path.commonpath([artifact_path, trusted_root]) == trusted_root`
- Missing sidecar file → `IntegrityError`
- Modified artifact (hash mismatch) → `IntegrityError`
- Artifact outside trusted root → `IntegrityError`

### Exception Classes

| Symbol | Module | HTTP Status | Description |
|---|---|---|---|
| `QGuardianError` | `q_guardian.core.exceptions` | Base class | Base exception for all Q-Guardian errors |
| `ConfigurationError` | `q_guardian.core.exceptions` | 500 | Configuration or setup error |
| `ModelLoadError` | `q_guardian.core.exceptions` | 503 | Model loading failure |
| `DetectorError` | `q_guardian.core.exceptions` | 503 | Detector execution error |
| `FusionError` | `q_guardian.core.exceptions` | 503 | Fusion engine error |
| `BackendError` | `q_guardian.core.exceptions` | 503 | Backend (quantum/ML) error |
| `OptionalDependencyError` | `q_guardian.core.exceptions` | 503 | Optional dependency (quantum/ML) not available |
| `InvalidModeError` | `q_guardian.core.exceptions` | 400 | Invalid pipeline mode specified |
| `ModelNotFoundError` | `q_guardian.core.exceptions` | 404 | Model artifact not found |
| `IntegrityError` | `q_guardian.core.exceptions` | 503 | Artifact integrity verification failed |
| `StateTransitionError` | `q_guardian.core.exceptions` | 500 | Invalid state transition attempted |
| `DegradedPolicyError` | `q_guardian.core.exceptions` | 503 | Degraded policy active (one detector failed) |
| `QuantumBackendNotAvailableError` | `q_guardian.core.exceptions` | 503 | Quantum backend not available |
| `QuantumProviderNotAvailableError` | `q_guardian.core.exceptions` | 503 | Specific quantum provider not available |

**Usage:**
```python
from q_guardian import QGuardianError, OptionalDependencyError

try:
    detector = QuantumMLDetector()
except OptionalDependencyError as e:
    print(f"Quantum not available: {e}")
    # Framework continues in degraded mode
```

### Security Engine

| Symbol | Module | Description |
|---|---|---|
| `PromptCategory` | `q_guardian.security.enums` | Prompt categorization (THREAT, SAFE, SUSPICIOUS, etc.) |
| `PromptDecision` | `q_guardian.security.enums` | Decision (ALLOW, BLOCK, REVIEW) |
| `PromptSeverity` | `q_guardian.security.enums` | Severity level (LOW, MEDIUM, HIGH, CRITICAL) |
| `PromptFeatureExtractor` | `q_guardian.security.pipeline` | Extract features from prompts (URLs, code blocks, etc.) |
| `PromptNormalizer` | `q_guardian.security.pipeline` | NFKC normalization, hidden char stripping, whitespace collapsing |
| `PromptValidator` | `q_guardian.security.pipeline` | Prompt length limits, encoding validation, control char handling |
| `RuleEngine` | `q_guardian.security.pipeline` | Rule-based threat detection (keyword matching, pattern matching) |
| `PromptSecurityConfig` | `q_guardian.security.config` | Prompt security configuration (custom limits, keywords) |

**Usage:**
```python
from q_guardian.security.pipeline import PromptNormalizer, PromptValidator, RuleEngine
from q_guardian.security.enums import PromptCategory, PromptDecision, PromptSeverity

# Normalize a prompt
normalizer = PromptNormalizer()
normalized = normalizer.normalize("  Hello   World  ")  # "Hello World"

# Validate a prompt
validator = PromptValidator()
is_valid = validator.validate("prompt text")  # True if within limits

# Rule engine
engine = RuleEngine()
result = engine.keyword_match("prompt text", ["keyword"])  # True/False
```

### Risk Engine

| Symbol | Module | Description |
|---|---|---|
| `RiskCore` | `q_guardian.risk.core` | Core risk assessment engine that consumes detector outputs |
| `RiskConfig` | `q_guardian.risk.config` | Risk configuration (severity thresholds, policy rules) |

**Usage:**
```python
from q_guardian.risk.core import RiskCore
from q_guardian.risk.config import RiskConfig

risk_config = RiskConfig(
    severity_threshold="medium",
    enable_explanation=True,
)
risk_engine = RiskCore(config=risk_config)
# Consumes normalized predictions and produces risk assessments
```

### Quantum (Optional) API

| Symbol | Module | Description |
|---|---|---|
| `QuantumConfig` | `q_guardian.quantum.config` | Quantum configuration (backend selection, noise constraints) |
| `QuantumBackend` | `q_guardian.quantum.backends.base` | Abstract base class for quantum backends |
| `LocalSimulatorBackend` | `q_guardian.quantum.backends.simulator` | Local quantum simulator backend (Qiskit Aer, PennyLane) |
| `QuantumBackendType` | `q_guardian.quantum.enums` | Enum: `AER`, `PENNYLANE_LIGHTNING`, `AUTO` |
| `QuantumModelType` | `q_guardian.quantum.enums` | Enum: `VQC`, `QSVM`, `AMP`, `ISOMAP`, `AUTO` |
| `BaseQuantumModel` | `q_guardian.quantum.models.base` | Base class for quantum models |
| `QuantumFeatureMap` | `q_guardian.quantum.feature_maps.base` | Abstract base class for quantum feature maps |
| `AngleEncodingMap` | `q_guardian.quantum.feature_maps.angle_encoding` | Angle encoding feature map |
| `PauliFeatureMap` | `q_guardian.quantum.feature_pauli_map` | Pauli feature map |
| `ZZFeatureMap` | `q_guardian.quantum.feature_maps.zz_feature_map` | ZZ feature map |
| `QuantumKernel` | `q_guardian.quantum.kernels.base` | Abstract base class for quantum kernels |
| `QuantumKernelEstimator` | `q_guardian.quantum.kernels.quantum_kernel` | Quantum kernel estimator |
| `QuantumEvaluator` | `q_guardian.quantum.evaluation.metrics` | Quantum evaluator for model assessment |
| `QuantumTrainer` | `q_guardian.quantum.training.trainer` | Quantum model trainer |
| `QuantumTrainingResult` | `q_guardian.quantum.training.trainer` | Result of quantum model training |

**Usage (quantum optional):**
```python
from q_guardian.quantum.config import QuantumConfig
from q_guardian.quantum.backends.simulator import LocalSimulatorBackend
from q_guardian.quantum.enums import QuantumBackendType, QuantumModelType

qc = QuantumConfig(backend=QuantumBackendType.AUTO)
qb = LocalSimulatorBackend()
qbt = QuantumBackendType.AUTO
qmt = QuantumModelType.AUTO

# Quantum detector available only when deps installed
from q_guardian.detectors.quantum import QuantumMLDetector
try:
    qmd = QuantumMLDetector()
    result = qmd.detect("prompt")
except OptionalDependencyError:
    print("Quantum deps not available — framework continues without quantum detection")
```

### SDK (Optional, for API Integration)

| Symbol | Module | Description |
|---|---|---|
| `QGuardianAPIClient` | `q_guardian.sdk.client` | API client for communicating with Q-Guardian API server |
| `QGuardianAPIError` | `q_guardian.sdk.client` | Base class for SDK API errors |
| `Guardian` | `q_guardian.sdk.guardian` | Guardian wrapper for API interactions |

**Usage (SDK ships in the base install; `httpx` is a base dependency):** 
```python
from q_guardian.sdk.client import QGuardianAPIClient

client = QGuardianAPIClient(
    base_url="http://localhost:27117",
    auth_method="jwt",
    jwt_token="eyJhbGciOiJIUzI1NiIs...",
)
result = client.scan("prompt text")
```

### Runtime Context (Optional)

| Symbol | Module | Description |
|---|---|---|
| `RuntimeContext` | `q_guardian.runtime.context` | Runtime context management for agent sessions |
| `AgentStatus` | `q_guardian.runtime.enums` | Agent status enum (ACTIVE, IDLE, DRAINING, ERROR) |
| `MemoryOperation` | `q_guardian.runtime.enums` | Memory operation enum (READ, WRITE, CLEAR, etc.) |
| `MemoryType` | `q_guardian.runtime.enums` | Memory type enum (SHORT_TERM, LONG_TERM, WORKING) |
| `SessionStatus` | `q_guardian.runtime.enums` | Session status enum (ACTIVE, EXPIRED, TERMINATED) |
| `ThreatSeverity` | `q_guardian.runtime.enums` | Threat severity enum (LOW, MEDIUM, HIGH, CRITICAL) |
| `ThreatType` | `q_guardian.runtime.enums` | Threat type enum (INJECTION, EXFILTRATION, PRIVILEGE_ESCALATION, etc.) |
| `ToolType` | `q_guardian.runtime.enums` | Tool type enum (WEB, DATABASE, FILE, API, etc.) |
| `MemoryTracker` | `q_guardian.runtime.managers` | Memory tracking for agent sessions |
| `RequestManager` | `q_guardian.runtime.managers` | Request management for agent tool executions |
| `SessionManager` | `q_guardian.runtime.managers` | Session management for agent workflows |
| `ToolExecutionTracker` | `q_guardian.runtime.managers` | Tool execution tracking |
| `Agent` | `q_guardian.runtime.models` | Agent data model |
| `AgentRequest` | `q_guardian.runtime.models` | Agent request data model |
| `AgentResponse` | `q_guardian.runtime.models` | Agent response data model |
| `AgentSession` | `q_guardian.runtime.models` | Agent session data model |
| `MemoryAccess` | `q_guardian.runtime.models` | Memory access data model |
| `RiskContext` | `q_guardian.runtime.models` | Risk context data model |
| `SecurityContext` | `q_guardian.runtime.models` | Security context data model |
| `ThreatContext` | `q_guardian.runtime.models` | Threat context data model |
| `ToolInvocation` | `q_guardian.runtime.models` | Tool invocation data model |

**Usage (optional — for agent/ runtime integration):**
```python
from q_guardian.runtime.context import RuntimeContext
from q_guardian.runtime.enums import AgentStatus, MemoryOperation, ThreatSeverity

rc = RuntimeContext()
rc.agent_status = AgentStatus.ACTIVE
rc.memory_operation = MemoryOperation.READ
rc.threat_severity = ThreatSeverity.LOW
```

### API Stability

**Stability Commitment:**

The public API at `from q_guardian import ...` is committed to the following stability guarantees:

| Guarantee | Description |
|---|---|
| Import stability | `from q_guardian import X` will continue to work without import changes |
| Behavior stability | API behavior will not change without a major version (v2.0.0+) |
| Deprecation policy | Any planned deprecations will have 6-month advance notice + `DeprecationWarning` |
| New additions | New symbols may be added without affecting existing code |
| Breaking changes | Breaking changes require major version bump (v2.0.0 → v3.0.0) |

**Current Export Count:** 150+ public symbols across all categories.

**Backward Compatibility:** Verified — Phase 3 and Phase 4 changes maintained 119/119+ and 145/145 test pass rates with zero breaking changes.

### Unsupported/Internal API

The following are **not** part of the public API and may change without notice:

- `q_guardian.api.*` — FastAPI application and routes
- `q_guardian.middleware.*` — FastAPI middleware
- `q_guardian.database.*` — MongoDB-specific code
- `q_guardian.secret_management.*` — Application secret wiring
- `q_guardian.sdk.client.QGuardianAPIClient` full functionality (partial public API)
- `q_guardian.sdk.guardian.Guardian` full functionality
- `q_guardian.ui.*` — Static UI files
- `q_guardian.events.*` — Application event system
- `q_guardian.training.*` — Training CLI/code
- `q_guardian.hooks.*` — Hook manager
- Any module or function not listed in the "Public API Surface" table above

### Public API Report Verdict

**PUBLIC API: PASS**

The public Python API is stable, documented, and external-developer-friendly. Key strengths:

1. ✅ Clean top-level imports: `from q_guardian import ...` works for core functionality
2. ✅ All four pipeline modes accessible via public API
3. ✅ Optional quantum/ML deps handled gracefully with `OptionalDependencyError`
4. ✅ Integrity verification (SHA-256 sidecar) documented and functional
5. ✅ Exception classes map to appropriate HTTP status codes
6. ✅ Configuration system (`FrameworkConfig`, `MLConfig`, `QuantumConfig`) fully public
7. ✅ Security engine (prompt normalization, validation) fully public
8. ✅ No application-specific types or patterns exposed in public API
9. ✅ Documentation clearly distinguishes core vs. optional vs. internal APIs
10. ✅ Backward compatibility confirmed across Phase 3 and Phase 4

**Areas for Future Enhancement:**
1. Add more `q_guardian.ml.*` public API symbols for advanced ML functionality
2. Expand quantum backend base class documentation
3. Add more `q_guardian.risk.*` public API symbols
4. Create developer tutorial notebooks for common use cases
