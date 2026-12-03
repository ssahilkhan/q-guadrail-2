"""Tests for quantum feature maps — Angle, ZZ, Pauli."""

from __future__ import annotations

import pytest

from q_guardian.quantum.config import QuantumFeatureMapConfig
from q_guardian.quantum.enums import EncodingType
from q_guardian.quantum.exceptions import EncodingDimensionError
from q_guardian.quantum.feature_maps.angle_encoding import AngleEncodingMap
from q_guardian.quantum.feature_maps.base import EncodedCircuit, QuantumFeatureMap
from q_guardian.quantum.feature_maps.pauli_feature_map import PauliFeatureMap
from q_guardian.quantum.feature_maps.zz_feature_map import ZZFeatureMap


class DummyFeatureMap(QuantumFeatureMap):
    """Minimal concrete feature map for testing ABC contract."""

    @property
    def name(self) -> str:
        return "dummy-map"

    @property
    def encoding_type(self) -> EncodingType:
        return EncodingType.ANGLE

    @property
    def num_qubits(self) -> int:
        return 4

    def encode(self, features: list[float]) -> EncodedCircuit:
        return EncodedCircuit(
            circuit={"num_qubits": len(features), "gates": [], "measurements": []},
            num_qubits=len(features),
            encoding_type=EncodingType.ANGLE,
        )


class TestQuantumFeatureMapABC:
    def test_interface_contract(self) -> None:
        fm = DummyFeatureMap()
        assert fm.name == "dummy-map"
        assert fm.encoding_type == EncodingType.ANGLE
        assert fm.num_qubits == 4

    def test_encode(self) -> None:
        fm = DummyFeatureMap()
        result = fm.encode([1.0, 2.0, 3.0])
        assert isinstance(result, EncodedCircuit)
        assert result.num_qubits == 3

    def test_encode_batch(self) -> None:
        fm = DummyFeatureMap()
        batch = [[1.0, 2.0], [3.0, 4.0]]
        results = fm.encode_batch(batch)
        assert len(results) == 2

    def test_validate_features(self) -> None:
        fm = DummyFeatureMap()
        assert fm.validate_features([1.0, 2.0]) is True
        assert fm.validate_features([]) is False

    def test_health(self) -> None:
        fm = DummyFeatureMap()
        h = fm.health()
        assert h["status"] == "healthy"
        assert h["feature_map"] == "dummy-map"


class TestAngleEncodingMap:
    def setup_method(self) -> None:
        self.fm = AngleEncodingMap(num_qubits=5)

    def test_name(self) -> None:
        assert self.fm.name == "angle-encoding"

    def test_encoding_type(self) -> None:
        assert self.fm.encoding_type == EncodingType.ANGLE

    def test_num_qubits(self) -> None:
        assert self.fm.num_qubits == 5

    def test_encode_basic(self) -> None:
        result = self.fm.encode([0.5, 1.0, 1.5])
        assert result.num_qubits == 3
        assert result.encoding_type == EncodingType.ANGLE
        assert len(result.circuit["gates"]) == 3

    def test_encode_exact_qubits(self) -> None:
        result = self.fm.encode([0.1, 0.2, 0.3, 0.4, 0.5])
        assert result.num_qubits == 5

    def test_encode_more_features_than_qubits_raises(self) -> None:
        with pytest.raises(EncodingDimensionError, match="qubits"):
            self.fm.encode([0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7])

    def test_encode_fewer_features_than_qubits(self) -> None:
        result = self.fm.encode([0.1, 0.2])
        assert result.num_qubits == 2
        assert len(result.circuit["gates"]) == 2
        assert result.metadata["features_dropped"] == 0

    def test_encode_empty_raises(self) -> None:
        with pytest.raises(EncodingDimensionError):
            self.fm.encode([])

    def test_encode_normalization(self) -> None:
        result = self.fm.encode([10.0, 20.0, 30.0])
        assert result.num_qubits == 3
        gates = result.circuit["gates"]
        for gate in gates:
            assert gate["type"] == "ry"

    def test_encode_different_rotation_gates(self) -> None:
        fm = AngleEncodingMap(num_qubits=3, rotation_gates=["rx", "ry", "rz"])
        result = fm.encode([0.5, 1.0, 1.5])
        gates = result.circuit["gates"]
        assert gates[0]["type"] == "rx"
        assert gates[1]["type"] == "ry"
        assert gates[2]["type"] == "rz"

    def test_encode_with_config(self) -> None:
        config = QuantumFeatureMapConfig(
            normalize_features=False,
            feature_range=(0.0, 6.28),
        )
        fm = AngleEncodingMap(num_qubits=3, config=config)
        result = fm.encode([0.5, 1.0, 1.5])
        assert result.num_qubits == 3

    def test_validate_features(self) -> None:
        assert self.fm.validate_features([1.0, 2.0, 3.0]) is True
        assert self.fm.validate_features([]) is False

    def test_encode_metadata(self) -> None:
        result = self.fm.encode([0.5, 1.0])
        assert "feature_map" in result.metadata
        assert result.metadata["features_encoded"] == 2

    def test_encode_single_feature(self) -> None:
        result = self.fm.encode([1.5])
        assert result.num_qubits == 1
        assert len(result.circuit["gates"]) == 1


class TestZZFeatureMap:
    def setup_method(self) -> None:
        self.fm = ZZFeatureMap(num_qubits=4, depth=2)

    def test_name(self) -> None:
        assert self.fm.name == "zz-feature-map"

    def test_encoding_type(self) -> None:
        assert self.fm.encoding_type == EncodingType.ZZ_FEATURE_MAP

    def test_num_qubits(self) -> None:
        assert self.fm.num_qubits == 4

    def test_depth(self) -> None:
        assert self.fm.depth == 2

    def test_encode_basic(self) -> None:
        result = self.fm.encode([0.5, 1.0, 1.5, 2.0])
        assert result.num_qubits == 4
        assert result.encoding_type == EncodingType.ZZ_FEATURE_MAP
        gates = result.circuit["gates"]
        assert len(gates) > 0

    def test_encode_empty_raises(self) -> None:
        with pytest.raises(EncodingDimensionError):
            self.fm.encode([])

    def test_linear_entanglement(self) -> None:
        fm = ZZFeatureMap(num_qubits=4, entanglement="linear")
        result = fm.encode([0.5, 1.0, 1.5, 2.0])
        gate_types = [g["type"] for g in result.circuit["gates"]]
        assert "cz" in gate_types

    def test_circular_entanglement(self) -> None:
        fm = ZZFeatureMap(num_qubits=4, entanglement="circular")
        result = fm.encode([0.5, 1.0, 1.5, 2.0])
        gate_types = [g["type"] for g in result.circuit["gates"]]
        assert "cz" in gate_types

    def test_full_entanglement(self) -> None:
        fm = ZZFeatureMap(num_qubits=3, entanglement="full")
        result = fm.encode([0.5, 1.0, 1.5])
        cz_count = sum(1 for g in result.circuit["gates"] if g["type"] == "cz")
        assert cz_count >= 3

    def test_depth_1(self) -> None:
        fm = ZZFeatureMap(num_qubits=3, depth=1)
        result = fm.encode([0.5, 1.0, 1.5])
        assert result.metadata["depth"] == 1

    def test_circuit_structure(self) -> None:
        result = self.fm.encode([0.5, 1.0, 1.5, 2.0])
        circuit = result.circuit
        assert "num_qubits" in circuit
        assert "gates" in circuit
        assert "measurements" in circuit
        assert circuit["num_qubits"] == 4

    def test_encode_more_features(self) -> None:
        result = self.fm.encode([0.1, 0.2, 0.3, 0.4, 0.5, 0.6])
        assert result.num_qubits == 4


class TestPauliFeatureMap:
    def setup_method(self) -> None:
        self.fm = PauliFeatureMap(num_qubits=3, depth=2)

    def test_name(self) -> None:
        assert self.fm.name == "pauli-feature-map"

    def test_encoding_type(self) -> None:
        assert self.fm.encoding_type == EncodingType.PAULI

    def test_num_qubits(self) -> None:
        assert self.fm.num_qubits == 3

    def test_encode_basic(self) -> None:
        result = self.fm.encode([0.5, 1.0, 1.5])
        assert result.num_qubits == 3
        assert result.encoding_type == EncodingType.PAULI

    def test_encode_empty_raises(self) -> None:
        with pytest.raises(EncodingDimensionError):
            self.fm.encode([])

    def test_circuit_has_ry_and_cz(self) -> None:
        result = self.fm.encode([0.5, 1.0, 1.5])
        gate_types = [g["type"] for g in result.circuit["gates"]]
        assert "ry" in gate_types
        assert "cz" in gate_types

    def test_depth_impacts_gates(self) -> None:
        fm1 = PauliFeatureMap(num_qubits=3, depth=1)
        fm2 = PauliFeatureMap(num_qubits=3, depth=3)
        r1 = fm1.encode([0.5, 1.0, 1.5])
        r2 = fm2.encode([0.5, 1.0, 1.5])
        assert len(r2.circuit["gates"]) > len(r1.circuit["gates"])

    def test_measurements(self) -> None:
        result = self.fm.encode([0.5, 1.0, 1.5])
        assert result.circuit["measurements"] == [0, 1, 2]


class TestAngleEncodingIsAFixedFunction:
    """Per-sample min/max rescaling made phi(x) depend on the other features (Phase 4 defect)."""

    @staticmethod
    def _angles(fm, x):
        return [g["params"][0] for g in fm.encode(x).circuit["gates"]]

    def test_feature_encoding_is_independent_of_other_features(self) -> None:
        fm = AngleEncodingMap(num_qubits=3)
        assert self._angles(fm, [0.5, -2.0, 2.5])[0] == pytest.approx(
            self._angles(fm, [0.5, 1.0, -0.4])[0]
        )

    def test_two_different_vectors_do_not_collapse_to_one_encoding(self) -> None:
        fm = AngleEncodingMap(num_qubits=2)
        assert self._angles(fm, [0.1, 0.4]) != pytest.approx(self._angles(fm, [1.2, 0.3]))
        assert self._angles(fm, [0.1, 0.4]) != pytest.approx(self._angles(fm, [0.6, 2.4]))

    def test_single_feature_encoding_is_not_a_constant(self) -> None:
        fm = AngleEncodingMap(num_qubits=1)
        assert self._angles(fm, [-1.0]) != pytest.approx(self._angles(fm, [1.0]))

    def test_mapping_is_monotone_clipped_and_in_feature_range(self) -> None:
        fm = AngleEncodingMap(num_qubits=1)
        lo, hi = fm._config.feature_range
        a = [self._angles(fm, [v])[0] for v in (-9.0, -3.0, 0.0, 3.0, 9.0)]
        assert a[0] == pytest.approx(lo) and a[-1] == pytest.approx(hi)
        assert a[0] == pytest.approx(a[1]) and a[3] == pytest.approx(a[4])
        assert a[2] == pytest.approx((lo + hi) / 2)
        assert a == sorted(a)

    def test_invalid_input_range_rejected(self) -> None:
        config = QuantumFeatureMapConfig(input_range=(1.0, 1.0))
        with pytest.raises(EncodingDimensionError):
            AngleEncodingMap(num_qubits=1, config=config).encode([0.0])


class TestAngleEncodingRejectsBadInput:
    @pytest.mark.parametrize("bad", [float("nan"), float("inf"), float("-inf")])
    def test_non_finite_features_rejected_not_clipped(self, bad: float) -> None:
        with pytest.raises(EncodingDimensionError):
            AngleEncodingMap(num_qubits=2).encode([0.5, bad])

    def test_reversed_feature_range_rejected(self) -> None:
        config = QuantumFeatureMapConfig(feature_range=(3.0, 0.0))
        with pytest.raises(EncodingDimensionError):
            AngleEncodingMap(num_qubits=1, config=config).encode([0.0])


class TestInputRangeClippingLimitation:
    """N2 (documented limitation): inputs outside input_range saturate and lose their order."""

    def test_fraction_clipped_for_standard_normal_matches_theory(self) -> None:
        import numpy as np

        fm = AngleEncodingMap(num_qubits=1)
        lo, hi = fm._config.feature_range
        v = np.random.default_rng(0).standard_normal(20_000)
        angles = np.array([fm.encode([float(x)]).circuit["gates"][0]["params"][0] for x in v])
        saturated = float(np.mean(np.isclose(angles, lo) | np.isclose(angles, hi)))
        assert 0.002 < saturated < 0.0035  # theory: 2*(1-Phi(3)) = 0.27%

    def test_clipped_values_are_indistinguishable_but_inner_values_are_not(self) -> None:
        fm = AngleEncodingMap(num_qubits=1)
        enc = lambda v: fm.encode([v]).circuit["gates"][0]["params"][0]  # noqa: E731
        assert enc(3.5) == pytest.approx(enc(9.0))  # saturated: order lost
        assert enc(2.0) != pytest.approx(enc(2.5))  # in range: order kept

    def test_widening_input_range_restores_resolution(self) -> None:
        fm = AngleEncodingMap(
            num_qubits=1, config=QuantumFeatureMapConfig(input_range=(-10.0, 10.0))
        )
        a, b = (fm.encode([v]).circuit["gates"][0]["params"][0] for v in (3.5, 9.0))
        assert a != pytest.approx(b)
