"""Qiskit backend implementation.

All Qiskit imports remain strictly inside this module.
No other package in the framework imports Qiskit directly.
"""

from __future__ import annotations

import asyncio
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

            transpiled = qiskit_transpile(
                circuit,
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
                circuit,
                self._backend,
                optimization_level=optimization_level,
            )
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
        self._backend: Any = None
        self._available = False
        self._execution_count = 0
        # job_id -> (provider job, transpiled circuit, shots). ponytail: unbounded in-memory store.
        self._store: dict[str, tuple[Any, Any, int]] = {}
        self.poll_interval_s = 0.5

        self._try_init()

    def _try_init(self) -> None:
        try:
            from qiskit_ibm_runtime import QiskitRuntimeService

            kwargs: dict[str, Any] = {}
            if self._token:
                kwargs["token"] = self._token
            elif self._secrets is not None:
                # F3: the token only ever comes from SecretManager (grant quantum.runtime).
                kwargs["token"] = self._secrets.get(
                    "IBM_QUANTUM_TOKEN", consumer="quantum.runtime"
                ).value.get_secret_value()
            instance = self._config.provider_options.get("instance")
            if instance:
                kwargs["instance"] = instance

            self._provider = QiskitRuntimeService(**kwargs)
            backend_name = self._config.provider_options.get("backend", "ibm_brisbane")
            self._backend = self._provider.backend(backend_name)
            self._available = True
            logger.info("qiskit_runtime_initialized", backend=backend_name)
        except ImportError:
            logger.warning("qiskit_ibm_runtime_not_available")
        except Exception as e:
            # Type only: provider errors and tracebacks can echo the token.
            logger.error("qiskit_runtime_init_error", error_type=type(e).__name__)

    @property
    def name(self) -> str:
        return "qiskit-runtime"

    @property
    def backend_info(self) -> BackendInfo:
        num_qubits = 0
        if self._backend is not None and hasattr(self._backend, "num_qubits"):
            num_qubits = self._backend.num_qubits or 0

        return BackendInfo(
            name=self.name,
            backend_type=QuantumBackendType.QISKIT_RUNTIME,
            status=BackendStatus.HEALTHY if self._available else BackendStatus.UNAVAILABLE,
            num_qubits=num_qubits,
            max_shots=40000,
            supports_simulation=False,
            supports_hardware=self._available,  # F5: only once a reachable backend is observed
            capabilities=["dynamic_circuits", "error_mitigation", "runtime_jobs"],
        )

    def is_available(self) -> bool:
        return self._available

    def provenance(self) -> dict[str, Any]:
        # Always hardware, even while unavailable: this class can never produce simulated data.
        return {
            "execution_kind": "hardware",
            "backend_type": QuantumBackendType.QISKIT_RUNTIME.value,
        }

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

    async def submit_circuit(self, circuit: Any, shots: int = 1024, **kwargs: Any) -> str:
        if not self._available:
            msg = "Qiskit Runtime backend is not available"
            raise BackendNotAvailableError(msg)
        self._check_limits(circuit, shots)

        def _submit() -> tuple[Any, Any]:
            from qiskit import transpile as qiskit_transpile

            t = qiskit_transpile(
                circuit, self._backend, optimization_level=self._config.optimization_level
            )
            return t, self._backend.run(t, shots=shots)

        try:
            transpiled, job = await asyncio.to_thread(_submit)
        except Exception as e:
            logger.error("runtime_execution_error", error_type=type(e).__name__)
            msg = f"Runtime execution failed: {type(e).__name__}"
            raise CircuitExecutionError(msg) from None
        job_id = generate_uuid()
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
            counts = result.get_counts(transpiled)
        except Exception as e:
            logger.error("runtime_execution_error", error_type=type(e).__name__)
            msg = f"Runtime execution failed: {type(e).__name__}"
            raise CircuitExecutionError(msg) from None
        self._execution_count += 1
        total = sum(counts.values()) if counts else 0
        logger.info("quantum_job_audit", action="result", job_id=job_id, backend=self.name)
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

        try:
            from qiskit import transpile as qiskit_transpile

            return qiskit_transpile(
                circuit,
                self._backend,
                optimization_level=optimization_level,
            )
        except Exception as e:
            logger.error("circuit_transpile_error", error_type=type(e).__name__)
            msg = f"Transpilation failed: {type(e).__name__}"
            raise TranspilationError(msg) from None

    def health(self) -> dict[str, Any]:
        base = super().health()
        base["execution_count"] = self._execution_count
        if self._backend and hasattr(self._backend, "status"):
            try:
                status = self._backend.status()
                base["hardware_status"] = str(status)
            except Exception:
                base["hardware_status"] = "unknown"
        return base
