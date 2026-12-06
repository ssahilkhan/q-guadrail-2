"""ML configuration for Q-Guardian framework.

Adapts the existing ``q_guardian.ml.config.MLConfig`` for use as a
framework-level configuration object. Provides default values and
validation for classical ML detection parameters.

Used by ``MinimalPipeline`` and ``StandardPipeline`` for ML threshold
configuration and backend availability checks.
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Literal


MlMode = Literal["rules-only", "ml-only", "qml-only", "hybrid"]


class MLConfig:
    """Configuration for classical ML detection backend.

    Wraps relevant ``AppSettings`` fields and provides pipeline‑specific
    defaults. All values are intentionally simple scalar types so the
    config can be serialized, persisted, or passed across threads without
    requiring pydantic at the framework boundary.
    """

    def __init__(
        self,
        anomaly_threshold: float = 0.5,
        classification_threshold: float = 0.5,
        ml_mode: MlMode = "hybrid",
        quantum_backend: str = "auto",
        quantum_feature_count: int = 5,
        shots: int = 128,
    ) -> None:
        self.anomaly_threshold = anomaly_threshold
        self.classification_threshold = classification_threshold
        self.ml_mode = ml_mode
        self.quantum_backend = quantum_backend
        self.quantum_feature_count = quantum_feature_count
        self.shots = shots

    @property
    def mode(self) -> MlMode:
        """Return the configured ML mode."""
        return self._ml_mode

    @mode.setter
    def mode(self, value: MlMode) -> None:
        if value not in ("rules-only", "ml-only", "qml-only", "hybrid"):
            msg = f"Invalid ml_mode: {value!r}. Must be one of 'rules-only', 'ml-only', 'qml-only', 'hybrid'"
            raise ValueError(msg)
        self._ml_mode = value

    def to_dict(self) -> dict[str, Any]:
        """Convert to serializable dictionary."""
        return {
            "anomaly_threshold": self.anomaly_threshold,
            "classification_threshold": self.classification_threshold,
            "ml_mode": self.ml_mode,
            "quantum_backend": self.quantum_backend,
            "quantum_feature_count": self.quantum_feature_count,
            "shots": self.shots,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> MLConfig:
        """Create MLConfig from a dictionary."""
        return cls(
            anomaly_threshold=data.get("anomaly_threshold", 0.5),
            classification_threshold=data.get("classification_threshold", 0.5),
            ml_mode=data.get("ml_mode", "hybrid"),
            quantum_backend=data.get("quantum_backend", "auto"),
            quantum_feature_count=data.get("quantum_feature_count", 5),
            shots=data.get("shots", 128),
        )


# Default config instance used when none is provided
default = MLConfig()
