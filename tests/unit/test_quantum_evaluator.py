"""Tests for QuantumEvaluator metrics, including multiclass correctness.

Reference values are computed independently with scikit-learn.
"""

from __future__ import annotations

from typing import Any

import pytest

from q_guardian.quantum.data import QuantumModelMetadata
from q_guardian.quantum.evaluation.metrics import QuantumEvaluator
from q_guardian.quantum.enums import QuantumBackendType, QuantumModelType


class _FakeModel:
    """Stand-in model returning canned predictions."""

    def __init__(
        self,
        outputs: list[dict[str, Any]],
        name: str = "fake",
        num_qubits: int = 2,
    ) -> None:
        self._outputs = outputs
        self._name = name
        self._num_qubits = num_qubits
        self._index = 0

    @property
    def name(self) -> str:
        return self._name

    @property
    def quantum_metadata(self) -> QuantumModelMetadata:
        return QuantumModelMetadata(
            name=self._name,
            model_type=QuantumModelType.QSVM,
            backend_type=QuantumBackendType.LOCAL,
            num_qubits=self._num_qubits,
        )

    async def predict(self, features: list[float]) -> dict[str, Any]:
        output = self._outputs[self._index]
        self._index += 1
        return output

    async def predict_quantum(self, features: list[float]):
        from q_guardian.quantum.data import QuantumInferenceResult

        out = self._outputs[self._index]
        self._index += 1
        return QuantumInferenceResult(
            model_name=self._name,
            predictions=out.get("probabilities", {}),
            predicted_class=out.get("predicted_class", "unknown"),
            confidence=out.get("confidence", 0.0),
        )


class TestQuantumEvaluatorBinary:
    def test_binary_matches_sklearn_macro(self) -> None:
        # predictions: 0,0,1,1 ; truth: 0,1,1,0  -> 2 correct
        model = _FakeModel(
            [
                {"predicted_class": "0", "confidence": 0.9},
                {"predicted_class": "0", "confidence": 0.8},
                {"predicted_class": "1", "confidence": 0.7},
                {"predicted_class": "1", "confidence": 0.6},
            ]
        )
        metrics = QuantumEvaluator().evaluate(model, [[0.0]] * 4, [0, 1, 1, 0])
        assert metrics.accuracy == pytest.approx(0.5)

        from sklearn.metrics import precision_recall_fscore_support

        p, r, f, _ = precision_recall_fscore_support(
            [0, 1, 1, 0], [0, 0, 1, 1], average="macro", zero_division=0
        )
        assert metrics.precision == pytest.approx(round(p, 4))
        assert metrics.recall == pytest.approx(round(r, 4))
        assert metrics.f1_score == pytest.approx(round(f, 4))

    def test_binary_perfect(self) -> None:
        model = _FakeModel(
            [
                {"predicted_class": "0", "confidence": 1.0},
                {"predicted_class": "1", "confidence": 1.0},
            ]
        )
        metrics = QuantumEvaluator().evaluate(model, [[0.0]] * 2, [0, 1])
        assert metrics.accuracy == 1.0
        assert metrics.precision == 1.0
        assert metrics.recall == 1.0
        assert metrics.f1_score == 1.0


class TestQuantumEvaluatorMulticlass:
    def test_multiclass_matches_sklearn_macro(self) -> None:
        # 3-class problem.
        outputs = [
            {"predicted_class": "0", "confidence": 0.9},
            {"predicted_class": "1", "confidence": 0.8},
            {"predicted_class": "2", "confidence": 0.7},
            {"predicted_class": "0", "confidence": 0.6},  # wrong (truth 1)
            {"predicted_class": "1", "confidence": 0.5},  # wrong (truth 2)
        ]
        model = _FakeModel(outputs)
        metrics = QuantumEvaluator().evaluate(model, [[0.0]] * 5, [0, 1, 2, 1, 2])

        from sklearn.metrics import precision_recall_fscore_support

        p, r, f, _ = precision_recall_fscore_support(
            [0, 1, 2, 1, 2], [0, 1, 2, 0, 1], average="macro", zero_division=0
        )
        assert metrics.accuracy == pytest.approx(3 / 5)
        assert metrics.precision == pytest.approx(round(p, 4))
        assert metrics.recall == pytest.approx(round(r, 4))
        assert metrics.f1_score == pytest.approx(round(f, 4))

    def test_multiclass_imbalanced(self) -> None:
        # Class 2 never predicted; recall for class 2 is 0.
        model = _FakeModel(
            [
                {"predicted_class": "0", "confidence": 0.9},
                {"predicted_class": "0", "confidence": 0.8},
                {"predicted_class": "0", "confidence": 0.7},
            ]
        )
        metrics = QuantumEvaluator().evaluate(model, [[0.0]] * 3, [0, 1, 2])
        assert metrics.accuracy == pytest.approx(1 / 3, abs=1e-4)
        # precision macro: class0=1/3, class1=0 (no pred), class2=0 (no pred)
        assert metrics.precision == pytest.approx(round((1 / 3 + 0 + 0) / 3, 4))
        # recall macro: class0=1, class1=0, class2=0
        assert metrics.recall == pytest.approx(round((1.0 + 0 + 0) / 3, 4))

    def test_single_class(self) -> None:
        model = _FakeModel(
            [
                {"predicted_class": "0", "confidence": 0.9},
                {"predicted_class": "0", "confidence": 0.8},
            ]
        )
        metrics = QuantumEvaluator().evaluate(model, [[0.0]] * 2, [0, 0])
        assert metrics.accuracy == 1.0
        assert metrics.precision == 1.0
        assert metrics.recall == 1.0
        assert metrics.f1_score == 1.0

    def test_failed_predictions(self) -> None:
        # predict raises -> recorded as -1 (failed).
        def _boom(features: list[float]) -> dict[str, Any]:
            raise RuntimeError("boom")

        model = _FakeModel([])
        model.predict = _boom  # type: ignore[method-assign]
        metrics = QuantumEvaluator().evaluate(model, [[0.0]] * 2, [0, 1])
        assert metrics.accuracy == 0.0
        assert metrics.metadata["num_samples"] == 2


class TestQuantumEvaluatorClassNames:
    def test_class_names_mapping(self) -> None:
        model = _FakeModel(
            [
                {"predicted_class": "benign", "confidence": 0.9},
                {"predicted_class": "threat", "confidence": 0.8},
            ]
        )
        metrics = QuantumEvaluator().evaluate(
            model, [[0.0]] * 2, [0, 1], class_names=["benign", "threat"]
        )
        assert metrics.accuracy == 1.0

    def test_unknown_predicted_class_counts_as_failed(self) -> None:
        model = _FakeModel(
            [
                {"predicted_class": "not-a-class", "confidence": 0.9},
            ]
        )
        metrics = QuantumEvaluator().evaluate(
            model, [[0.0]] * 1, [0], class_names=["benign", "threat"]
        )
        assert metrics.accuracy == 0.0
