"""Quantum model evaluation metrics."""

from __future__ import annotations

import time
from typing import TYPE_CHECKING

import structlog

from q_guardian.quantum.data import QuantumEvaluationMetrics

if TYPE_CHECKING:
    from q_guardian.quantum.models.base import BaseQuantumModel

logger = structlog.get_logger("quantum.evaluation")


class QuantumEvaluator:
    """Evaluates quantum models with comprehensive metrics.

    Provides classification metrics, circuit analysis, and
    quantum-specific evaluation for research benchmarks.
    """

    def __init__(self) -> None:
        pass

    def evaluate(
        self,
        model: BaseQuantumModel,
        x_test: list[list[float]],
        y_test: list[int],
        class_names: list[str] | None = None,
    ) -> QuantumEvaluationMetrics:
        """Evaluate a quantum model on test data.

        Args:
            model: The trained quantum model.
            x_test: Test feature vectors.
            y_test: Test labels.
            class_names: Optional class name mapping.

        Returns:
            QuantumEvaluationMetrics with full evaluation results.
        """
        import asyncio

        predictions: list[int] = []
        confidences: list[float] = []
        start = time.monotonic()

        for x in x_test:
            try:
                result = asyncio.run(model.predict(x))
                pred_class = result.get("predicted_class", "")
                confidence = result.get("confidence", 0.0)
                if class_names:
                    pred_idx = class_names.index(pred_class) if pred_class in class_names else -1
                else:
                    try:
                        pred_idx = int(pred_class)
                    except (ValueError, TypeError):
                        pred_idx = -1
                predictions.append(pred_idx)
                confidences.append(float(confidence))
            except Exception:
                predictions.append(-1)
                confidences.append(0.0)

        elapsed = time.monotonic() - start

        total = len(y_test)
        correct = sum(1 for p, t in zip(predictions, y_test, strict=False) if p == t)
        accuracy = correct / total if total > 0 else 0.0

        # Per-class confusion counts. Predictions of -1 denote a failed
        # inference and are never counted as a true or false positive.
        classes = sorted(set(y_test) | {p for p in predictions if p >= 0})
        per_class: dict[int, dict[str, int]] = {}
        for c in classes:
            tp_c = fp_c = fn_c = tn_c = 0
            for p, t in zip(predictions, y_test, strict=False):
                if p == c and t == c:
                    tp_c += 1
                elif p == c and t != c:
                    fp_c += 1
                elif t == c and p != c:
                    fn_c += 1
                elif p != c and t != c and p >= 0:
                    tn_c += 1
            per_class[c] = {"tp": tp_c, "fp": fp_c, "fn": fn_c, "tn": tn_c}

        def _mean(values: list[float]) -> float:
            return sum(values) / len(values) if values else 0.0

        precisions = [
            pc["tp"] / (pc["tp"] + pc["fp"]) if (pc["tp"] + pc["fp"]) > 0 else 0.0
            for pc in per_class.values()
        ]
        recalls = [
            pc["tp"] / (pc["tp"] + pc["fn"]) if (pc["tp"] + pc["fn"]) > 0 else 0.0
            for pc in per_class.values()
        ]
        f1s = [
            2 * pr * rc / (pr + rc) if (pr + rc) > 0 else 0.0
            for pr, rc in zip(precisions, recalls, strict=True)
        ]
        fprs = [
            pc["fp"] / (pc["fp"] + pc["tn"]) if (pc["fp"] + pc["tn"]) > 0 else 0.0
            for pc in per_class.values()
        ]
        fnrs = [
            pc["fn"] / (pc["fn"] + pc["tp"]) if (pc["fn"] + pc["tp"]) > 0 else 0.0
            for pc in per_class.values()
        ]

        # Macro-averaged precision/recall/f1: correct for multiclass and
        # equivalent to the standard binary values when there are two classes.
        precision = _mean(precisions)
        recall = _mean(recalls)
        f1 = _mean(f1s)
        fpr = _mean(fprs)
        fnr = _mean(fnrs)

        avg_confidence = sum(confidences) / len(confidences) if confidences else 0.0
        avg_time_ms = (elapsed * 1000) / max(len(x_test), 1)

        qmeta = model.quantum_metadata
        return QuantumEvaluationMetrics(
            accuracy=round(accuracy, 4),
            precision=round(precision, 4),
            recall=round(recall, 4),
            f1_score=round(f1, 4),
            false_positive_rate=round(fpr, 4),
            false_negative_rate=round(fnr, 4),
            circuit_width=qmeta.num_qubits,
            inference_time_ms=round(avg_time_ms, 3),
            backend_used=qmeta.backend_type.value,
            metadata={
                "model_name": model.name,
                "num_samples": len(x_test),
                "avg_confidence": round(avg_confidence, 4),
                "classes": [str(c) for c in classes],
                "average": "macro",
            },
        )

    def compare_models(
        self,
        models: list[BaseQuantumModel],
        x_test: list[list[float]],
        y_test: list[int],
        class_names: list[str] | None = None,
    ) -> dict[str, QuantumEvaluationMetrics]:
        """Evaluate and compare multiple models.

        Args:
            models: List of trained quantum models.
            x_test: Test feature vectors.
            y_test: Test labels.
            class_names: Optional class name mapping.

        Returns:
            Dictionary mapping model names to their evaluation metrics.
        """
        results: dict[str, QuantumEvaluationMetrics] = {}
        for model in models:
            try:
                metrics = self.evaluate(model, x_test, y_test, class_names)
                results[model.name] = metrics
            except Exception as e:
                logger.error("model_evaluation_error", model=model.name, error=str(e))
        return results
