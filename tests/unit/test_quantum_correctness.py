"""Regression tests for quantum correctness findings Q-F1 to Q-F6.

No quantum SDK or hardware is used. "Hardware" backends here are test doubles
that only advertise ``supports_hardware``; the SDK modules injected into
``sys.modules`` only observe what the adapters pass to them. Nothing in this
file is evidence of execution on a real device.
"""

from __future__ import annotations

import json
import sys
import types
from typing import Any

import pytest
from structlog.testing import capture_logs

from q_guardian.quantum.backends.base import QuantumBackend
from q_guardian.quantum.backends.manager import BackendManager
from q_guardian.quantum.backends.qiskit_backend import QiskitAerBackend, QiskitRuntimeBackend
from q_guardian.quantum.backends.simulator import LocalSimulatorBackend
from q_guardian.quantum.config import QuantumBackendConfig, QuantumConfig
from q_guardian.quantum.data import BackendInfo, CircuitResult
from q_guardian.quantum.enums import BackendStatus, QuantumBackendType
from q_guardian.quantum.exceptions import (
    BackendNotAvailableError,
    CircuitExecutionError,
)
from q_guardian.quantum.execution.executor import CircuitExecutor
from q_guardian.quantum.plugin import QuantumAnalysisPlugin

HARDWARE_TYPES = [QuantumBackendType.QISKIT_RUNTIME, QuantumBackendType.IBM_QUANTUM]


class _FakeHardware(QuantumBackend):
    """Test double that advertises hardware support. It executes nothing."""

    def __init__(self, num_qubits: int = 27, available: bool = True) -> None:
        self.num_qubits = num_qubits
        self.available = available

    @property
    def name(self) -> str:
        return "fake-hardware"

    @property
    def backend_info(self) -> BackendInfo:
        return BackendInfo(
            name=self.name,
            backend_type=QuantumBackendType.QISKIT_RUNTIME,
            status=BackendStatus.HEALTHY if self.available else BackendStatus.UNAVAILABLE,
            num_qubits=self.num_qubits,
            supports_simulation=False,
            supports_hardware=True,
        )

    def is_available(self) -> bool:
        return self.available

    async def execute_circuit(self, circuit: Any, shots: int = 1024, **kwargs: Any) -> CircuitResult:
        raise NotImplementedError

    def transpile(self, circuit: Any, optimization_level: int = 1, **kwargs: Any) -> Any:
        return circuit


def _bell_like() -> dict[str, Any]:
    return {
        "num_qubits": 3,
        "gates": [{"type": "h", "qubits": [i], "params": []} for i in range(3)],
        "measurements": [0, 1, 2],
    }


# ── Q-F1: no silent hardware-to-simulator fallback ──────────────────


@pytest.mark.parametrize("backend_type", HARDWARE_TYPES)
def test_hardware_config_never_falls_back_to_a_simulator(backend_type):
    manager = BackendManager(QuantumBackendConfig(backend_type=backend_type))
    manager.register_backend(LocalSimulatorBackend())

    with pytest.raises(BackendNotAvailableError, match="hardware"):
        manager.get_active_or_fallback()


def test_unavailable_active_hardware_is_not_replaced_by_a_simulator():
    manager = BackendManager()
    manager.register_backend(_FakeHardware(available=False))
    manager.register_backend(LocalSimulatorBackend())
    manager.set_active_backend("fake-hardware")
    manager.set_fallback_order(["local-simulator"])

    with pytest.raises(BackendNotAvailableError, match="hardware"):
        manager.get_active_or_fallback()
    assert manager.active_backend is not None
    assert manager.active_backend.name == "fake-hardware"


def test_explicit_hardware_requirement_rejects_an_active_simulator():
    manager = BackendManager()
    manager.create_default_backend()

    with pytest.raises(BackendNotAvailableError, match="hardware"):
        manager.get_active_or_fallback(require_hardware=True)


def test_hardware_request_selects_available_hardware():
    manager = BackendManager(QuantumBackendConfig(backend_type=QuantumBackendType.IBM_QUANTUM))
    manager.register_backend(LocalSimulatorBackend())
    manager.register_backend(_FakeHardware())
    manager.set_active_backend("local-simulator")

    assert manager.get_active_or_fallback().name == "fake-hardware"


def test_simulator_fallback_is_logged_as_a_warning():
    down = LocalSimulatorBackend()
    down.set_availability(False)
    manager = BackendManager()
    manager.register_backend(down)
    manager.set_active_backend(down.name)
    other = LocalSimulatorBackend()
    manager._backends["other-simulator"] = other

    with capture_logs() as logs:
        assert manager.get_active_or_fallback() is other

    assert any(entry["log_level"] == "warning" for entry in logs)


# ── Q-F2: needs_hardware=True never yields a simulator ──────────────


def test_needs_hardware_never_returns_a_simulator():
    manager = BackendManager()
    manager.create_default_backend()

    with pytest.raises(CircuitExecutionError, match="hardware"):
        CircuitExecutor(manager).get_backend_for_model(3, needs_hardware=True)


def test_needs_hardware_rejects_hardware_that_is_too_small():
    manager = BackendManager()
    manager.create_default_backend()
    manager.register_backend(_FakeHardware(num_qubits=2))

    with pytest.raises(CircuitExecutionError, match="qubits"):
        CircuitExecutor(manager).get_backend_for_model(3, needs_hardware=True)


def test_never_returns_a_backend_with_too_few_qubits():
    manager = BackendManager()
    manager.create_default_backend()

    with pytest.raises(CircuitExecutionError, match="qubits"):
        CircuitExecutor(manager).get_backend_for_model(50)


def test_needs_hardware_returns_suitable_hardware():
    manager = BackendManager()
    manager.create_default_backend()
    manager.register_backend(_FakeHardware())

    backend = CircuitExecutor(manager).get_backend_for_model(3, needs_hardware=True)

    assert backend.name == "fake-hardware"


def test_hardware_config_applies_to_model_selection():
    manager = BackendManager(QuantumBackendConfig(backend_type=QuantumBackendType.QISKIT_RUNTIME))
    manager.register_backend(LocalSimulatorBackend())

    with pytest.raises(CircuitExecutionError, match="hardware"):
        CircuitExecutor(manager).get_backend_for_model(3)


# ── Q-F3: invalid circuits fail explicitly ──────────────────────────


@pytest.mark.parametrize(
    "circuit",
    [
        pytest.param(object(), id="unknown-object"),
        pytest.param(types.SimpleNamespace(num_qubits=2, gates=[]), id="object-with-dict"),
        pytest.param(None, id="none"),
        pytest.param("h q[0];", id="string"),
        pytest.param({}, id="empty-dict"),
        pytest.param({"gates": []}, id="no-num-qubits"),
        pytest.param({"num_qubits": 2}, id="no-gates-key"),
        pytest.param({"num_qubits": 0, "gates": []}, id="zero-qubits"),
        pytest.param({"num_qubits": "2", "gates": []}, id="non-int-qubits"),
        pytest.param({"num_qubits": 2, "gates": "h"}, id="gates-not-a-list"),
        pytest.param({"num_qubits": 2, "gates": ["h"]}, id="gate-not-a-dict"),
        pytest.param({"num_qubits": 2, "gates": [{"qubits": [0]}]}, id="gate-no-type"),
        pytest.param({"num_qubits": 2, "gates": [{"type": "h"}]}, id="gate-no-qubits"),
        pytest.param(
            {"num_qubits": 2, "gates": [{"type": "toffoli", "qubits": [0]}]}, id="unknown-gate"
        ),
        pytest.param(
            {"num_qubits": 2, "gates": [{"type": "cx", "qubits": [0]}]}, id="wrong-arity"
        ),
        pytest.param(
            {"num_qubits": 2, "gates": [{"type": "cx", "qubits": [1, 1]}]}, id="repeated-qubit"
        ),
        pytest.param(
            {"num_qubits": 2, "gates": [{"type": "x", "qubits": [2]}]}, id="qubit-too-high"
        ),
        pytest.param(
            {"num_qubits": 2, "gates": [{"type": "cz", "qubits": [0, -1]}]}, id="negative-qubit"
        ),
        pytest.param(
            {"num_qubits": 2, "gates": [{"type": "ry", "qubits": [0]}]}, id="missing-angle"
        ),
        pytest.param(
            {"num_qubits": 2, "gates": [], "measurements": [5]}, id="bad-measurement"
        ),
    ],
)
async def test_invalid_circuit_raises_instead_of_returning_a_result(circuit):
    from q_guardian.quantum.exceptions import InvalidCircuitError

    simulator = LocalSimulatorBackend(num_qubits=2)

    with pytest.raises(InvalidCircuitError):
        await simulator.execute_circuit(circuit, shots=16)
    assert simulator.health()["available"] is True


async def test_unknown_gate_added_to_a_local_circuit_raises():
    from q_guardian.quantum.exceptions import InvalidCircuitError

    simulator = LocalSimulatorBackend(num_qubits=1)
    circuit = simulator.create_circuit()
    circuit.add_gate("sdg", [0])

    with pytest.raises(InvalidCircuitError, match="sdg"):
        await simulator.execute_circuit(circuit, shots=16)


async def test_invalid_circuit_error_survives_the_executor():
    from q_guardian.quantum.exceptions import InvalidCircuitError

    manager = BackendManager()
    manager.create_default_backend()

    with pytest.raises(InvalidCircuitError):
        await CircuitExecutor(manager).execute(object())


async def test_empty_gate_list_remains_a_valid_circuit():
    result = await LocalSimulatorBackend(num_qubits=2).execute_circuit(
        {"num_qubits": 2, "gates": []}, shots=16
    )

    assert result.counts == {"00": 16}


# ── Q-F4: configured seeds are respected ────────────────────────────


async def test_same_circuit_and_seed_reproduce_across_instances():
    first = await LocalSimulatorBackend(seed=7).execute_circuit(_bell_like(), shots=2048)
    second = await LocalSimulatorBackend(seed=7).execute_circuit(_bell_like(), shots=2048)

    assert first.counts == second.counts


async def test_same_circuit_and_seed_reproduce_on_one_instance():
    simulator = LocalSimulatorBackend(seed=7)

    first = await simulator.execute_circuit(_bell_like(), shots=2048)
    second = await simulator.execute_circuit(_bell_like(), shots=2048)

    assert first.counts == second.counts
    assert first.metadata["seed"] == 7


async def test_different_seeds_sample_differently():
    first = await LocalSimulatorBackend(seed=7).execute_circuit(_bell_like(), shots=2048)
    second = await LocalSimulatorBackend(seed=8).execute_circuit(_bell_like(), shots=2048)

    assert first.counts != second.counts


async def test_configured_seed_reaches_the_default_backend():
    async def run() -> dict[str, int]:
        backend = BackendManager(QuantumBackendConfig(seed=11)).create_default_backend()
        return (await backend.execute_circuit(_bell_like(), shots=2048)).counts

    assert await run() == await run()


async def test_unseeded_simulator_still_samples_randomly():
    simulator = LocalSimulatorBackend()

    runs = [
        (await simulator.execute_circuit(_bell_like(), shots=2048)).counts for _ in range(3)
    ]

    assert not (runs[0] == runs[1] == runs[2])


async def test_configured_seed_is_passed_to_aer(monkeypatch):
    seen: dict[str, Any] = {}

    class _Backend:
        def run(self, circuit: Any, **kwargs: Any) -> Any:
            seen.update(kwargs)
            result = types.SimpleNamespace(get_counts=lambda _c: {"0": kwargs["shots"]})
            return types.SimpleNamespace(result=lambda: result, job_id=lambda: "job")

    fake = types.ModuleType("qiskit")
    fake.transpile = lambda circuit, backend, **kwargs: circuit  # type: ignore[attr-defined]
    monkeypatch.setitem(sys.modules, "qiskit", fake)
    aer = QiskitAerBackend(QuantumBackendConfig(seed=5))
    aer._backend, aer._available = _Backend(), True

    # A circuit-shaped stand-in: Phase 7 resource limits refuse objects without a width.
    circuit = types.SimpleNamespace(num_qubits=2, size=lambda: 2)
    await aer.execute_circuit(circuit, shots=4)

    assert seen["seed_simulator"] == 5


# ── Q-F5: the configured backend_type is respected ──────────────────


class _Context:
    pass


async def _initialized(backend_type: QuantumBackendType) -> QuantumAnalysisPlugin:
    config = QuantumConfig(enabled=True, backend=QuantumBackendConfig(backend_type=backend_type))
    plugin = QuantumAnalysisPlugin(config)
    await plugin.initialize(_Context())  # type: ignore[arg-type]
    return plugin


@pytest.mark.parametrize("backend_type", HARDWARE_TYPES)
async def test_plugin_never_substitutes_a_simulator_for_hardware(backend_type, monkeypatch):
    monkeypatch.setitem(sys.modules, "qiskit_ibm_runtime", None)  # SDK unavailable
    plugin = await _initialized(backend_type)

    assert plugin.backend_manager.list_backends() == ["qiskit-runtime"]
    assert plugin.health()["status"] == "unhealthy"
    with pytest.raises(BackendNotAvailableError):
        await plugin.executor.execute(_bell_like())


async def test_plugin_does_not_substitute_a_simulator_for_aer(monkeypatch):
    monkeypatch.setitem(sys.modules, "qiskit_aer", None)
    plugin = await _initialized(QuantumBackendType.QISKIT_AER)

    assert plugin.backend_manager.list_backends() == ["qiskit-aer"]
    assert plugin.health()["status"] == "unhealthy"


@pytest.mark.parametrize(
    "backend_type",
    [QuantumBackendType.CUDAQ, QuantumBackendType.CUSTOM],
)
async def test_plugin_rejects_types_without_an_adapter(backend_type):
    with pytest.raises(BackendNotAvailableError, match=backend_type.value):
        await _initialized(backend_type)


@pytest.mark.parametrize(
    "backend_type", [QuantumBackendType.SIMULATOR, QuantumBackendType.LOCAL]
)
async def test_plugin_creates_the_local_simulator_when_asked(backend_type):
    plugin = await _initialized(backend_type)

    assert plugin.backend_manager.list_backends() == ["local-simulator"]
    assert plugin.health()["status"] == "healthy"


# ── Q-F6: provider secrets never serialise ──────────────────────────

SECRETS = {
    "token": "SENTINEL-token-1",
    "instance": "SENTINEL-crn-2",
    "url": "https://user:SENTINEL-pass-3@example.invalid",
    "nested": {"api_key": "SENTINEL-key-4"},
    "headers": ["SENTINEL-header-5"],
}


def _secret_config() -> QuantumConfig:
    return QuantumConfig(
        ibm_token="SENTINEL-top-6",
        backend=QuantumBackendConfig(
            provider_options={**SECRETS, "backend": "ibm_brisbane"},
            api_token="SENTINEL-extra-7",
        ),
        training={"credentials": {"value": "SENTINEL-training-8"}},
        fusion={"bayesian": {"secret": "SENTINEL-deep-9"}},
    )


def test_plugin_configuration_never_serialises_secrets():
    plugin = QuantumAnalysisPlugin(_secret_config())

    serialised = json.dumps(plugin.configuration(), default=str)

    assert "SENTINEL" not in serialised


def test_plugin_configuration_keeps_non_sensitive_values_and_option_names():
    config = _secret_config()

    dumped = QuantumAnalysisPlugin(config).configuration()

    assert dumped["backend"]["provider_options"]["backend"] == "ibm_brisbane"
    assert set(dumped["backend"]["provider_options"]) == {*SECRETS, "backend"}
    assert dumped["backend"]["num_qubits"] == 5
    # Redaction must not mutate the live configuration.
    assert config.backend.provider_options["token"] == "SENTINEL-token-1"


def test_config_repr_does_not_expose_provider_options():
    config = QuantumBackendConfig(provider_options={"token": "SENTINEL-repr"})

    assert "SENTINEL" not in repr(config)


def test_runtime_init_failure_does_not_log_the_token(monkeypatch):
    def _service(**kwargs: Any) -> Any:
        raise RuntimeError(f"rejected token {kwargs['token']}")

    fake = types.ModuleType("qiskit_ibm_runtime")
    fake.QiskitRuntimeService = _service  # type: ignore[attr-defined]
    monkeypatch.setitem(sys.modules, "qiskit_ibm_runtime", fake)

    with capture_logs() as logs:
        backend = QiskitRuntimeBackend(token="SENTINEL-log")

    assert backend.is_available() is False
    failures = [e for e in logs if e["event"] == "qiskit_runtime_init_error"]
    assert failures
    assert "SENTINEL" not in repr(logs)
    # exc_info would render the vendor exception, token included.
    assert not failures[0].get("exc_info")


async def test_local_simulator_refuses_circuits_that_would_exhaust_memory_or_cpu() -> None:
    from q_guardian.quantum.backends.simulator import (
        MAX_SIMULATOR_GATES,
        MAX_SIMULATOR_QUBITS,
        LocalSimulatorBackend,
    )
    from q_guardian.quantum.exceptions import InvalidCircuitError

    sim = LocalSimulatorBackend()
    with pytest.raises(InvalidCircuitError):  # 2**40 amplitudes would be ~16 TiB
        await sim.execute_circuit({"num_qubits": 40, "gates": []}, shots=1)
    with pytest.raises(InvalidCircuitError):
        await sim.execute_circuit(
            {"num_qubits": 1, "gates": [{"type": "h", "qubits": [0], "params": []}] * (MAX_SIMULATOR_GATES + 1)},
            shots=1,
        )
    ok = await sim.execute_circuit({"num_qubits": MAX_SIMULATOR_QUBITS - 14, "gates": []}, shots=4)
    assert sum(ok.counts.values()) == 4


async def test_resource_limits_cannot_be_bypassed_through_alternate_construction_paths() -> None:
    from q_guardian.quantum.backends.pennylane_backend import PennyLaneBackend
    from q_guardian.quantum.backends.simulator import LocalSimulatorBackend, _LocalCircuit
    from q_guardian.quantum.config import QuantumBackendConfig
    from q_guardian.quantum.exceptions import InvalidCircuitError

    sim = LocalSimulatorBackend()
    with pytest.raises(InvalidCircuitError):  # a prebuilt internal circuit object
        await sim.execute_circuit(_LocalCircuit(40), shots=1)
    with pytest.raises(InvalidCircuitError):  # the backend's own factory
        await sim.execute_circuit(sim.create_circuit(40), shots=1)
    job = await sim.submit_circuit({"num_qubits": 40, "gates": []}, shots=1)  # job API
    with pytest.raises(InvalidCircuitError):
        await sim.job_result(job)

    pl_importable = __import__("importlib.util").util.find_spec("pennylane") is not None
    if pl_importable:
        pl = PennyLaneBackend(QuantumBackendConfig(num_qubits=100))
        with pytest.raises(InvalidCircuitError):
            await pl.execute_circuit({"num_qubits": 40, "gates": []}, shots=1)
        job = await pl.submit_circuit({"num_qubits": 40, "gates": []}, shots=1)
        with pytest.raises(InvalidCircuitError):
            await pl.job_result(job)
