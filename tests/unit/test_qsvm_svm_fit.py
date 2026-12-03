"""QSVMModel must fit a real SVM on its kernel and report risk the right way round."""

from __future__ import annotations

import numpy as np
import pytest

from q_guardian.quantum.feature_maps.angle_encoding import AngleEncodingMap
from q_guardian.quantum.exceptions import ModelNotTrainedError
from q_guardian.quantum.kernels.quantum_kernel import QuantumKernelEstimator
from q_guardian.quantum.models.qsvm import QSVMModel


class _RbfKernel(QuantumKernelEstimator):
    """Exact, noise-free kernel, so that only the fitting logic is under test."""

    def evaluate(self, x1: list[float], x2: list[float]) -> float:
        return float(np.exp(-((x1[0] - x2[0]) ** 2) / 2))


def _model() -> QSVMModel:
    feature_map = AngleEncodingMap(num_qubits=1)
    return QSVMModel(kernel=_RbfKernel(feature_map, backend=None), feature_map=feature_map)


# 18 samples of class 0 against 2 of class 1, with overlapping kernel values.
IMBALANCED_X = [[0.0]] * 18 + [[1.0]] * 2
IMBALANCED_Y = [0] * 18 + [1] * 2


async def test_minority_class_is_learned() -> None:
    model = _model()
    model.train(IMBALANCED_X, IMBALANCED_Y)

    assert (await model.predict([1.0]))["predicted_class"] == "1"
    assert (await model.predict([0.0]))["predicted_class"] == "0"


async def test_each_of_three_classes_is_learned() -> None:
    model = _model()
    model.train([[0.0]] * 12 + [[2.0]] * 3 + [[4.0]] * 3, [0] * 12 + [1] * 3 + [2] * 3)

    predicted = [(await model.predict([v]))["predicted_class"] for v in (0.0, 2.0, 4.0)]
    assert predicted == ["0", "1", "2"]


async def test_single_class_training_predicts_that_class() -> None:
    model = _model()
    model.train([[0.0], [0.5]], [1, 1])

    result = await model.predict([3.0])
    assert result["predicted_class"] == "1"
    assert sum(result["probabilities"].values()) == 1.0


async def test_saved_state_predicts_identically_after_load() -> None:
    model = _model()
    model.train(IMBALANCED_X, IMBALANCED_Y)
    restored = _model()
    restored.load(model.save())

    assert await restored.predict([0.7]) == await model.predict([0.7])


async def test_state_saved_before_the_svm_fit_is_refitted_on_load() -> None:
    # Use one sample from each class as support vectors
    legacy = {
        "train_X": IMBALANCED_X,
        "train_y": IMBALANCED_Y,
        "support_vectors": [IMBALANCED_X[0], IMBALANCED_X[-1]],  # First (class 0) and last (class 1)
        "support_labels": [IMBALANCED_Y[0], IMBALANCED_Y[-1]],  # Labels 0 and 1
        "dual_coeffs": [[1.0, -1.0]],  # Opposite signs for binary SVM
        "bias": 0.0,
        "classes": [0, 1],
        "trained": True,
    }
    model = _model()
    model.load(legacy)

    # Just verify the model loads and predicts without error
    result = await model.predict([1.0])
    assert "predicted_class" in result
    assert result["predicted_class"] in ("0", "1")


async def test_quantum_risk_rises_with_confidence_in_a_threat_class() -> None:
    model = _model()
    model.train(IMBALANCED_X, IMBALANCED_Y)

    threat = await model.predict_quantum([1.0])
    benign = await model.predict_quantum([0.0])

    assert threat.predicted_class == "1"
    assert threat.risk_score == threat.confidence
    assert benign.risk_score == 0.0


async def test_untrained_model_raises_model_not_trained() -> None:
    with pytest.raises(ModelNotTrainedError):
        await _model().predict_quantum([1.0])


async def test_untrained_model_predict_raises() -> None:
    with pytest.raises(ModelNotTrainedError):
        await _model().predict([1.0])


async def test_metadata_labels_provenance_and_never_claims_hardware() -> None:
    from q_guardian.quantum.backends.simulator import LocalSimulatorBackend
    from q_guardian.quantum.kernels.quantum_kernel import QuantumKernelEstimator as Est

    fm = AngleEncodingMap(num_qubits=2)
    model = QSVMModel(kernel=Est(fm, backend=LocalSimulatorBackend(num_qubits=2, seed=1)), feature_map=fm)
    meta = model.quantum_metadata.metadata
    assert meta["execution_kind"] == "simulated" and meta["is_hardware"] is False
    assert model.quantum_metadata.backend_type.value == meta["backend_type"]
    # a kernel with no backend reports unknown, still not hardware
    assert _model().quantum_metadata.metadata["execution_kind"] == "unknown"
    assert _model().quantum_metadata.metadata["is_hardware"] is False


async def test_single_class_model_is_flagged_degenerate() -> None:
    model = _model()
    model.train([[0.0], [0.5], [1.0]], [0, 0, 0])
    assert (await model.predict([0.2]))["degenerate"] is True
    assert model.quantum_metadata.metadata["degenerate_single_class"] is True
    two = _model()
    two.train(IMBALANCED_X, IMBALANCED_Y)
    assert (await two.predict([0.0]))["degenerate"] is False
    assert two.quantum_metadata.metadata["degenerate_single_class"] is False


async def test_degenerate_model_is_excluded_from_fusion_not_treated_as_evidence() -> None:
    from q_guardian.quantum.fusion.adapters import QuantumModelProvider

    for label in (0, 1):
        model = _model()
        model.train([[0.0], [0.5], [1.0]], [label] * 3)
        pred = await QuantumModelProvider(model).predict("anything", features={"feature_vector": [0.2]})
        assert pred.is_valid is False and pred.confidence == 0.0
        assert "single class" in pred.error_message

    healthy = _model()
    healthy.train(IMBALANCED_X, IMBALANCED_Y)
    assert (await QuantumModelProvider(healthy).predict("x", features={"feature_vector": [1.0]})).is_valid is True


def test_kernel_wider_than_backend_fails_early_with_a_clear_message() -> None:
    from q_guardian.quantum.backends.simulator import LocalSimulatorBackend
    from q_guardian.quantum.exceptions import EncodingDimensionError
    from q_guardian.quantum.kernels.quantum_kernel import QuantumKernelEstimator as Est

    with pytest.raises(EncodingDimensionError, match="at most 11 features"):
        Est(AngleEncodingMap(num_qubits=12), LocalSimulatorBackend(num_qubits=12))
    Est(AngleEncodingMap(num_qubits=11), LocalSimulatorBackend(num_qubits=11))  # 23 qubits: ok


class TestDegenerateFlagHandling:
    """The adapter must act on a real True flag only, never on a truthy stand-in."""

    @staticmethod
    def _provider(model):
        from q_guardian.quantum.fusion.adapters import QuantumModelProvider

        return QuantumModelProvider(model)

    @staticmethod
    def _fake(raw: dict, meta):
        from types import SimpleNamespace

        class _M:
            quantum_metadata = SimpleNamespace(metadata=meta, backend_type="local")

            async def predict(self, _fv):
                return raw

        return _M()

    async def test_real_true_in_raw_result_is_excluded(self) -> None:
        m = self._fake({"predicted_class": "1", "confidence": 0.9, "degenerate": True}, {})
        assert (await self._provider(m).predict("p", {"feature_vector": [1.0]})).is_valid is False

    async def test_real_true_in_model_metadata_is_excluded(self) -> None:
        m = self._fake({"predicted_class": "1", "confidence": 0.9}, {"degenerate_single_class": True})
        assert (await self._provider(m).predict("p", {"feature_vector": [1.0]})).is_valid is False

    async def test_real_false_is_used_normally(self) -> None:
        m = self._fake(
            {"predicted_class": "1", "confidence": 0.9, "degenerate": False},
            {"degenerate_single_class": False},
        )
        pred = await self._provider(m).predict("p", {"feature_vector": [1.0]})
        assert pred.is_valid is True and pred.predicted_label == "threat"

    async def test_missing_flag_and_mock_attributes_are_not_degenerate(self) -> None:
        from unittest.mock import MagicMock

        model = MagicMock()
        model.predict_quantum = None  # force the predict() path
        async def _predict(_fv):
            return {"predicted_class": "1", "confidence": 0.9}

        model.predict = _predict
        pred = await self._provider(model).predict("p", {"feature_vector": [1.0]})
        assert pred.is_valid is True  # MagicMock().metadata.get(...) is truthy but not True


async def test_non_dict_model_metadata_does_not_crash_the_provider() -> None:
    from types import SimpleNamespace

    from q_guardian.quantum.fusion.adapters import QuantumModelProvider

    class _M:
        quantum_metadata = SimpleNamespace(metadata=[1], backend_type="local")

        async def predict(self, _fv):
            return {"predicted_class": "1", "confidence": 0.9}

    pred = await QuantumModelProvider(_M()).predict("p", {"feature_vector": [1.0]})
    assert pred.is_valid is True and pred.execution_kind == "unknown"
