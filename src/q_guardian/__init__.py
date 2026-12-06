"""Q-Guardian: A Hybrid Quantum-Classical Framework for Runtime Security of Autonomous AI Agents."""

__version__ = "2.0.0"
__title__ = "Q-Guardian"
__description__ = (
    "A Hybrid Quantum-Classical Framework for Runtime Security of Autonomous AI Agents"
)

# === Framework Core ===
from q_guardian.core.exceptions import (
    QGuardianError,
    ConfigurationError,
    ModelLoadError,
    DetectorError,
    FusionError,
    BackendError,
    OptionalDependencyError,
    InvalidModeError,
    ModelNotFoundError,
    IntegrityError,
    StateTransitionError,
    DegradedPolicyError,
    QuantumBackendNotAvailableError,
    QuantumProviderNotAvailableError,
)
from q_guardian.core.framework_state import FrameworkState, FrameworkStateMachine
from q_guardian.core.interfaces import (
    DetectorBackend,
    FusionStrategy,
    ModelProfile,
    PipelineStep,
)
from q_guardian.core.constants import (
    APP_TITLE,
    APP_DESCRIPTION,
    APP_VERSION,
    API_V1_PREFIX,
    HEALTH_ENDPOINT,
    VERSION_ENDPOINT,
    ROOT_ENDPOINT,
    CORRELATION_ID_HEADER,
    REQUEST_ID_HEADER,
    MONGODB_MIN_POOL_SIZE,
    MONGODB_MAX_POOL_SIZE,
    MONGODB_TIMEOUT_MS,
)

# === Configuration ===
from q_guardian.config.FrameworkConfig import FrameworkConfig
from q_guardian.config.ml import MLConfig
from q_guardian.config.quantum import QuantumConfig

# === Detectors ===
from q_guardian.detectors.rule import RuleDetector
from q_guardian.detectors.classical import ClassicalMLDetector
from q_guardian.detectors.quantum import QuantumMLDetector

# === Fusion Engine ===
from q_guardian.fusion.engine import HybridFusionEngineAdapter
from q_guardian.fusion.adapters import *

# === Pipelines ===
from q_guardian.pipelines.standard import StandardPipeline
from q_guardian.pipelines.minimal import MinimalPipeline

# === Models ===
from q_guardian.models.manager import ModelManager
from q_guardian.models.loading import validate_artifact, load_state

# === Security (prompt normalization, validation) ===
from q_guardian.security.enums import PromptCategory, PromptDecision, PromptSeverity
from q_guardian.security.pipeline import PromptFeatureExtractor, PromptNormalizer, PromptValidator, RuleEngine
from q_guardian.security.models import PromptAnalysis, PromptFeatures, PromptFinding, PromptRule
from q_guardian.security.config import PromptSecurityConfig

# === Risk ===

# === Quantum (optional) ===
from q_guardian.quantum.config import QuantumConfig
from q_guardian.quantum.backends.base import QuantumBackend
from q_guardian.quantum.backends.manager import BackendManager
from q_guardian.quantum.backends.simulator import LocalSimulatorBackend
from q_guardian.quantum.feature_maps.base import QuantumFeatureMap
from q_guardian.quantum.kernels.base import QuantumKernel
from q_guardian.quantum.models.base import BaseQuantumModel
from q_guardian.quantum.enums import QuantumBackendType, QuantumModelType

# === ML ===
from q_guardian.ml.config import MLConfig
from q_guardian.ml.models.model_manager import ModelManager as MLModelManager
from q_guardian.ml.plugin import ThreatAnalysisPlugin
from q_guardian.ml.storage import ModelStorage
from q_guardian.ml.feature_pipeline import MLFeatureProvider

# === SDK (optional, for API integration) ===
from q_guardian.sdk.client import QGuardianAPIClient, QGuardianAPIError
from q_guardian.sdk.guardian import Guardian

# === Runtime context (optional) ===
from q_guardian.runtime.context import RuntimeContext
from q_guardian.runtime.enums import AgentStatus, MemoryOperation, MemoryType, SessionStatus, ThreatSeverity, ThreatType, ToolType
from q_guardian.runtime.managers import MemoryTracker, RequestManager, SessionManager, ToolExecutionTracker
from q_guardian.runtime.models import Agent, AgentRequest, AgentResponse, AgentSession, MemoryAccess, RiskContext, SecurityContext, ThreatContext, ToolInvocation

__all__ = [
    # Framework core
    "QGuardianError",
    "ConfigurationError",
    "ModelLoadError",
    "DetectorError",
    "FusionError",
    "BackendError",
    "OptionalDependencyError",
    "InvalidModeError",
    "ModelNotFoundError",
    "IntegrityError",
    "StateTransitionError",
    "DegradedPolicyError",
    "QuantumBackendNotAvailableError",
    "QuantumProviderNotAvailableError",
    # Framework core (re-exports)
    "FrameworkState",
    "FrameworkStateMachine",
    "DetectorBackend",
    "FusionStrategy",
    "ModelProfile",
    "PipelineStep",
    "APP_TITLE",
    "APP_DESCRIPTION",
    "APP_VERSION",
    "API_V1_PREFIX",
    "HEALTH_ENDPOINT",
    "VERSION_ENDPOINT",
    "ROOT_ENDPOINT",
    "CORRELATION_ID_HEADER",
    "REQUEST_ID_HEADER",
    "MONGODB_MIN_POOL_SIZE",
    "MONGODB_MAX_POOL_SIZE",
    "MONGODB_TIMEOUT_MS",
    # Configuration
    "FrameworkConfig",
    "MLConfig",
    "QuantumConfig",
    # Detectors
    "RuleDetector",
    "ClassicalMLDetector",
    "QuantumMLDetector",
    # Fusion Engine
    "HybridFusionEngineAdapter",
    # Pipelines
    "StandardPipeline",
    "MinimalPipeline",
    # Models
    "ModelManager",
    "validate_artifact",
    "load_state",
    # Security
    "PromptCategory",
    "PromptDecision",
    "PromptSeverity",
    "PromptFeatureExtractor",
    "PromptNormalizer",
    "PromptValidator",
    "RuleEngine",
    "PromptAnalysis",
    "PromptFeatures",
    "PromptFinding",
    "PromptRule",
    "PromptSecurityConfig",
    # Risk
    "RiskCore",
    # Quantum (optional)
    "QuantumConfig",
    "QuantumBackend",
    "BackendManager",
    "LocalSimulatorBackend",
    "QuantumFeatureMap",
    "QuantumKernel",
    "QuantumBackendType",
    "QuantumModelType",
    # ML
    "MLConfig",
    "MLModelManager",
    "ThreatAnalysisPlugin",
    "ModelStorage",
    "MLFeatureProvider",
    # SDK (optional, for API integration)
    "QGuardianAPIClient",
    "QGuardianAPIError",
    "Guardian",
    # Runtime context (optional)
    "RuntimeContext",
    "AgentStatus",
    "MemoryOperation",
    "MemoryType",
    "SessionStatus",
    "ThreatSeverity",
    "ThreatType",
    "ToolType",
    "MemoryTracker",
    "RequestManager",
    "SessionManager",
    "ToolExecutionTracker",
    "Agent",
    "AgentRequest",
    "AgentResponse",
    "AgentSession",
    "RiskContext",
    "SecurityContext",
    "ThreatContext",
    "ToolInvocation",
]
