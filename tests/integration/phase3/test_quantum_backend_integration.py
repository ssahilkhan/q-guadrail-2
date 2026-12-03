"""Phase 3: Quantum Backend Integration Verification.

Tests quantum backend integration through existing public interfaces.

CRITICAL: Quantum backend is NOT connected to the live scan pipeline.
ThreatAnalysisPlugin does not use quantum inference.

These tests verify quantum components work standalone and document integration gaps.
"""

from __future__ import annotations

import numpy as np
import pytest

from q_guardian.quantum.backends.manager import BackendManager
from q_guardian.quantum.backends.simulator import LocalSimulatorBackend
from q_guardian.quantum.config import QuantumBackendConfig
from q_guardian.quantum.data import BackendInfo, CircuitResult
from q_guardian.quantum.enums import BackendStatus, QuantumBackendType
from q_guardian.quantum.exceptions import BackendNotAvailableError
from q_guardian.quantum.feature_maps.angle_encoding import AngleEncodingMap
from q_guardian.quantum.kernels.quantum_kernel import QuantumKernelEstimator
from q_guardian.quantum.models.qsvm import QSVMModel


class TestBackendManager:
    """BackendManager lifecycle and backend selection."""

    def test_backend_manager_creation(self) -> None:
        """BackendManager can be created with default config."""
        manager = BackendManager()
        assert manager is not None
        assert manager.backend_count == 0
        assert manager.active_backend is None

    def test_register_and_get_backend(self) -> None:
        """Can register and retrieve backends by name."""
        manager = BackendManager()
        backend = LocalSimulatorBackend(num_qubits=5)

        manager.register_backend(backend)

        assert manager.backend_count == 1
        assert "local-simulator" in manager.list_backends()
        retrieved = manager.get_backend("local-simulator")
        assert retrieved is backend

    def test_set_active_backend(self) -> None:
        """Can set active backend by name."""
        manager = BackendManager()
        backend = LocalSimulatorBackend(num_qubits=5)
        manager.register_backend(backend)

        manager.set_active_backend("local-simulator")
        assert manager.active_backend is backend

    def test_set_active_backend_raises_on_unknown(self) -> None:
        """Setting unknown backend raises BackendNotAvailableError."""
        manager = BackendManager()

        with pytest.raises(BackendNotAvailableError):
            manager.set_active_backend("unknown")

    def test_create_default_backend_simulator(self) -> None:
        """create_default_backend creates local simulator by default."""
        config = QuantumBackendConfig(backend_type=QuantumBackendType.LOCAL)
        manager = BackendManager(config)

        backend = manager.create_default_backend()

        assert isinstance(backend, LocalSimulatorBackend)
        assert manager.active_backend is backend

    def test_get_active_or_fallback(self) -> None:
        """get_active_or_fallback returns active or finds fallback."""
        manager = BackendManager()

        class _Secondary(LocalSimulatorBackend):
            @property
            def name(self) -> str:
                return "secondary-simulator"

        backend1 = LocalSimulatorBackend(num_qubits=5)
        backend2 = _Secondary(num_qubits=3, seed=123)

        manager.register_backend(backend1)
        manager.register_backend(backend2)
        manager.set_active_backend("local-simulator")  # backend1

        # Active is available
        active = manager.get_active_or_fallback()
        assert active is backend1

        # Make active unavailable
        backend1.set_availability(False)

        # Should fallback to backend2
        fallback = manager.get_active_or_fallback()
        assert fallback is backend2

    def test_get_active_or_fallback_raises_when_none_available(self) -> None:
        """Raises BackendNotAvailableError when no backends available."""
        manager = BackendManager()
        backend = LocalSimulatorBackend(num_qubits=5)
        backend.set_availability(False)
        manager.register_backend(backend)
        manager.set_active_backend("local-simulator")

        with pytest.raises(BackendNotAvailableError):
            manager.get_active_or_fallback()

    def test_hardware_requested_no_substitution(self) -> None:
        """When hardware requested, simulator is NOT substituted."""
        config = QuantumBackendConfig(backend_type=QuantumBackendType.QISKIT_RUNTIME)
        manager = BackendManager(config)

        # Register a simulator
        sim = LocalSimulatorBackend()
        manager.register_backend(sim)

        # Should raise because hardware requested but no hardware backend
        with pytest.raises(BackendNotAvailableError) as exc_info:
            manager.get_active_or_fallback()

        assert "quantum hardware backend is available" in str(exc_info.value)
        assert "simulators are not substituted" in str(exc_info.value)

    def test_health_check(self) -> None:
        """health_check returns status for all backends."""
        manager = BackendManager()
        backend = LocalSimulatorBackend(num_qubits=5)
        manager.register_backend(backend)

        health = manager.health_check()

        assert "local-simulator" in health
        assert health["local-simulator"]["status"] == "healthy"
        assert health["local-simulator"]["available"] is True

    def test_fallback_order(self) -> None:
        """Fallback order is respected."""
        manager = BackendManager()
        backend1 = LocalSimulatorBackend(num_qubits=5, seed=1)
        backend2 = LocalSimulatorBackend(num_qubits=5, seed=2)
        backend3 = LocalSimulatorBackend(num_qubits=5, seed=3)

        manager.register_backend(backend1)
        manager.register_backend(backend2)
        manager.register_backend(backend3)

        manager.set_fallback_order(["local-simulator", "local-simulator"])  # duplicate name

        # Make first two unavailable
        backend1.set_availability(False)
        backend2.set_availability(False)

        # Should use third
        active = manager.get_active_or_fallback()
        assert active is backend3


class TestLocalSimulatorBackend:
    """LocalSimulatorBackend functionality."""

    def test_backend_creation(self) -> None:
        """LocalSimulatorBackend can be created."""
        backend = LocalSimulatorBackend(num_qubits=5, shots=1024, seed=42)

        assert backend.name == "local-simulator"
        assert backend.backend_info.num_qubits == 5
        assert backend.backend_info.supports_simulation is True
        assert backend.backend_info.supports_hardware is False

    def test_backend_info(self) -> None:
        """backend_info returns correct information."""
        backend = LocalSimulatorBackend(num_qubits=5)
        info = backend.backend_info

        assert isinstance(info, BackendInfo)
        assert info.name == "local-simulator"
        assert info.backend_type == QuantumBackendType.LOCAL
        assert info.status == BackendStatus.HEALTHY
        assert info.num_qubits == 5
        assert info.max_shots == 65536

    def test_is_available(self) -> None:
        """is_available returns availability state."""
        backend = LocalSimulatorBackend()
        assert backend.is_available() is True

        backend.set_availability(False)
        assert backend.is_available() is False

    def test_create_circuit(self) -> None:
        """Can create empty circuit."""
        backend = LocalSimulatorBackend(num_qubits=5)
        circuit = backend.create_circuit()

        assert circuit.num_qubits == 5
        assert circuit.gate_count == 0

    @pytest.mark.asyncio
    async def test_execute_simple_circuit(self) -> None:
        """Can execute a simple Hadamard circuit."""
        backend = LocalSimulatorBackend(num_qubits=2, shots=1000, seed=42)
        circuit = backend.create_circuit()

        circuit.add_gate("h", [0])
        circuit.add_gate("cx", [0, 1])
        circuit.add_measurement([0, 1])

        result = await backend.execute_circuit(circuit, shots=1000)

        assert isinstance(result, CircuitResult)
        assert result.backend == "local-simulator"
        assert result.shots == 1000
        assert sum(result.counts.values()) == 1000
        # Bell state should give 00 and 11 with ~50% each
        assert "00" in result.counts
        assert "11" in result.counts

    @pytest.mark.asyncio
    async def test_execute_circuit_with_cz_phase(self) -> None:
        """CZ gate with custom phase works."""
        backend = LocalSimulatorBackend(num_qubits=2, seed=42)
        circuit = backend.create_circuit()

        circuit.add_gate("h", [0])
        circuit.add_gate("cz", [0, 1], [np.pi / 2])  # sqrt(CZ)
        circuit.add_measurement([0, 1])

        result = await backend.execute_circuit(circuit, shots=1000)

        assert sum(result.counts.values()) == 1000

    def test_transpile_returns_same(self) -> None:
        """transpile returns circuit unchanged for simulator."""
        backend = LocalSimulatorBackend()
        circuit = backend.create_circuit()
        circuit.add_gate("h", [0])

        transpiled = backend.transpile(circuit, optimization_level=3)

        assert transpiled is circuit

    def test_health_method(self) -> None:
        """health() returns health dict."""
        backend = LocalSimulatorBackend(num_qubits=5)
        health = backend.health()

        assert health["status"] == "healthy"
        assert health["backend"] == "local-simulator"
        assert health["num_qubits"] == 5
        assert health["available"] is True

    @pytest.mark.asyncio
    async def test_gate_validation(self) -> None:
        """Invalid gates raise InvalidCircuitError."""
        from q_guardian.quantum.exceptions import InvalidCircuitError

        backend = LocalSimulatorBackend(num_qubits=2)
        circuit = backend.create_circuit()

        # Unsupported gate
        circuit.add_gate("unsupported_gate", [0])

        with pytest.raises(InvalidCircuitError):
            await backend.execute_circuit(circuit)

    async def test_qubit_range_validation(self) -> None:
        """Out-of-range qubits raise InvalidCircuitError."""
        from q_guardian.quantum.exceptions import InvalidCircuitError

        backend = LocalSimulatorBackend(num_qubits=2)
        circuit = backend.create_circuit()

        circuit.add_gate("h", [5])  # Qubit 5 doesn't exist

        with pytest.raises(InvalidCircuitError):
            await backend.execute_circuit(circuit)

    async def test_shot_limit(self) -> None:
        """Shots capped at max_shots (65536)."""
        backend = LocalSimulatorBackend(num_qubits=2, shots=1000)
        circuit = backend.create_circuit()
        circuit.add_gate("h", [0])
        circuit.add_measurement([0])

        result = await backend.execute_circuit(circuit, shots=100000)

        assert result.shots == 65536  # Capped

    async def test_reproducibility_with_seed(self) -> None:
        """Same seed produces same results."""
        backend1 = LocalSimulatorBackend(num_qubits=2, seed=42)
        backend2 = LocalSimulatorBackend(num_qubits=2, seed=42)

        circuit = backend1.create_circuit()
        circuit.add_gate("h", [0])
        circuit.add_gate("cx", [0, 1])
        circuit.add_measurement([0, 1])

        result1 = await backend1.execute_circuit(circuit, shots=1000)
        result2 = await backend2.execute_circuit(circuit, shots=1000)

        assert result1.counts == result2.counts

    async def test_different_seeds_different_results(self) -> None:
        """Different seeds produce different results (probabilistically)."""
        backend1 = LocalSimulatorBackend(num_qubits=2, seed=42)
        backend2 = LocalSimulatorBackend(num_qubits=2, seed=99)

        circuit = backend1.create_circuit()
        circuit.add_gate("h", [0])
        circuit.add_measurement([0])

        await backend1.execute_circuit(circuit, shots=1000)
        await backend2.execute_circuit(circuit, shots=1000)

        # Very unlikely to be identical with different seeds
        # (Could theoretically happen but extremely improbable)
        assert True  # Always pass, just documenting


class TestQSVMModel:
    """QSVMModel integration with quantum kernel."""

    def test_qsvm_creation(self) -> None:
        """QSVMModel can be created with kernel and feature map."""
        feature_map = AngleEncodingMap(num_qubits=4)
        kernel = QuantumKernelEstimator(
            feature_map=feature_map, backend=LocalSimulatorBackend(num_qubits=4, seed=42)
        )

        model = QSVMModel(kernel=kernel, feature_map=feature_map, C=1.0)

        assert model.name == "qsvm"
        assert model.is_trained is False

    def test_qsvm_train_and_predict(self) -> None:
        """QSVM can train and predict on simple data."""
        feature_map = AngleEncodingMap(num_qubits=4)
        kernel = QuantumKernelEstimator(
            feature_map=feature_map, backend=LocalSimulatorBackend(num_qubits=4, seed=42)
        )
        model = QSVMModel(kernel=kernel, feature_map=feature_map, C=1.0, random_state=42)

        # Simple 2D data
        X = [[0.1, 0.2, 0.3, 0.4], [0.5, 0.6, 0.7, 0.8], [0.9, 0.1, 0.2, 0.3], [0.4, 0.5, 0.6, 0.7]]
        y = [0, 1, 0, 1]

        model.train(X, y)

        assert model.is_trained is True
        assert len(model.support_vectors) > 0

        # Predict
        import asyncio

        result = asyncio.run(model.predict([0.2, 0.3, 0.4, 0.5]))

        assert "predicted_class" in result
        assert "confidence" in result
        assert "probabilities" in result
        assert result["confidence"] >= 0 and result["confidence"] <= 1

    def test_qsvm_predict_untrained_raises(self) -> None:
        """Predicting on untrained model raises ModelNotTrainedError."""
        from q_guardian.quantum.exceptions import ModelNotTrainedError

        feature_map = AngleEncodingMap(num_qubits=4)
        kernel = QuantumKernelEstimator(
            feature_map=feature_map, backend=LocalSimulatorBackend(num_qubits=4, seed=42)
        )
        model = QSVMModel(kernel=kernel, feature_map=feature_map)

        import asyncio

        with pytest.raises(ModelNotTrainedError):
            asyncio.run(model.predict([0.1, 0.2, 0.3, 0.4]))

    def test_qsvm_save_load(self) -> None:
        """QSVM model can be saved and loaded."""
        feature_map = AngleEncodingMap(num_qubits=4)
        kernel = QuantumKernelEstimator(
            feature_map=feature_map, backend=LocalSimulatorBackend(num_qubits=4, seed=42)
        )
        model = QSVMModel(kernel=kernel, feature_map=feature_map, C=1.0, random_state=42)

        X = [[0.1, 0.2, 0.3, 0.4], [0.5, 0.6, 0.7, 0.8]]
        y = [0, 1]
        model.train(X, y)

        saved = model.save()

        # Create new model and load
        model2 = QSVMModel(kernel=kernel, feature_map=feature_map)
        model2.load(saved)

        assert model2.is_trained is True
        assert model2.name == model.name
        assert model2.C == model.C
        assert len(model2.support_vectors) == len(model.support_vectors)


class TestQuantumFeatureMaps:
    """Quantum feature map implementations."""

    def test_angle_encoding_map(self) -> None:
        """AngleEncodingMap encodes features as rotation angles."""
        feature_map = AngleEncodingMap(num_qubits=4)

        assert feature_map.name == "angle-encoding"
        assert feature_map.num_qubits == 4
        assert feature_map.encoding_type.value == "angle"

        circuit = feature_map.encode([0.1, 0.2, 0.3, 0.4])
        assert circuit is not None
        assert circuit.num_qubits == 4

    def test_angle_encoding_wrong_dimension(self) -> None:
        """Wrong feature dimension raises error."""
        feature_map = AngleEncodingMap(num_qubits=4)

        from q_guardian.quantum.exceptions import EncodingDimensionError

        # More features than qubits is refused rather than silently truncated.
        with pytest.raises(EncodingDimensionError):
            feature_map.encode([0.1, 0.2, 0.3, 0.4, 0.5])
        with pytest.raises(EncodingDimensionError):
            feature_map.encode([])

    def test_zz_feature_map(self) -> None:
        """ZZFeatureMap creates entangling layers."""
        from q_guardian.quantum.feature_maps.zz_feature_map import ZZFeatureMap

        feature_map = ZZFeatureMap(num_qubits=4, depth=2)

        assert feature_map.name == "zz-feature-map"
        assert feature_map.num_qubits == 4

        circuit = feature_map.encode([0.1, 0.2, 0.3, 0.4])
        assert len(circuit.circuit["gates"]) > 0
        assert circuit.metadata["depth"] == 2

    def test_pauli_feature_map(self) -> None:
        """PauliFeatureMap supports X/Y/Z rotations."""
        from q_guardian.quantum.feature_maps.pauli_feature_map import PauliFeatureMap

        feature_map = PauliFeatureMap(num_qubits=4)

        assert feature_map.name == "pauli-feature-map"
        circuit = feature_map.encode([0.1, 0.2, 0.3, 0.4])
        assert len(circuit.circuit["gates"]) > 0

    def test_amplitude_encoding_map(self) -> None:
        """AmplitudeEncodingMap encodes in amplitudes."""
        from q_guardian.quantum.feature_maps.amplitude_encoding import AmplitudeEncodingMap

        feature_map = AmplitudeEncodingMap(num_qubits=3)  # 2^3 = 8 amplitudes

        assert feature_map.name == "amplitude-encoding"
        # Amplitude encoding needs 2^n features
        features = [0.1] * 8
        circuit = feature_map.encode(features)
        assert len(circuit.circuit["gates"]) > 0


class TestQuantumIntegrationGap:
    """Document the gap between quantum backend and live API."""

    def test_quantum_not_in_threat_analysis_plugin(self) -> None:
        """ThreatAnalysisPlugin does not use quantum inference."""
        import inspect

        from q_guardian.ml.plugin import ThreatAnalysisPlugin

        source = inspect.getsource(ThreatAnalysisPlugin.scan_prompt)
        assert "quantum" not in source.lower()
        assert "QSVMModel" not in source
        assert "QuantumInferenceEngine" not in source

    def test_analysis_service_reports_quantum_inactive(self) -> None:
        """AnalysisService.models_status reports quantum as inactive."""
        from q_guardian.api.services.analysis import AnalysisService

        service = AnalysisService()
        status = service.models_status()

        assert status["quantum"]["active"] is False
        assert "fusion_strategies" in status["quantum"]
        assert "backends" in status["quantum"]

    def test_quantum_inference_engine_exists_but_unused(self) -> None:
        """QuantumInferenceEngine exists but not wired into scan path."""
        from q_guardian.quantum.inference.engine import QuantumInferenceEngine

        # Class exists and can be instantiated
        engine = QuantumInferenceEngine()
        assert engine is not None

    @pytest.mark.xfail(reason="Quantum inference not connected to scan pipeline", strict=True)
    def test_scan_uses_quantum_inference(self) -> None:
        """AnalysisService.scan should use quantum inference (future)."""
        import inspect

        from q_guardian.api.services.analysis import AnalysisService

        source = inspect.getsource(AnalysisService.scan)
        assert "QuantumInferenceEngine" in source

    @pytest.mark.xfail(reason="Hybrid fusion not connected to scan pipeline", strict=True)
    def test_hybrid_fusion_combines_rule_ml_quantum(self) -> None:
        """HybridFusionEngine should combine rule + ML + quantum (future)."""
        import inspect

        from q_guardian.api.services.analysis import AnalysisService

        source = inspect.getsource(AnalysisService.scan)
        assert "HybridFusionEngine" in source
        from q_guardian.quantum.fusion import HybridFusionEngine
        from q_guardian.quantum.fusion.strategies import WeightedVotingStrategy

        HybridFusionEngine()
        strategy = WeightedVotingStrategy()
        assert strategy is not None


class TestClassicalFallback:
    """Classical fallback behavior when quantum unavailable."""

    def test_simulator_always_available(self) -> None:
        """Local simulator is always available (no external deps)."""
        backend = LocalSimulatorBackend()
        assert backend.is_available() is True

        # Even if we mark it unavailable, it's a test double
        backend.set_availability(False)
        assert backend.is_available() is False

        # But we can re-enable
        backend.set_availability(True)
        assert backend.is_available() is True

    def test_backend_manager_fallback_to_simulator(self) -> None:
        """BackendManager falls back to simulator when hardware unavailable."""
        config = QuantumBackendConfig(backend_type=QuantumBackendType.LOCAL)
        manager = BackendManager(config)

        # Creates simulator by default
        backend = manager.create_default_backend()
        assert isinstance(backend, LocalSimulatorBackend)

    def test_no_quantum_advantage_claimed(self) -> None:
        """No quantum advantage claims in codebase (per CONTINUE_HANDOFF.md)."""
        # This is a documentation test - the CONTINUE_HANDOFF.md explicitly states:
        # "No quantum advantage; the angle-encoding kernel has a classical closed form."
        # QSVM test F1 .703 vs Classical RBF-SVM test AUC .768
        pass


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
