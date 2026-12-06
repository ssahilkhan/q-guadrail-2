# PHASE 3: Framework Integration & System-Level Validation

## Integration Assessment

### Existing Application Architecture

The existing Q-Guardian application consists of:

- **API Layer** (`src/q_guardian/api/`): FastAPI application with endpoints for prompt scanning (`/api/v1/scan`), analysis history (`/api/v1/{analysis_id}`), console UI, and system management.
- **Detection Pipeline** (`q_guardian.ml.plugin.ThreatAnalysisPlugin`): The core pipeline implementing normalize -> validate -> features -> rules -> optional ML/quantum -> policy -> decision. Uses `ThreatAnalysisPlugin` with an `inference_engine` that registers detectors and classifiers.
- **Model Evaluation** (`q_guardian.evaluation.pipeline.HybridEvaluator`): Loads trained model checkpoints and evaluates them over dataset pools. Uses `HybridEvaluator.load_state()` with artifact integrity validation.
- **Configuration** (`q_guardian.config.settings.AppSettings` + `q_guardian.config.settings.SecuritySettings`): Pydantic-settings based configuration read from `.env` files with `APP_`, `MONGODB_`, `CORS_`, `RATE_LIMIT_`, etc. prefixes.
- **Quantum Backends** (`q_guardian.quantum.backends`): Local simulator, Qiskit Aer, Qiskit IBM Runtime. Status reported per-scan with `quantum_status` dict.
- **Security** (`q_guardian.security`): Prompt security config, decision engine, inference contract (mode/quantum backend management), threat analysis plugin, components/status reporting.
- **Endpoints** (`src/q_guardian/api/v1/endpoints/`): Analysis scan, analysis retrieval, history listing, plus system/health/security/datasets/training/console endpoints.
- **UI** (`src/q_guardian/ui/`): Static console user interface.

### New Framework Components (Phase 2)

- **Core interfaces** (`q_guardian.core.interfaces`): `DetectorBackend` (abstract base), `FusionStrategy` (abstract base), `ModelProfile`, `PipelineStep`, `DetectionPipeline`.
- **Core exceptions** (`q_guardian.core.exceptions`): `QGuardianError` + 12 subclasses including `ConfigurationError`, `ModelLoadError`, `DetectorError`, `FusionError`, `BackendError`, `OptionalDependencyError`, `InvalidModeError`, `ModelNotFoundError`, `IntegrityError`, `StateTransitionError`, `DegradedPolicyError`, `QuantumBackendNotAvailableError`, `QuantumProviderNotAvailableError`.
- **Detectors** (`q_guardian.detectors`): `RuleDetector` (always available, uses existing RuleEngine), `ClassicalMLDetector` (sklearn/xgboost with graceful fallback), `QuantumMLDetector` (PennyLane/Qiskit optional, graceful degradation).
- **Backends** (`q_guardian.backends`): `ClassicalBackend` (sklearn/xgboost inference), `QuantumBackend` (optional deps, graceful degradation).
- **Fusion** (`q_guardian.fusion`): `HybridFusionEngineAdapter` wrapping `q_guardian.quantum.fusion.HybridFusionEngine` with `WeightedVotingStrategy`.
- **Models** (`q_guardian.models`): `ModelManager` wrapping `q_guardian.ml.models.model_manager.ModelManager`; `validate_artifact()` and `load_state()` with sha256 sidecar verification, WindowsPath shim, trusted-root containment.
- **Pipelines** (`q_guardian.pipelines`): `StandardPipeline` (default: rules → classical ML → quantum → fusion), `MinimalPipeline` (configurable: rules-only/ML-only/qml-only/hybrid), `base.py` (PipelineStep + DetectionPipeline interfaces).
- **Config** (`q_guardian.config`): `MLConfig` (anomaly_threshold, classification_threshold, ml_mode, quantum_backend, quantum_feature_count, shots), `QuantumConfig` (backend, quantum_feature_count, shots, fallback_mode), `FrameworkConfig` (aggregates ML+Quantum, env var support, from_dict/from_env).

### Integration Mapping

| Existing component | New framework component | Integration status | Required action |
|---|---|---|---|
| `ThreatAnalysisPlugin` | `StandardPipeline` / `MinimalPipeline` | Partial overlap | Add mode parameter to `/scan` endpoint to delegate to framework pipelines; plugin pipeline remains default |
| `HybridEvaluator` | `ModelManager` / `validate_artifact` / `load_state` | Complementary | Framework `validate_artifact()` / `load_state()` can enhance existing HybridEvaluator artifact loading with integrity checks |
| `MLConfig` | `FrameworkConfig.ml` | Supersets | `FrameworkConfig` absorbs `MLConfig` values; existing `MLConfig` still used by `AnalysisService`; gradual migration possible |
| Quantum backends | `QuantumBackend` | New optional layer | `Framework.QuantumBackend` can supplement existing quantum status reporting in `models_status()` |
| Detection endpoints | Framework pipelines | New capability | Add `mode` query parameter to `/api/v1/scan` supporting `rules-only`, `ml-only`, `qml-only`, `hybrid` |
| `AnalysisService.components()` | `Pipeline health()` | Complementary | Framework `health()` can augment existing component status reporting |
| `AnalysisService.ml_readiness()` | `FrameworkConfig` | Supersets | `FrameworkConfig.from_env()` provides env-based config; `AnalysisService.ml_readiness()` still manages runtime state |
| `INFERENCE_MODE` / `REQUESTED_QUANTUM_BACKEND` | `FrameworkConfig.mode` / `FrameworkConfig.quantum.backend` | Mapping needed | Map existing inference mode/quantum backend strings to FrameworkConfig values |
| SCAN_FUSION_STRATEGY | `HybridFusionEngineAdapter` | Replacement | Framework fusion engine can replace direct strategy usage; backward compat via strategy name |

### Directly Reusable Components

- `q_guardian.core.exceptions` — Exception hierarchy can replace existing custom exceptions
- `q_guardian.core.interfaces` — Abstractions can define new contract boundaries
- `q_guardian.detectors.RuleDetector` — Always-available rule detection, replaces direct RuleEngine usage in new code
- `q_guardian.detectors.ClassicalMLDetector` — sklearn/xgboost with fallback, can supplement ML pipeline
- `q_guardian.detectors.QuantumMLDetector` — Optional quantum detection, can supplement existing quantum status
- `q_guardian.models.Manager` — Model lifecycle with integrity validation, complements `HybridEvaluator.load_state()`
- `q_guardian.pipelines.StandardPipeline` — Default detection pipeline, can replace plugin pipeline when mode=hybrid
- `q_guardian.pipelines.MinimalPipeline` — Configurable detection pipeline, enables mode switching
- `q_guardian.config.FrameworkConfig` — Unified config, can eventually replace scattered settings

### Components Requiring Adapters

| Integration | Adapter Needed | Approach |
|---|---|---|
| `/api/v1/scan` endpoint | Mode parameter | Add `mode: str = Body(...)` query parameter; map to `FrameworkConfig.mode`; delegate to `StandardPipeline` or `MinimalPipeline` |
| `AnalysisService.scan()` | Pipeline mode support | Pass `inference_mode` and `quantum_backend` through; when mode specified, use framework pipeline instead of plugin pipeline |
| Model loading | `validate_artifact()` / `load_state()` | Use framework integrity checks alongside existing `HybridEvaluator.load_state()` |
| Component status reporting | `Pipeline.health()` | Add framework health info to existing `components()` response |
| Configuration | `FrameworkConfig` | Add `FrameworkConfig` as alternative to `MLConfig`; migrate endpoints gradually |

### Components That Must Remain Independent

- `ThreatAnalysisPlugin` with its internal pipeline sequence — core scanning path; cannot be removed without breaking existing workflows
- `HybridEvaluator` with its checkpoint format and evaluation harness — existing model evaluation; framework integrity validation complements rather than replaces
- `AnalysisService` singleton and its audit/history persistence — runtime state management; framework config provides declarative setup
- FastAPI app, middleware, exception handlers, route permissions — web layer; framework must integrate through adapters
- UI console and its component inventory — user-facing state; framework health can augment but not replace

### Potential Duplicate Implementations

- **Rule detection**: `RuleEngine` (existing) vs `RuleDetector` (framework). Existing `RuleEngine` remains in plugin; `RuleDetector` is for new pipeline usage.
- **ML detection**: `ThreatAnalysisPlugin._ml_state` (existing) vs `ClassicalMLDetector` / `QuantumMLDetector` (framework). Framework detectors are pipeline-stage building blocks.
- **Fusion**: `IMPLEMENTED_STRATEGIES` / `SCAN_FUSION_STRATEGY` (existing) vs `HybridFusionEngineAdapter` / `WeightedVotingStrategy` (framework). Framework fusion is a reusable adapter; existing scan fusion strategy remains for backward compatibility.

### Missing Integration Interfaces

1. **`/scan` endpoint mode parameter** — No current way to request rules-only/ML-only/QML-only/hybrid modes
2. **FrameworkConfig → AnalysisService config migration** — No existing path to use `FrameworkConfig` in place of scattered `MLConfig`/`SecuritySettings`
3. **Framework exception translation** — No existing mapping from `QGuardianError` subclasses to HTTP errors
4. **Pipeline health in component status** — No existing integration of `Pipeline.health()` into `AnalysisService.components()`
5. **Quantum backend mapping** — No existing map from framework `QuantumBackend` to existing quantum status reporting

### Key Integration Insights

1. **Framework is additive, not replacemental** — All new components integrate through adapters; existing core scanning path remains operational.

2. **FastAPI-independent core** — Framework core has no FastAPI dependency; `fastapi`/`uvicorn` are in `[api]` extra only. This means framework can be used without the web layer.

3. **Quantum fully optional** — Users without PennyLane/Qiskit still get rule-based and classical ML detection. This aligns with existing quantum optional behavior in `AnalysisService`.

4. **Pipeline mode switching** — The principal new API surface is the `mode` parameter on scan requests, enabling four execution modes.

5. **Gradual migration path** — `FrameworkConfig` absorbs `MLConfig` values incrementally; `AnalysisService` continues working with existing `MLConfig` during transition.

6. **Integrity validation** — `validate_artifact()` / `load_state()` adds sha256 sidecar verification to existing artifact loading, enhancing rather than replacing `HybridEvaluator.load_state()`.

7. **No circular imports** — All `q_guardian.*` imports in pipeline/config modules use lazy imports inside method bodies, avoiding `__init__.py` namespace collisions.

### Recommended Integration Order

1. Add `mode` query parameter to `/api/v1/scan` with values `rules-only`, `ml-only`, `qml-only`, `hybrid`
2. Map mode to `FrameworkConfig.mode`; when mode is specified, use `MinimalPipeline` or `StandardPipeline`
3. Add `validate_artifact()` check in model loading path alongside existing `HybridEvaluator.load_state()`
4. Add framework health info to `AnalysisService.components()` response
5. Add Framework exception translation middleware
6. Migrate `AnalysisService.ml_readiness()` to use `FrameworkConfig` as config source
7. Add FrameworkConfig as alternative to scattered settings; deprecate gradually
