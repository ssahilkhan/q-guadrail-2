"""PennyLane backend implementation.

All PennyLane imports remain strictly inside this module.
No other package in the framework imports PennyLane directly.

When PennyLane is not installed the backend reports itself as
unavailable (``is_available() == False``) and any attempt to execute
or transpile raises ``BackendNotAvailableError``. Nothing is silently
substituted for another backend.
"""

from __future__ import annotations

import asyncio
import math
import time
from typing import Any

import numpy as np
import structlog

from q_guardian.quantum.backends.base import QuantumBackend
from q_guardian.quantum.config import QuantumBackendConfig
from q_guardian.quantum.data import BackendInfo, CircuitResult
from q_guardian.quantum.enums import BackendStatus, QuantumBackendType
from q_guardian.quantum.exceptions import (
    BackendNotAvailableError,
    CircuitExecutionError,
    InvalidCircuitError,
    TranspilationError,
)

logger = structlog.get_logger("quantum.pennylane_backend")

_MAX_SHOTS = 65536
# Hard resource limits, independent of configuration: a statevector holds 2**n complex numbers
# (n=24 is 256 MiB) and a worker thread cannot be cancelled once started.
_MAX_QUBITS = 24
_MAX_GATES = 10_000

# gate type -> (number of qubits, number of required parameters)
_GATES: dict[str, tuple[int, int]] = {
    **{g: (1, 0) for g in ("h", "x", "y", "z")},
    **{g: (1, 1) for g in ("rx", "ry", "rz")},
    **{g: (2, 0) for g in ("cx", "cz", "swap")},
    "cswap": (3, 0),
}


def _is_finite_number(value: Any) -> bool:
    """A real, finite number. Booleans, strings and values too large for a float are not."""
    if isinstance(value, bool) or not isinstance(value, (int, float, np.integer, np.floating)):
        return False
    try:
        return math.isfinite(float(value))
    except OverflowError:
        return False


def _is_int(value: Any) -> bool:
    return isinstance(value, (int, np.integer)) and not isinstance(value, bool)


class PennyLaneBackend(QuantumBackend):
    """PennyLane statevector backend.

    Executes circuits on PennyLane's ``default.qubit`` device. All
    PennyLane-specific code is isolated within this class.

    Integration point:
      BackendManager manages backend lifecycle.
      CircuitExecutor delegates execution to the active backend.
    """

    def __init__(self, config: QuantumBackendConfig | None = None) -> None:
        self._config = config or QuantumBackendConfig()
        self._device: Any = None
        self._available = False
        self._import_error: str | None = None
        self._execution_count = 0
        self._try_init()

    # ── Initialization ──────────────────────────────────────────────

    def _try_init(self) -> None:
        try:
            import pennylane as qml  # type: ignore[import-not-found]

            self._device = qml.device(
                "default.qubit",
                wires=self._config.num_qubits,
                seed=self._config.seed,
            )
            self._available = True
            logger.info("pennylane_initialized")
        except ImportError as exc:
            self._import_error = str(exc)
            logger.warning("pennylane_not_available")
        except Exception as exc:
            self._import_error = str(exc)
            logger.error("pennylane_init_error", error_type=type(exc).__name__)

    # ── Backend interface ───────────────────────────────────────────

    @property
    def max_circuit_qubits(self) -> int:
        return _MAX_QUBITS

    @property
    def name(self) -> str:
        return "pennylane"

    @property
    def backend_info(self) -> BackendInfo:
        return BackendInfo(
            name=self.name,
            backend_type=QuantumBackendType.PENNYLANE,
            status=BackendStatus.HEALTHY if self._available else BackendStatus.UNAVAILABLE,
            num_qubits=self._config.num_qubits,
            max_shots=_MAX_SHOTS,
            supports_simulation=True,
            supports_hardware=False,
            capabilities=["statevector", "measurements", "expectation_values"],
        )

    def is_available(self) -> bool:
        return self._available

    def import_error(self) -> str | None:
        """Return the import error message, or None when PennyLane is installed."""
        return self._import_error

    async def execute_circuit(
        self,
        circuit: Any,
        shots: int = 1024,
        **kwargs: Any,
    ) -> CircuitResult:
        if not self._available:
            msg = (
                "PennyLane backend is not available"
                + (f" ({self._import_error})" if self._import_error else "")
            )
            raise BackendNotAvailableError(msg)

        import pennylane as qml  # type: ignore[import-not-found]

        # Validation errors are the caller's fault: raised as InvalidCircuitError, never wrapped.
        local_circuit = self._from_dict(circuit)
        n = local_circuit["num_qubits"]
        if not _is_int(shots) or not 1 <= shots <= _MAX_SHOTS:
            msg = f"shots must be an integer between 1 and {_MAX_SHOTS}"
            raise InvalidCircuitError(msg)
        if n > self._config.num_qubits:
            msg = f"Circuit needs {n} qubits; backend is configured for {self._config.num_qubits}"
            raise InvalidCircuitError(msg)

        start = time.monotonic()

        def _simulate() -> np.ndarray:
            device = qml.device("default.qubit", wires=n, seed=self._config.seed)

            @qml.qnode(device)
            def _circuit() -> Any:
                for gate in local_circuit.get("gates", []):
                    self._apply_gate(qml, gate)
                return qml.probs(wires=list(range(n)))

            return np.array(_circuit(), dtype=np.float64)

        try:
            # Off the event loop so the executor's timeout can actually fire.
            probs = await asyncio.to_thread(_simulate)

            actual_shots = shots
            counts = self._sample_counts(probs, actual_shots, self._config.seed)
            total = sum(counts.values())
            probabilities = (
                {k: v / total for k, v in counts.items()} if total > 0 else {}
            )

            elapsed_ms = (time.monotonic() - start) * 1000
            self._execution_count += 1

            return CircuitResult(
                counts=counts,
                probabilities=probabilities,
                backend=self.name,
                **self.provenance(),
                shots=actual_shots,
                execution_time_ms=round(elapsed_ms, 3),
                metadata={
                    "num_qubits": n,
                    "gate_count": len(local_circuit.get("gates", [])),
                    "seed": self._config.seed,
                },
            )
        except (BackendNotAvailableError, InvalidCircuitError):
            raise
        except Exception as e:
            elapsed_ms = (time.monotonic() - start) * 1000
            msg = f"Circuit execution failed: {e}"
            logger.error("circuit_execution_error", error=str(e), execution_time_ms=elapsed_ms)
            raise CircuitExecutionError(msg) from e

    def transpile(self, circuit: Any, optimization_level: int = 1, **kwargs: Any) -> Any:
        if not self._available:
            msg = (
                "PennyLane backend is not available"
                + (f" ({self._import_error})" if self._import_error else "")
            )
            raise BackendNotAvailableError(msg)
        # PennyLane circuits are executed directly; no transpilation step
        # is required. Return the circuit unchanged.
        return circuit

    def health(self) -> dict[str, Any]:
        base = super().health()
        base["execution_count"] = self._execution_count
        base["import_error"] = self._import_error
        return base

    # ── Circuit helpers ─────────────────────────────────────────────

    @staticmethod
    def _validate_dict(circuit: dict[str, Any]) -> None:
        if not isinstance(circuit, dict):
            msg = f"Unsupported circuit object: {type(circuit).__name__}"
            raise InvalidCircuitError(msg)
        if "num_qubits" not in circuit or not isinstance(circuit.get("gates"), list):
            msg = "Circuit dict needs 'num_qubits' and a 'gates' list"
            raise InvalidCircuitError(msg)
        n = circuit["num_qubits"]
        if not _is_int(n) or n < 1:
            msg = f"num_qubits must be a positive integer, got {n!r}"
            raise InvalidCircuitError(msg)
        if n > _MAX_QUBITS:
            msg = f"num_qubits {n} exceeds the hard limit of {_MAX_QUBITS}"
            raise InvalidCircuitError(msg)
        if len(circuit["gates"]) > _MAX_GATES:
            msg = f"Circuit has {len(circuit['gates'])} gates; the limit is {_MAX_GATES}"
            raise InvalidCircuitError(msg)

        def in_range(qubit: Any) -> bool:
            return _is_int(qubit) and 0 <= qubit < n

        for gate in circuit["gates"]:
            if not isinstance(gate, dict) or "type" not in gate or "qubits" not in gate:
                msg = "Each gate needs 'type' and 'qubits'"
                raise InvalidCircuitError(msg)
            gate_type = gate["type"]
            qubits = gate["qubits"]
            params = gate.get("params", [])
            if not isinstance(gate_type, str) or gate_type not in _GATES:
                msg = f"Unsupported gate: {gate_type!r}"
                raise InvalidCircuitError(msg)
            arity, num_params = _GATES[gate_type]
            if (
                not isinstance(qubits, (list, tuple))
                or len(qubits) != arity
                or not all(in_range(q) for q in qubits)
                or len(set(qubits)) != arity
            ):
                msg = (
                    f"Gate '{gate_type}' needs {arity} distinct qubits below {n}, "
                    f"got {qubits!r}"
                )
                raise InvalidCircuitError(msg)
            if gate_type == "cz" and params:
                if not isinstance(params, (list, tuple)) or len(params) != 1:
                    msg = "Gate 'cz' takes at most one phase parameter"
                    raise InvalidCircuitError(msg)
            angles = params[:num_params] if isinstance(params, (list, tuple)) else []
            if len(angles) != num_params or not all(_is_finite_number(a) for a in angles):
                msg = f"Gate '{gate_type}' needs {num_params} finite numeric parameter(s)"
                raise InvalidCircuitError(msg)

        measurements = circuit.get("measurements", [])
        if not isinstance(measurements, list):
            msg = "'measurements' must be a list of qubit indices"
            raise InvalidCircuitError(msg)
        if not all(in_range(q) for q in measurements):
            msg = f"Measurement indices must be qubits below {n}"
            raise InvalidCircuitError(msg)

    @staticmethod
    def _from_dict(circuit: Any) -> dict[str, Any]:
        if not isinstance(circuit, dict):
            msg = f"Unsupported circuit object: {type(circuit).__name__}"
            raise InvalidCircuitError(msg)
        PennyLaneBackend._validate_dict(circuit)
        return circuit

    @staticmethod
    def _apply_gate(qml: Any, gate: dict[str, Any]) -> None:
        gate_type = gate["type"]
        qubits = gate["qubits"]
        params = gate.get("params", [])

        if gate_type == "h":
            qml.Hadamard(wires=qubits[0])
        elif gate_type == "x":
            qml.PauliX(wires=qubits[0])
        elif gate_type == "y":
            qml.PauliY(wires=qubits[0])
        elif gate_type == "z":
            qml.PauliZ(wires=qubits[0])
        elif gate_type == "rx":
            qml.RX(params[0], wires=qubits[0])
        elif gate_type == "ry":
            qml.RY(params[0], wires=qubits[0])
        elif gate_type == "rz":
            qml.RZ(params[0], wires=qubits[0])
        elif gate_type == "cx":
            qml.CNOT(wires=[qubits[0], qubits[1]])
        elif gate_type == "cz":
            qml.CZ(wires=[qubits[0], qubits[1]])
        elif gate_type == "swap":
            qml.SWAP(wires=[qubits[0], qubits[1]])
        elif gate_type == "cswap":
            qml.CSWAP(wires=[qubits[0], qubits[1], qubits[2]])
        else:  # pragma: no cover - validated upstream
            msg = f"Unsupported gate: {gate_type!r}"
            raise InvalidCircuitError(msg)

    @staticmethod
    def _sample_counts(probs: np.ndarray, shots: int, seed: int | None = None) -> dict[str, int]:
        n = int(math.log2(probs.shape[0]))
        probs = np.clip(probs, 0.0, None)
        probs = probs / probs.sum()  # guard float drift so rng.choice accepts it
        rng = np.random.default_rng(seed)
        indices = rng.choice(probs.shape[0], size=shots, p=probs)
        counts: dict[str, int] = {}
        for idx in indices:
            key = format(int(idx), f"0{n}b")
            counts[key] = counts.get(key, 0) + 1
        return counts

    def create_circuit(self, num_qubits: int | None = None) -> dict[str, Any]:
        """Create an empty PennyLane-compatible circuit dict."""
        return {
            "num_qubits": num_qubits or self._config.num_qubits,
            "gates": [],
            "measurements": [],
        }
