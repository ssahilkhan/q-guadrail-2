"""Abstract base class for quantum backend implementations."""

from __future__ import annotations

import asyncio
from abc import ABC, abstractmethod
from typing import TYPE_CHECKING, Any

from q_guardian.quantum.enums import JobStatus
from q_guardian.quantum.exceptions import BackendError
from q_guardian.utils.uuid_utils import generate_uuid

if TYPE_CHECKING:
    from q_guardian.quantum.data import BackendInfo, CircuitResult


class QuantumBackend(ABC):
    """Abstract base class for quantum computing backends.

    Every quantum backend (Qiskit Aer, PennyLane, CUDA-Q, IBM Runtime,
    etc.) must implement this interface. This ensures the rest of the
    framework never directly imports any quantum SDK.

    Integration point:
      BackendManager manages backend lifecycle.
      CircuitExecutor delegates execution to the active backend.
    """

    @property
    @abstractmethod
    def name(self) -> str:
        """Return the backend name identifier."""

    @property
    @abstractmethod
    def backend_info(self) -> BackendInfo:
        """Return backend information and capabilities."""

    @abstractmethod
    def is_available(self) -> bool:
        """Check if the backend is currently available.

        Returns:
            True if the backend can accept circuit executions.
        """

    @abstractmethod
    async def execute_circuit(
        self,
        circuit: Any,
        shots: int = 1024,
        **kwargs: Any,
    ) -> CircuitResult:
        """Execute a quantum circuit and return measurement results.

        Args:
            circuit: The quantum circuit to execute (backend-specific type).
            shots: Number of measurement shots.
            **kwargs: Additional backend-specific execution options.

        Returns:
            CircuitResult with measurement outcomes.
        """

    @abstractmethod
    def transpile(
        self,
        circuit: Any,
        optimization_level: int = 1,
        **kwargs: Any,
    ) -> Any:
        """Compile/transpile a circuit for this backend.

        Args:
            circuit: The quantum circuit to transpile.
            optimization_level: Optimization level (0-3).
            **kwargs: Additional transpiler options.

        Returns:
            Transpiled circuit ready for execution.
        """

    def health(self) -> dict[str, Any]:
        """Return backend health status.

        Returns:
            Dictionary with health information.
        """
        info = self.backend_info
        return {
            "status": info.status.value,
            "backend": self.name,
            "num_qubits": info.num_qubits,
            "available": self.is_available(),
        }

    def provenance(self) -> dict[str, Any]:
        """F1: how results from this backend must be labelled (never inferred elsewhere)."""
        info = self.backend_info
        return {
            "execution_kind": "hardware" if info.supports_hardware else "simulated",
            "backend_type": info.backend_type.value,
        }

    # -- F1 job API. Generic version: the circuit runs as a local task. Backends with a
    # remote job (Qiskit Runtime) override these so cancel reaches the provider. --------
    def _jobs(self) -> dict[str, asyncio.Task[CircuitResult]]:
        tasks: dict[str, asyncio.Task[CircuitResult]] = self.__dict__.setdefault("_job_tasks", {})
        return tasks

    def _job(self, job_id: str) -> asyncio.Task[CircuitResult]:
        try:
            return self._jobs()[job_id]
        except KeyError:
            msg = f"Unknown job '{job_id}'"
            raise BackendError(msg) from None

    async def submit_circuit(self, circuit: Any, shots: int = 1024, **kwargs: Any) -> str:
        """Start a circuit without waiting for it; returns a job id."""
        job_id = generate_uuid()
        self._jobs()[job_id] = asyncio.ensure_future(
            self.execute_circuit(circuit, shots=shots, **kwargs)
        )
        return job_id

    async def job_status(self, job_id: str) -> JobStatus:
        task = self._job(job_id)
        if task.cancelled():
            return JobStatus.CANCELLED
        if not task.done():
            return JobStatus.RUNNING
        return JobStatus.ERROR if task.exception() else JobStatus.DONE

    async def job_result(self, job_id: str) -> CircuitResult:
        return await self._job(job_id)

    async def cancel_job(self, job_id: str) -> bool:
        """True only if the job was still running and is now cancelled."""
        return self._job(job_id).cancel()

    def supports_operation(self, operation: str) -> bool:
        """Check if the backend supports a specific operation.

        Args:
            operation: The operation name to check.

        Returns:
            True if the operation is supported.
        """
        return True
