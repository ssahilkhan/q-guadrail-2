"""Tests for PennyLaneBackend — unavailable behavior and mocked execution.

PennyLane is not installed in this environment, so the backend must
report itself unavailable and raise ``BackendNotAvailableError`` on
execution/transpile. A mocked ``pennylane`` module is used to verify
the circuit-execution path logic when the dependency IS present.
"""

from __future__ import annotations

import sys
import types
from typing import Any

import pytest

from q_guardian.quantum.backends.manager import BackendManager
from q_guardian.quantum.backends.pennylane_backend import PennyLaneBackend
from q_guardian.quantum.config import QuantumBackendConfig
from q_guardian.quantum.enums import QuantumBackendType
from q_guardian.quantum.exceptions import BackendNotAvailableError


# ── Helpers ─────────────────────────────────────────────────────────


def _install_fake_pennylane(probs: list[float]) -> types.ModuleType:
    """Install a minimal fake ``pennylane`` module into sys.modules."""
    qml = types.ModuleType("pennylane")
    calls: list[dict[str, Any]] = []

    class _Device:
        def __init__(self, *args: Any, **kwargs: Any) -> None:
            self.wires = kwargs.get("wires", 0)
            self.seed = kwargs.get("seed", None)

    def qnode(device: Any) -> Any:
        def decorator(fn: Any) -> Any:
            def wrapper(*args: Any, **kwargs: Any) -> list[float]:
                calls.clear()
                fn()
                return list(probs)

            return wrapper

        return decorator

    qml.device = _Device
    qml.qnode = qnode
    qml.Hadamard = lambda wires: calls.append({"op": "Hadamard", "wires": wires})
    qml.PauliX = lambda wires: calls.append({"op": "PauliX", "wires": wires})
    qml.PauliY = lambda wires: calls.append({"op": "PauliY", "wires": wires})
    qml.PauliZ = lambda wires: calls.append({"op": "PauliZ", "wires": wires})
    qml.RX = lambda p, wires: calls.append({"op": "RX", "p": p, "wires": wires})
    qml.RY = lambda p, wires: calls.append({"op": "RY", "p": p, "wires": wires})
    qml.RZ = lambda p, wires: calls.append({"op": "RZ", "p": p, "wires": wires})
    qml.CNOT = lambda wires: calls.append({"op": "CNOT", "wires": wires})
    qml.CZ = lambda wires: calls.append({"op": "CZ", "wires": wires})
    qml.SWAP = lambda wires: calls.append({"op": "SWAP", "wires": wires})
    qml.CSWAP = lambda wires: calls.append({"op": "CSWAP", "wires": wires})
    qml.probs = lambda wires: list(probs)

    sys.modules["pennylane"] = qml
    return qml


def _pl_modules() -> list[str]:
    return [m for m in sys.modules if m == "pennylane" or m.startswith("pennylane.")]


# Every pennylane module present at import (collection) time; restored intact after each test.
_SAVED_PL = {m: sys.modules[m] for m in _pl_modules()}


class _Blocker:
    """Meta-path finder that makes `import pennylane` fail as if it were not installed."""

    def find_spec(self, name, path=None, target=None):
        if name == "pennylane":
            raise ModuleNotFoundError("No module named 'pennylane'", name="pennylane")
        return None


def _remove_fake_pennylane() -> None:
    # Behave exactly like an environment without PennyLane (same ModuleNotFoundError text),
    # even when it is installed here.
    for name in _pl_modules():
        sys.modules.pop(name, None)
    if _Blocker not in map(type, sys.meta_path):
        sys.meta_path.insert(0, _Blocker())


@pytest.fixture(autouse=True)
def _restore_pennylane():
    # Snapshot every pennylane module (not just the top level) so a library that was already
    # imported is restored intact, and fakes are never left behind.
    yield
    sys.meta_path[:] = [f for f in sys.meta_path if not isinstance(f, _Blocker)]
    for name in _pl_modules():
        sys.modules.pop(name, None)
    sys.modules.update(_SAVED_PL)


# ── Construction / availability ─────────────────────────────────────


class TestPennyLaneBackendConstruction:
    def test_default_config(self) -> None:
        b = PennyLaneBackend()
        assert b.name == "pennylane"
        assert b.backend_info.backend_type == QuantumBackendType.PENNYLANE
        assert b.backend_info.supports_simulation is True
        assert b.backend_info.supports_hardware is False

    def test_unavailable_when_missing(self) -> None:
        _remove_fake_pennylane()
        b = PennyLaneBackend(QuantumBackendConfig(num_qubits=3))
        assert b.is_available() is False
        assert b.import_error() is not None
        assert "No module named 'pennylane'" in b.import_error()

    def test_backend_info_reports_unavailable(self) -> None:
        _remove_fake_pennylane()
        b = PennyLaneBackend(QuantumBackendConfig(num_qubits=4))
        info = b.backend_info
        assert info.num_qubits == 4
        assert info.status.value == "unavailable"
        assert info.backend_type == QuantumBackendType.PENNYLANE


class TestPennyLaneBackendUnavailableExecution:
    def test_execute_circuit_raises(self) -> None:
        _remove_fake_pennylane()
        b = PennyLaneBackend()
        import asyncio

        with pytest.raises(BackendNotAvailableError):
            asyncio.run(
                b.execute_circuit(
                    {"num_qubits": 2, "gates": [], "measurements": [0, 1]}, shots=100
                )
            )

    def test_transpile_raises(self) -> None:
        _remove_fake_pennylane()
        b = PennyLaneBackend()
        with pytest.raises(BackendNotAvailableError):
            b.transpile({"num_qubits": 2, "gates": []})

    def test_health_reports_unavailable(self) -> None:
        _remove_fake_pennylane()
        b = PennyLaneBackend()
        h = b.health()
        assert h["status"] == "unavailable"
        assert h["backend"] == "pennylane"
        assert h["import_error"] is not None


# ── Manager registration ────────────────────────────────────────────

class TestBackendManagerPennyLane:
    def test_create_default_backend_pennylane(self) -> None:
        manager = BackendManager(
            QuantumBackendConfig(
                backend_type=QuantumBackendType.PENNYLANE, num_qubits=3
            )
        )
        backend = manager.create_default_backend()
        assert isinstance(backend, PennyLaneBackend)
        assert manager.backend_count == 1
        assert manager.active_backend is backend
        assert manager.list_backends() == ["pennylane"]


# ── Mocked execution path ───────────────────────────────────────────


class TestPennyLaneBackendMockedExecution:
    def setup_method(self) -> None:
        _remove_fake_pennylane()

    def teardown_method(self) -> None:
        _remove_fake_pennylane()

    def test_h_gate_produces_superposition_counts(self) -> None:
        _install_fake_pennylane([0.5, 0.5])
        b = PennyLaneBackend(QuantumBackendConfig(num_qubits=1, shots=1000, seed=1))
        assert b.is_available() is True
        import asyncio

        result = asyncio.run(
            b.execute_circuit(
                {
                    "num_qubits": 1,
                    "gates": [{"type": "h", "qubits": [0], "params": []}],
                    "measurements": [0],
                },
                shots=1000,
            )
        )
        assert result.backend == "pennylane"
        assert result.shots == 1000
        assert sum(result.counts.values()) == 1000
        assert set(result.counts) == {"0", "1"}
        # probs derived from counts should match the fake probs [0.5, 0.5]
        total = sum(result.counts.values())
        p0 = result.counts.get("0", 0) / total
        assert abs(p0 - 0.5) < 0.05

    def test_x_gate_flips_to_one(self) -> None:
        _install_fake_pennylane([0.0, 1.0])
        b = PennyLaneBackend(QuantumBackendConfig(num_qubits=1, shots=100, seed=2))
        import asyncio

        result = asyncio.run(
            b.execute_circuit(
                {
                    "num_qubits": 1,
                    "gates": [{"type": "x", "qubits": [0], "params": []}],
                    "measurements": [0],
                },
                shots=100,
            )
        )
        assert result.counts.get("1", 0) == 100

    def test_cx_gate_creates_bell_correlation(self) -> None:
        # Fake probs: only |00> and |11> have mass.
        _install_fake_pennylane([0.5, 0.0, 0.0, 0.5])
        b = PennyLaneBackend(QuantumBackendConfig(num_qubits=2, shots=200, seed=3))
        import asyncio

        result = asyncio.run(
            b.execute_circuit(
                {
                    "num_qubits": 2,
                    "gates": [
                        {"type": "h", "qubits": [0], "params": []},
                        {"type": "cx", "qubits": [0, 1], "params": []},
                    ],
                    "measurements": [0, 1],
                },
                shots=200,
            )
        )
        assert set(result.counts) <= {"00", "11"}
        assert sum(result.counts.values()) == 200

    def test_rejects_invalid_circuit(self) -> None:
        _install_fake_pennylane([1.0, 0.0])
        b = PennyLaneBackend(QuantumBackendConfig(num_qubits=1))
        import asyncio

        with pytest.raises(Exception):
            asyncio.run(
                b.execute_circuit(
                    {"num_qubits": 1, "gates": [{"type": "h", "qubits": [5], "params": []}]},
                    shots=10,
                )
            )
