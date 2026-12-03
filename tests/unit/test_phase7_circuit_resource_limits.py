"""Phase 7 P1: resource limits on every circuit execution path.

All circuit execution goes through ``QuantumBackend.execute_circuit`` (kernel, VQC, executor).
Before this change the local simulator and PennyLane enforced qubit/gate/shot limits, but the
Qiskit Aer path enforced none, the Qiskit Runtime path did not bound circuit size, and the local
simulator accepted zero or negative shots. Qiskit is not installed here, so its checks are
exercised with stand-in circuit objects: refusal happens before any Qiskit import.
"""

from __future__ import annotations

from typing import Any

import pytest

from q_guardian.quantum.backends.qiskit_backend import QiskitAerBackend, QiskitRuntimeBackend
from q_guardian.quantum.backends.simulator import LocalSimulatorBackend
from q_guardian.quantum.exceptions import InvalidCircuitError

BELL = {
    "num_qubits": 2,
    "gates": [{"type": "h", "qubits": [0]}, {"type": "cx", "qubits": [0, 1]}],
    "measurements": [0, 1],
}


class _Circuit:
    def __init__(self, num_qubits: Any, gates: int) -> None:
        self.num_qubits = num_qubits
        self._gates = gates

    def size(self) -> int:
        return self._gates


class _Backend:
    num_qubits = 32


def _aer() -> QiskitAerBackend:
    backend = QiskitAerBackend()
    backend._available = True
    backend._backend = _Backend()
    return backend


def _runtime() -> QiskitRuntimeBackend:
    backend = QiskitRuntimeBackend()
    backend._available = True
    backend._backend = _Backend()
    return backend


@pytest.mark.parametrize(
    ("circuit", "shots"),
    [
        (_Circuit(2, 3), 0),
        (_Circuit(2, 3), -5),
        (_Circuit(2, 3), 65537),
        (_Circuit(2, 3), True),
        (_Circuit(2, 3), 1.5),
        (_Circuit(25, 3), 1024),  # above the 24-qubit statevector cap
        (_Circuit(2, 100_001), 1024),
        (_Circuit(None, 3), 1024),
        (_Circuit(0, 3), 1024),
    ],
)
async def test_qiskit_aer_refuses_out_of_limit_circuits(circuit: _Circuit, shots: Any) -> None:
    with pytest.raises(InvalidCircuitError):
        await _aer().execute_circuit(circuit, shots=shots)


@pytest.mark.parametrize(
    ("circuit", "shots"),
    [
        (_Circuit(2, 3), 0),
        (_Circuit(2, 3), True),
        (_Circuit(33, 3), 1024),  # wider than the device
        (_Circuit(2, 100_001), 1024),
    ],
)
async def test_qiskit_runtime_refuses_before_submitting(circuit: _Circuit, shots: Any) -> None:
    with pytest.raises(InvalidCircuitError):
        await _runtime().submit_circuit(circuit, shots=shots)


@pytest.mark.parametrize("shots", [0, -1, True, 2.5])
async def test_local_simulator_refuses_non_positive_or_non_integer_shots(shots: Any) -> None:
    with pytest.raises(InvalidCircuitError):
        await LocalSimulatorBackend(seed=1).execute_circuit(BELL, shots=shots)


async def test_local_simulator_still_caps_and_reports_large_shot_counts() -> None:
    result = await LocalSimulatorBackend(seed=1).execute_circuit(BELL, shots=100_000)
    assert result.shots == 65536


async def test_qiskit_aer_checks_every_circuit_in_a_batch() -> None:
    with pytest.raises(InvalidCircuitError):
        await _aer().execute_circuit([_Circuit(2, 3), _Circuit(30, 3)], shots=1024)
