"""Tests for VQCModel (Variational Quantum Classifier)."""

from __future__ import annotations

import math

import numpy as np
import pytest

from q_guardian.quantum.backends.simulator import LocalSimulatorBackend
from q_guardian.quantum.exceptions import ModelNotTrainedError, TrainingError
from q_guardian.quantum.feature_maps.angle_encoding import AngleEncodingMap
from q_guardian.quantum.models.vqc import VQCModel


class TestVQCConstruction:
    def test_defaults(self) -> None:
        fm = AngleEncodingMap(num_qubits=2)
        backend = LocalSimulatorBackend(num_qubits=2, seed=42)
        vqc = VQCModel(feature_map=fm, backend=backend)
        assert vqc.name == "vqc"
        assert vqc.is_trained is False
        assert vqc.num_layers == 2
        assert vqc.theta is None

    def test_custom_params(self) -> None:
        fm = AngleEncodingMap(num_qubits=3)
        backend = LocalSimulatorBackend(num_qubits=3, seed=42)
        vqc = VQCModel(
            feature_map=fm,
            backend=backend,
            num_layers=3,
            name="my-vqc",
            version="2.0.0",
            max_iterations=50,
        )
        assert vqc.name == "my-vqc"
        assert vqc.version == "2.0.0"
        assert vqc.num_layers == 3
        assert vqc._max_iterations == 50

    def test_not_trained_initially(self) -> None:
        fm = AngleEncodingMap(num_qubits=2)
        backend = LocalSimulatorBackend(num_qubits=2, seed=42)
        vqc = VQCModel(feature_map=fm, backend=backend)
        assert vqc.is_trained is False


class TestVQCTraining:
    def setup_method(self) -> None:
        self.fm = AngleEncodingMap(num_qubits=2)
        self.backend = LocalSimulatorBackend(num_qubits=2, shots=2048, seed=42)
        self.x = [
            [0.0, 0.0],
            [0.1, 0.1],
            [math.pi, math.pi],
            [math.pi - 0.1, math.pi - 0.1],
        ]
        self.y = [0, 0, 1, 1]

    def test_train_basic(self) -> None:
        vqc = VQCModel(feature_map=self.fm, backend=self.backend, num_layers=2)
        vqc.train(self.x, self.y)
        assert vqc.is_trained is True
        assert vqc.theta is not None
        assert len(vqc.theta) > 0

    def test_train_empty_raises(self) -> None:
        vqc = VQCModel(feature_map=self.fm, backend=self.backend)
        with pytest.raises(TrainingError, match="empty"):
            vqc.train([], [])

    def test_train_no_labels_raises(self) -> None:
        vqc = VQCModel(feature_map=self.fm, backend=self.backend)
        with pytest.raises(TrainingError, match="labeled"):
            vqc.train([[0.1, 0.2]])

    def test_train_length_mismatch_raises(self) -> None:
        vqc = VQCModel(feature_map=self.fm, backend=self.backend)
        with pytest.raises(TrainingError, match="mismatch"):
            vqc.train([[0.1, 0.2], [0.3, 0.4]], [0])

    def test_training_time_recorded(self) -> None:
        vqc = VQCModel(feature_map=self.fm, backend=self.backend, num_layers=1)
        vqc.train(self.x, self.y)
        assert vqc._training_time_s > 0


class TestVQCPrediction:
    def setup_method(self) -> None:
        self.fm = AngleEncodingMap(num_qubits=2)
        self.backend = LocalSimulatorBackend(num_qubits=2, shots=2048, seed=42)
        self.x = [
            [0.0, 0.0],
            [0.1, 0.1],
            [math.pi, math.pi],
            [math.pi - 0.1, math.pi - 0.1],
        ]
        self.y = [0, 0, 1, 1]
        self.vqc = VQCModel(feature_map=self.fm, backend=self.backend, num_layers=2)
        self.vqc.train(self.x, self.y)

    async def _predict(self, features):
        return await self.vqc.predict(features)

    def test_predict_before_training_raises(self) -> None:
        import asyncio

        vqc = VQCModel(feature_map=self.fm, backend=self.backend)
        with pytest.raises(ModelNotTrainedError):
            asyncio.run(vqc.predict([0.1, 0.2]))

    def test_predict_returns_valid_output(self) -> None:
        import asyncio

        r = asyncio.run(self.vqc.predict(self.x[0]))
        assert "predicted_class" in r
        assert "confidence" in r
        assert "probabilities" in r
        assert r["predicted_class"] in ("0", "1")
        assert 0.0 <= r["confidence"] <= 1.0
        assert abs(sum(r["probabilities"].values()) - 1.0) < 1e-6

    def test_predict_probabilities_sum_to_one(self) -> None:
        import asyncio

        for xi in self.x:
            r = asyncio.run(self.vqc.predict(xi))
            total = sum(r["probabilities"].values())
            assert abs(total - 1.0) < 1e-6, f"probs sum={total} for {xi}"

    def test_predict_quantum(self) -> None:
        import asyncio

        r = asyncio.run(self.vqc.predict_quantum(self.x[0]))
        assert r.model_name == "vqc"
        assert 0.0 <= r.confidence <= 1.0
        assert r.predicted_class in ("0", "1")

    def test_predict_quantum_before_training_raises(self) -> None:
        import asyncio

        vqc = VQCModel(feature_map=self.fm, backend=self.backend)
        with pytest.raises(ModelNotTrainedError):
            asyncio.run(vqc.predict_quantum([0.1, 0.2]))


class TestVQCMulticlassUntrainedSubmodel:
    """A multiclass model must refuse to predict when a one-vs-rest sub-model has no parameters."""

    def setup_method(self) -> None:
        self.fm = AngleEncodingMap(num_qubits=2)
        self.backend = LocalSimulatorBackend(num_qubits=2, shots=512, seed=42)
        self.x = [
            [0.0, 0.0],
            [0.1, 0.1],
            [math.pi / 2, math.pi / 2],
            [math.pi / 2 + 0.1, math.pi / 2 + 0.1],
            [math.pi, math.pi],
            [math.pi - 0.1, math.pi - 0.1],
        ]
        self.y = [0, 0, 1, 1, 2, 2]
        self.vqc = VQCModel(
            feature_map=self.fm, backend=self.backend, num_layers=1, max_iterations=12
        )
        self.vqc.train(self.x, self.y)

    def test_trained_multiclass_model_still_predicts(self) -> None:
        import asyncio

        result = asyncio.run(self.vqc.predict(self.x[0]))

        assert result["predicted_class"] in ("0", "1", "2")
        assert set(result["probabilities"]) == {"0", "1", "2"}

    def test_submodel_without_parameters_raises_model_not_trained(self) -> None:
        import asyncio

        state = self.vqc.save()
        # A persisted sub-model that was never trained. (A sub-model marked trained but
        # lacking theta would be refitted on load, so it must be marked untrained too.)
        state["binary_models"]["1"]["theta"] = []
        state["binary_models"]["1"]["trained"] = False
        reloaded = VQCModel(
            feature_map=self.fm, backend=self.backend, num_layers=1, max_iterations=12
        )
        reloaded.load(state)
        assert reloaded.is_trained is True
        assert reloaded._binary_models[1].theta is None

        with pytest.raises(ModelNotTrainedError, match="class 1"):
            asyncio.run(reloaded.predict(self.x[0]))


class TestVQCSaveLoad:
    def test_save_load_roundtrip(self) -> None:
        fm = AngleEncodingMap(num_qubits=2)
        backend = LocalSimulatorBackend(num_qubits=2, shots=2048, seed=42)
        x = [[0.0, 0.0], [0.1, 0.1], [math.pi, math.pi], [math.pi - 0.1, math.pi - 0.1]]
        y = [0, 0, 1, 1]
        vqc = VQCModel(feature_map=fm, backend=backend, num_layers=2)
        vqc.train(x, y)

        state = vqc.save()
        assert state["trained"] is True
        assert len(state["theta"]) > 0
        assert state["num_layers"] == 2

        vqc2 = VQCModel(feature_map=fm, backend=backend, num_layers=2)
        assert vqc2.is_trained is False
        vqc2.load(state)
        assert vqc2.is_trained is True
        assert np.allclose(vqc2.theta, vqc.theta)

    def test_save_untrained(self) -> None:
        fm = AngleEncodingMap(num_qubits=2)
        backend = LocalSimulatorBackend(num_qubits=2, seed=42)
        vqc = VQCModel(feature_map=fm, backend=backend)
        state = vqc.save()
        assert state["trained"] is False
        assert state["theta"] == []

    def test_load_untrained_refits(self) -> None:
        # Legacy state with trained=True but no theta should refit on load
        fm = AngleEncodingMap(num_qubits=2)
        backend = LocalSimulatorBackend(num_qubits=2, shots=2048, seed=42)
        x = [[0.0, 0.0], [0.1, 0.1], [math.pi, math.pi], [math.pi - 0.1, math.pi - 0.1]]
        y = [0, 0, 1, 1]
        vqc = VQCModel(feature_map=fm, backend=backend, num_layers=2)
        vqc.train(x, y)
        state = vqc.save()
        # Remove theta to simulate legacy state
        del state["theta"]
        state["trained"] = True

        vqc2 = VQCModel(feature_map=fm, backend=backend, num_layers=2)
        vqc2.load(state)
        assert vqc2.is_trained is True
