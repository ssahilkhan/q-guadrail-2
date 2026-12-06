"""Core package for Q-Guardian framework.

Provides the framework engine, shared interfaces, state management,
and exceptions used by all modules.
"""

from __future__ import annotations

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

from q_guardian.core.framework_state import FrameworkState, FrameworkStateMachine, StateTransitionError as FSStateTransitionError

# Re-export FrameworkStateMachine for convenience; alias to avoid collision
_framework_state_cls = FrameworkStateMachine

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

from q_guardian.core.interfaces import (
    DetectorBackend,
    FusionStrategy,
)

__all__ = [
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
    # Framework core
    "FrameworkState",
    "FrameworkStateMachine",
    "DetectorBackend",
    "FusionStrategy",
    # Constants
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
]
