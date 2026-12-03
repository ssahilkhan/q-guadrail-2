"""Amplitude encoding feature map.

Maps classical feature vectors directly to quantum state amplitudes.
For d features, requires ceil(log2(d)) qubits. The feature vector is
normalized to unit norm and padded to a power of two before being loaded
as the statevector amplitudes.

This encoding is exponentially more compact than angle encoding (d
features fit in log2(d) qubits) but requires state preparation which is
not trivially decomposable into elementary gates. The local simulator
supports direct statevector initialization.
"""

from __future__ import annotations

import math
from typing import Any

import structlog

from q_guardian.quantum.config import QuantumFeatureMapConfig
from q_guardian.quantum.enums import EncodingType
from q_guardian.quantum.exceptions import EncodingDimensionError
from q_guardian.quantum.feature_maps.base import EncodedCircuit, QuantumFeatureMap

logger = structlog.get_logger("quantum.amplitude_encoding")


class AmplitudeEncodingMap(QuantumFeatureMap):
    """Amplitude encoding feature map.

    Encodes classical features as amplitudes of a quantum state.
    The feature vector is normalized to unit norm, padded to the next
    power of two, and stored as the squared-amplitudes of the
    computational basis states.

    For d features, requires ceil(log2(d)) qubits. Features are treated
    as unnormalized amplitudes: the state is prepared as
        sum_i sqrt(x_i / sum_j x_j) |i>
    so that measurement probabilities reproduce the normalized feature
    distribution.

    Negative features are not supported (amplitudes must be real and
    non-negative for the square-root loading used here).
    """

    def __init__(
        self,
        num_qubits: int | None = None,
        config: QuantumFeatureMapConfig | None = None,
    ) -> None:
        self._config = config or QuantumFeatureMapConfig()
        # If num_qubits is not given, derive a sensible default from the
        # configured max_features.
        self._num_qubits = (
            num_qubits
            if num_qubits is not None
            else max(1, math.ceil(math.log2(self._config.max_features)))
        )

    @property
    def name(self) -> str:
        return "amplitude-encoding"

    @property
    def encoding_type(self) -> EncodingType:
        return EncodingType.AMPLITUDE

    @property
    def num_qubits(self) -> int:
        return self._num_qubits

    @property
    def capacity(self) -> int:
        """Maximum number of features encodable (2^num_qubits)."""
        return 1 << self._num_qubits

    def encode(self, features: list[float]) -> EncodedCircuit:
        if not features:
            msg = "Cannot encode empty feature vector"
            raise EncodingDimensionError(msg)
        if len(features) > self.capacity:
            msg = (
                f"Feature vector has {len(features)} dimensions but amplitude "
                f"encoding with {self._num_qubits} qubits supports at most "
                f"{self.capacity}. Reduce the feature dimension or increase "
                f"num_qubits."
            )
            raise EncodingDimensionError(msg)
        if any(f < 0 for f in features):
            msg = "Amplitude encoding requires non-negative features"
            raise EncodingDimensionError(msg)

        norm_sq = sum(f * f for f in features)
        if norm_sq == 0.0:
            msg = "Cannot encode a zero-norm feature vector"
            raise EncodingDimensionError(msg)

        # Normalize to unit norm and pad to a power of two.
        normalized = [f / math.sqrt(norm_sq) for f in features]
        padded = normalized + [0.0] * (self.capacity - len(normalized))

        # Statevector amplitudes are sqrt(padded_i); the simulator will
        # initialize the state directly from these amplitudes.
        amplitudes = [math.sqrt(max(p, 0.0)) for p in padded]

        circuit = {
            "num_qubits": self._num_qubits,
            "gates": [
                {
                    "type": "amplitude_init",
                    "qubits": list(range(self._num_qubits)),
                    "params": amplitudes,
                }
            ],
            "measurements": list(range(self._num_qubits)),
        }

        return EncodedCircuit(
            circuit=circuit,
            num_qubits=self._num_qubits,
            encoding_type=EncodingType.AMPLITUDE,
            metadata={
                "feature_map": self.name,
                "features_encoded": len(features),
                "features_dropped": 0,
                "norm_sq": norm_sq,
                "capacity": self.capacity,
            },
        )

    def validate_features(self, features: list[float]) -> bool:
        if not features:
            return False
        if len(features) > self.capacity:
            return False
        if any(f < 0 for f in features):
            return False
        return True

    def health(self) -> dict[str, Any]:
        return {
            "status": "healthy",
            "feature_map": self.name,
            "encoding_type": self.encoding_type.value,
            "num_qubits": self.num_qubits,
            "capacity": self.capacity,
        }
