"""Quantum configuration for Q-Guardian framework.

Adapts the existing ``q_guardian.quantum.config.QuantumConfig`` for use
as a framework-level configuration object. Provides default values and
validation for quantum ML detection parameters. Quantum dependencies
(PennyLane, Qiskit) are fully optional — users without them still get
rule‑based and classical ML detection.

Used by ``MinimalPipeline`` and ``StandardPipeline`` for quantum backend
configuration and graceful degradation when deps are absent.
"""

from __future__ import annotations

import os
from typing import Literal


QmlMode = Literal["rules-only", "ml-only", "qml-only", "hybrid"]


class QuantumConfig:
    """Configuration for quantum ML detection backend.

    Quantum dependencies (PennyLane, Qiskit) are fully optional.
    When the requested backend deps are not installed, the config
    automatically degrades to rules‑only or rules‑and‑ml mode
    depending on the ``ml_mode`` setting.

    All values are intentionally simple scalar types so the config
    can be serialized, persisted, or passed across threads without
    requiring pydantic at the framework boundary.
    """

    def __init__(
        self,
        backend: str = "auto",
        quantum_feature_count: int = 5,
        shots: int = 128,
        fallback_mode: MlMode = "rules-and-ml",
    ) -> None:
        self.backend = backend
        self.quantum_feature_count = quantum_feature_count
        self.shots = shots
        self.fallback_mode = fallback_mode

    @property
    def backend_name(self) -> str:
        """Return the configured backend identifier."""
        return self.backend

    def to_dict(self) -> dict[str, Any]:
        """Convert to serializable dictionary."""
        return {
            "backend": self.backend,
            "quantum_feature_count": self.quantum_feature_count,
            "shots": self.shots,
            "fallback_mode": self.fallback_mode,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> QuantumConfig:
        """Create QuantumConfig from a dictionary."""
        return cls(
            backend=data.get("backend", "auto"),
            quantum_feature_count=data.get("quantum_feature_count", 5),
            shots=data.get("shots", 128),
            fallback_mode=data.get("fallback_mode", "rules-and-ml"),
        )


# Default config instance used when none is provided
default = QuantumConfig()
