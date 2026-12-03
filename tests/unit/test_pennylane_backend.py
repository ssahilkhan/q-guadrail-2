"""F6: PennyLane backend. Real-library tests skip when pennylane is not installed."""

from __future__ import annotations

import importlib.util
import sys

import pytest

from q_guardian.quantum.backends.manager import BackendManager
from q_guardian.quantum.backends.pennylane_backend import PennyLaneBackend
from q_guardian.quantum.config import QuantumBackendConfig
from q_guardian.quantum.enums import QuantumBackendType
from q_guardian.quantum.exceptions import BackendNotAvailableError, InvalidCircuitError

BELL = {
    "num_qubits": 2,
    "gates": [
        {"type": "h", "qubits": [0], "params": []},
        {"type": "cx", "qubits": [0, 1], "params": []},
    ],
}
HAVE_PL = importlib.util.find_spec("pennylane") is not None


async def test_missing_pennylane_is_unavailable_and_never_substituted(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setitem(sys.modules, "pennylane", None)  # forces ImportError
    b = PennyLaneBackend()
    assert b.is_available() is False and b.backend_info.status.value != "healthy"
    with pytest.raises(BackendNotAvailableError):
        await b.execute_circuit(BELL, shots=8)


def test_manager_registers_pennylane_backend(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setitem(sys.modules, "pennylane", None)
    m = BackendManager(QuantumBackendConfig(backend_type=QuantumBackendType.PENNYLANE))
    assert m.create_default_backend().name == "pennylane"


@pytest.mark.skipif(not HAVE_PL, reason="pennylane not installed")
async def test_bell_counts_labelled_simulated() -> None:
    r = await PennyLaneBackend(QuantumBackendConfig(seed=1)).execute_circuit(BELL, shots=200)
    assert set(r.counts) <= {"00", "11"} and sum(r.counts.values()) == 200
    assert (r.execution_kind, r.is_hardware) == ("simulated", False)


@pytest.mark.skipif(not HAVE_PL, reason="pennylane not installed")
async def test_bad_gate_and_shots_rejected() -> None:
    b = PennyLaneBackend()
    with pytest.raises(InvalidCircuitError):
        await b.execute_circuit({"num_qubits": 1, "gates": [{"type": "nope", "qubits": [0]}]}, 8)
    with pytest.raises(InvalidCircuitError):
        await b.execute_circuit(BELL, shots=0)
