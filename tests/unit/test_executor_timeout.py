"""F2: executor timeout, concurrency cap, retry policy and sanitized logging."""

from __future__ import annotations

import asyncio
from typing import Any

import pytest
from structlog.testing import capture_logs

from q_guardian.quantum.backends.base import QuantumBackend
from q_guardian.quantum.backends.manager import BackendManager
from q_guardian.quantum.config import QuantumBackendConfig
from q_guardian.quantum.data import BackendInfo, CircuitResult
from q_guardian.quantum.enums import BackendStatus, QuantumBackendType
from q_guardian.quantum.exceptions import (
    CircuitExecutionError,
    CircuitTimeoutError,
    InvalidCircuitError,
)
from q_guardian.quantum.execution.executor import CircuitExecutor


class FakeBackend(QuantumBackend):
    def __init__(self, behaviour: Any, *, hardware: bool = False) -> None:
        self.behaviour = behaviour
        self.hardware = hardware
        self.calls = 0
        self.active = 0
        self.peak = 0

    name = "fake"  # type: ignore[assignment]

    @property
    def backend_info(self) -> BackendInfo:
        return BackendInfo(
            name="fake",
            backend_type=QuantumBackendType.QISKIT_RUNTIME
            if self.hardware
            else QuantumBackendType.SIMULATOR,
            status=BackendStatus.HEALTHY,
            num_qubits=5,
            supports_simulation=not self.hardware,
            supports_hardware=self.hardware,
        )

    def is_available(self) -> bool:
        return True

    def transpile(self, circuit: Any, optimization_level: int = 1, **kw: Any) -> Any:
        return circuit

    async def execute_circuit(self, circuit: Any, shots: int = 1024, **kw: Any) -> CircuitResult:
        self.calls += 1
        self.active += 1
        self.peak = max(self.peak, self.active)
        try:
            return await self.behaviour(self)
        finally:
            self.active -= 1


def executor(backend: FakeBackend, **cfg: Any) -> CircuitExecutor:
    config = QuantumBackendConfig(**cfg)
    manager = BackendManager(config)
    manager.register_backend(backend)
    manager.set_active_backend("fake")
    return CircuitExecutor(manager, config)


async def ok(_: FakeBackend) -> CircuitResult:
    return CircuitResult(backend="fake")


async def test_timeout_raises_typed_error() -> None:
    async def slow(_: FakeBackend) -> CircuitResult:
        await asyncio.sleep(5)
        return CircuitResult()

    with pytest.raises(CircuitTimeoutError):
        await executor(FakeBackend(slow), timeout_seconds=0.05).execute(object())


async def test_timeout_is_not_retried_or_resubmitted() -> None:
    async def slow(_: FakeBackend) -> CircuitResult:
        await asyncio.sleep(5)
        return CircuitResult()

    b = FakeBackend(slow)
    with pytest.raises(CircuitTimeoutError):
        await executor(b, timeout_seconds=0.05, max_retries=3).execute(object())
    assert b.calls == 1


async def test_backend_error_text_never_logged_or_raised() -> None:
    async def boom(_: FakeBackend) -> CircuitResult:
        raise RuntimeError("SENTINEL-token-abc")

    with capture_logs() as logs, pytest.raises(CircuitExecutionError) as err:
        await executor(FakeBackend(boom)).execute(object())
    assert "SENTINEL" not in repr(logs) and "SENTINEL" not in str(err.value)
    assert any(e.get("error_type") == "RuntimeError" for e in logs)


async def test_concurrency_capped_by_max_parallel_jobs() -> None:
    async def work(_: FakeBackend) -> CircuitResult:
        await asyncio.sleep(0.02)
        return CircuitResult()

    b = FakeBackend(work)
    ex = executor(b, max_parallel_jobs=2)
    await asyncio.gather(*(ex.execute(object()) for _ in range(8)))
    assert b.peak == 2 and b.calls == 8


async def test_simulator_retried_up_to_max_retries() -> None:
    async def flaky(b: FakeBackend) -> CircuitResult:
        if b.calls < 3:
            raise RuntimeError("transient")
        return CircuitResult()

    b = FakeBackend(flaky)
    await executor(b, max_retries=2).execute(object())
    assert b.calls == 3


async def test_hardware_never_auto_resubmitted() -> None:
    async def boom(_: FakeBackend) -> CircuitResult:
        raise RuntimeError("transient")

    b = FakeBackend(boom, hardware=True)
    with pytest.raises(CircuitExecutionError):
        await executor(b, backend_type=QuantumBackendType.QISKIT_RUNTIME, max_retries=5).execute(
            object()
        )
    assert b.calls == 1


async def test_invalid_circuit_never_retried() -> None:
    async def bad(_: FakeBackend) -> CircuitResult:
        raise InvalidCircuitError("bad")

    b = FakeBackend(bad)
    with pytest.raises(InvalidCircuitError):
        await executor(b, max_retries=3).execute(object())
    assert b.calls == 1


async def test_zero_timeout_disables_timeout_and_default_unchanged() -> None:
    assert QuantumBackendConfig().max_retries == 0
    b = FakeBackend(ok)
    assert (await executor(b, timeout_seconds=0).execute(object())).backend == "fake"
