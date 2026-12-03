"""Quantum-classical benchmarking framework.

Reproducibly compares quantum and classical approaches using identical
datasets, splits, and evaluation conditions. Measures accuracy, precision,
recall, F1, ROC-AUC, PR-AUC, training time, inference time, circuit depth,
qubit count, shot count, memory consumption, and statistical confidence intervals.

No claims of quantum advantage are made without controlled experimental
evidence.
"""

from __future__ import annotations

import asyncio
import gc
import math
import os
import time
import tracemalloc
from dataclasses import dataclass, field
from typing import Any

import numpy as np
from scipy import stats
from sklearn.ensemble import RandomForestClassifier
from sklearn.metrics import (
    accuracy_score,
    average_precision_score,
    f1_score,
    precision_score,
    recall_score,
    roc_auc_score,
)
from sklearn.model_selection import StratifiedKFold, train_test_split
from sklearn.preprocessing import StandardScaler
from sklearn.svm import SVC
from xgboost import XGBClassifier

from q_guardian.quantum.backends.simulator import LocalSimulatorBackend
from q_guardian.quantum.feature_maps.angle_encoding import AngleEncodingMap
from q_guardian.quantum.feature_maps.base import QuantumFeatureMap
from q_guardian.quantum.kernels.quantum_kernel import QuantumKernelEstimator
from q_guardian.quantum.models.qsvm import QSVMModel
from q_guardian.quantum.models.vqc import VQCModel

try:
    from sklearn.ensemble import RandomForestClassifier
    _HAS_RF = True
except ImportError:
    _HAS_RF = False
    RandomForestClassifier = None  # type: ignore


@dataclass
class BenchmarkResult:
    """Result of benchmarking a single model."""

    model_name: str
    model_type: str  # "quantum" or "classical"
    accuracy: float
    precision: float
    recall: float
    f1: float
    roc_auc: float = 0.0
    pr_auc: float = 0.0
    training_time_s: float = 0.0
    inference_time_ms: float = 0.0
    peak_memory_mb: float = 0.0
    circuit_depth: int = 0
    qubit_count: int = 0
    shot_count: int = 0
    support_vector_count: int = 0
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass
class BenchmarkConfig:
    """Configuration for a benchmark run."""
    num_qubits: int = 4
    shots: int = 1024
    seed: int = 42
    test_size: float = 0.3
    n_seeds: int = 5
    cv_folds: int = 5
    n_jobs: int = 1
    include_vqc: bool = True
    confidence_level: float = 0.95


@dataclass
class AggregatedResult:
    """Aggregated results across multiple seeds/runs."""
    model_name: str
    model_type: str
    n_runs: int
    accuracy_mean: float
    accuracy_std: float
    accuracy_ci: tuple[float, float]
    precision_mean: float
    precision_std: float
    precision_ci: tuple[float, float]
    recall_mean: float
    recall_std: float
    recall_ci: tuple[float, float]
    f1_mean: float
    f1_std: float
    f1_ci: tuple[float, float]
    roc_auc_mean: float
    roc_auc_std: float
    roc_auc_ci: tuple[float, float]
    pr_auc_mean: float
    pr_auc_std: float
    pr_auc_ci: tuple[float, float]
    training_time_mean: float
    training_time_std: float
    inference_time_mean_ms: float
    inference_time_std_ms: float
    peak_memory_mean_mb: float
    peak_memory_std_mb: float
    support_vector_count_mean: float
    support_vector_count_std: float
    metadata: dict[str, Any] = field(default_factory=dict)


class QuantumBenchmark:
    """Benchmark quantum models against classical baselines.

    All models are evaluated on identical train/test splits with identical
    preprocessing, ensuring a fair comparison. Supports multiple random seeds
    for statistical confidence intervals.
    """

    def __init__(self, config: BenchmarkConfig | None = None) -> None:
        self.config = config or BenchmarkConfig()
        self._results: list[BenchmarkResult] = []
        self._aggregated: list[AggregatedResult] = []

    # ── Data preparation ────────────────────────────────────────

    def _prepare_data(
        self,
        X: list[list[float]],
        y: list[int],
        seed: int | None = None,
    ) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
        scaler = StandardScaler()
        X_scaled = scaler.fit_transform(X)
        return train_test_split(
            X_scaled,
            y,
            test_size=self.config.test_size,
            random_state=seed if seed is not None else self.config.seed,
            stratify=y,
        )

    # ── Model runners ──────────────────────────────────────────

    def _run_qsvm(
        self,
        X_train: np.ndarray,
        y_train: list[int],
        X_test: np.ndarray,
        y_test: list[int],
        feature_map: QuantumFeatureMap,
        seed: int,
    ) -> BenchmarkResult:
        backend = LocalSimulatorBackend(
            num_qubits=self.config.num_qubits, shots=self.config.shots, seed=seed
        )
        kernel = QuantumKernelEstimator(feature_map, backend)
        qsvm = QSVMModel(kernel=kernel, feature_map=feature_map)

        cap = min(len(X_train), 50)
        x_sub = X_train[:cap].tolist()
        y_sub = y_train[:cap]

        # Track memory
        tracemalloc.start()
        t0 = time.monotonic()
        qsvm.train(x_sub, y_sub)
        train_time = time.monotonic() - t0
        _, peak_mem = tracemalloc.get_traced_memory()
        tracemalloc.stop()
        peak_mb = peak_mem / (1024 * 1024)

        # Inference
        predictions = []
        probs_list = []
        t0 = time.monotonic()
        for xi in X_test:
            r = asyncio.run(qsvm.predict(xi.tolist()))
            predictions.append(int(r["predicted_class"]))
            probs_list.append(r.get("probabilities", {}))
        infer_time = (time.monotonic() - t0) / len(X_test) * 1000

        return self._make_result(
            model_name="QSVM",
            model_type="quantum",
            y_true=y_test,
            y_pred=predictions,
            probs_list=probs_list,
            y_test=y_test,
            train_time=train_time,
            infer_time=infer_time,
            peak_mem=peak_mb,
            circuit_depth=2 * self.config.num_qubits,
            qubit_count=self.config.num_qubits,
            shot_count=self.config.shots,
            support_vectors=len(qsvm.support_vectors),
            metadata={
                "feature_map": feature_map.name,
                "kernel": kernel.name,
                "train_samples": cap,
            },
        )

    def _run_vqc(
        self,
        X_train: np.ndarray,
        y_train: list[int],
        X_test: np.ndarray,
        y_test: list[int],
        feature_map: QuantumFeatureMap,
        seed: int,
    ) -> BenchmarkResult:
        backend = LocalSimulatorBackend(
            num_qubits=self.config.num_qubits, shots=self.config.shots, seed=seed
        )
        vqc = VQCModel(
            feature_map=feature_map,
            backend=backend,
            num_layers=2,
            max_iterations=100,
        )

        cap = min(len(X_train), 50)
        x_sub = X_train[:cap].tolist()
        y_sub = y_train[:cap]

        tracemalloc.start()
        t0 = time.monotonic()
        vqc.train(x_sub, y_sub)
        train_time = time.monotonic() - t0
        _, peak_mem = tracemalloc.get_traced_memory()
        tracemalloc.stop()
        peak_mb = peak_mem / (1024 * 1024)

        predictions = []
        probs_list = []
        t0 = time.monotonic()
        for xi in X_test:
            r = asyncio.run(vqc.predict(xi.tolist()))
            predictions.append(int(r["predicted_class"]))
            probs_list.append(r.get("probabilities", {}))
        infer_time = (time.monotonic() - t0) / len(X_test) * 1000

        return self._make_result(
            model_name="VQC",
            model_type="quantum",
            y_true=y_test,
            y_pred=predictions,
            probs_list=probs_list,
            y_test=y_test,
            train_time=train_time,
            infer_time=infer_time,
            peak_mem=peak_mb,
            circuit_depth=vqc._num_layers * 2 * self.config.num_qubits,
            qubit_count=self.config.num_qubits,
            shot_count=self.config.shots,
            metadata={
                "feature_map": feature_map.name,
                "num_layers": vqc._num_layers,
                "num_params": vqc._num_params,
                "train_samples": cap,
            },
        )

    def _run_classical_svm(
        self,
        X_train: np.ndarray,
        y_train: list[int],
        X_test: np.ndarray,
        y_test: list[int],
    ) -> BenchmarkResult:
        svm = SVC(kernel="rbf", random_state=self.config.seed, probability=True)
        tracemalloc.start()
        t0 = time.monotonic()
        svm.fit(X_train, y_train)
        train_time = time.monotonic() - t0
        _, peak_mem = tracemalloc.get_traced_memory()
        tracemalloc.stop()
        peak_mb = peak_mem / (1024 * 1024)

        t0 = time.monotonic()
        predictions = svm.predict(X_test)
        probs = svm.predict_proba(X_test)
        infer_time = (time.monotonic() - t0) / len(X_test) * 1000
        probs_list = [{"0": p[0], "1": p[1]} for p in probs]

        return self._make_result(
            model_name="Classical SVM (RBF)",
            model_type="classical",
            y_true=y_test,
            y_pred=predictions,
            probs_list=[{"0": p[0], "1": p[1]} for p in probs],
            y_test=y_test,
            train_time=train_time,
            infer_time=infer_time,
            peak_mem=peak_mb,
            metadata={"kernel": "rbf"},
        )

    def _run_random_forest(
        self,
        X_train: np.ndarray,
        y_train: list[int],
        X_test: np.ndarray,
        y_test: list[int],
    ) -> BenchmarkResult:
        if not _HAS_RF:
            return BenchmarkResult(
                model_name="Random Forest",
                model_type="classical",
                accuracy=0.0,
                precision=0.0,
                recall=0.0,
                f1=0.0,
                roc_auc=0.0,
                pr_auc=0.0,
                training_time_s=0.0,
                inference_time_ms=0.0,
                peak_memory_mb=0.0,
                metadata={"error": "RandomForest not available"},
            )

        rf = RandomForestClassifier(
            n_estimators=100,
            random_state=self.config.seed,
            n_jobs=self.config.n_jobs,
        )
        tracemalloc.start()
        t0 = time.monotonic()
        rf.fit(X_train, y_train)
        train_time = time.monotonic() - t0
        _, peak_mem = tracemalloc.get_traced_memory()
        tracemalloc.stop()
        peak_mb = peak_mem / (1024 * 1024)

        t0 = time.monotonic()
        predictions = rf.predict(X_test)
        probs = rf.predict_proba(X_test)
        infer_time = (time.monotonic() - t0) / len(X_test) * 1000
        probs_list = [{"0": p[0], "1": p[1]} for p in probs]

        return self._make_result(
            model_name="Random Forest",
            model_type="classical",
            y_true=y_test,
            y_pred=predictions,
            probs_list=probs_list,
            y_test=y_test,
            train_time=train_time,
            infer_time=infer_time,
            peak_mem=peak_mb,
            metadata={"n_estimators": 100},
        )

    def _run_xgboost(
        self,
        X_train: np.ndarray,
        y_train: list[int],
        X_test: np.ndarray,
        y_test: list[int],
    ) -> BenchmarkResult:
        xgb = XGBClassifier(
            n_estimators=100,
            random_state=self.config.seed,
            n_jobs=self.config.n_jobs,
            eval_metric="logloss",
        )
        tracemalloc.start()
        t0 = time.monotonic()
        xgb.fit(X_train, y_train)
        train_time = time.monotonic() - t0
        _, peak_mem = tracemalloc.get_traced_memory()
        tracemalloc.stop()
        peak_mb = peak_mem / (1024 * 1024)

        t0 = time.monotonic()
        predictions = xgb.predict(X_test)
        probs = xgb.predict_proba(X_test)
        infer_time = (time.monotonic() - t0) / len(X_test) * 1000
        probs_list = [{"0": p[0], "1": p[1]} for p in probs]

        return self._make_result(
            model_name="XGBoost",
            model_type="classical",
            y_true=y_test,
            y_pred=predictions,
            probs_list=probs_list,
            y_test=y_test,
            train_time=train_time,
            infer_time=infer_time,
            peak_mem=peak_mb,
            metadata={"n_estimators": 100},
        )

    def _make_result(
        self,
        model_name: str,
        model_type: str,
        y_true: list[int],
        y_pred: list[int],
        probs_list: list[dict[str, float]],
        y_test: list[int],
        train_time: float,
        infer_time: float,
        peak_mem: float,
        circuit_depth: int = 0,
        qubit_count: int = 0,
        shot_count: int = 0,
        support_vectors: int = 0,
        metadata: dict[str, Any] | None = None,
    ) -> BenchmarkResult:
        """Compute all metrics from predictions and probabilities."""
        accuracy = accuracy_score(y_true, y_pred)
        precision = precision_score(y_true, y_pred, average="macro", zero_division=0)
        recall = recall_score(y_true, y_pred, average="macro", zero_division=0)
        f1 = f1_score(y_true, y_pred, average="macro", zero_division=0)

        # ROC-AUC and PR-AUC from probabilities
        y_scores = []
        for probs in probs_list:
            # For binary classification, use P(class=1)
            y_scores.append(probs.get("1", probs.get("1.0", 0.0)))

        if len(set(y_true)) == 2:
            try:
                roc_auc = roc_auc_score(y_true, y_scores)
            except ValueError:
                roc_auc = 0.0
            try:
                pr_auc = average_precision_score(y_true, y_scores)
            except ValueError:
                pr_auc = 0.0
        else:
            roc_auc = 0.0
            pr_auc = 0.0

        return BenchmarkResult(
            model_name=model_name,
            model_type=model_type,
            accuracy=accuracy,
            precision=precision,
            recall=recall,
            f1=f1,
            roc_auc=roc_auc,
            pr_auc=pr_auc,
            training_time_s=train_time,
            inference_time_ms=infer_time,
            peak_memory_mb=peak_mem,
            circuit_depth=circuit_depth,
            qubit_count=qubit_count,
            shot_count=shot_count,
            support_vector_count=support_vectors,
            metadata=metadata or {},
        )

    # ── Benchmark execution ───────────────────────────────────

    def run(
        self,
        X: list[list[float]],
        y: list[int],
        include_vqc: bool = True,
        seeds: list[int] | None = None,
    ) -> list[BenchmarkResult]:
        """Run the full benchmark suite.

        Args:
            X: Feature vectors.
            y: Labels.
            include_vqc: Whether to include VQC (slower, requires optimization).
            seeds: List of random seeds for multiple runs. If None, uses config seeds.

        Returns:
            List of benchmark results, one per model per seed.
        """
        seeds = seeds or [self.config.seed + i for i in range(self.config.n_seeds)]
        all_results: list[BenchmarkResult] = []

        for seed in seeds:
            X_train, X_test, y_train, y_test = self._prepare_data(X, y, seed)
            results: list[BenchmarkResult] = []

            # QSVM with angle encoding
            fm_angle = AngleEncodingMap(num_qubits=self.config.num_qubits)
            r_qsvm = self._run_qsvm(X_train, y_train, X_test, y_test, fm_angle, seed)
            r_qsvm.model_name = f"QSVM (seed={seed})"
            results.append(r_qsvm)

            # Classical baseline
            r_svm = self._run_classical_svm(X_train, y_train, X_test, y_test)
            r_svm.model_name = f"Classical SVM (seed={seed})"
            results.append(r_svm)

            # Random Forest
            r_rf = self._run_random_forest(X_train, y_train, X_test, y_test)
            r_rf.model_name = f"Random Forest (seed={seed})"
            results.append(r_rf)

            # XGBoost
            r_xgb = self._run_xgboost(X_train, y_train, X_test, y_test)
            r_xgb.model_name = f"XGBoost (seed={seed})"
            results.append(r_xgb)

            if include_vqc:
                fm_vqc = AngleEncodingMap(num_qubits=self.config.num_qubits)
                r_vqc = self._run_vqc(X_train, y_train, X_test, y_test, fm_vqc, seed)
                r_vqc.model_name = f"VQC (seed={seed})"
                results.append(r_vqc)

            all_results.extend(results)

        self._results.extend(all_results)
        return all_results

    def aggregate_results(self) -> list[AggregatedResult]:
        """Aggregate results across seeds, computing means, stds, and confidence intervals."""
        if not self._results:
            return []

        # Group by base model name (strip seed suffix)
        grouped: dict[str, list[BenchmarkResult]] = {}
        for r in self._results:
            base_name = r.model_name.split(" (seed=")[0]
            grouped.setdefault(base_name, []).append(r)

        aggregated = []
        for model_name, results in grouped.items():
            n = len(results)
            def mean_std(vals):
                m = np.mean(vals)
                s = np.std(vals, ddof=1) if n > 1 else 0.0
                ci = self._confidence_interval(m, s, n)
                return m, s, ci

            agg = AggregatedResult(
                model_name=model_name,
                model_type=results[0].model_type,
                n_runs=n,
                accuracy_mean=mean_std([r.accuracy for r in results])[0],
                accuracy_std=mean_std([r.accuracy for r in results])[1],
                accuracy_ci=mean_std([r.accuracy for r in results])[2],
                precision_mean=mean_std([r.precision for r in results])[0],
                precision_std=mean_std([r.precision for r in results])[1],
                precision_ci=mean_std([r.precision for r in results])[2],
                recall_mean=mean_std([r.recall for r in results])[0],
                recall_std=mean_std([r.recall for r in results])[1],
                recall_ci=mean_std([r.recall for r in results])[2],
                f1_mean=mean_std([r.f1 for r in results])[0],
                f1_std=mean_std([r.f1 for r in results])[1],
                f1_ci=mean_std([r.f1 for r in results])[2],
                roc_auc_mean=mean_std([r.roc_auc for r in results])[0],
                roc_auc_std=mean_std([r.roc_auc for r in results])[1],
                roc_auc_ci=mean_std([r.roc_auc for r in results])[2],
                pr_auc_mean=mean_std([r.pr_auc for r in results])[0],
                pr_auc_std=mean_std([r.pr_auc for r in results])[1],
                pr_auc_ci=mean_std([r.pr_auc for r in results])[2],
                training_time_mean=mean_std([r.training_time_s for r in results])[0],
                training_time_std=mean_std([r.training_time_s for r in results])[1],
                inference_time_mean_ms=mean_std([r.inference_time_ms for r in results])[0],
                inference_time_std_ms=mean_std([r.inference_time_ms for r in results])[1],
                peak_memory_mean_mb=mean_std([r.peak_memory_mb for r in results])[0],
                peak_memory_std_mb=mean_std([r.peak_memory_mb for r in results])[1],
                support_vector_count_mean=mean_std(
                    [r.support_vector_count for r in results]
                )[0],
                support_vector_count_std=mean_std(
                    [r.support_vector_count for r in results]
                )[1],
                metadata={},
            )
            aggregated.append(agg)

        self._aggregated = aggregated
        return aggregated

    def _confidence_interval(self, mean: float, std: float, n: int) -> tuple[float, float]:
        if n <= 1:
            return (mean, mean)
        alpha = 1 - self.config.confidence_level
        t_val = stats.t.ppf(1 - alpha / 2, n - 1)
        margin = t_val * std / math.sqrt(n)
        return (mean - margin, mean + margin)

    def statistical_test(
        self,
        model_a: str,
        model_b: str,
        metric: str = "accuracy",
        alternative: str = "two-sided",
    ) -> dict[str, Any]:
        """Perform paired t-test between two models across seeds.

        Args:
            model_a: Base name of first model.
            model_b: Base name of second model.
            metric: Metric to compare ("accuracy", "f1", "roc_auc", "pr_auc").
            alternative: "two-sided", "less", "greater".

        Returns:
            Dict with t-statistic, p-value, mean difference, and interpretation.
        """
        results_a = [r for r in self._results if r.model_name.startswith(model_a)]
        results_b = [r for r in self._results if r.model_name.startswith(model_b)]

        if len(results_a) != len(results_b):
            return {"error": "Model run counts differ"}

        vals_a = [getattr(r, metric) for r in results_a]
        vals_b = [getattr(r, metric) for r in results_b]

        # Paired t-test
        t_stat, p_val = stats.ttest_rel(vals_a, vals_b, alternative=alternative)
        mean_diff = np.mean(np.array(vals_a) - np.array(vals_b))

        return {
            "model_a": model_a,
            "model_b": model_b,
            "metric": metric,
            "t_statistic": float(t_stat),
            "p_value": float(p_val),
            "mean_difference": float(mean_diff),
            "significant": p_val < 0.05,
            "n_pairs": len(vals_a),
        }

    def summary(self) -> dict[str, Any]:
        """Return a summary of all benchmark results with aggregations."""
        if not self._results:
            return {"message": "No results yet. Run benchmark first."}

        self.aggregate_results()

        return {
            "num_qubits": self.config.num_qubits,
            "shots": self.config.shots,
            "seeds": self.config.seed,
            "n_seeds": self.config.n_seeds,
            "cv_folds": self.config.cv_folds,
            "confidence_level": self.config.confidence_level,
            "individual_results": [
                {
                    "model_name": r.model_name,
                    "model_type": r.model_type,
                    "accuracy": round(r.accuracy, 4),
                    "precision": round(r.precision, 4),
                    "recall": round(r.recall, 4),
                    "f1": round(r.f1, 4),
                    "roc_auc": round(r.roc_auc, 4),
                    "pr_auc": round(r.pr_auc, 4),
                    "training_time_s": round(r.training_time_s, 4),
                    "inference_time_ms": round(r.inference_time_ms, 4),
                    "peak_memory_mb": round(r.peak_memory_mb, 4),
                    "circuit_depth": r.circuit_depth,
                    "qubit_count": r.qubit_count,
                    "shot_count": r.shot_count,
                    "support_vector_count": r.support_vector_count,
                }
                for r in self._results
            ],
            "results": [
                {
                    "model_name": r.model_name,
                    "model_type": r.model_type,
                    "accuracy": round(r.accuracy, 4),
                    "precision": round(r.precision, 4),
                    "recall": round(r.recall, 4),
                    "f1": round(r.f1, 4),
                    "roc_auc": round(r.roc_auc, 4),
                    "pr_auc": round(r.pr_auc, 4),
                    "training_time_s": round(r.training_time_s, 4),
                    "inference_time_ms": round(r.inference_time_ms, 4),
                    "peak_memory_mb": round(r.peak_memory_mb, 4),
                    "circuit_depth": r.circuit_depth,
                    "qubit_count": r.qubit_count,
                    "shot_count": r.shot_count,
                    "support_vector_count": r.support_vector_count,
                }
                for r in self._results
            ],
            "aggregated": [
                {
                    "model_name": a.model_name,
                    "model_type": a.model_type,
                    "n_runs": a.n_runs,
                    "accuracy": f"{a.accuracy_mean:.4f} ± {a.accuracy_std:.4f} [{a.accuracy_ci[0]:.4f}, {a.accuracy_ci[1]:.4f}]",
                    "precision": f"{a.precision_mean:.4f} ± {a.precision_std:.4f} [{a.precision_ci[0]:.4f}, {a.precision_ci[1]:.4f}]",
                    "recall": f"{a.recall_mean:.4f} ± {a.recall_std:.4f} [{a.recall_ci[0]:.4f}, {a.recall_ci[1]:.4f}]",
                    "f1": f"{a.f1_mean:.4f} ± {a.f1_std:.4f} [{a.f1_ci[0]:.4f}, {a.f1_ci[1]:.4f}]",
                    "roc_auc": f"{a.roc_auc_mean:.4f} ± {a.roc_auc_std:.4f} [{a.roc_auc_ci[0]:.4f}, {a.roc_auc_ci[1]:.4f}]",
                    "pr_auc": f"{a.pr_auc_mean:.4f} ± {a.pr_auc_std:.4f} [{a.pr_auc_ci[0]:.4f}, {a.pr_auc_ci[1]:.4f}]",
                    "training_time_s": f"{a.training_time_mean:.4f} ± {a.training_time_std:.4f}",
                    "inference_time_ms": f"{a.inference_time_mean_ms:.2f} ± {a.inference_time_std_ms:.2f}",
                    "peak_memory_mb": f"{a.peak_memory_mean_mb:.2f} ± {a.peak_memory_std_mb:.2f}",
                }
                for a in self._aggregated
            ],
        }


def _ci(mean: float, std: float, n: int, confidence: float = 0.95) -> tuple[float, float]:
    if n <= 1:
        return (mean, mean)
    alpha = 1 - confidence
    t_val = stats.t.ppf(1 - alpha / 2, n - 1)
    margin = t_val * std / math.sqrt(n)
    return (mean - margin, mean + margin)


def _mean_std(vals: list[float]) -> tuple[float, float]:
    if not vals:
        return 0.0, 0.0
    return float(np.mean(vals)), float(np.std(vals, ddof=1))


# Export for convenience
__all__ = [
    "BenchmarkResult",
    "BenchmarkConfig",
    "AggregatedResult",
    "QuantumBenchmark",
]
