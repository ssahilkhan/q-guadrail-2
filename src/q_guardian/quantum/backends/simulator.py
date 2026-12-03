"""Local statevector simulator backend (no external dependencies).

Supports noise models: depolarizing, bit-flip, phase-flip, amplitude damping.
"""
from __future__ import annotations

import math
import numbers
import time
from dataclasses import dataclass
from enum import StrEnum
from typing import Any

import numpy as np
import structlog

from q_guardian.quantum.backends.base import QuantumBackend
from q_guardian.quantum.config import QuantumBackendConfig
from q_guardian.quantum.data import BackendInfo, CircuitResult
from q_guardian.quantum.enums import BackendStatus, QuantumBackendType
from q_guardian.quantum.exceptions import InvalidCircuitError

logger = structlog.get_logger("quantum.local_simulator")


MAX_SIMULATOR_QUBITS = 24  # 2**24 complex128 amplitudes = 256 MiB
MAX_SIMULATOR_GATES = 100_000


class NoiseModel(StrEnum):
    """Supported noise models for noisy simulation."""
    NONE = "none"
    DEPOLARIZING = "depolarizing"
    BIT_FLIP = "bit_flip"
    PHASE_FLIP = "phase_flip"
    AMPLITUDE_DAMPING = "amplitude_damping"


@dataclass
class NoiseConfig:
    """Configuration for noise model."""
    model: NoiseModel = NoiseModel.NONE
    # Depolarizing: probability of depolarizing error per gate
    depolarizing_prob: float = 0.0
    # Bit-flip: probability of X error per qubit per gate
    bit_flip_prob: float = 0.0
    # Phase-flip: probability of Z error per qubit per gate
    phase_flip_prob: float = 0.0
    # Amplitude damping: probability of energy loss per qubit per gate
    amplitude_damping_prob: float = 0.0

    def __post_init__(self):
        if isinstance(self.model, str):
            self.model = NoiseModel(self.model)


# gate type -> (number of qubits, number of required parameters)
# arity -1 means "all qubits" (used by amplitude_init).
_GATES: dict[str, tuple[int, int]] = {
    **dict.fromkeys(("h", "x", "y", "z"), (1, 0)),
    **dict.fromkeys(("rx", "ry", "rz"), (1, 1)),
    **dict.fromkeys(("cx", "cz", "swap"), (2, 0)),
    "cswap": (3, 0),
    "amplitude_init": (-1, 0),  # validated specially: all qubits, 2^n params
}


def _is_int(value: Any) -> bool:
    return isinstance(value, numbers.Integral) and not isinstance(value, bool)


class _LocalCircuit:
    """Minimal internal circuit representation for the local simulator.

    Stores gates as a list of (gate_type, qubits, params) tuples
    and measurements as a list of qubit indices.
    """

    def __init__(self, num_qubits: int) -> None:
        self.num_qubits = num_qubits
        self.gates: list[tuple[str, list[int], list[float]]] = []
        self.measurements: list[int] = []
        self._depth = 0

    def add_gate(
        self, gate_type: str, qubits: list[int], params: list[float] | None = None
    ) -> None:
        self.gates.append((gate_type, qubits, params or []))
        self._depth += 1

    def add_measurement(self, qubits: list[int]) -> None:
        self.measurements.extend(qubits)

    @property
    def depth(self) -> int:
        return self._depth

    @property
    def gate_count(self) -> int:
        return len(self.gates)

    def add_gate(
        self, gate_type: str, qubits: list[int], params: list[float] | None = None
    ) -> None:
        self.gates.append((gate_type, qubits, params or []))
        self._depth += 1

    def add_measurement(self, qubits: list[int]) -> None:
        self.measurements.extend(qubits)

    @property
    def depth(self) -> int:
        return self._depth

    @property
    def gate_count(self) -> int:
        return len(self.gates)


class LocalSimulatorBackend(QuantumBackend):
    """Pure-Python statevector simulator backend.

    No external quantum SDK required. The statevector is computed exactly;
    measurement counts are random samples from it. Counts are reproducible only
    when ``seed`` is set (same circuit, shots, seed and numpy version).

    Supports: H, X, Y, Z, Rx, Ry, Rz, CX, CZ, SWAP, CSWAP. CZ takes an optional
    angle and then applies a controlled phase exp(i*angle) to |11>. Any other gate
    raises ``InvalidCircuitError``. Measurement lists are range-checked but not
    applied: every qubit is sampled.

    QV-5 Enhancement: Supports noise models (depolarizing, bit-flip, phase-flip,
    amplitude damping) applied after each gate for noisy simulation.
    """

    def __init__(
        self,
        num_qubits: int = 5,
        shots: int = 1024,
        seed: int | None = None,
        noise_config: NoiseConfig | None = None,
    ) -> None:
        self._num_qubits = num_qubits
        self._shots = shots
        self._seed = seed
        self._available = True
        self._execution_count = 0
        self._noise_config = noise_config or NoiseConfig()

    @property
    def max_circuit_qubits(self) -> int:
        return MAX_SIMULATOR_QUBITS

    @property
    def name(self) -> str:
        return "local-simulator"

    @property
    def noise_config(self) -> NoiseConfig:
        return self._noise_config

    def set_noise(self, noise_config: NoiseConfig) -> None:
        """Update the noise configuration."""
        self._noise_config = noise_config

    @property
    def backend_info(self) -> BackendInfo:
        return BackendInfo(
            name=self.name,
            backend_type=QuantumBackendType.LOCAL,
            status=BackendStatus.HEALTHY if self._available else BackendStatus.UNAVAILABLE,
            num_qubits=self._num_qubits,
            max_shots=65536,
            supports_simulation=True,
            supports_hardware=False,
            capabilities=["statevector", "measurements", "expectation_values"],
        )

    def is_available(self) -> bool:
        return self._available

    def set_availability(self, available: bool) -> None:
        """Set backend availability (for testing)."""
        self._available = available

    async def execute_circuit(
        self,
        circuit: Any,
        shots: int = 1024,
        **kwargs: Any,
    ) -> CircuitResult:
        start = time.monotonic()

        local_circuit = circuit if isinstance(circuit, _LocalCircuit) else self._from_dict(circuit)

        if isinstance(shots, bool) or not isinstance(shots, int) or shots < 1:
            # Shots above the limit are capped (and reported in result.shots); a non-positive
            # or non-integer count is a caller error, not something to simulate.
            msg = "shots must be a positive integer"
            raise InvalidCircuitError(msg)
        actual_shots = min(shots, 65536)
        counts = self._simulate(local_circuit, actual_shots)
        total = sum(counts.values())
        probabilities = {k: v / total for k, v in counts.items()} if total > 0 else {}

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
                "num_qubits": local_circuit.num_qubits,
                "circuit_depth": local_circuit.depth,
                "gate_count": local_circuit.gate_count,
                "seed": self._seed,
                "noise_model": self._noise_config.model.value,
            },
        )

    def transpile(self, circuit: Any, optimization_level: int = 1, **kwargs: Any) -> Any:
        return circuit

    def _simulate(self, circuit: _LocalCircuit, shots: int) -> dict[str, int]:
        self._validate(circuit)
        n = circuit.num_qubits
        state = np.zeros(2**n, dtype=complex)
        state[0] = 1.0

        for gate_type, qubits, params in circuit.gates:
            state = self._apply_gate(state, gate_type, qubits, params, n)

            # Apply noise after each gate if noise is configured
            if self._noise_config.model != NoiseModel.NONE:
                state = self._apply_noise(state, qubits)

        probs = np.abs(state) ** 2
        # ponytail: a fresh generator per call, so a seed replays the same noise for
        # every circuit (correlated across circuits). Spawn per-circuit streams if
        # experiments need independent noise that is still reproducible.
        counts_array = np.random.default_rng(self._seed).choice(2**n, size=shots, p=probs)
        counts: dict[str, int] = {}
        for idx in counts_array:
            key = format(int(idx), f"0{n}b")
            counts[key] = counts.get(key, 0) + 1
        return counts

    def _apply_noise(self, state: np.ndarray, qubits: list[int]) -> np.ndarray:
        """Apply configured noise model to the state after a gate."""
        nc = self._noise_config
        n = int(np.log2(state.shape[0]))

        if nc.model == NoiseModel.DEPOLARIZING and nc.depolarizing_prob > 0:
            state = self._apply_depolarizing_noise(state, nc.depolarizing_prob)
        elif nc.model == NoiseModel.BIT_FLIP and nc.bit_flip_prob > 0:
            state = self._apply_bit_flip_noise(state, nc.bit_flip_prob)
        elif nc.model == NoiseModel.PHASE_FLIP and nc.phase_flip_prob > 0:
            state = self._apply_phase_flip_noise(state, nc.phase_flip_prob)
        elif nc.model == NoiseModel.AMPLITUDE_DAMPING and nc.amplitude_damping_prob > 0:
            state = self._apply_amplitude_damping_noise(state, nc.amplitude_damping_prob)
        return state

    def _apply_depolarizing_noise(self, state: np.ndarray, prob: float) -> np.ndarray:
        """Apply depolarizing noise: with probability p, apply a random Pauli error (X, Y, or Z).
        This preserves the state vector norm.
        """
        if prob <= 0:
            return state
        n = int(np.log2(state.shape[0]))
        rng = np.random.default_rng()
        # For each qubit, with probability prob/3 apply X, Y, or Z
        for q in range(n):
            r = rng.random()
            if r < prob / 3:
                state = self._apply_single(state, self._pauli_x(), q, n)
            elif r < 2 * prob / 3:
                state = self._apply_single(state, self._pauli_y(), q, n)
            elif r < prob:
                state = self._apply_single(state, self._pauli_z(), q, n)
        # Renormalize to handle numerical precision
        norm = np.linalg.norm(state)
        if norm > 0:
            state /= norm
        return state

    def _apply_bit_flip_noise(self, state: np.ndarray, prob: float) -> np.ndarray:
        """Apply bit-flip (X) noise to each qubit independently with probability prob."""
        if prob <= 0:
            return state
        n = int(np.log2(state.shape[0]))
        rng = np.random.default_rng()
        # For each qubit, with probability prob, apply X
        flipped = rng.random(n) < prob
        out = state.copy()
        for q in np.where(flipped)[0]:
            out = self._apply_single(out, self._pauli_x(), q, n)
        # Renormalize
        norm = np.linalg.norm(out)
        if norm > 0:
            out /= norm
        return out

    def _apply_phase_flip_noise(self, state: np.ndarray, prob: float) -> np.ndarray:
        """Apply phase-flip (Z) noise to each qubit independently."""
        if prob <= 0:
            return state
        n = int(np.log2(state.shape[0]))
        rng = np.random.default_rng()
        flipped = rng.random(n) < prob
        if not np.any(flipped):
            return state
        out = state.copy()
        for q in np.where(flipped)[0]:
            out = self._apply_single(out, self._pauli_z(), q, n)
        # Renormalize
        norm = np.linalg.norm(out)
        if norm > 0:
            out /= norm
        return out

    def _apply_amplitude_damping_noise(self, state: np.ndarray, prob: float) -> np.ndarray:
        """Apply amplitude damping (energy loss) to each qubit."""
        if prob <= 0:
            return state
        n = int(np.log2(state.shape[0]))
        if prob <= 0:
            return state
        out = state.copy()
        for q in range(n):
            bit = n - 1 - q
            mask = 1 << (n - 1 - q)
            indices_1 = np.where((np.arange(state.shape[0]) & mask) != 0)[0]
            if len(indices_1) > 0:
                out[indices_1] *= np.sqrt(max(0.0, 1 - prob))
                # Renormalize
        norm = np.linalg.norm(out)
        if norm > 0:
            out /= norm
        return out

    def _apply_gate(
        self,
        state: np.ndarray,
        gate_type: str,
        qubits: list[int],
        params: list[float],
        num_qubits: int,
    ) -> np.ndarray:
        if gate_type == "h":
            return self._apply_single(state, self._hadamard(), qubits[0], num_qubits)
        elif gate_type == "x":
            return self._apply_single(state, self._pauli_x(), qubits[0], num_qubits)
        elif gate_type == "y":
            return self._apply_single(state, self._pauli_y(), qubits[0], num_qubits)
        elif gate_type == "z":
            return self._apply_single(state, self._pauli_z(), qubits[0], num_qubits)
        elif gate_type == "rx":
            return self._apply_single(state, self._rx(params[0]), qubits[0], num_qubits)
        elif gate_type == "ry":
            return self._apply_single(state, self._ry(params[0]), qubits[0], num_qubits)
        elif gate_type == "rz":
            return self._apply_single(state, self._rz(params[0]), qubits[0], num_qubits)
        elif gate_type == "cx":
            return self._apply_cx(state, qubits[0], qubits[1], num_qubits)
        elif gate_type == "cz":
            phase = params[0] if params else math.pi
            return self._apply_cz(state, qubits[0], qubits[1], num_qubits, phase)
        elif gate_type == "swap":
            return self._apply_swap(state, qubits[0], qubits[1], num_qubits)
        elif gate_type == "cswap":
            return self._apply_cswap(state, qubits[0], qubits[1], qubits[2], num_qubits)
        elif gate_type == "amplitude_init":
            return self._apply_amplitude_init(state, params, num_qubits)
        msg = f"Unsupported gate: {gate_type!r}"
        raise InvalidCircuitError(msg)

    @staticmethod
    def _hadamard() -> np.ndarray:
        return np.array([[1, 1], [1, -1]], dtype=complex) / math.sqrt(2)

    @staticmethod
    def _pauli_x() -> np.ndarray:
        return np.array([[0, 1], [1, 0]], dtype=complex)

    @staticmethod
    def _pauli_y() -> np.ndarray:
        return np.array([[0, -1j], [1j, 0]], dtype=complex)

    @staticmethod
    def _pauli_z() -> np.ndarray:
        return np.array([[1, 0], [0, -1]], dtype=complex)

    @staticmethod
    def _rx(theta: float) -> np.ndarray:
        c, s = math.cos(theta / 2), math.sin(theta / 2)
        return np.array([[c, -1j * s], [-1j * s, c]], dtype=complex)

    @staticmethod
    def _ry(theta: float) -> np.ndarray:
        c, s = math.cos(theta / 2), math.sin(theta / 2)
        return np.array([[c, -s], [s, c]], dtype=complex)

    @staticmethod
    def _rz(theta: float) -> np.ndarray:
        return np.array(
            [
                [complex(math.cos(theta / 2), -math.sin(theta / 2)), 0],
                [0, complex(math.cos(theta / 2), math.sin(theta / 2))],
            ],
            dtype=complex,
        )

    @staticmethod
    def _apply_single(
        state: np.ndarray, matrix: np.ndarray, qubit: int, num_qubits: int
    ) -> np.ndarray:
        # Qubit q corresponds to index bit (num_qubits-1-q). Reshape so that
        # bit is the middle axis: reshape(2^qubit, 2, 2^(num_qubits-1-qubit)).
        bit = num_qubits - 1 - qubit
        a = state.reshape(2**qubit, 2, 2**bit)
        s0 = a[:, 0, :]
        s1 = a[:, 1, :]
        out = np.empty_like(state)
        b = out.reshape(2**qubit, 2, 2**bit)
        b[:, 0, :] = matrix[0, 0] * s0 + matrix[0, 1] * s1
        b[:, 1, :] = matrix[1, 0] * s0 + matrix[1, 1] * s1
        return out

    @staticmethod
    def _apply_cx(state: np.ndarray, control: int, target: int, num_qubits: int) -> np.ndarray:
        c = num_qubits - 1 - control
        t = num_qubits - 1 - target
        idx = np.arange(state.shape[0])
        cbit = (idx >> c) & 1
        mapped = idx ^ (1 << t)
        return state[np.where(cbit == 1, mapped, idx)]

    @staticmethod
    def _apply_swap(state: np.ndarray, q0: int, q1: int, num_qubits: int) -> np.ndarray:
        b0 = num_qubits - 1 - q0
        b1 = num_qubits - 1 - q1
        idx = np.arange(state.shape[0])
        i0 = (idx >> b0) & 1
        i1 = (idx >> b1) & 1
        mapped = idx & ~(1 << b0) & ~(1 << b1)
        mapped |= i1 << b0
        mapped |= i0 << b1
        result: np.ndarray = state[mapped]
        return result

    @staticmethod
    def _apply_cswap(
        state: np.ndarray, control: int, q1: int, q2: int, num_qubits: int
    ) -> np.ndarray:
        cb = num_qubits - 1 - control
        b1 = num_qubits - 1 - q1
        b2 = num_qubits - 1 - q2
        idx = np.arange(state.shape[0])
        cbit = (idx >> cb) & 1
        i1 = (idx >> b1) & 1
        i2 = (idx >> b2) & 1
        mapped = idx & ~(1 << b1) & ~(1 << b2)
        mapped |= i2 << b1
        mapped |= i1 << b2
        return state[np.where(cbit == 1, mapped, idx)]

    @staticmethod
    def _apply_cz(
        state: np.ndarray, qubit1: int, qubit2: int, num_qubits: int, phase: float
    ) -> np.ndarray:
        out = state.copy()
        c = num_qubits - 1 - qubit1
        t = num_qubits - 1 - qubit2
        idx = np.arange(state.shape[0])
        mask = (((idx >> c) & 1) & ((idx >> t) & 1)).astype(bool)
        # The mask must be boolean: an integer array would index amplitudes 0 and 1.
        out[mask] *= complex(math.cos(phase), math.sin(phase))
        return out

    @staticmethod
    def _apply_amplitude_init(
        state: np.ndarray, params: list[float], num_qubits: int
    ) -> np.ndarray:
        """Replace the statevector with the given amplitudes.

        The amplitudes are expected to be real, finite, and unit norm
        (validated upstream). The qubit bit ordering follows the
        simulator convention: qubit q corresponds to bit (n-1-q).
        """
        amplitudes = np.array(params, dtype=complex)
        # Verify the amplitudes match the statevector size.
        if amplitudes.shape[0] != state.shape[0]:
            msg = (
                f"amplitude_init expects {state.shape[0]} amplitudes for "
                f"{num_qubits} qubits, got {amplitudes.shape[0]}"
            )
            raise InvalidCircuitError(msg)
        return amplitudes

    @staticmethod
    def _from_dict(data: Any) -> _LocalCircuit:
        """Convert a circuit dict. Checks shape only; :meth:`_validate` checks content."""
        if not isinstance(data, dict):
            msg = f"Unsupported circuit object: {type(data).__name__}"
            raise InvalidCircuitError(msg)
        if "num_qubits" not in data or not isinstance(data.get("gates"), list):
            msg = "Circuit dict needs 'num_qubits' and a 'gates' list"
            raise InvalidCircuitError(msg)
        c = _LocalCircuit(data["num_qubits"])
        for gate in data["gates"]:
            if not isinstance(gate, dict) or "type" not in gate or "qubits" not in gate:
                msg = "Each gate needs 'type' and 'qubits'"
                raise InvalidCircuitError(msg)
            c.add_gate(gate["type"], gate["qubits"], gate.get("params"))
        measurements = data.get("measurements", [])
        if not isinstance(measurements, list):
            msg = "'measurements' must be a list of qubit indices"
            raise InvalidCircuitError(msg)
        c.add_measurement(measurements)
        return c

    @staticmethod
    def _validate(circuit: _LocalCircuit) -> None:
        """Reject a circuit that cannot be simulated exactly as written."""
        n = circuit.num_qubits
        if not _is_int(n) or n < 1:
            msg = f"num_qubits must be a positive integer, got {n!r}"
            raise InvalidCircuitError(msg)
        # A statevector is 2**n complex numbers; refuse before allocating it.
        if n > MAX_SIMULATOR_QUBITS:
            msg = f"num_qubits {n} exceeds the simulator limit of {MAX_SIMULATOR_QUBITS}"
            raise InvalidCircuitError(msg)
        if len(circuit.gates) > MAX_SIMULATOR_GATES:
            msg = f"Circuit has {len(circuit.gates)} gates; the limit is {MAX_SIMULATOR_GATES}"
            raise InvalidCircuitError(msg)

        def in_range(qubit: Any) -> bool:
            return _is_int(qubit) and 0 <= qubit < n

        for gate_type, qubits, params in circuit.gates:
            if not isinstance(gate_type, str) or gate_type not in _GATES:
                msg = f"Unsupported gate: {gate_type!r}"
                raise InvalidCircuitError(msg)
            arity, num_params = _GATES[gate_type]

            if gate_type == "amplitude_init":
                # amplitude_init acts on all qubits and takes 2^n amplitudes.
                if not isinstance(qubits, (list, tuple)) or len(qubits) != n:
                    msg = (
                        f"Gate 'amplitude_init' needs all {n} qubits, got {qubits!r}"
                    )
                    raise InvalidCircuitError(msg)
                if sorted(qubits) != list(range(n)):
                    msg = f"Gate 'amplitude_init' qubits must be 0..{n-1}, got {qubits!r}"
                    raise InvalidCircuitError(msg)
                if not isinstance(params, (list, tuple)) or len(params) != (1 << n):
                    msg = (
                        f"Gate 'amplitude_init' needs {1 << n} amplitudes for "
                        f"{n} qubits, got {len(params) if isinstance(params, (list, tuple)) else type(params).__name__}"
                    )
                    raise InvalidCircuitError(msg)
                if not all(
                    isinstance(a, numbers.Real) and math.isfinite(a) for a in params
                ):
                    msg = f"Gate 'amplitude_init' needs {1 << n} finite numeric amplitude(s)"
                    raise InvalidCircuitError(msg)
                norm_sq = sum(float(a) ** 2 for a in params)
                if not math.isclose(norm_sq, 1.0, rel_tol=1e-9, abs_tol=1e-9):
                    msg = (
                        f"Gate 'amplitude_init' amplitudes must be unit norm, "
                        f"got norm^2={norm_sq}"
                    )
                    raise InvalidCircuitError(msg)
                continue

            if (
                not isinstance(qubits, (list, tuple))
                or len(qubits) != arity
                or not all(in_range(q) for q in qubits)
                or len(set(qubits)) != arity
            ):
                msg = f"Gate '{gate_type}' needs {arity} distinct qubits below {n}, got {qubits!r}"
                raise InvalidCircuitError(msg)
            if gate_type == "cz" and params:
                if not isinstance(params, (list, tuple)) or len(params) != 1:
                    msg = "Gate 'cz' takes at most one phase parameter"
                    raise InvalidCircuitError(msg)
                num_params = 1
            angles = params[:num_params] if isinstance(params, (list, tuple)) else []
            if len(angles) != num_params or not all(
                isinstance(a, numbers.Real) and math.isfinite(a) for a in angles
            ):
                msg = f"Gate '{gate_type}' needs {num_params} finite numeric parameter(s)"
                raise InvalidCircuitError(msg)

        if not all(in_range(q) for q in circuit.measurements):
            msg = f"Measurement indices must be qubits below {n}"
            raise InvalidCircuitError(msg)

    def create_circuit(self, num_qubits: int | None = None) -> _LocalCircuit:
        """Create an empty local circuit.

        Args:
            num_qubits: Number of qubits (defaults to backend num_qubits).

        Returns:
            A new _LocalCircuit instance.
        """
        return _LocalCircuit(num_qubits or self._num_qubits)

    def health(self) -> dict[str, Any]:
        base = super().health()
        base["noise_model"] = self._noise_config.model.value
        base["depolarizing_prob"] = self._noise_config.depolarizing_prob
        base["bit_flip_prob"] = self._noise_config.bit_flip_prob
        base["phase_flip_prob"] = self._noise_config.phase_flip_prob
        base["amplitude_damping_prob"] = self._noise_config.amplitude_damping_prob
        return base
