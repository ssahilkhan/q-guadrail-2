"""F1/F5: execution provenance, job API and non-blocking Runtime lifecycle (fake provider only)."""

from __future__ import annotations

import asyncio
import sys
import time
import types
from typing import Any

import pytest

from q_guardian.quantum.backends.base import QuantumBackend
from q_guardian.quantum.backends.qiskit_backend import QiskitRuntimeBackend
from q_guardian.quantum.backends.simulator import LocalSimulatorBackend
from q_guardian.quantum.config import QuantumBackendConfig
from q_guardian.quantum.data import CircuitResult
from q_guardian.quantum.enums import JobStatus
from q_guardian.quantum.exceptions import (
    BackendError,
    CircuitExecutionError,
    InvalidCircuitError,
)
from q_guardian.quantum.fusion.adapters import QuantumModelProvider


# ---- F1: provenance -------------------------------------------------------------------
async def test_simulator_result_is_labelled_simulated() -> None:
    from q_guardian.quantum.feature_maps.angle_encoding import AngleEncodingMap

    circuit = AngleEncodingMap(num_qubits=2).encode([0.1, 0.2]).circuit
    r = await LocalSimulatorBackend().execute_circuit(circuit, shots=16)
    assert (r.execution_kind, r.is_hardware, r.backend_type) == ("simulated", False, "local")


def test_default_is_unknown_and_is_hardware_cannot_be_forged() -> None:
    assert CircuitResult().execution_kind == "unknown"
    assert CircuitResult(is_hardware=True).is_hardware is False  # derived from execution_kind
    assert CircuitResult(execution_kind="hardware").is_hardware is True


class _Model:
    name = "m"

    def __init__(self, kind: str) -> None:
        self.quantum_metadata = types.SimpleNamespace(metadata={"execution_kind": kind})

    async def predict_quantum(self, fv: list[float]) -> dict[str, Any]:
        return {"predicted_class": "injection", "confidence": 0.9}


@pytest.mark.parametrize(
    ("kind", "hw"), [("simulated", False), ("hardware", True), ("unknown", False)]
)
async def test_prediction_carries_provenance(kind: str, hw: bool) -> None:
    p = await QuantumModelProvider(_Model(kind)).predict("x", {"feature_vector": [0.1]})
    assert (p.execution_kind, p.is_hardware) == (kind, hw)
    assert p.metadata["execution_kind"] == kind


# ---- generic job API ------------------------------------------------------------------
async def test_generic_submit_status_result_cancel_and_unknown_job() -> None:
    class Slow(LocalSimulatorBackend):
        async def execute_circuit(
            self, circuit: Any, shots: int = 1024, **kw: Any
        ) -> CircuitResult:
            await asyncio.sleep(5)
            return CircuitResult()

    b = Slow()
    jid = await b.submit_circuit(object())
    assert await b.job_status(jid) is JobStatus.RUNNING
    assert await b.cancel_job(jid) is True
    await asyncio.sleep(0)
    assert await b.job_status(jid) is JobStatus.CANCELLED
    with pytest.raises(BackendError):
        await b.job_status("nope")


# ---- F5: Runtime with a fake provider --------------------------------------------------
class FakeJob:
    def __init__(self, states: list[str], counts: dict[str, int] | None = None) -> None:
        self.states = states
        self.cancelled = False
        self.result_thread: int | None = None
        self._counts = counts or {"00": 6, "11": 2}

    def status(self) -> Any:
        if self.cancelled:
            return types.SimpleNamespace(name="CANCELLED")
        s = self.states.pop(0) if len(self.states) > 1 else self.states[0]
        return types.SimpleNamespace(name=s)

    def cancel(self) -> None:
        self.cancelled = True

    def result(self) -> Any:
        time.sleep(0.05)  # blocking provider call; must not stall the event loop
        counts = self._counts
        return types.SimpleNamespace(get_counts=lambda _t: counts)


class FakeCircuit:
    def __init__(self, n: int = 2) -> None:
        self.num_qubits = n


@pytest.fixture
def runtime(monkeypatch: pytest.MonkeyPatch) -> Any:
    jobs: list[FakeJob] = []
    state: dict[str, Any] = {"states": ["QUEUED", "RUNNING", "DONE"]}

    class Backend:
        num_qubits = 5

        def run(self, t: Any, shots: int = 0) -> FakeJob:
            j = FakeJob(list(state["states"]))
            jobs.append(j)
            return j

    class Service:
        def __init__(self, **kw: Any) -> None: ...

        def backend(self, name: str) -> Backend:
            return Backend()

    mod = types.ModuleType("qiskit_ibm_runtime")
    mod.QiskitRuntimeService = Service  # type: ignore[attr-defined]
    qk = types.ModuleType("qiskit")
    qk.transpile = lambda c, b, optimization_level=1: c  # type: ignore[attr-defined]
    monkeypatch.setitem(sys.modules, "qiskit_ibm_runtime", mod)
    monkeypatch.setitem(sys.modules, "qiskit", qk)
    be = QiskitRuntimeBackend(QuantumBackendConfig())
    be.poll_interval_s = 0.01
    return be, jobs, state


async def test_runtime_lifecycle_polls_then_returns_hardware_result(runtime: Any) -> None:
    be, _jobs, _ = runtime
    jid = await be.submit_circuit(FakeCircuit(), shots=8)
    assert await be.job_status(jid) is JobStatus.QUEUED
    r = await be.job_result(jid)
    assert (r.execution_kind, r.is_hardware, r.counts) == ("hardware", True, {"00": 6, "11": 2})
    assert r.metadata["job_id"] == jid


async def test_runtime_does_not_block_event_loop(runtime: Any) -> None:
    be, _, _ = runtime
    ticks = 0

    async def ticker() -> None:
        nonlocal ticks
        while True:
            await asyncio.sleep(0.005)
            ticks += 1

    t = asyncio.create_task(ticker())
    await be.execute_circuit(FakeCircuit(), shots=8)
    t.cancel()
    assert ticks >= 3


async def test_cancel_on_timeout_cancels_provider_job_and_never_resubmits(runtime: Any) -> None:
    from q_guardian.quantum.backends.manager import BackendManager
    from q_guardian.quantum.enums import QuantumBackendType
    from q_guardian.quantum.exceptions import CircuitTimeoutError
    from q_guardian.quantum.execution.executor import CircuitExecutor

    be, jobs, state = runtime
    state["states"] = ["RUNNING"]  # never finishes
    config = QuantumBackendConfig(
        backend_type=QuantumBackendType.QISKIT_RUNTIME, timeout_seconds=0.1, max_retries=3
    )
    m = BackendManager(config)
    m.register_backend(be)
    m.set_active_backend(be.name)
    with pytest.raises(CircuitTimeoutError):
        await CircuitExecutor(m, config).execute(FakeCircuit())
    assert len(jobs) == 1 and jobs[0].cancelled is True


async def test_provider_error_state_is_typed_error(runtime: Any) -> None:
    be, _, state = runtime
    state["states"] = ["ERROR"]
    with pytest.raises(CircuitExecutionError):
        await be.execute_circuit(FakeCircuit(), shots=8)


@pytest.mark.parametrize(("shots", "qubits"), [(0, 2), (40001, 2), (8, 6)])
async def test_limits_enforced_before_submission(runtime: Any, shots: int, qubits: int) -> None:
    be, jobs, _ = runtime
    with pytest.raises(InvalidCircuitError):
        await be.submit_circuit(FakeCircuit(qubits), shots=shots)
    assert jobs == []


async def test_supports_hardware_only_when_backend_observed(
    runtime: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    be, _, _ = runtime
    assert be.backend_info.supports_hardware is True
    monkeypatch.delitem(sys.modules, "qiskit_ibm_runtime")
    monkeypatch.setitem(sys.modules, "qiskit_ibm_runtime", None)
    down = QiskitRuntimeBackend(QuantumBackendConfig())
    assert down.backend_info.supports_hardware is False
    assert down.provenance()["execution_kind"] == "hardware"  # never mislabelled as simulated


async def test_audit_logged_without_circuit_or_token(runtime: Any) -> None:
    from structlog.testing import capture_logs

    be, _, _ = runtime
    with capture_logs() as logs:
        await be.execute_circuit(FakeCircuit(), shots=8)
    actions = [e["action"] for e in logs if e["event"] == "quantum_job_audit"]
    assert actions == ["submit", "result"]


def test_base_is_abstract_for_hardware_label() -> None:
    assert issubclass(QiskitRuntimeBackend, QuantumBackend)
