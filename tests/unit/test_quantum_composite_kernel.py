"""Tests for CompositeKernel."""

from __future__ import annotations

import numpy as np
import pytest

from q_guardian.quantum.backends.simulator import LocalSimulatorBackend
from q_guardian.quantum.feature_maps.angle_encoding import AngleEncodingMap
from q_guardian.quantum.feature_maps.zz_feature_map import ZZFeatureMap
from q_guardian.quantum.kernels.composite_kernel import CompositeKernel
from q_guardian.quantum.kernels.quantum_kernel import QuantumKernelEstimator


class TestCompositeKernelConstruction:
    def test_sum_construction(self) -> None:
        fm = AngleEncodingMap(num_qubits=2)
        backend = LocalSimulatorBackend(num_qubits=2, seed=1, shots=1024)
        k1 = QuantumKernelEstimator(fm, backend)
        k2 = QuantumKernelEstimator(fm, backend)
        comp = CompositeKernel([k1, k2], operation="sum")
        assert comp.name == "composite-sum-quantum-kernel-angle-encoding-quantum-kernel-angle-encoding"
        assert comp.operation == "sum"
        assert comp.num_qubits == 2
        assert len(comp.kernels) == 2

    def test_product_construction(self) -> None:
        fm = AngleEncodingMap(num_qubits=2)
        backend = LocalSimulatorBackend(num_qubits=2, seed=1, shots=1024)
        k1 = QuantumKernelEstimator(fm, backend)
        k2 = QuantumKernelEstimator(fm, backend)
        comp = CompositeKernel([k1, k2], operation="product")
        assert comp.operation == "product"

    def test_single_kernel_raises(self) -> None:
        fm = AngleEncodingMap(num_qubits=2)
        backend = LocalSimulatorBackend(num_qubits=2, seed=1, shots=1024)
        k1 = QuantumKernelEstimator(fm, backend)
        with pytest.raises(ValueError, match="at least two"):
            CompositeKernel([k1], operation="sum")

    def test_invalid_operation_raises(self) -> None:
        fm = AngleEncodingMap(num_qubits=2)
        backend = LocalSimulatorBackend(num_qubits=2, seed=1, shots=1024)
        k1 = QuantumKernelEstimator(fm, backend)
        k2 = QuantumKernelEstimator(fm, backend)
        with pytest.raises(ValueError, match="must be 'sum' or 'product'"):
            CompositeKernel([k1, k2], operation="invalid")

    def test_different_qubit_counts_raises(self) -> None:
        backend = LocalSimulatorBackend(num_qubits=2, seed=1, shots=1024)
        k1 = QuantumKernelEstimator(AngleEncodingMap(num_qubits=2), backend)
        k2 = QuantumKernelEstimator(AngleEncodingMap(num_qubits=3), backend)
        with pytest.raises(ValueError, match="same num_qubits"):
            CompositeKernel([k1, k2], operation="sum")


class TestCompositeKernelEvaluate:
    def setup_method(self) -> None:
        self.fm1 = AngleEncodingMap(num_qubits=2)
        self.fm2 = ZZFeatureMap(num_qubits=2, depth=1)
        self.backend = LocalSimulatorBackend(num_qubits=2, seed=7, shots=8192)
        self.k1 = QuantumKernelEstimator(self.fm1, self.backend)
        self.k2 = QuantumKernelEstimator(self.fm2, self.backend)

    def test_sum_evaluate(self) -> None:
        comp = CompositeKernel([self.k1, self.k2], operation="sum")
        x = [0.1, 0.2]
        y = [0.3, 0.4]
        k1_val = self.k1.evaluate(x, y)
        k2_val = self.k2.evaluate(x, y)
        comp_val = comp.evaluate(x, y)
        assert abs(comp_val - (k1_val + k2_val)) < 0.05

    def test_product_evaluate(self) -> None:
        comp = CompositeKernel([self.k1, self.k2], operation="product")
        x = [0.1, 0.2]
        y = [0.3, 0.4]
        k1_val = self.k1.evaluate(x, y)
        k2_val = self.k2.evaluate(x, y)
        comp_val = comp.evaluate(x, y)
        assert abs(comp_val - (k1_val * k2_val)) < 0.01

    def test_kernel_range(self) -> None:
        comp = CompositeKernel([self.k1, self.k2], operation="sum")
        x = [0.1, 0.2]
        y = [0.3, 0.4]
        val = comp.evaluate(x, y)
        assert 0.0 <= val <= 2.0  # sum of two [0,1] kernels

        comp_prod = CompositeKernel([self.k1, self.k2], operation="product")
        val_prod = comp_prod.evaluate(x, y)
        assert 0.0 <= val_prod <= 1.0


class TestCompositeKernelMatrix:
    def setup_method(self) -> None:
        self.fm = AngleEncodingMap(num_qubits=2)
        self.backend = LocalSimulatorBackend(num_qubits=2, seed=7, shots=8192)
        self.k1 = QuantumKernelEstimator(self.fm, self.backend)
        self.k2 = QuantumKernelEstimator(self.fm, self.backend)

    def test_sum_matrix_symmetry(self) -> None:
        comp = CompositeKernel([self.k1, self.k2], operation="sum")
        x = [[0.1, 0.2], [0.3, 0.4], [0.5, 0.6]]
        m = comp.compute_kernel_matrix(x)
        mat = np.array(m)
        assert np.allclose(mat, mat.T, atol=0.05)

    def test_product_matrix_symmetry(self) -> None:
        comp = CompositeKernel([self.k1, self.k2], operation="product")
        x = [[0.1, 0.2], [0.3, 0.4], [0.5, 0.6]]
        m = comp.compute_kernel_matrix(x)
        mat = np.array(m)
        assert np.allclose(mat, mat.T, atol=0.05)

    def test_sum_matrix_diagonal(self) -> None:
        comp = CompositeKernel([self.k1, self.k2], operation="sum")
        x = [[0.1, 0.2], [0.3, 0.4]]
        m = comp.compute_kernel_matrix(x)
        for i in range(2):
            # K(x,x) = 1+1 = 2 for sum of two identical kernels
            assert abs(m[i][i] - 2.0) < 0.1

    def test_product_matrix_diagonal(self) -> None:
        comp = CompositeKernel([self.k1, self.k2], operation="product")
        x = [[0.1, 0.2], [0.3, 0.4]]
        m = comp.compute_kernel_matrix(x)
        for i in range(2):
            assert abs(m[i][i] - 1.0) < 0.05

    def test_sum_matrix_psd(self) -> None:
        comp = CompositeKernel([self.k1, self.k2], operation="sum")
        x = [[0.1, 0.2], [0.3, 0.4], [0.5, 0.6], [0.7, 0.8]]
        m = comp.compute_kernel_matrix(x)
        eig = np.linalg.eigvalsh(np.array(m))
        assert eig[0] >= -0.2  # PSD within shot-noise tolerance

    def test_product_matrix_psd(self) -> None:
        comp = CompositeKernel([self.k1, self.k2], operation="product")
        x = [[0.1, 0.2], [0.3, 0.4], [0.5, 0.6], [0.7, 0.8]]
        m = comp.compute_kernel_matrix(x)
        eig = np.linalg.eigvalsh(np.array(m))
        assert eig[0] >= -0.2

    def test_compute_kernel_matrix_with_x2(self) -> None:
        comp = CompositeKernel([self.k1, self.k2], operation="sum")
        x1 = [[0.1, 0.2]]
        x2 = [[0.3, 0.4], [0.5, 0.6]]
        m = comp.compute_kernel_matrix(x1, x2)
        assert len(m) == 1
        assert len(m[0]) == 2

    def test_get_circuit_info(self) -> None:
        comp = CompositeKernel([self.k1, self.k2], operation="sum")
        info = comp.get_circuit_info()
        assert info.num_qubits == 2
        assert info.circuit_type.value == "kernel"

    def test_health(self) -> None:
        comp = CompositeKernel([self.k1, self.k2], operation="sum")
        h = comp.health()
        assert h["status"] == "healthy"
        assert h["operation"] == "sum"
        assert h["num_kernels"] == 2
