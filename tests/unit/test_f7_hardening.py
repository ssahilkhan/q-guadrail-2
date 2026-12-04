"""F7: kernel timeout from config, CZ phase, provider-weight fallbacks, Aer offload/logging."""

from __future__ import annotations

import asyncio
import sys
import threading
import traceback
import types
from typing import Any

import pytest
from structlog.testing import capture_logs

from q_guardian.evaluation.pipeline import DEFAULT_PROVIDER_WEIGHTS, HybridEvaluator
from q_guardian.quantum.backends.qiskit_backend import QiskitAerBackend
from q_guardian.quantum.backends.simulator import LocalSimulatorBackend
from q_guardian.quantum.config import QuantumBackendConfig
from q_guardian.quantum.exceptions import (
    CircuitExecutionError,
    CircuitTimeoutError,
    InvalidCircuitError,
    TranspilationError,
)
from q_guardian.quantum.feature_maps.angle_encoding import AngleEncodingMap
from q_guardian.quantum.kernels.quantum_kernel import QuantumKernelEstimator


# ---- kernel timeout ---------------------------------------------------------------------
class Hang(LocalSimulatorBackend):
    async def execute_circuit(self, circuit: Any, shots: int = 1024, **kw: Any) -> Any:
        await asyncio.sleep(5)


def test_kernel_timeout_comes_from_backend_config_not_hardcoded() -> None:
    b = Hang()
    b._config = QuantumBackendConfig(timeout_seconds=0.2)  # type: ignore[attr-defined]
    k = QuantumKernelEstimator(AngleEncodingMap(num_qubits=2), b)
    with pytest.raises(CircuitTimeoutError):
        k.evaluate([0.1, 0.2], [0.3, 0.4])


def test_kernel_explicit_timeout_and_default() -> None:
    fm = AngleEncodingMap(num_qubits=2)
    assert QuantumKernelEstimator(fm, LocalSimulatorBackend(), timeout_s=7)._timeout_s == 7
    assert QuantumKernelEstimator(fm, LocalSimulatorBackend())._timeout_s == 30.0
    assert QuantumKernelEstimator(fm, LocalSimulatorBackend(), timeout_s=0)._timeout_s is None


def test_kernel_cache_is_value_keyed_not_id_keyed() -> None:
    k = QuantumKernelEstimator(AngleEncodingMap(num_qubits=2), LocalSimulatorBackend(seed=1))
    a = [0.1, 0.2]
    first = k.evaluate(a, [0.3, 0.4])
    a[0] = 1.5  # mutated in place: must not return the stale entry
    assert k.evaluate(a, [0.3, 0.4]) != first


# ---- CZ phase ---------------------------------------------------------------------------
async def _p11(phase: list[float]) -> float:
    gates = [
        {"type": "h", "qubits": [0], "params": []},
        {"type": "h", "qubits": [1], "params": []},
        {"type": "cz", "qubits": [0, 1], "params": phase},
        {"type": "h", "qubits": [0], "params": []},
        {"type": "h", "qubits": [1], "params": []},
    ]
    r = await LocalSimulatorBackend(seed=3).execute_circuit(
        {"num_qubits": 2, "gates": gates, "measurements": [0, 1]}, shots=4096
    )
    return r.probabilities.get("11", 0.0)


async def test_cz_phase_is_honoured_default_pi_and_explicit_differ() -> None:
    assert await _p11([]) == pytest.approx(await _p11([3.141592653589793]), abs=0.03)
    assert abs(await _p11([]) - await _p11([0.5])) > 0.1


@pytest.mark.parametrize("bad", [[1.0, 2.0], [float("nan")], ["x"]])
async def test_cz_phase_validated(bad: list[Any]) -> None:
    c = {"num_qubits": 2, "gates": [{"type": "cz", "qubits": [0, 1], "params": bad}]}
    with pytest.raises(InvalidCircuitError):
        await LocalSimulatorBackend().execute_circuit(c, shots=4)


# ---- provider weight fallbacks ----------------------------------------------------------
def test_setup_providers_fallbacks_equal_defaults() -> None:
    ev = HybridEvaluator(quantum=False, provider_weights={})
    ev.scaler = ev.anomaly = ev.rf = ev.xgb = types.SimpleNamespace()  # type: ignore[assignment]
    ev.qsvm = types.SimpleNamespace(name="q")  # type: ignore[assignment]
    ev._setup_providers()
    got = {k: w for k, (_, w) in ev._providers.items()}
    assert got == {k: DEFAULT_PROVIDER_WEIGHTS[k] for k in got} and len(got) == 5


# ---- Aer --------------------------------------------------------------------------------
@pytest.fixture
def fake_aer(monkeypatch: pytest.MonkeyPatch) -> dict[str, Any]:
    seen: dict[str, Any] = {}

    class Job:
        def result(self) -> Any:
            seen["thread"] = threading.current_thread() is threading.main_thread()
            return types.SimpleNamespace(get_counts=lambda _t: {"0": 4})

    class Sim:
        num_qubits = 5

        def run(self, t: Any, **kw: Any) -> Job:
            return Job()

    qa = types.ModuleType("qiskit_aer")
    qa.AerSimulator = Sim  # type: ignore[attr-defined]
    qk = types.ModuleType("qiskit")
    qk.transpile = lambda c, b, optimization_level=1: c  # type: ignore[attr-defined]
    monkeypatch.setitem(sys.modules, "qiskit_aer", qa)
    monkeypatch.setitem(sys.modules, "qiskit", qk)
    return seen


def _circuit() -> types.SimpleNamespace:
    """A 2-qubit, 2-gate stand-in: within the Phase 7 resource limits, so execution proceeds."""
    return types.SimpleNamespace(num_qubits=2, size=lambda: 2)


async def test_aer_result_runs_off_the_event_loop_thread_and_is_simulated(
    fake_aer: dict[str, Any],
) -> None:
    r = await QiskitAerBackend().execute_circuit(_circuit(), shots=4)
    assert fake_aer["thread"] is False
    assert (r.execution_kind, r.is_hardware) == ("simulated", False)


async def test_aer_errors_and_init_failure_never_log_message_or_traceback(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    class Boom:
        def __init__(self) -> None:
            raise RuntimeError("SENTINEL-secret")

    qa = types.ModuleType("qiskit_aer")
    qa.AerSimulator = Boom  # type: ignore[attr-defined]
    monkeypatch.setitem(sys.modules, "qiskit_aer", qa)
    with capture_logs() as logs:
        b = QiskitAerBackend()
    assert not b.is_available()
    assert "SENTINEL" not in repr(logs) and not any("exc_info" in e for e in logs)

    seen = {"calls": 0}

    class Sim:
        num_qubits = 2

        def run(self, *a: Any, **k: Any) -> Any:
            seen["calls"] += 1
            raise RuntimeError("SENTINEL-secret")

    qa.AerSimulator = Sim  # type: ignore[attr-defined]
    qk = types.ModuleType("qiskit")
    qk.transpile = lambda c, b, optimization_level=1: c  # type: ignore[attr-defined]
    monkeypatch.setitem(sys.modules, "qiskit", qk)
    with capture_logs() as logs, pytest.raises(CircuitExecutionError) as err:
        await QiskitAerBackend().execute_circuit(_circuit(), shots=4)
    assert seen["calls"] == 1  # the redaction check exercised provider run()
    assert "SENTINEL" not in repr(logs) and "SENTINEL" not in str(err.value)
    assert err.value.__cause__ is None
    formatted = "".join(traceback.format_exception(err.value))
    assert "SENTINEL" not in formatted


async def test_aer_transpile_error_is_sanitized(monkeypatch: pytest.MonkeyPatch) -> None:
    class Sim:
        num_qubits = 2

    qa = types.ModuleType("qiskit_aer")
    qa.AerSimulator = Sim  # type: ignore[attr-defined]
    qk = types.ModuleType("qiskit")

    def _transpile(*_a: Any, **_k: Any) -> Any:
        raise RuntimeError("SENTINEL-transpile")

    qk.transpile = _transpile  # type: ignore[attr-defined]
    monkeypatch.setitem(sys.modules, "qiskit_aer", qa)
    monkeypatch.setitem(sys.modules, "qiskit", qk)

    with capture_logs() as logs, pytest.raises(TranspilationError) as err:
        QiskitAerBackend().transpile(_circuit())

    assert "SENTINEL" not in repr(logs) and "SENTINEL" not in str(err.value)
    assert err.value.__cause__ is None
    assert "SENTINEL" not in "".join(traceback.format_exception(err.value))
