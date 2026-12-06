"""Explicit scan backends: seed handling and the Aer no-transpile fast path.

Two release-blocker fixes are pinned here:

* ``with_backend`` builds the explicit backend with the *same seed* as the model's own backend,
  so an explicit ``local-simulator`` scan equals the default scan and repeats across processes;
* ``QiskitAerBackend`` submits circuits made only of Aer-native gates without transpiling them
  (transpiling cost about 140 ms per kernel call and made 311-support-vector scans exceed the
  20 s budget), and still transpiles anything else.
"""

from __future__ import annotations

import importlib.util
from types import SimpleNamespace

import pytest

from q_guardian.evaluation import scan_backends
from q_guardian.quantum.backends.simulator import LocalSimulatorBackend
from q_guardian.quantum.feature_maps.angle_encoding import AngleEncodingMap
from q_guardian.quantum.kernels.quantum_kernel import QuantumKernelEstimator

HAS_AER = importlib.util.find_spec("qiskit_aer") is not None
N_QUBITS = 3
SHOTS = 512
POINT_A = [0.3, 1.2, 2.7]
POINT_B = [1.1, 0.4, 2.0]


def _model(seed: int | None) -> SimpleNamespace:
    feature_map = AngleEncodingMap(num_qubits=N_QUBITS)
    backend = LocalSimulatorBackend(num_qubits=N_QUBITS, shots=SHOTS, seed=seed)
    kernel = QuantumKernelEstimator(feature_map=feature_map, backend=backend, shots=SHOTS)
    return SimpleNamespace(_kernel=kernel)


@pytest.fixture(autouse=True)
def _fresh_backend_cache() -> None:
    scan_backends._instances.clear()


class TestSeedHandling:
    def test_build_passes_the_seed_to_the_local_simulator(self) -> None:
        backend = scan_backends._build("local-simulator", 7, SHOTS, 123)
        assert backend._seed == 123

    def test_variant_inherits_the_models_backend_seed(self) -> None:
        variant = scan_backends.with_backend(_model(seed=42), "local-simulator")
        assert variant._kernel.backend._seed == 42

    def test_unseeded_source_model_stays_unseeded(self) -> None:
        variant = scan_backends.with_backend(_model(seed=None), "local-simulator")
        assert variant._kernel.backend._seed is None

    def test_explicit_local_simulator_equals_the_default_path(self) -> None:
        model = _model(seed=42)
        variant = scan_backends.with_backend(model, "local-simulator")
        assert variant._kernel.evaluate(POINT_A, POINT_B) == model._kernel.evaluate(
            POINT_A, POINT_B
        )

    def test_repeated_variants_agree_as_separate_processes_would(self) -> None:
        first = scan_backends.with_backend(_model(seed=42), "local-simulator")
        value = first._kernel.evaluate(POINT_A, POINT_B)
        scan_backends._instances.clear()  # a new process starts with no cached backends
        second = scan_backends.with_backend(_model(seed=42), "local-simulator")
        assert second._kernel.evaluate(POINT_A, POINT_B) == value

    def test_different_seeds_do_not_share_a_cached_backend(self) -> None:
        a = scan_backends.resolve_backend("local-simulator", 7, SHOTS, 1)
        b = scan_backends.resolve_backend("local-simulator", 7, SHOTS, 2)
        assert a is not b
        assert scan_backends.resolve_backend("local-simulator", 7, SHOTS, 1) is a

    def test_seeded_variant_does_not_modify_the_source_model(self) -> None:
        model = _model(seed=42)
        backend_before = model._kernel.backend
        scan_backends.with_backend(model, "local-simulator")
        assert model._kernel.backend is backend_before
        assert model._kernel.backend._seed == 42


@pytest.mark.skipif(not HAS_AER, reason="qiskit-aer is not installed")
class TestAerNativeFastPath:
    @staticmethod
    def _swap_test_circuit() -> dict:
        kernel = _model(seed=1)._kernel
        enc_a = kernel.feature_map.encode(POINT_A).circuit
        enc_b = kernel.feature_map.encode(POINT_B).circuit
        return kernel._build_kernel_circuit(enc_a, enc_b)

    @staticmethod
    def _aer(seed: int | None) -> object:
        from q_guardian.quantum.backends.qiskit_backend import QiskitAerBackend
        from q_guardian.quantum.config import QuantumBackendConfig

        backend = QiskitAerBackend(QuantumBackendConfig(num_qubits=2 * N_QUBITS + 1, seed=seed))
        assert backend.is_available()
        return backend

    def test_native_circuit_is_not_transpiled(self, monkeypatch: pytest.MonkeyPatch) -> None:
        import qiskit

        def _forbidden(*_a: object, **_k: object) -> None:
            raise AssertionError("a native-gate circuit must not be transpiled")

        monkeypatch.setattr(qiskit, "transpile", _forbidden)
        result = self._run(self._aer(seed=5), self._swap_test_circuit())
        assert abs(sum(result.probabilities.values()) - 1.0) < 1e-9

    def test_fast_path_gives_the_same_counts_as_transpiling(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        circuit = self._swap_test_circuit()
        fast = self._run(self._aer(seed=5), circuit)

        backend = self._aer(seed=5)
        monkeypatch.setattr(type(backend), "_runs_natively", lambda *_a, **_k: False)
        slow = self._run(backend, circuit)
        assert fast.counts == slow.counts

    def test_seeded_aer_repeats_exactly(self) -> None:
        circuit = self._swap_test_circuit()
        one = self._run(self._aer(seed=9), circuit)
        two = self._run(self._aer(seed=9), circuit)
        assert one.counts == two.counts

    def test_circuit_with_a_non_native_operation_is_still_transpiled(self) -> None:
        backend = self._aer(seed=5)
        stub = SimpleNamespace(
            data=[SimpleNamespace(operation=SimpleNamespace(name="not_a_native_gate"))]
        )
        assert backend._runs_natively(stub) is False

    def test_doubt_about_the_backend_means_transpile(self) -> None:
        backend = self._aer(seed=5)
        backend._backend = object()  # no configuration(): cannot prove the gates are native
        stub = SimpleNamespace(data=[SimpleNamespace(operation=SimpleNamespace(name="h"))])
        assert backend._runs_natively(stub) is False

    @staticmethod
    def _run(backend: object, circuit: dict) -> object:
        import asyncio

        return asyncio.run(backend.execute_circuit(circuit, shots=SHOTS))
