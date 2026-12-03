"""Angle encoding feature map — maps features to rotation gate angles."""

from __future__ import annotations

import math
from typing import Any

import structlog

from q_guardian.quantum.config import QuantumFeatureMapConfig
from q_guardian.quantum.enums import EncodingType
from q_guardian.quantum.exceptions import EncodingDimensionError
from q_guardian.quantum.feature_maps.base import EncodedCircuit, QuantumFeatureMap

logger = structlog.get_logger("quantum.angle_encoding")


class AngleEncodingMap(QuantumFeatureMap):
    """Angle encoding feature map.

    Encodes classical features as rotation angles on individual qubits.
    Each feature controls the rotation angle of one qubit.
    Supports Rx, Ry, and Rz rotation gates.

    For d features, requires ceil(d) qubits.
    Features outside the configured range are normalized.
    """

    def __init__(
        self,
        num_qubits: int = 5,
        config: QuantumFeatureMapConfig | None = None,
        rotation_gates: list[str] | None = None,
    ) -> None:
        self._config = config or QuantumFeatureMapConfig()
        self._num_qubits = num_qubits
        self._rotation_gates = rotation_gates or ["ry"]

    @property
    def name(self) -> str:
        return "angle-encoding"

    @property
    def encoding_type(self) -> EncodingType:
        return EncodingType.ANGLE

    @property
    def num_qubits(self) -> int:
        return self._num_qubits

    @property
    def rotation_gates(self) -> list[str]:
        return list(self._rotation_gates)

    def encode(self, features: list[float]) -> EncodedCircuit:
        if not features:
            msg = "Cannot encode empty feature vector"
            raise EncodingDimensionError(msg)
        if len(features) > self._num_qubits:
            msg = (
                f"Feature vector has {len(features)} dimensions but the angle "
                f"encoding map has only {self._num_qubits} qubits. Refusing to "
                "silently drop features: reduce the feature dimension or "
                "increase num_qubits."
            )
            raise EncodingDimensionError(msg)

        normalized = self._normalize(features)
        circuit = self._build_circuit(normalized, len(normalized))

        return EncodedCircuit(
            circuit=circuit,
            num_qubits=len(normalized),
            encoding_type=EncodingType.ANGLE,
            metadata={
                "feature_map": self.name,
                "rotation_gates": self._rotation_gates,
                "features_encoded": len(normalized),
                "features_dropped": 0,
            },
        )

    def validate_features(self, features: list[float]) -> bool:
        return 0 < len(features) <= self._num_qubits

    def _normalize(self, features: list[float]) -> list[float]:
        if not self._config.normalize_features:
            return features

        # A feature map must be one fixed function phi(x). Rescaling by each sample's own
        # min/max would make the encoding depend on the other features of that sample (two
        # features always became (lo, hi)), so the kernel would not compare magnitudes at
        # all. Each feature is instead mapped from a fixed input range, independently.
        lo, hi = self._config.feature_range
        in_lo, in_hi = self._config.input_range
        if not all(math.isfinite(v) for v in features):
            msg = "Features must be finite numbers (got NaN or infinity)"
            raise EncodingDimensionError(msg)
        if not hi > lo:
            msg = f"feature_range must be increasing, got {self._config.feature_range!r}"
            raise EncodingDimensionError(msg)
        if not in_hi > in_lo:
            msg = f"input_range must be increasing, got {self._config.input_range!r}"
            raise EncodingDimensionError(msg)
        span = in_hi - in_lo
        return [lo + (min(max(v, in_lo), in_hi) - in_lo) / span * (hi - lo) for v in features]

    def _build_circuit(self, features: list[float], num_qubits: int) -> dict[str, Any]:
        gates: list[dict[str, Any]] = []
        for i, angle in enumerate(features[:num_qubits]):
            gate = self._rotation_gates[i % len(self._rotation_gates)]
            gates.append({"type": gate, "qubits": [i], "params": [float(angle)]})

        return {
            "num_qubits": num_qubits,
            "gates": gates,
            "measurements": list(range(num_qubits)),
        }
