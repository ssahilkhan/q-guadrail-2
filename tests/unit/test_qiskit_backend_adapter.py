"""Focused tests for the Q-Guardian dict -> Qiskit Aer circuit adapter."""

from __future__ import annotations

import sys
from typing import Any

import numpy as np
import pytest

from q_guardian.quantum.backends.qiskit_backend import (
    QiskitAerBackend,
    _dict_to_quantum_circuit,
)
from q_guardian.quantum.backends.simulator import LocalSimulatorBackend
from q_guardian.quantum.config import QuantumBackendConfig
from q_guardian.quantum.exceptions import BackendNotAvailableError, InvalidCircuitError
from q_guardian.quantum.feature_maps.angle_encoding import AngleEncodingMap
from q_guardian.quantum.feature_maps.pauli_feature_map import PauliFeatureMap
from q_guardian.quantum.kernels.quantum_kernel import QuantumKernelEstimator


@pytest.fixture(scope="module")
def qiskit_sdk() -> Any:
    return pytest.importorskip("qiskit")


@pytest.fixture
def aer_backend(qiskit_sdk: Any) -> QiskitAerBackend:
    pytest.importorskip("qiskit_aer")
    return QiskitAerBackend(QuantumBackendConfig(num_qubits=5, seed=42))


def _operation_names(qc: Any) -> list[str]:
    return [item.operation.name for item in qc.data]


def test_converts_all_supported_gates_and_measurements(qiskit_sdk: Any) -> None:
    circuit_dict = {
        "num_qubits": 3,
        "gates": [
            {"type": "h", "qubits": [0], "params": []},
            {"type": "x", "qubits": [1]},
            {"type": "y", "qubits": [2], "params": []},
            {"type": "z", "qubits": [0], "params": []},
            {"type": "rx", "qubits": [0], "params": [0.5]},
            {"type": "ry", "qubits": [1], "params": [-0.25]},
            {"type": "rz", "qubits": [2], "params": [1.25]},
            {"type": "cx", "qubits": [0, 1], "params": []},
            {"type": "cz", "qubits": [1, 2], "params": []},
            {"type": "cz", "qubits": [0, 2], "params": [0.3]},
            {"type": "swap", "qubits": [0, 1], "params": []},
            {"type": "cswap", "qubits": [2, 0, 1], "params": []},
        ],
        "measurements": [0, 1, 2],
    }

    qc = _dict_to_quantum_circuit(circuit_dict)

    assert qiskit_sdk.QuantumCircuit is not None
    assert qc.num_qubits == 3
    assert qc.num_clbits == 3
    assert _operation_names(qc) == [
        "h",
        "x",
        "y",
        "z",
        "rx",
        "ry",
        "rz",
        "cx",
        "cz",
        "cp",
        "swap",
        "cswap",
        "measure",
        "measure",
        "measure",
    ]
    assert [float(p) for p in qc.data[4].operation.params] == [0.5]
    assert [float(p) for p in qc.data[5].operation.params] == [-0.25]
    assert [float(p) for p in qc.data[6].operation.params] == [1.25]
    assert [float(p) for p in qc.data[9].operation.params] == [0.3]
    assert [qc.find_bit(bit).index for bit in qc.data[11].qubits] == [2, 0, 1]


def test_amplitude_init_converts_to_initialize(qiskit_sdk: Any) -> None:
    circuit_dict = {
        "num_qubits": 2,
        "gates": [
            {
                "type": "amplitude_init",
                "qubits": [0, 1],
                "params": [0.5, 0.5, 0.5, 0.5],
            }
        ],
        "measurements": [0, 1],
    }

    qc = _dict_to_quantum_circuit(circuit_dict)

    assert qc.data[0].operation.name == "initialize"
    assert [complex(p) for p in qc.data[0].operation.params] == [0.5] * 4
    assert [qc.find_bit(bit).index for bit in qc.data[0].qubits] == [0, 1]


def test_native_quantum_circuit_is_passed_through(qiskit_sdk: Any) -> None:
    qc = qiskit_sdk.QuantumCircuit(2)
    assert _dict_to_quantum_circuit(qc) is qc


@pytest.mark.parametrize(
    "bad_circuit",
    [
        {"num_qubits": 1},
        {"gates": []},
        {"num_qubits": 0, "gates": [], "measurements": []},
        {"num_qubits": True, "gates": [], "measurements": []},
        {"num_qubits": 1, "gates": [{"type": "h", "qubits": [1]}], "measurements": [0]},
        {"num_qubits": 2, "gates": [{"type": "cx", "qubits": [0, 0]}], "measurements": [0]},
        {"num_qubits": 2, "gates": [{"type": "h", "qubits": [0, 1]}], "measurements": [0]},
        {"num_qubits": 1, "gates": [{"type": "rx", "qubits": [0], "params": []}]},
        {"num_qubits": 1, "gates": [{"type": "rx", "qubits": [0], "params": [float("nan")]}]},
        {"num_qubits": 1, "gates": [{"type": "h", "qubits": [0], "params": [1.0]}]},
        {"num_qubits": 2, "gates": [{"type": "cz", "qubits": [0, 1], "params": [1.0, 2.0]}]},
        {"num_qubits": 2, "gates": [{"type": "teleport", "qubits": [0, 1]}]},
        {"num_qubits": 1, "gates": [{"type": 7, "qubits": [0]}]},
        {"num_qubits": 1, "gates": [{"type": "h", "qubits": "0"}]},
        {"num_qubits": 1, "gates": [{"type": "h", "qubits": [0], "params": 1.0}]},
        {"num_qubits": 1, "gates": "not-a-list", "measurements": [0]},
        {"num_qubits": 1, "gates": [], "measurements": "0"},
        {"num_qubits": 1, "gates": [], "measurements": [1]},
        {
            "num_qubits": 2,
            "gates": [{"type": "amplitude_init", "qubits": [1, 0], "params": [0.5] * 4}],
            "measurements": [0, 1],
        },
        {
            "num_qubits": 2,
            "gates": [{"type": "amplitude_init", "qubits": [0, 1], "params": [0.5] * 3}],
            "measurements": [0, 1],
        },
        {
            "num_qubits": 2,
            "gates": [{"type": "amplitude_init", "qubits": [0, 1], "params": [1.0, 1.0, 0.0, 0.0]}],
            "measurements": [0, 1],
        },
    ],
)
def test_invalid_circuit_dicts_are_rejected(qiskit_sdk: Any, bad_circuit: dict[str, Any]) -> None:
    with pytest.raises(InvalidCircuitError):
        _dict_to_quantum_circuit(bad_circuit)


@pytest.mark.asyncio
async def test_native_quantum_circuit_path_executes(aer_backend: QiskitAerBackend) -> None:
    from qiskit import QuantumCircuit

    qc = QuantumCircuit(2, 2)
    qc.h(0)
    qc.cx(0, 1)
    qc.measure([0, 1], [0, 1])

    result = await aer_backend.execute_circuit(qc, shots=512)

    assert result.backend == "qiskit-aer"
    assert sum(result.counts.values()) == 512
    assert set(result.counts).issubset({"00", "11"})


@pytest.mark.asyncio
async def test_dict_circuit_executes_through_aer(aer_backend: QiskitAerBackend) -> None:
    circuit_dict = {
        "num_qubits": 2,
        "gates": [
            {"type": "h", "qubits": [0], "params": []},
            {"type": "cx", "qubits": [0, 1], "params": []},
        ],
        "measurements": [0, 1],
    }

    result = await aer_backend.execute_circuit(circuit_dict, shots=512)

    assert result.backend == "qiskit-aer"
    assert sum(result.counts.values()) == 512
    assert set(result.counts).issubset({"00", "11"})


@pytest.mark.asyncio
async def test_measurement_bit_order_matches_local_simulator(
    aer_backend: QiskitAerBackend,
) -> None:
    circuit_dict = {
        "num_qubits": 2,
        "gates": [{"type": "x", "qubits": [0], "params": []}],
        "measurements": [0, 1],
    }

    aer_result = await aer_backend.execute_circuit(circuit_dict, shots=64)
    local_result = await LocalSimulatorBackend(num_qubits=2, seed=42).execute_circuit(
        circuit_dict, shots=64
    )

    assert aer_result.counts == {"10": 64}
    assert local_result.counts == {"10": 64}


@pytest.mark.asyncio
async def test_dict_without_measurements_is_rejected(aer_backend: QiskitAerBackend) -> None:
    with pytest.raises(InvalidCircuitError, match="no measurements"):
        await aer_backend.execute_circuit(
            {"num_qubits": 1, "gates": [], "measurements": []}, shots=10
        )


@pytest.mark.asyncio
async def test_qguardian_kernel_runs_through_qiskit_aer(
    aer_backend: QiskitAerBackend,
) -> None:
    features = [[0.1, 0.2], [0.15, 0.25], [0.8, 0.9], [0.85, 0.95]]
    feature_map = AngleEncodingMap(num_qubits=2)

    aer_kernel = QuantumKernelEstimator(feature_map, aer_backend, shots=2048)
    aer_matrix = np.asarray(aer_kernel.compute_kernel_matrix(features))

    local_backend = LocalSimulatorBackend(num_qubits=5, shots=2048, seed=42)
    local_kernel = QuantumKernelEstimator(feature_map, local_backend, shots=2048)
    local_matrix = np.asarray(local_kernel.compute_kernel_matrix(features))

    assert aer_matrix.shape == (4, 4)
    assert np.allclose(aer_matrix, aer_matrix.T, atol=1e-12)
    assert np.allclose(np.diag(aer_matrix), 1.0, atol=0.02)
    assert np.all((aer_matrix >= 0.0) & (aer_matrix <= 1.0))
    np.testing.assert_allclose(aer_matrix, local_matrix, atol=0.08)


@pytest.mark.asyncio
async def test_qguardian_pauli_kernel_uses_aer_phased_cz(
    aer_backend: QiskitAerBackend,
) -> None:
    features = [[0.1, 0.2], [0.15, 0.25], [0.8, 0.9], [0.85, 0.95]]
    feature_map = PauliFeatureMap(num_qubits=2, depth=1)

    aer_kernel = QuantumKernelEstimator(feature_map, aer_backend, shots=2048)
    aer_matrix = np.asarray(aer_kernel.compute_kernel_matrix(features))

    local_backend = LocalSimulatorBackend(num_qubits=5, shots=2048, seed=42)
    local_kernel = QuantumKernelEstimator(feature_map, local_backend, shots=2048)
    local_matrix = np.asarray(local_kernel.compute_kernel_matrix(features))

    assert aer_matrix.shape == (4, 4)
    assert np.allclose(aer_matrix, aer_matrix.T, atol=1e-12)
    assert np.allclose(np.diag(aer_matrix), 1.0, atol=0.02)
    np.testing.assert_allclose(aer_matrix, local_matrix, atol=0.08)


@pytest.mark.asyncio
async def test_amplitude_init_executes_through_aer(aer_backend: QiskitAerBackend) -> None:
    circuit_dict = {
        "num_qubits": 2,
        "gates": [
            {
                "type": "amplitude_init",
                "qubits": [0, 1],
                "params": [0.5, 0.5, 0.5, 0.5],
            }
        ],
        "measurements": [0, 1],
    }

    result = await aer_backend.execute_circuit(circuit_dict, shots=1024)

    assert result.backend == "qiskit-aer"
    assert sum(result.counts.values()) == 1024
    assert set(result.counts) == {"00", "01", "10", "11"}


@pytest.mark.asyncio
async def test_aer_backend_unavailable_without_qiskit_aer(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setitem(sys.modules, "qiskit_aer", None)

    backend = QiskitAerBackend()

    assert backend.is_available() is False
    with pytest.raises(BackendNotAvailableError):
        await backend.execute_circuit({"num_qubits": 1, "gates": [], "measurements": [0]}, shots=10)
