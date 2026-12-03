"""Tests for AmplitudeEncodingMap feature map."""

from __future__ import annotations

import math

import pytest

from q_guardian.quantum.backends.simulator import LocalSimulatorBackend
from q_guardian.quantum.enums import EncodingType
from q_guardian.quantum.exceptions import EncodingDimensionError
from q_guardian.quantum.feature_maps.amplitude_encoding import AmplitudeEncodingMap


class TestAmplitudeEncodingConstruction:
    def test_default_qubits(self) -> None:
        fm = AmplitudeEncodingMap()
        assert fm.num_qubits >= 1
        assert fm.capacity == 1 << fm.num_qubits

    def test_custom_qubits(self) -> None:
        fm = AmplitudeEncodingMap(num_qubits=3)
        assert fm.num_qubits == 3
        assert fm.capacity == 8

    def test_name(self) -> None:
        fm = AmplitudeEncodingMap(num_qubits=4)
        assert fm.name == "amplitude-encoding"

    def test_encoding_type(self) -> None:
        fm = AmplitudeEncodingMap(num_qubits=4)
        assert fm.encoding_type == EncodingType.AMPLITUDE

    def test_capacity(self) -> None:
        fm = AmplitudeEncodingMap(num_qubits=3)
        assert fm.capacity == 8

    def test_health(self) -> None:
        fm = AmplitudeEncodingMap(num_qubits=3)
        h = fm.health()
        assert h["status"] == "healthy"
        assert h["feature_map"] == "amplitude-encoding"
        assert h["num_qubits"] == 3
        assert h["capacity"] == 8


class TestAmplitudeEncodingEncode:
    def setup_method(self) -> None:
        self.fm = AmplitudeEncodingMap(num_qubits=2)

    def test_encode_basis_state_00(self) -> None:
        result = self.fm.encode([1.0, 0.0, 0.0, 0.0])
        assert result.num_qubits == 2
        assert result.metadata["features_encoded"] == 4
        assert result.metadata["features_dropped"] == 0

    def test_encode_basis_state_01(self) -> None:
        result = self.fm.encode([0.0, 1.0, 0.0, 0.0])
        assert result.num_qubits == 2

    def test_encode_normalization(self) -> None:
        # [2, 0, 0, 0] should normalize to [1, 0, 0, 0]
        result = self.fm.encode([2.0, 0.0, 0.0, 0.0])
        circuit = result.circuit
        # Find the amplitude_init gate
        amp_gate = [g for g in circuit["gates"] if g["type"] == "amplitude_init"][0]
        amps = amp_gate["params"]
        # First amplitude should be 1.0, rest 0
        assert math.isclose(amps[0], 1.0, abs_tol=1e-10)
        for a in amps[1:]:
            assert math.isclose(a, 0.0, abs_tol=1e-10)

    def test_encode_simulator_execution(self) -> None:
        import asyncio

        backend = LocalSimulatorBackend(num_qubits=2, shots=10000, seed=42)

        async def run(features):
            result = self.fm.encode(features)
            return await backend.execute_circuit(result.circuit, shots=10000)

        # |1,0,0,0> -> measure 00
        r = asyncio.run(run([1.0, 0.0, 0.0, 0.0]))
        total = sum(r.counts.values())
        assert r.counts.get("00", 0) == total

        # |0,1,0,0> -> measure 01 (qubit 1 = 1)
        r = asyncio.run(run([0.0, 1.0, 0.0, 0.0]))
        assert r.counts.get("01", 0) == total

    def test_encode_empty_raises(self) -> None:
        with pytest.raises(EncodingDimensionError, match="empty"):
            self.fm.encode([])

    def test_encode_too_many_features_raises(self) -> None:
        with pytest.raises(EncodingDimensionError, match="qubits"):
            self.fm.encode([0.1, 0.2, 0.3, 0.4, 0.5])

    def test_encode_negative_feature_raises(self) -> None:
        with pytest.raises(EncodingDimensionError, match="non-negative"):
            self.fm.encode([-1.0, 0.0, 0.0, 0.0])

    def test_encode_zero_norm_raises(self) -> None:
        with pytest.raises(EncodingDimensionError, match="zero-norm"):
            self.fm.encode([0.0, 0.0, 0.0, 0.0])

    def test_encode_fewer_features(self) -> None:
        # 2 features with 2 qubits (capacity 4) - should pad with zeros
        result = self.fm.encode([1.0, 0.0])
        assert result.num_qubits == 2
        assert result.metadata["features_encoded"] == 2


class TestAmplitudeEncodingValidate:
    def setup_method(self) -> None:
        self.fm = AmplitudeEncodingMap(num_qubits=2)

    def test_valid(self) -> None:
        assert self.fm.validate_features([1.0, 0.0, 0.0, 0.0]) is True
        assert self.fm.validate_features([0.5, 0.5]) is True

    def test_empty(self) -> None:
        assert self.fm.validate_features([]) is False

    def test_too_many(self) -> None:
        assert self.fm.validate_features([0.1] * 5) is False

    def test_negative(self) -> None:
        assert self.fm.validate_features([-1.0, 0.0, 0.0, 0.0]) is False
