"""Framework configuration for Q-Guardian.

Aggregates ``MLConfig`` and ``QuantumConfig`` into a single
configuration object usable by the ``QGuardian`` class and
pipeline modules. Provides mode validation and default values
for the full detection pipeline.

Typical usage::

    from q_guardian.config.framework import FrameworkConfig

    config = FrameworkConfig()
    result = config.pipeline.run("sensitive prompt text")
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any, Literal

from q_guardian.config.ml import MLConfig, default as ml_default
from q_guardian.config.quantum import QuantumConfig, default as quantum_default


FrameworkMode = Literal["rules-only", "ml-only", "qml-only", "hybrid"]


class FrameworkConfig:
    """Top‑level configuration for the Q-Guardian framework.

    Aggregates ``MLConfig`` and ``QuantumConfig`` and provides
    mode‑aware defaults for the detection pipeline. The config is
    intentionally immutable after construction — use
    ``FrameworkConfig.from_dict()`` or the builder pattern to
    create modified copies.
    """

    def __init__(
        self,
        ml: MLConfig | None = None,
        quantum: QuantumConfig | None = None,
        mode: FrameworkMode = "hybrid",
    ) -> None:
        self.ml = ml if ml is not None else ml_default
        self.quantum = quantum if quantum is not None else quantum_default
        self.mode = mode

    @property
    def mode(self) -> FrameworkMode:
        """Return the configured pipeline mode."""
        return self._mode

    @mode.setter
    def mode(self, value: FrameworkMode) -> None:
        if value not in ("rules-only", "ml-only", "qml-only", "hybrid"):
            msg = f"Invalid mode: {value!r}. Must be one of 'rules-only', 'ml-only', 'qml-only', 'hybrid'"
            raise ValueError(msg)
        self._mode = value

    def to_dict(self) -> dict[str, Any]:
        """Convert to serializable dictionary."""
        return {
            "mode": self.mode,
            "ml": self.ml.to_dict(),
            "quantum": self.quantum.to_dict(),
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> FrameworkConfig:
        """Create FrameworkConfig from a dictionary."""
        ml_data = data.get("ml", {})
        quantum_data = data.get("quantum", {})
        return cls(
            mode=data.get("mode", "hybrid"),
            ml=MLConfig.from_dict(ml_data),
            quantum=QuantumConfig.from_dict(quantum_data),
        )

    @classmethod
    def from_env(cls) -> FrameworkConfig:
        """Create FrameworkConfig from environment variables.

        Relevant environment variables (all optional, all have defaults):

        - ``QG_ML_ANOMALY_THRESHOLD`` (float, default ``0.5``)
        - ``QG_ML_CLASSIFICATION_THRESHOLD`` (float, default ``0.5``)
        - ``QG_ML_MODE`` (one of ``rules-only``, ``ml-only``, ``qml-only``, ``hybrid``, default ``hybrid``)
        - ``QG_Q_BACKEND`` (string, default ``auto``)
        - ``QG_Q_FEATURE_COUNT`` (int, default ``5``)
        - ``QG_Q_SHOTS`` (int, default ``128``)
        """
        ml = MLConfig(
            anomaly_threshold=float(os.getenv("QG_ML_ANOMALY_THRESHOLD", "0.5")),
            classification_threshold=float(os.getenv("QG_ML_CLASSIFICATION_THRESHOLD", "0.5")),
            ml_mode=os.getenv("QG_ML_MODE", "hybrid"),
            quantum_backend=os.getenv("QG_Q_BACKEND", "auto"),
            quantum_feature_count=int(os.getenv("QG_Q_FEATURE_COUNT", "5")),
            shots=int(os.getenv("QG_Q_SHOTS", "128")),
        )
        quantum = QuantumConfig(
            backend=os.getenv("QG_Q_BACKEND", "auto"),
            quantum_feature_count=int(os.getenv("QG_Q_FEATURE_COUNT", "5")),
            shots=int(os.getenv("QG_Q_SHOTS", "128")),
            fallback_mode=os.getenv("QG_Q_FALLBACK_MODE", "rules-and-ml"),
        )
        # Derive framework mode from ML mode
        mode_map: dict[str, FrameworkMode] = {
            "rules-only": "rules-only",
            "ml-only": "ml-only",
            "qml-only": "qml-only",
            "hybrid": "hybrid",
        }
        mode = mode_map.get(ml.ml_mode, "hybrid")
        return cls(ml=ml, quantum=quantum, mode=mode)


# Default config instance used when none is provided
default = FrameworkConfig()
