"""Qiskit backend implementation.

All Qiskit imports remain strictly inside this module.
No other package in the framework imports Qiskit directly.
"""

from __future__ import annotations

import asyncio
import math
import numbers
import time
from typing import TYPE_CHECKING, Any

import structlog

from q_guardian.quantum.backends.base import QuantumBackend
from q_guardian.quantum.config import QuantumBackendConfig
from q_guardian.quantum.data import BackendInfo, CircuitResult
from q_guardian.quantum.enums import BackendStatus, JobStatus, QuantumBackendType
from q_guardian.quantum.exceptions import (
    BackendNotAvailableError,
    CircuitExecutionError,
    InvalidCircuitError,
    TranspilationError,
)
from q_guardian.utils.uuid_utils import generate_uuid

if TYPE_CHECKING:
    from q_guardian.secret_management.manager import SecretManager

logger = structlog.get_logger("quantum.qiskit_backend")

# Resource limits checked before any Qiskit work, as the local and PennyLane simulators do
# (Phase 7: the Aer path had none, and the Runtime path did not bound circuit size). The Aer
# qubit cap matches the local statevector limit (2**24 amplitudes, 256 MiB).
_MAX_SHOTS = 65536
_MAX_AER_QUBITS = 24
_MAX_GATES = 100_000


def _check_circuit_limits(
    circuit: Any, shots: Any, *, max_shots: int, max_qubits: int, max_gates: int
) -> None:
    """Refuse a circuit (or batch of circuits) or shot count outside the resource limits."""
    if isinstance(shots, bool) or not isinstance(shots, int) or not 1 <= shots <= max_shots:
        msg = f"shots must be an integer between 1 and {max_shots}"
        raise InvalidCircuitError(msg)
    for item in circuit if isinstance(circuit, (list, tuple)) else [circuit]:
        _check_one_circuit(item, max_qubits=max_qubits, max_gates=max_gates)


def _check_one_circuit(circuit: Any, *, max_qubits: int, max_gates: int) -> None:
    if isinstance(circuit, dict):  # framework circuit dict: bound it before it is converted
        width = circuit.get("num_qubits")
        gate_list = circuit.get("gates")
        gates = len(gate_list) if isinstance(gate_list, list) else 0
        if isinstance(width, bool) or not isinstance(width, int) or width < 1:
            msg = "circuit must declare a positive integer num_qubits"
            raise InvalidCircuitError(msg)
        if max_qubits and width > max_qubits:
            msg = f"circuit needs {width} qubits; the limit is {max_qubits}"
            raise InvalidCircuitError(msg)
        if gates > max_gates:
            msg = f"circuit has {gates} gates; the limit is {max_gates}"
            raise InvalidCircuitError(msg)
        return
    width = getattr(circuit, "num_qubits", None)
    if not isinstance(width, int) or width < 1:
        msg = "circuit must declare a positive integer num_qubits"
        raise InvalidCircuitError(msg)
    if max_qubits and width > max_qubits:
        msg = f"circuit needs {width} qubits; the limit is {max_qubits}"
        raise InvalidCircuitError(msg)
    size = getattr(circuit, "size", None)
    gates = size() if callable(size) else len(getattr(circuit, "data", ()) or ())
    if gates > max_gates:
        msg = f"circuit has {gates} gates; the limit is {max_gates}"
        raise InvalidCircuitError(msg)


# Q-Guardian circuit-dictionary gate schema. Arity is the number of qubits;
# num_params is the exact number of parameters, except for ``cz`` which accepts
# either none (standard CZ) or one phase angle (controlled phase).
_GATE_SPECS: dict[str, tuple[int, int]] = {
    "h": (1, 0),
    "x": (1, 0),
    "y": (1, 0),
    "z": (1, 0),
    "rx": (1, 1),
    "ry": (1, 1),
    "rz": (1, 1),
    "cx": (2, 0),
    "cz": (2, 0),
    "swap": (2, 0),
    "cswap": (3, 0),
}


def _is_int(value: Any) -> bool:
    return isinstance(value, numbers.Integral) and not isinstance(value, bool)


def _is_finite_number(value: Any) -> bool:
    return (
        isinstance(value, numbers.Real)
        and not isinstance(value, bool)
        and math.isfinite(float(value))
    )


def _dict_to_quantum_circuit(circuit: dict[str, Any]) -> Any:
    """Convert a Q-Guardian circuit dictionary into a Qiskit ``QuantumCircuit``.

    The dictionary schema is::

        {
            "num_qubits": int,
            "gates": [
                {"type": str, "qubits": list[int], "params": list[float]?},
                ...
            ],
            "measurements": list[int],
        }

    Gate order, qubit indices, parameters, and measurement order are preserved.
    Malformed or unsupported instructions raise ``InvalidCircuitError`` before
    any Qiskit circuit is executed.
    """
    if not isinstance(circuit, dict):
        return circuit

    from qiskit import QuantumCircuit
    from qiskit.circuit.library import CPhaseGate

    if "num_qubits" not in circuit or not isinstance(circuit.get("gates"), list):
        msg = "Circuit dict needs 'num_qubits' and a 'gates' list"
        raise InvalidCircuitError(msg)

    n = circuit["num_qubits"]
    if not _is_int(n) or n < 1:
        msg = f"num_qubits must be a positive integer, got {n!r}"
        raise InvalidCircuitError(msg)

    measurements = circuit.get("measurements", [])
    if not isinstance(measurements, list):
        msg = "'measurements' must be a list of qubit indices"
        raise InvalidCircuitError(msg)

    def in_range(qubit: Any) -> bool:
        return _is_int(qubit) and 0 <= qubit < n

    if not all(in_range(q) for q in measurements):
        msg = f"Measurement indices must be qubits below {n}"
        raise InvalidCircuitError(msg)

    normalized: list[tuple[str, list[int], list[float]]] = []
    for gate in circuit["gates"]:
        if not isinstance(gate, dict) or "type" not in gate or "qubits" not in gate:
            msg = "Each gate needs 'type' and 'qubits'"
            raise InvalidCircuitError(msg)

        gate_type = gate["type"]
        qubits = gate["qubits"]
        params = gate.get("params", [])

        if gate_type == "amplitude_init":
            if (
                not isinstance(qubits, (list, tuple))
                or len(qubits) != n
                or list(qubits) != list(range(n))
            ):
                msg = f"Gate 'amplitude_init' needs qubits 0..{n - 1} in order, got {qubits!r}"
                raise InvalidCircuitError(msg)
            if not isinstance(params, (list, tuple)) or len(params) != (1 << n):
                msg = (
                    f"Gate 'amplitude_init' needs {1 << n} amplitudes for "
                    f"{n} qubits, got {params!r}"
                )
                raise InvalidCircuitError(msg)
            if not all(_is_finite_number(a) for a in params):
                msg = f"Gate 'amplitude_init' needs {1 << n} finite numeric amplitude(s)"
                raise InvalidCircuitError(msg)
            norm_sq = sum(float(a) ** 2 for a in params)
            if not math.isclose(norm_sq, 1.0, rel_tol=1e-9, abs_tol=1e-9):
                msg = f"Gate 'amplitude_init' amplitudes must be unit norm, got norm^2={norm_sq}"
                raise InvalidCircuitError(msg)
            normalized.append((gate_type, [int(q) for q in qubits], [float(a) for a in params]))
            continue

        if not isinstance(gate_type, str) or gate_type not in _GATE_SPECS:
            msg = f"Unsupported gate: {gate_type!r}"
            raise InvalidCircuitError(msg)

        arity, num_params = _GATE_SPECS[gate_type]
        if (
            not isinstance(qubits, (list, tuple))
            or len(qubits) != arity
            or not all(in_range(q) for q in qubits)
            or len(set(qubits)) != arity
        ):
            msg = f"Gate '{gate_type}' needs {arity} distinct qubits below {n}, got {qubits!r}"
            raise InvalidCircuitError(msg)

        if params is None:
            params = []
        if not isinstance(params, (list, tuple)):
            msg = f"Gate '{gate_type}' parameters must be a list, got {type(params).__name__}"
            raise InvalidCircuitError(msg)

        if gate_type == "cz":
            if len(params) not in (0, 1):
                msg = "Gate 'cz' takes no parameters or one phase parameter"
                raise InvalidCircuitError(msg)
            if params and not _is_finite_number(params[0]):
                msg = "Gate 'cz' needs one finite numeric phase parameter"
                raise InvalidCircuitError(msg)
            normalized.append((gate_type, [int(q) for q in qubits], [float(a) for a in params]))
            continue

        if len(params) != num_params or not all(_is_finite_number(a) for a in params):
            msg = f"Gate '{gate_type}' needs {num_params} finite numeric parameter(s)"
            raise InvalidCircuitError(msg)
        normalized.append((gate_type, [int(q) for q in qubits], [float(a) for a in params]))

    qc = QuantumCircuit(n, len(measurements))

    for gate_type, qubits, params in normalized:
        if gate_type == "h":
            qc.h(qubits[0])
        elif gate_type == "x":
            qc.x(qubits[0])
        elif gate_type == "y":
            qc.y(qubits[0])
        elif gate_type == "z":
            qc.z(qubits[0])
        elif gate_type == "rx":
            qc.rx(params[0], qubits[0])
        elif gate_type == "ry":
            qc.ry(params[0], qubits[0])
        elif gate_type == "rz":
            qc.rz(params[0], qubits[0])
        elif gate_type == "cx":
            qc.cx(qubits[0], qubits[1])
        elif gate_type == "cz":
            if params:
                qc.append(CPhaseGate(params[0]), qubits)
            else:
                qc.cz(qubits[0], qubits[1])
        elif gate_type == "swap":
            qc.swap(qubits[0], qubits[1])
        elif gate_type == "cswap":
            qc.cswap(qubits[0], qubits[1], qubits[2])
        elif gate_type == "amplitude_init":
            # Validation above already checked length, finiteness, and unit norm.
            qc.initialize(params, qubits, normalize=False)
        else:  # pragma: no cover - normalized above
            msg = f"Unsupported gate: {gate_type!r}"
            raise InvalidCircuitError(msg)

    # Qiskit's count key is c[n-1]...c[0]. Reverse the classical-bit assignment
    # so the key order matches the measurement list (qubit 0 leftmost), which is
    # also the local simulator's bit order.
    for clbit_index, qubit in enumerate(measurements):
        qc.measure(qubit, len(measurements) - 1 - clbit_index)

    return qc


class QiskitAerBackend(QuantumBackend):
    """Qiskit Aer simulator backend.

    Provides execution via Qiskit's Aer statevector and qasm simulators.
    All Qiskit-specific code is isolated within this class.
    """

    def __init__(self, config: QuantumBackendConfig | None = None) -> None:
        self._config = config or QuantumBackendConfig()
        self._provider: Any = None
        self._backend: Any = None
        self._available = False
        self._execution_count = 0

        self._try_init()

    def _try_init(self) -> None:
        try:
            from qiskit_aer import AerSimulator

            self._backend = AerSimulator()
            self._available = True
            logger.info("qiskit_aer_initialized")
        except ImportError:
            logger.warning("qiskit_aer_not_available")
        except Exception as e:
            logger.error("qiskit_aer_init_error", error_type=type(e).__name__)

    @property
    def name(self) -> str:
        return "qiskit-aer"

    @property
    def backend_info(self) -> BackendInfo:
        num_qubits = 0
        if self._backend is not None and hasattr(self._backend, "num_qubits"):
            num_qubits = self._backend.num_qubits or 0

        return BackendInfo(
            name=self.name,
            backend_type=QuantumBackendType.QISKIT_AER,
            status=BackendStatus.HEALTHY if self._available else BackendStatus.UNAVAILABLE,
            num_qubits=num_qubits or self._config.num_qubits,
            max_shots=_MAX_SHOTS,
            supports_simulation=True,
            supports_hardware=False,
            capabilities=["statevector", "density_matrix", "matrix_product_state"],
        )

    def is_available(self) -> bool:
        return self._available

    def _runs_natively(self, qiskit_circuit: Any) -> bool:
        """True when every operation is one the Aer simulator executes without transpiling."""
        try:
            native = set(self._backend.configuration().basis_gates) | {"measure", "barrier"}
            return all(inst.operation.name in native for inst in qiskit_circuit.data)
        except Exception:  # any doubt means "transpile as before"
            return False

    async def execute_circuit(
        self,
        circuit: Any,
        shots: int = 1024,
        **kwargs: Any,
    ) -> CircuitResult:
        if not self._available:
            msg = "Qiskit Aer backend is not available"
            raise BackendNotAvailableError(msg)
        backend_qubits = getattr(self._backend, "num_qubits", None)
        _check_circuit_limits(
            circuit,
            shots,
            max_shots=_MAX_SHOTS,
            max_qubits=min(_MAX_AER_QUBITS, backend_qubits or _MAX_AER_QUBITS),
            max_gates=_MAX_GATES,
        )

        start = time.monotonic()

        try:
            from qiskit import transpile as qiskit_transpile

            qiskit_circuit = _dict_to_quantum_circuit(circuit)
            if isinstance(circuit, dict) and qiskit_circuit.num_clbits == 0:
                msg = "Circuit dict has no measurements; Aer execution requires at least one"
                raise InvalidCircuitError(msg)

            # Transpiling dominated the cost of a SWAP-test kernel call (about 140 ms against
            # about 12 ms to simulate). A circuit made only of gates Aer runs natively gains
            # nothing from it, so it is submitted as is; anything else is still transpiled.
            if self._runs_natively(qiskit_circuit):
                transpiled = qiskit_circuit
            else:
                transpiled = qiskit_transpile(
                    qiskit_circuit,
                    self._backend,
                    optimization_level=self._config.optimization_level,
                )
            run_options: dict[str, Any] = {"shots": shots}
            if self._config.seed is not None:
                run_options["seed_simulator"] = self._config.seed
            job = self._backend.run(transpiled, **run_options)
            result = await asyncio.to_thread(job.result)  # F7: never block the event loop
            counts = result.get_counts(transpiled)

            elapsed_ms = (time.monotonic() - start) * 1000
            self._execution_count += 1

            total = sum(counts.values()) if counts else 0
            probabilities = {k: v / total for k, v in counts.items()} if total > 0 else {}

            return CircuitResult(
                counts=counts or {},
                probabilities=probabilities,
                backend=self.name,
                **self.provenance(),
                shots=shots,
                execution_time_ms=round(elapsed_ms, 3),
                raw_result=result,
                metadata={"job_id": getattr(job, "job_id", lambda: "unknown")()},
            )
        except InvalidCircuitError:
            raise
        except Exception as e:
            elapsed_ms = (time.monotonic() - start) * 1000
            msg = f"Circuit execution failed: {type(e).__name__}"
            logger.error(
                "circuit_execution_error",
                error_type=type(e).__name__,
                execution_time_ms=elapsed_ms,
            )
            raise CircuitExecutionError(msg) from None

    def transpile(self, circuit: Any, optimization_level: int = 1, **kwargs: Any) -> Any:
        if not self._available:
            msg = "Qiskit Aer backend is not available"
            raise BackendNotAvailableError(msg)

        try:
            from qiskit import transpile as qiskit_transpile

            return qiskit_transpile(
                _dict_to_quantum_circuit(circuit),
                self._backend,
                optimization_level=optimization_level,
            )
        except InvalidCircuitError:
            raise
        except Exception as e:
            logger.error("circuit_transpile_error", error_type=type(e).__name__)
            msg = f"Transpilation failed: {type(e).__name__}"
            raise TranspilationError(msg) from None

    def health(self) -> dict[str, Any]:
        base = super().health()
        base["execution_count"] = self._execution_count
        return base


class QiskitRuntimeBackend(QuantumBackend):
    """Qiskit Runtime / IBM Quantum backend.

    Connects to IBM Quantum services for real hardware execution.
    Requires valid IBM Quantum credentials.
    """

    def __init__(
        self,
        config: QuantumBackendConfig | None = None,
        secrets: SecretManager | None = None,
        token: str | None = None,
    ) -> None:
        self._config = config or QuantumBackendConfig()
        self._secrets = secrets
        self._token = token  # explicit argument only; never read from provider_options (F3)
        self._provider: Any = None
        # ``_backend`` is the resolved device; ``_backends`` the discovered list.
        # Both are kept in sync so the single-backend interface and discovery
        # coexist without a second architecture.
        self._backend: Any = None
        self._backends: list[Any] = []
        self._selected_backend: Any = None
        self._available = False
        self._execution_count = 0
        # job_id -> (provider job, transpiled circuit, shots). ponytail: unbounded in-memory store.
        self._store: dict[str, tuple[Any, Any, int]] = {}
        self.poll_interval_s = 0.5
        # True once a token arrives explicitly (arg or SecretManager). Ambient
        # saved accounts must not be promoted to a selected hardware backend.
        self._explicit_credentials = False

        self._try_init()

    def _try_init(self) -> None:
        try:
            from qiskit_ibm_runtime import QiskitRuntimeService

            kwargs: dict[str, Any] = {}
            token_provided = False

            if self._token:
                kwargs["token"] = self._token
                token_provided = True
            elif self._secrets is not None:
                # F3: the token only ever comes from SecretManager (grant
                # quantum.runtime). A missing secret must leave the backend
                # unavailable; it must not build a credential-less provider.
                secret = self._secrets.get(
                    "IBM_QUANTUM_TOKEN", consumer="quantum.runtime"
                )
                kwargs["token"] = secret.value.get_secret_value()
                token_provided = True

            instance = self._config.provider_options.get("instance")
            if instance:
                kwargs["instance"] = instance

            self._explicit_credentials = token_provided
            self._provider = QiskitRuntimeService(**kwargs)
            self._discover_backends()

            is_available = getattr(self._provider, "is_available", None)
            if callable(is_available):
                self._available = bool(is_available())
            else:
                # Simple providers expose no health probe; a resolved device is
                # the best available signal.
                self._available = self._backend is not None

            active = self._active_backend
            logger.info(
                "qiskit_runtime_initialized",
                backend=getattr(active, "name", "unknown") if active is not None else "unknown",
                backends_discovered=len(self._backends),
                token_provided=token_provided,
            )
        except ImportError:
            logger.warning("qiskit_ibm_runtime_not_available")
        except Exception as e:
            # Type only: provider errors and tracebacks can echo the token.
            logger.error("qiskit_runtime_init_error", error_type=type(e).__name__)

    def _discover_backends(self) -> None:
        """Populate the discovered hardware list and pick a default backend.

        Providers that expose ``backends()`` are filtered to operational,
        non-simulator QPUs. A simpler provider (or a test double) that only
        exposes ``backend(name)`` falls back to the configured backend name.
        """
        try:
            if not self._provider:
                return

            listed = getattr(self._provider, "backends", None)
            if callable(listed):
                if not self._explicit_credentials:
                    # A provider with multi-backend listing that was built from
                    # an ambient saved account (no token arg / SecretManager
                    # entry): do not implicitly adopt hardware.
                    logger.info("ibm_quantum_discovery_skipped_no_explicit_credentials")
                    return
                discovered = []
                for backend in listed():
                    status = backend.status()
                    is_simulator = backend.configuration().simulator
                    # ``BackendStatus`` on current IBM Runtime exposes
                    # ``status_msg`` (no ``status``); guard for both.
                    status_msg = str(getattr(status, "status_msg", "") or "").lower()
                    if (
                        status.operational
                        and not status_msg.startswith("pending")
                        and is_simulator is False
                    ):
                        discovered.append(backend)
                discovered.sort(key=lambda b: b.status().pending_jobs or 999)
                self._backends = discovered
                self._selected_backend = discovered[0] if discovered else None
                self._backend = self._selected_backend
                if discovered:
                    logger.info(
                        "ibm_quantum_backends_discovered",
                        count=len(discovered),
                        default_backend=getattr(self._selected_backend, "name", "unknown"),
                    )
                else:
                    logger.warning("ibm_quantum_no_operational_backends")
                return

            getter = getattr(self._provider, "backend", None)
            if callable(getter):
                backend_name = self._config.provider_options.get("backend", "ibm_brisbane")
                self._backend = getter(backend_name)
                self._selected_backend = self._backend
                self._backends = [self._backend]
                return

            logger.warning("ibm_quantum_no_operational_backends")
        except Exception as e:
            logger.error("ibm_quantum_backend_discovery_error", error_type=type(e).__name__)
            self._backends = []
            self._selected_backend = None
            self._backend = None

    @property
    def name(self) -> str:
        return "qiskit-runtime"

    @property
    def _active_backend(self) -> Any:
        """The selected device, falling back to the single configured backend."""
        return self._selected_backend if self._selected_backend is not None else self._backend

    @property
    def backend_info(self) -> BackendInfo:
        active = self._active_backend
        num_qubits = 0
        if active is not None:
            width = getattr(active, "num_qubits", None)
            if isinstance(width, int):
                num_qubits = width
            else:
                configuration = getattr(active, "configuration", None)
                if callable(configuration):
                    try:
                        num_qubits = int(getattr(configuration(), "n_qubits", 0) or 0)
                    except Exception:
                        num_qubits = 0

        capabilities = getattr(active, "capabilities", None) if active is not None else None
        if not isinstance(capabilities, list):
            capabilities = ["dynamic_circuits", "error_mitigation", "runtime_jobs"]

        return BackendInfo(
            name=self.name,
            backend_type=QuantumBackendType.QISKIT_RUNTIME,
            status=BackendStatus.HEALTHY if self._available else BackendStatus.UNAVAILABLE,
            num_qubits=num_qubits,
            max_shots=40000,
            supports_simulation=False,
            supports_hardware=self._available and active is not None,
            capabilities=capabilities,
        )

    def is_available(self) -> bool:
        return self._available

    def provenance(self) -> dict[str, Any]:
        # Always hardware, even while unavailable: this class can never produce simulated data.
        return {
            "execution_kind": "hardware",
            "backend_type": QuantumBackendType.QISKIT_RUNTIME.value,
        }

    def select_backend(self, backend_name: str) -> bool:
        """Select a specific backend by name from discovered backends.

        Args:
            backend_name: Name of the backend to select (e.g., 'ibm_fez').

        Returns:
            True if the backend was found and selected, False otherwise.
        """
        for backend in self._backends:
            if getattr(backend, "name", None) == backend_name:
                self._selected_backend = backend
                self._backend = backend
                logger.info("ibm_quantum_backend_selected", backend=backend_name)
                return True
        logger.warning("ibm_quantum_backend_not_found", backend=backend_name)
        return False

    def has_job(self, job_id: str) -> bool:
        """True if this backend submitted (and retains) the given job id."""
        return job_id in self._store

    def _check_limits(self, circuit: Any, shots: int) -> None:
        info = self.backend_info
        _check_circuit_limits(
            circuit,
            shots,
            max_shots=info.max_shots,
            max_qubits=info.num_qubits,
            max_gates=_MAX_GATES,
        )

    def _entry(self, job_id: str) -> tuple[Any, Any, int]:
        try:
            return self._store[job_id]
        except KeyError:
            msg = f"Unknown job '{job_id}'"
            raise CircuitExecutionError(msg) from None

    @staticmethod
    def _extract_counts(result: Any, transpiled: Any) -> dict[str, int]:
        """Normalise measurement counts from either provider result shape.

        ``backend.run`` returns an object exposing ``get_counts``; the Sampler
        primitive returns a ``PrimitiveResult`` whose per-pub data carries a
        bit-string measurement with ``get_counts``. Both reduce to a dict.
        """
        getter = getattr(result, "get_counts", None)
        if callable(getter):
            return dict(getter(transpiled))
        counts: dict[str, int] = {}
        try:
            pub = result[0]
        except Exception:
            return counts
        data = getattr(pub, "data", None)
        if data is None:
            return counts
        keys = getattr(data, "keys", None)
        field_names = list(keys()) if callable(keys) else [
            n for n in dir(data) if not n.startswith("_")
        ]
        for name in field_names:
            bit_array = getattr(data, name, None)
            get_counts = getattr(bit_array, "get_counts", None)
            if not callable(get_counts):
                continue
            try:
                for key, val in get_counts().items():
                    counts[key] = counts.get(key, 0) + int(val)
            except Exception:
                continue
        return counts

    async def submit_circuit(self, circuit: Any, shots: int = 1024, **kwargs: Any) -> str:
        if not self._available:
            msg = "Qiskit Runtime backend is not available"
            raise BackendNotAvailableError(msg)
        # Refuse out-of-limit work before touching the provider, and before the
        # selected-device check, so a stand-in device still enforces limits.
        self._check_limits(circuit, shots)
        active = self._active_backend
        if active is None:
            msg = "No IBM Quantum backend selected. Discover backends first."
            raise BackendNotAvailableError(msg)

        def _submit() -> tuple[Any, Any]:
            from qiskit import transpile as qiskit_transpile

            # Transpile for the selected backend
            t = qiskit_transpile(
                circuit, active, optimization_level=self._config.optimization_level
            )
            # Execute via the Sampler primitive: backend.run was removed from
            # the current IBM Runtime. Providers without primitives (test
            # doubles, older runtimes) fall back to backend.run.
            runner = getattr(active, "run", None)
            try:
                from qiskit_ibm_runtime import SamplerV2

                sampler = SamplerV2(mode=active)
                job = sampler.run([t], shots=shots)
            except (ImportError, AttributeError, TypeError):
                if runner is None:
                    raise
                job = runner(t, shots=shots)
            return t, job

        try:
            transpiled, job = await asyncio.to_thread(_submit)
        except Exception as e:
            logger.error("runtime_execution_error", error_type=type(e).__name__)
            msg = f"Runtime execution failed: {type(e).__name__}"
            raise CircuitExecutionError(msg) from None
        # Prefer the provider's real job id (IBM Runtime) so status/result and
        # evidence reference the actual hardware job; fall back to a local id.
        real_id = getattr(job, "job_id", None)
        job_id = generate_uuid()
        if callable(real_id):
            try:
                candidate = str(real_id())
                if candidate:
                    job_id = candidate
            except Exception:
                pass
        self._store[job_id] = (job, transpiled, shots)
        logger.info(
            "quantum_job_audit", action="submit", job_id=job_id, shots=shots, backend=self.name
        )
        return job_id

    async def job_status(self, job_id: str) -> JobStatus:
        job = self._entry(job_id)[0]
        raw = await asyncio.to_thread(job.status)
        name = str(getattr(raw, "name", raw)).upper()
        return {
            "RUNNING": JobStatus.RUNNING,
            "DONE": JobStatus.DONE,
            "CANCELLED": JobStatus.CANCELLED,
            "ERROR": JobStatus.ERROR,
        }.get(name, JobStatus.QUEUED)

    async def cancel_job(self, job_id: str) -> bool:
        job = self._entry(job_id)[0]
        try:
            await asyncio.to_thread(job.cancel)
        except Exception as e:
            logger.error("runtime_cancel_error", error_type=type(e).__name__, job_id=job_id)
            return False
        logger.info("quantum_job_audit", action="cancel", job_id=job_id, backend=self.name)
        return True

    async def job_result(self, job_id: str) -> CircuitResult:
        job, transpiled, shots = self._entry(job_id)
        start = time.monotonic()
        while (status := await self.job_status(job_id)) in (JobStatus.QUEUED, JobStatus.RUNNING):
            await asyncio.sleep(self.poll_interval_s)
        if status is not JobStatus.DONE:
            logger.error("runtime_execution_error", error_type=f"job_{status.value}")
            msg = f"Runtime job ended as {status.value}"
            raise CircuitExecutionError(msg)
        try:
            result = await asyncio.to_thread(job.result)
            counts = self._extract_counts(result, transpiled)
        except Exception as e:
            logger.error("runtime_execution_error", error_type=type(e).__name__)
            msg = f"Runtime execution failed: {type(e).__name__}"
            raise CircuitExecutionError(msg) from None
        self._execution_count += 1
        total = sum(counts.values()) if counts else 0
        logger.info("quantum_job_audit", action="result", job_id=job_id, backend=self.name)
        # provenance() carries execution_kind="hardware" (this class never simulates).
        return CircuitResult(
            counts=counts or {},
            probabilities={k: v / total for k, v in counts.items()} if total > 0 else {},
            backend=self.name,
            **self.provenance(),
            shots=shots,
            execution_time_ms=round((time.monotonic() - start) * 1000, 3),
            raw_result=result,
            metadata={"job_id": job_id},
        )

    async def execute_circuit(
        self,
        circuit: Any,
        shots: int = 1024,
        **kwargs: Any,
    ) -> CircuitResult:
        job_id = await self.submit_circuit(circuit, shots=shots)
        try:
            return await self.job_result(job_id)
        except asyncio.CancelledError:
            # Executor timeout / caller cancel: stop the provider job. Never resubmit.
            await asyncio.shield(self.cancel_job(job_id))
            raise

    def transpile(self, circuit: Any, optimization_level: int = 1, **kwargs: Any) -> Any:
        if not self._available:
            msg = "Qiskit Runtime backend is not available"
            raise BackendNotAvailableError(msg)
        active = self._active_backend
        if active is None:
            msg = "No IBM Quantum backend selected. Discover backends first."
            raise BackendNotAvailableError(msg)

        try:
            from qiskit import transpile as qiskit_transpile

            return qiskit_transpile(
                circuit,
                active,
                optimization_level=optimization_level,
            )
        except Exception as e:
            logger.error("circuit_transpile_error", error_type=type(e).__name__)
            msg = f"Transpilation failed: {type(e).__name__}"
            raise TranspilationError(msg) from None

    def health(self) -> dict[str, Any]:
        base = super().health()
        base["execution_count"] = self._execution_count
        active = self._active_backend
        if active is not None and hasattr(active, "status"):
            try:
                status = active.status()
                base["hardware_status"] = str(status)
            except Exception:
                base["hardware_status"] = "unknown"
        return base
