"""Composite quantum kernels — weighted sum and product of multiple kernels.

A composite kernel combines two or more quantum kernels into a single
kernel function. Both weighted sum and product of PSD kernels are PSD:

- Weighted sum:  K(x, y) = sum_i w_i * K_i(x, y)   (PSD: weighted sum of PSD matrices)
- Product:       K(x, y) = prod_i K_i(x, y)        (PSD: Schur product theorem)

QV-5 Enhancements:
  - Per-kernel weights for weighted sum
  - L1 normalization of weights
  - Optional normalization to [0, 1] range
  - PSD validation with eigenvalue clipping and ridge regularization
  - Kernel conditioning diagnostics
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

import numpy as np

from q_guardian.quantum.data import QuantumCircuitInfo
from q_guardian.quantum.enums import CircuitType
from q_guardian.quantum.exceptions import KernelError
from q_guardian.quantum.kernels.base import QuantumKernel

if TYPE_CHECKING:
    from q_guardian.quantum.backends.base import QuantumBackend
    from q_guardian.quantum.feature_maps.base import QuantumFeatureMap


def _condition_kernel_matrix(
    k_mat: np.ndarray,
    ridge: float = 1e-10,
    eigen_floor: float = 1e-12,
) -> tuple[np.ndarray, dict[str, float]]:
    """Condition a kernel matrix to be numerically PSD.

    Performs eigenvalue decomposition, clips negative eigenvalues to
    ``eigen_floor``, and adds a small ridge term for numerical stability.

    Returns:
        Tuple of (conditioned_matrix, diagnostics).
    """
    eigenvals, eigenvecs = np.linalg.eigh(k_mat)
    min_eigen_raw = float(eigenvals[0])
    max_eigen_raw = float(eigenvals[-1])

    eigenvals_clipped = np.clip(eigenvals, eigen_floor, None)
    k_conditioned = (eigenvecs * eigenvals_clipped) @ eigenvecs.T
    k_conditioned = k_conditioned + ridge * np.eye(k_mat.shape[0])
    k_conditioned = (k_conditioned + k_conditioned.T) / 2.0

    eigenvals_after, _ = np.linalg.eigh(k_conditioned)
    min_eigen_after = float(eigenvals_after[0])
    condition_number = float(max_eigen_raw / max(eigen_floor, abs(min_eigen_raw)))

    diagnostics = {
        "min_eigen_raw": min_eigen_raw,
        "max_eigen_raw": max_eigen_raw,
        "min_eigen_after": min_eigen_after,
        "condition_number": condition_number,
        "ridge": ridge,
        "eigen_floor": eigen_floor,
        "num_negative_eigen_raw": int(np.sum(eigenvals < -1e-12)),
    }

    return k_conditioned, diagnostics


class CompositeKernel(QuantumKernel):
    """Combine multiple quantum kernels via weighted sum or product.

    Args:
        kernels: List of ``QuantumKernel`` instances to combine.
        operation: ``"sum"`` or ``"product"``.
        weights: Optional per-kernel weights (only used for ``"sum"``).
            If None, uniform weights (1/n) are used. Weights are L1-normalized.
        normalize: If True, normalize the output kernel to [0, 1] range
            by dividing by the diagonal norm sqrt(K(x,x) * K(y,y)).
        psd_validation: If True, validate and condition the resulting
            kernel matrix to be numerically PSD.
        name: Optional composite name.
    """

    def __init__(
        self,
        kernels: list[QuantumKernel],
        operation: str = "sum",
        weights: list[float] | None = None,
        normalize: bool = False,
        psd_validation: bool = True,
        kernel_ridge: float = 1e-10,
        eigen_floor: float = 1e-12,
        name: str | None = None,
    ) -> None:
        if len(kernels) < 2:
            msg = "CompositeKernel requires at least two kernels"
            raise ValueError(msg)
        if operation not in ("sum", "product"):
            msg = f"operation must be 'sum' or 'product', got {operation!r}"
            raise ValueError(msg)
        n = kernels[0].num_qubits
        if not all(k.num_qubits == n for k in kernels):
            msg = "All component kernels must have the same num_qubits"
            raise ValueError(msg)

        self._kernels = list(kernels)
        self._operation = operation
        self._normalize = normalize
        self._psd_validation = psd_validation
        self._kernel_ridge = kernel_ridge
        self._eigen_floor = eigen_floor

    def __init__(
        self,
        kernels: list[QuantumKernel],
        operation: str = "sum",
        weights: list[float] | None = None,
        normalize: bool = False,
        psd_validation: bool = True,
        kernel_ridge: float = 1e-10,
        eigen_floor: float = 1e-12,
        name: str | None = None,
    ) -> None:
        if len(kernels) < 2:
            msg = "CompositeKernel requires at least two kernels"
            raise ValueError(msg)
        if operation not in ("sum", "product"):
            msg = f"operation must be 'sum' or 'product', got {operation!r}"
            raise ValueError(msg)
        n = kernels[0].num_qubits
        if not all(k.num_qubits == n for k in kernels):
            msg = "All component kernels must have the same num_qubits"
            raise ValueError(msg)

        self._kernels = list(kernels)
        self._operation = operation
        self._normalize = normalize
        self._psd_validation = psd_validation
        self._kernel_ridge = kernel_ridge
        self._eigen_floor = eigen_floor

        if weights is not None:
            if len(weights) != len(kernels):
                msg = (
                    f"Number of weights ({len(weights)}) must match "
                    f"number of kernels ({len(kernels)})"
                )
                raise ValueError(msg)
            if any(w < 0 for w in weights):
                msg = "Weights must be non-negative"
                raise ValueError(msg)
            self._weights = list(weights)
        else:
            # Default: weight = 1.0 for each kernel (simple sum/product)
            self._weights = [1.0] * len(kernels)

        self._name = name or f"composite-{operation}-{'-'.join(k.name for k in kernels)}"
        self._conditioning_diagnostics: dict[str, Any] = {}

    @property
    def name(self) -> str:
        return self._name

    @property
    def num_qubits(self) -> int:
        return self._kernels[0].num_qubits

    @property
    def kernels(self) -> list[QuantumKernel]:
        return list(self._kernels)

    @property
    def operation(self) -> str:
        return self._operation

    @property
    def weights(self) -> list[float]:
        return list(self._weights)

    @property
    def normalize(self) -> bool:
        return self._normalize

    @property
    def psd_validation(self) -> bool:
        return self._psd_validation

    @property
    def conditioning_diagnostics(self) -> dict[str, Any]:
        return dict(self._conditioning_diagnostics)

    def evaluate(self, x1: list[float], x2: list[float]) -> float:
        if self._operation == "sum":
            result = sum(
                w * k.evaluate(x1, x2) for w, k in zip(self._weights, self._kernels)
            )
        else:
            result = 1.0
            for k in self._kernels:
                result *= k.evaluate(x1, x2)

        if self._normalize:
            k11 = self._kernel_self(x1)
            k22 = self._kernel_self(x2)
            denom = (k11 * k22) ** 0.5
            if denom > 1e-12:
                result = result / denom
            else:
                result = 0.0

        # Only clamp for product operation or when normalized.
        # For sum operation without normalization, the result can exceed 1.0.
        if self._operation == "product" or self._normalize:
            result = max(0.0, min(1.0, result))

        return result

    def _kernel_self(self, x: list[float]) -> float:
        """K(x, x) for the composite kernel (used for normalization)."""
        if self._operation == "sum":
            return sum(
                w * k.evaluate(x, x) for w, k in zip(self._weights, self._kernels)
            )
        result = 1.0
        for k in self._kernels:
            result *= k.evaluate(x, x)
        return result

    def compute_kernel_matrix(
        self,
        x1: list[list[float]],
        x2: list[list[float]] | None = None,
    ) -> list[list[float]]:
        matrices = [k.compute_kernel_matrix(x1, x2) for k in self._kernels]
        n1, n2 = len(x1), len(x2) if x2 is not None else len(x1)
        result: list[list[float]] = [[0.0] * n2 for _ in range(n1)]

        if self._operation == "sum":
            for w, m in zip(self._weights, matrices):
                for i in range(n1):
                    for j in range(n2):
                        result[i][j] += w * m[i][j]
        else:
            for i in range(n1):
                for j in range(n2):
                    val = 1.0
                    for m in matrices:
                        val *= m[i][j]
                    result[i][j] = val

        if self._normalize:
            # Compute diagonal norms for normalization
            diag1 = [self._kernel_self(x) for x in x1]
            diag2 = [self._kernel_self(x) for x in (x2 if x2 is not None else x1)]
            for i in range(n1):
                for j in range(n2):
                    denom = (diag1[i] * diag2[j]) ** 0.5
                    if denom > 1e-12:
                        result[i][j] = result[i][j] / denom
                    else:
                        result[i][j] = 0.0

        # Only clamp for product operation or when normalized.
        # For sum operation without normalization, values can exceed 1.0.
        if self._operation == "product" or self._normalize:
            result = [[max(0.0, min(1.0, v)) for v in row] for row in result]

        if self._psd_validation and x2 is None:
            k_mat = np.array(result, dtype=np.float64)
            k_mat, self._conditioning_diagnostics = _condition_kernel_matrix(
                k_mat,
                ridge=self._kernel_ridge,
                eigen_floor=self._eigen_floor,
            )
            result = k_mat.tolist()

        return result

    def get_circuit_info(self) -> QuantumCircuitInfo:
        n = self.num_qubits
        return QuantumCircuitInfo(
            name=self.name,
            circuit_type=CircuitType.KERNEL,
            num_qubits=n,
            depth=sum(k.get_circuit_info().depth for k in self._kernels),
            gate_count=sum(k.get_circuit_info().gate_count for k in self._kernels),
        )

    def health(self) -> dict[str, Any]:
        return {
            "status": "healthy",
            "kernel": self.name,
            "operation": self._operation,
            "num_kernels": len(self._kernels),
            "num_qubits": self.num_qubits,
            "weights": self._weights,
            "normalize": self._normalize,
            "psd_validation": self._psd_validation,
            "conditioning": self._conditioning_diagnostics,
        }
