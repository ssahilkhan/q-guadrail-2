"""Tests for quantum kernels."""

from __future__ import annotations

import math

import numpy as np
import pytest

from q_guardian.quantum.backends.simulator import LocalSimulatorBackend
from q_guardian.quantum.data import QuantumCircuitInfo
from q_guardian.quantum.exceptions import InvalidCircuitError
from q_guardian.quantum.feature_maps.angle_encoding import AngleEncodingMap
from q_guardian.quantum.feature_maps.pauli_feature_map import PauliFeatureMap
from q_guardian.quantum.feature_maps.zz_feature_map import ZZFeatureMap
from q_guardian.quantum.kernels.base import QuantumKernel
from q_guardian.quantum.kernels.quantum_kernel import QuantumKernelEstimator


class DummyKernel(QuantumKernel):
    """Minimal concrete kernel for testing ABC contract."""

    @property
    def name(self) -> str:
        return "dummy-kernel"

    @property
    def num_qubits(self) -> int:
        return 4

    def compute_kernel_matrix(
        self, x1: list[list[float]], x2: list[list[float]] | None = None
    ) -> list[list[float]]:
        n = len(x1)
        return [[1.0 if i == j else 0.5 for j in range(n)] for i in range(n)]

    def evaluate(self, x1: list[float], x2: list[float]) -> float:
        return 1.0 if x1 == x2 else 0.5

    def get_circuit_info(self) -> QuantumCircuitInfo:
        return QuantumCircuitInfo(
            circuit_type="kernel",
            num_qubits=self.num_qubits,
        )


class TestQuantumKernelABC:
    def test_interface_contract(self) -> None:
        kernel = DummyKernel()
        assert kernel.name == "dummy-kernel"
        assert kernel.num_qubits == 4

    def test_compute_kernel_matrix(self) -> None:
        kernel = DummyKernel()
        x = [[1.0, 2.0], [3.0, 4.0]]
        matrix = kernel.compute_kernel_matrix(x)
        assert len(matrix) == 2
        assert len(matrix[0]) == 2
        assert matrix[0][0] == 1.0
        assert matrix[0][1] == 0.5

    def test_evaluate(self) -> None:
        kernel = DummyKernel()
        assert kernel.evaluate([1.0], [1.0]) == 1.0
        assert kernel.evaluate([1.0], [2.0]) == 0.5

    def test_health(self) -> None:
        kernel = DummyKernel()
        h = kernel.health()
        assert h["status"] == "healthy"
        assert h["kernel"] == "dummy-kernel"


class TestQuantumKernelEstimator:
    def setup_method(self) -> None:
        self.backend = LocalSimulatorBackend(num_qubits=8)
        self.feature_map = AngleEncodingMap(num_qubits=3)

    def test_name(self) -> None:
        kernel = QuantumKernelEstimator(self.feature_map, self.backend)
        assert "angle-encoding" in kernel.name

    def test_num_qubits(self) -> None:
        kernel = QuantumKernelEstimator(self.feature_map, self.backend)
        assert kernel.num_qubits == 3

    def test_evaluate_same_vector(self) -> None:
        kernel = QuantumKernelEstimator(self.feature_map, self.backend)
        k_val = kernel.evaluate([0.5, 1.0, 1.5], [0.5, 1.0, 1.5])
        assert 0.0 <= k_val <= 1.0

    def test_evaluate_different_vectors(self) -> None:
        kernel = QuantumKernelEstimator(self.feature_map, self.backend)
        k_val = kernel.evaluate([0.5, 1.0, 1.5], [2.0, 0.5, 0.1])
        assert 0.0 <= k_val <= 1.0

    def test_compute_kernel_matrix_symmetric(self) -> None:
        kernel = QuantumKernelEstimator(self.feature_map, self.backend)
        x = [[0.5, 1.0, 1.5], [2.0, 0.5, 0.1]]
        matrix = kernel.compute_kernel_matrix(x)
        assert len(matrix) == 2
        assert len(matrix[0]) == 2
        assert abs(matrix[0][1] - matrix[1][0]) < 0.01

    def test_compute_kernel_matrix_diagonal(self) -> None:
        kernel = QuantumKernelEstimator(self.feature_map, self.backend)
        x = [[0.5, 1.0, 1.5], [2.0, 0.5, 0.1]]
        matrix = kernel.compute_kernel_matrix(x)
        for i in range(2):
            assert matrix[i][i] >= 0.0

    def test_compute_kernel_matrix_with_x2(self) -> None:
        kernel = QuantumKernelEstimator(self.feature_map, self.backend)
        x1 = [[0.5, 1.0, 1.5]]
        x2 = [[2.0, 0.5, 0.1], [0.5, 1.0, 1.5]]
        matrix = kernel.compute_kernel_matrix(x1, x2)
        assert len(matrix) == 1
        assert len(matrix[0]) == 2

    def test_get_circuit_info(self) -> None:
        kernel = QuantumKernelEstimator(self.feature_map, self.backend)
        info = kernel.get_circuit_info()
        # SWAP test: 2n data qubits + 1 ancilla.
        assert info.num_qubits == 7
        assert info.circuit_type.value == "kernel"

    def test_clear_cache(self) -> None:
        kernel = QuantumKernelEstimator(self.feature_map, self.backend)
        kernel.evaluate([0.5, 1.0, 1.5], [0.5, 1.0, 1.5])
        assert len(kernel._cache) > 0
        kernel.clear_cache()
        assert len(kernel._cache) == 0

    def test_health(self) -> None:
        kernel = QuantumKernelEstimator(self.feature_map, self.backend)
        h = kernel.health()
        assert h["status"] == "healthy"


def test_cache_follows_vector_values_not_object_identity() -> None:
    def kernel() -> QuantumKernelEstimator:
        return QuantumKernelEstimator(AngleEncodingMap(num_qubits=3), LocalSimulatorBackend(seed=3))

    cached = kernel()
    x, y = [0.5, 1.0, 1.5], [0.5, 1.0, 1.5]
    before = cached.evaluate(x, y)
    x[:] = [1.5, 1.0, 0.5]  # same object, new data
    after = cached.evaluate(x, y)

    assert after == kernel().evaluate(list(x), list(y))
    assert after != before


def test_pauli_kernel_matches_the_analytic_controlled_phase_value() -> None:
    # |<psi(x)|psi(y)>|^2 for x=(.5,.5), y=(.5,1.5), one layer, is exactly 1/8.
    # Without the data-dependent controlled phase it would be exactly 0.
    kernel = QuantumKernelEstimator(
        PauliFeatureMap(num_qubits=2, depth=1), LocalSimulatorBackend(seed=3), shots=65536
    )

    assert abs(kernel.evaluate([0.5, 0.5], [0.5, 1.5]) - 0.125) < 0.015


@pytest.mark.parametrize("params", [[], [math.pi]])
async def test_cz_followed_by_hadamard_on_target_makes_a_bell_state(params: list[float]) -> None:
    # H(0) H(1) CZ H(1) is H(0) CNOT(0,1): only |00> and |11> can be measured.
    circuit = {
        "num_qubits": 2,
        "gates": [
            {"type": "h", "qubits": [0]},
            {"type": "h", "qubits": [1]},
            {"type": "cz", "qubits": [0, 1], "params": params},
            {"type": "h", "qubits": [1]},
        ],
    }

    result = await LocalSimulatorBackend(seed=3).execute_circuit(circuit, shots=2048)

    assert set(result.counts) == {"00", "11"}


@pytest.mark.parametrize("params", [[math.nan], ["pi"], [1.0, 2.0], 1.0])
async def test_cz_rejects_an_invalid_phase(params: object) -> None:
    circuit = {"num_qubits": 2, "gates": [{"type": "cz", "qubits": [0, 1], "params": params}]}

    with pytest.raises(InvalidCircuitError):
        await LocalSimulatorBackend().execute_circuit(circuit)


def test_angle_encoding_kernel_matches_its_classical_closed_form() -> None:
    # Ry product states: |<psi(x)|psi(y)>|^2 = prod_i cos^2((a_i - b_i) / 2), where a and b
    # are the encoded angles. This kernel needs no quantum computer to evaluate.
    feature_map = AngleEncodingMap(num_qubits=3)
    x, y = [0.1, 2.0, 0.7], [1.4, 0.2, 0.9]
    angles = [[g["params"][0] for g in feature_map.encode(v).circuit["gates"]] for v in (x, y)]
    exact = math.prod(math.cos((a - b) / 2) ** 2 for a, b in zip(*angles, strict=True))
    kernel = QuantumKernelEstimator(feature_map, LocalSimulatorBackend(seed=3), shots=65536)

    assert abs(kernel.evaluate(x, y) - exact) < 0.015


class TestKernelPSDVerification:
    """Positive-semidefinite verification for quantum kernel matrices.

    A quantum kernel K(x_i, x_j) = |<phi(x_i)|phi(x_j)>|^2 is a Gram matrix
    and must be positive semidefinite: all eigenvalues >= 0. Finite-shot
    estimation can introduce small negative eigenvalues, so tests use a
    numerical tolerance that scales with shot noise and explicitly
    distinguish tolerance effects from genuine mathematical failures.
    """

    def _eigenvalues(self, matrix: list[list[float]]) -> list[float]:
        return sorted(np.linalg.eigvalsh(np.array(matrix, dtype=np.float64)))

    def test_angle_encoding_kernel_psd(self) -> None:
        feature_map = AngleEncodingMap(num_qubits=3)
        backend = LocalSimulatorBackend(seed=7, shots=8192)
        kernel = QuantumKernelEstimator(feature_map, backend)
        x = [
            [0.1, 0.4, 0.9],
            [0.5, 0.2, 0.7],
            [0.9, 0.1, 0.3],
            [0.4, 0.8, 0.2],
        ]
        matrix = kernel.compute_kernel_matrix(x)
        # Symmetry.
        for i in range(len(x)):
            for j in range(len(x)):
                assert abs(matrix[i][j] - matrix[j][i]) < 0.02
        # Diagonal in [0, 1] (and ~1 for identical vectors).
        for i in range(len(x)):
            assert 0.0 <= matrix[i][i] <= 1.0 + 0.02
        # PSD within shot-noise tolerance.
        tol = 0.12
        min_eig = self._eigenvalues(matrix)[0]
        assert min_eig >= -tol, f"min eigenvalue {min_eig} below tolerance {-tol}"

    def test_zz_feature_map_kernel_psd(self) -> None:
        feature_map = ZZFeatureMap(num_qubits=3, depth=2)
        backend = LocalSimulatorBackend(seed=11, shots=8192)
        kernel = QuantumKernelEstimator(feature_map, backend)
        x = [
            [0.2, 0.5, 0.8],
            [0.7, 0.3, 0.4],
            [0.1, 0.9, 0.6],
        ]
        matrix = kernel.compute_kernel_matrix(x)
        tol = 0.12
        min_eig = self._eigenvalues(matrix)[0]
        assert min_eig >= -tol

    def test_pauli_feature_map_kernel_psd(self) -> None:
        feature_map = PauliFeatureMap(num_qubits=3, depth=2)
        backend = LocalSimulatorBackend(seed=13, shots=8192)
        kernel = QuantumKernelEstimator(feature_map, backend)
        x = [
            [0.3, 0.6, 0.9],
            [0.8, 0.4, 0.2],
            [0.5, 0.7, 0.1],
        ]
        matrix = kernel.compute_kernel_matrix(x)
        tol = 0.12
        min_eig = self._eigenvalues(matrix)[0]
        assert min_eig >= -tol

    def test_diagonal_one_for_identical_vectors(self) -> None:
        feature_map = AngleEncodingMap(num_qubits=3)
        backend = LocalSimulatorBackend(seed=7, shots=8192)
        kernel = QuantumKernelEstimator(feature_map, backend)
        x = [[0.1, 0.4, 0.9], [0.5, 0.2, 0.7]]
        matrix = kernel.compute_kernel_matrix(x)
        # K(x, x) should be 1 within shot noise.
        assert abs(matrix[0][0] - 1.0) < 0.05
        assert abs(matrix[1][1] - 1.0) < 0.05

    def test_single_sample_psd(self) -> None:
        feature_map = AngleEncodingMap(num_qubits=2)
        backend = LocalSimulatorBackend(seed=7, shots=8192)
        kernel = QuantumKernelEstimator(feature_map, backend)
        matrix = kernel.compute_kernel_matrix([[0.3, 0.6]])
        assert matrix == [[1.0]] or abs(matrix[0][0] - 1.0) < 0.05
        assert self._eigenvalues(matrix)[0] >= -0.05

    def test_duplicate_samples_psd(self) -> None:
        feature_map = AngleEncodingMap(num_qubits=2)
        backend = LocalSimulatorBackend(seed=7, shots=8192)
        kernel = QuantumKernelEstimator(feature_map, backend)
        v = [0.3, 0.6]
        matrix = kernel.compute_kernel_matrix([v, v])
        # Identical vectors => identical rows/cols, K=1 everywhere.
        assert abs(matrix[0][0] - 1.0) < 0.05
        assert abs(matrix[0][1] - 1.0) < 0.05
        assert abs(matrix[1][0] - 1.0) < 0.05
        assert abs(matrix[1][1] - 1.0) < 0.05
        assert self._eigenvalues(matrix)[0] >= -0.05

    def test_tolerance_scales_with_shots(self) -> None:
        # Fewer shots => more noise => wider tolerance needed. This test
        # documents that we distinguish shot noise from genuine failure:
        # with very few shots a kernel may legitimately need a wide
        # tolerance; a genuine non-PSD matrix would fail regardless.
        feature_map = AngleEncodingMap(num_qubits=3)
        x = [
            [0.1, 0.4, 0.9],
            [0.5, 0.2, 0.7],
            [0.9, 0.1, 0.3],
        ]
        kernel_few = QuantumKernelEstimator(
            feature_map, LocalSimulatorBackend(seed=7, shots=64)
        )
        kernel_many = QuantumKernelEstimator(
            feature_map, LocalSimulatorBackend(seed=7, shots=16384)
        )
        m_few = kernel_few.compute_kernel_matrix(x)
        m_many = kernel_many.compute_kernel_matrix(x)
        min_few = self._eigenvalues(m_few)[0]
        min_many = self._eigenvalues(m_many)[0]
        # Both should be PSD within an appropriate per-shot tolerance.
        assert min_many >= -0.06  # many shots: tight tolerance
        assert min_few >= -0.4  # few shots: wide tolerance for noise



def test_clipping_limitation_saturated_inputs_have_kernel_one_inner_inputs_do_not() -> None:
    """N2: beyond input_range two different values encode identically, so their kernel is 1."""
    fm = AngleEncodingMap(num_qubits=1)
    k = QuantumKernelEstimator(fm, LocalSimulatorBackend(seed=4), shots=65536)
    assert k.evaluate([3.5], [9.0]) > 0.99  # both saturate at the top of the range
    # in range: angles pi/6 and 5pi/6 -> cos^2((5pi/6 - pi/6)/2) = cos^2(pi/3) = 0.25
    assert abs(k.evaluate([-2.0], [2.0]) - 0.25) < 0.02
