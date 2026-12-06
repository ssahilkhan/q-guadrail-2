"""Framework-specific exceptions for Q-Guardian."""

from __future__ import annotations

from typing import Any


class QGuardianError(RuntimeError):
    """Base exception for all Q-Guardian framework errors."""

    def __init__(
        self,
        message: str,
        code: str | None = None,
        details: dict[str, Any] | None = None,
    ) -> None:
        self.code = code or "QGUARDIAN_ERROR"
        self.details = details or {}
        super().__init__(message)


class ConfigurationError(QGuardianError):
    """Raised when a configuration value is invalid or missing."""

    def __init__(
        self,
        message: str,
        code: str | None = None,
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(message, code=code, details=details)


class ModelLoadError(QGuardianError):
    """Raised when a model artifact cannot be loaded."""

    def __init__(
        self,
        message: str,
        artifact_path: str | None = None,
        code: str | None = None,
        details: dict[str, Any] | None = None,
    ) -> None:
        super_details: dict[str, Any] = details or {}
        if artifact_path:
            super_details["artifact_path"] = artifact_path
        super().__init__(
            message=message,
            code=code or "ML_MODEL_LOAD_FAILED",
            details=super_details,
        )


class DetectorError(QGuardianError):
    """Raised when a detector fails during inference."""

    def __init__(
        self,
        message: str,
        detector_name: str | None = None,
        code: str | None = None,
        details: dict[str, Any] | None = None,
    ) -> None:
        super_details: dict[str, Any] = details or {}
        if detector_name:
            super_details["detector_name"] = detector_name
        super().__init__(
            message=message,
            code=code or "DETECTOR_ERROR",
            details=super_details,
        )


class FusionError(QGuardianError):
    """Raised when hybrid fusion fails."""

    def __init__(
        self,
        message: str,
        strategy: str | None = None,
        code: str | None = None,
        details: dict[str, Any] | None = None,
    ) -> None:
        super_details: dict[str, Any] = details or {}
        if strategy:
            super_details["strategy"] = strategy
        super().__init__(
            message=message,
            code=code or "FUSION_ERROR",
            details=super_details,
        )


class BackendError(QGuardianError):
    """Raised when a computation backend fails to execute."""

    def __init__(
        self,
        message: str,
        backend_name: str | None = None,
        code: str | None = None,
        details: dict[str, Any] | None = None,
    ) -> None:
        super_details: dict[str, Any] = details or {}
        if backend_name:
            super_details["backend_name"] = backend_name
        super().__init__(
            message=message,
            code=code or "BACKEND_ERROR",
            details=super_details,
        )


class OptionalDependencyError(QGuardianError):
    """Raised when an optional dependency is not installed."""

    def __init__(
        self,
        message: str,
        missing_package: str,
        code: str | None = None,
        details: dict[str, Any] | None = None,
    ) -> None:
        super_details: dict[str, Any] = details or {}
        super_details["missing_package"] = missing_package
        super().__init__(
            message=message,
            code=code or "OPTIONAL_DEPENDENCY_MISSING",
            details=super_details,
        )


class InvalidModeError(QGuardianError):
    """Raised when an invalid inference mode is specified."""

    def __init__(
        self,
        message: str,
        mode: str | None = None,
        code: str | None = None,
        details: dict[str, Any] | None = None,
    ) -> None:
        super_details: dict[str, Any] = details or {}
        if mode:
            super_details["mode"] = mode
        super().__init__(
            message=message,
            code=code or "INVALID_MODE",
            details=super_details,
        )


class ModelNotFoundError(QGuardianError):
    """Raised when a model artifact is not found at the expected location."""

    def __init__(
        self,
        message: str,
        artifact_path: str | None = None,
        code: str | None = None,
        details: dict[str, Any] | None = None,
    ) -> None:
        super_details: dict[str, Any] = details or {}
        if artifact_path:
            super_details["artifact_path"] = artifact_path
        super().__init__(
            message=message,
            code=code or "MODEL_NOT_FOUND",
            details=super_details,
        )


class IntegrityError(QGuardianError):
    """Raised when a model artifact fails integrity validation."""

    def __init__(
        self,
        message: str,
        artifact_path: str | None = None,
        code: str | None = None,
        details: dict[str, Any] | None = None,
    ) -> None:
        super_details: dict[str, Any] = details or {}
        if artifact_path:
            super_details["artifact_path"] = artifact_path
        super().__init__(
            message=message,
            code=code or "INTEGRITY_ERROR",
            details=super_details,
        )


class StateTransitionError(QGuardianError):
    """Raised when an invalid framework state transition is attempted."""

    def __init__(
        self,
        message: str,
        from_state: str | None = None,
        to_state: str | None = None,
        code: str | None = None,
        details: dict[str, Any] | None = None,
    ) -> None:
        super_details: dict[str, Any] = details or {}
        if from_state:
            super_details["from_state"] = from_state
        if to_state:
            super_details["to_state"] = to_state
        super().__init__(
            message=message,
            code=code or "INVALID_STATE_TRANSITION",
            details=super_details,
        )


class DegradedPolicyError(QGuardianError):
    """Raised when the degraded detection policy would allow a decision that violates security floor."""

    def __init__(
        self,
        message: str,
        current_decision: str | None = None,
        proposed_decision: str | None = None,
        code: str | None = None,
        details: dict[str, Any] | None = None,
    ) -> None:
        super_details: dict[str, Any] = details or {}
        if current_decision:
            super_details["current_decision"] = current_decision
        if proposed_decision:
            super_details["proposed_decision"] = proposed_decision
        super().__init__(
            message=message,
            code=code or "DEGRADED_POLICY_VIOLATION",
            details=super_details,
        )


class QuantumBackendNotAvailableError(QGuardianError):
    """Raised when a requested quantum backend is not available."""

    def __init__(
        self,
        message: str,
        backend_name: str | None = None,
        code: str | None = None,
        details: dict[str, Any] | None = None,
    ) -> None:
        super_details: dict[str, Any] = details or {}
        if backend_name:
            super_details["backend_name"] = backend_name
        super().__init__(
            message=message,
            code=code or "QUANTUM_BACKEND_NOT_AVAILABLE",
            details=super_details,
        )


class QuantumProviderNotAvailableError(QGuardianError):
    """Raised when a quantum provider is not available in the loaded model."""

    def __init__(
        self,
        message: str,
        model_label: str | None = None,
        code: str | None = None,
        details: dict[str, Any] | None = None,
    ) -> None:
        super_details: dict[str, Any] = details or {}
        if model_label:
            super_details["model_label"] = model_label
        super().__init__(
            message=message,
            code=code or "QML_NOT_AVAILABLE",
            details=super_details,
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
]
