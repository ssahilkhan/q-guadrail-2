"""Dataset experiment infrastructure for quantum-classical benchmarking.

Provides a unified interface for running reproducible experiments on
real-world cybersecurity datasets with quantum and classical models.
"""

from __future__ import annotations

import hashlib
import json
import logging
import time
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

import numpy as np
from scipy import stats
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

from q_guardian.datasets.base import DatasetAdapter, DatasetMetadata, DatasetSplit
from q_guardian.datasets.cicids2017 import CICIDS2017Adapter, CICIDS2017BinaryAdapter
from q_guardian.datasets.unsw_nb15 import UNSWNB15Adapter, UNSWNB15BinaryAdapter
from q_guardian.datasets.ton_iot import ToNIoTAdapter, ToNIoTBinaryAdapter
from q_guardian.quantum.backends.simulator import LocalSimulatorBackend
from q_guardian.quantum.feature_maps.angle_encoding import AngleEncodingMap
from q_guardian.quantum.feature_maps.amplitude_encoding import AmplitudeEncodingMap
from q_guardian.quantum.kernels.quantum_kernel import QuantumKernelEstimator
from q_guardian.quantum.models.qsvm import QSVMModel
from q_guardian.quantum.models.vqc import VQCModel
from q_guardian.quantum.models.base import BaseQuantumModel

try:
    from sklearn.ensemble import RandomForestClassifier
    _HAS_RF = True
except ImportError:
    _HAS_RF = False
    RandomForestClassifier = None

try:
    from xgboost import XGBClassifier
    _HAS_XGB = True
except ImportError:
    _HAS_XGB = False
    XGBClassifier = None

from q_guardian.quantum.evaluation.metrics import QuantumEvaluator
from q_guardian.ml.models.classifier import (
    RandomForestThreatClassifier,
    XGBoostThreatClassifier,
)
from q_guardian.ml.models.anomaly import IsolationForestDetector
from q_guardian.ml.feature_pipeline import MLFeatureProvider
from q_guardian.quantum.fusion.adapters import (
    ClassicalModelProvider,
    QuantumModelProvider,
    RuleEngineProvider,
)
from q_guardian.quantum.fusion.engine import HybridFusionEngine
from q_guardian.quantum.fusion.strategies.weighted_voting import WeightedVotingStrategy
from q_guardian.security.enums import PromptCategory, PromptSeverity
from q_guardian.security.models import PromptFeatures, PromptFinding
from q_guardian.security.extensibility import DetectionResult
from q_guardian.security.pipeline import PromptNormalizer, PromptFeatureExtractor, RuleEngine

logger = logging.getLogger(__name__)


@dataclass
class ExperimentConfig:
    """Configuration for a dataset experiment."""
    dataset_name: str
    dataset_adapter: str  # "cicids2017", "unsw_nb15", "ton_iot"
    binary_classification: bool = True
    test_size: float = 0.3
    random_state: int = 42
    stratify: bool = True
    num_seeds: int = 10
    shots: int = 1024
    num_qubits: int = 4
    max_samples: int | None = None
    output_dir: str = "reports/research_results"


@dataclass
class ExperimentResult:
    """Result of a single experiment run."""
    experiment_id: str
    dataset_name: str
    model_name: str
    model_type: str  # "quantum" or "classical"
    seed: int
    accuracy: float
    precision: float
    recall: float
    f1: float
    roc_auc: float
    pr_auc: float
    training_time_s: float
    inference_time_ms: float
    peak_memory_mb: float
    circuit_depth: int
    qubit_count: int
    shot_count: int
    support_vector_count: int
    num_parameters: int
    converged: bool
    iterations: int
    final_loss: float
    metadata: dict = field(default_factory=dict)


@dataclass
class AggregatedResult:
    """Aggregated results across multiple seeds."""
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
    metadata: dict = field(default_factory=dict)


class DatasetExperiment:
    """Run reproducible experiments on cybersecurity datasets."""

    def __init__(self, config: ExperimentConfig):
        self.config = config
        self._results: list[ExperimentResult] = []
        self._aggregated: list = []

    def _create_dataset_adapter(self) -> DatasetAdapter:
        """Create dataset adapter based on config."""
        if self.config.dataset_adapter == "cicids2017":
            if self.config.binary_classification:
                return CICIDS2017BinaryAdapter(
                    CICIDS2017Config(
                        data_dir=Path("data/cicids2017"),
                        binary_classification=True,
                        test_size=self.config.test_size,
                        random_state=self.config.random_state,
                    )
                )
            return CICIDS2017Adapter(
                CICIDS2017Config(
                    data_dir=Path("data/cicids2017"),
                    binary_classification=self.config.binary_classification,
                    test_size=self.config.test_size,
                    random_state=self.config.random_state,
                )
            )
        elif self.config.dataset_adapter == "unsw_nb15":
            if self.config.binary_classification:
                return UNSWNB15BinaryAdapter(
                    UNSWNB15Config(
                        data_dir=Path("data/unsw_nb15"),
                        binary_classification=True,
                        test_size=self.config.test_size,
                        random_state=self.config.random_state,
                    )
                )
            return UNSWNB15Adapter(
                UNSWNB15Config(
                    data_dir=Path("data/unsw_nb15"),
                    binary_classification=self.config.binary_classification,
                    test_size=self.config.test_size,
                    random_state=self.config.random_state,
                )
            )
        elif self.config.dataset_adapter == "ton_iot":
            if self.config.binary_classification:
                return ToNIoTBinaryAdapter(
                    ToNIoTConfig(
                        data_dir=Path("data/ton_iot"),
                        binary_classification=True,
                        test_size=self.config.test_size,
                        random_state=self.config.random_state,
                    )
                )
            return ToNIoTAdapter(
                ToNIoTConfig(
                    data_dir=Path("data/ton_iot"),
                    binary_classification=self.config.binary_classification,
                    test_size=self.config.test_size,
                    random_state=self.config.random_state,
                )
            )
        raise ValueError(f"Unknown dataset adapter: {self.config.dataset_adapter}")

    def _run_qsvm(
        self,
        X_train: np.ndarray,
        y_train: np.ndarray,
        X_test: np.ndarray,
        y_test: np.ndarray,
        feature_map,
        seed: int,
    ) -> ExperimentResult:
        """Run QSVM experiment."""
        backend = LocalSimulatorBackend(
            num_qubits=self.config.num_qubits, shots=self.config.shots, seed=seed
        )
        kernel = QuantumKernelEstimator(feature_map, backend)
        qsvm = QSVMModel(kernel=kernel, feature_map=feature_map)

        tracemalloc.start()
        t0 = time.monotonic()
        qsvm.train(X_train, y_train)
        train_time = time.monotonic() - t0
        _, peak_mem = tracemalloc.get_traced_memory()
        tracemalloc.stop()

        predictions = []
        probs_list = []
        for xi in X_test:
            r = asyncio.run(qsvm.predict(xi))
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
            peak_mem=peak_mem / (1024 * 1024),
            circuit_depth=2 * self.config.num_qubits,
            qubit_count=self.config.num_qubits,
            shot_count=self.config.shots,
            support_vectors=len(qsvm.support_vectors),
            metadata={"feature_map": feature_map.name, "kernel": kernel.name},
        )

    def _run_vqc(
        self,
        X_train: np.ndarray,
        y_train: np.ndarray,
        X_test: np.ndarray,
        y_test: np.ndarray,
        feature_map,
        seed: int,
    ) -> ExperimentResult:
        """Run VQC experiment."""
        backend = LocalSimulatorBackend(
            num_qubits=self.config.num_qubits, shots=self.config.shots, seed=seed
        )
        vqc = VQCModel(
            feature_map=feature_map,
            backend=backend,
            num_layers=2,
            max_iterations=100,
        )

        tracemalloc.start()
        t0 = time.monotonic()
        vqc.train(X_train, y_train)
        train_time = time.monotonic() - t0
        _, peak_mem = tracemalloc.get_traced_memory()
        tracemalloc.stop()

        predictions = []
        probs_list = []
        for xi in X_test:
            r = asyncio.run(vqc.predict(xi))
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
            peak_mem=peak_mem / (1024 * 1024),
            circuit_depth=vqc._num_layers * 2 * self.config.num_qubits,
            qubit_count=self.config.num_qubits,
            shot_count=self.config.shots,
            num_params=vqc._num_params,
            converged=vqc._converged,
            iterations=vqc._n_iterations,
            final_loss=vqc._loss_history[-1] if vqc._loss_history else 0.0,
        )

    def _run_classical_svm(
        self,
        X_train: np.ndarray,
        y_train: np.ndarray,
        X_test: np.ndarray,
        y_test: np.ndarray,
        seed: int,
    ) -> ExperimentResult:
        """Run classical SVM baseline."""
        svm = SVC(kernel="rbf", probability=True, random_state=seed)

        tracemalloc.start()
        t0 = time.monotonic()
        svm.fit(X_train, y_train)
        train_time = time.monotonic() - t0
        _, peak_mem = tracemalloc.get_traced_memory()
        tracemalloc.stop()

        t0 = time.monotonic()
        predictions = svm.predict(X_test)
        probs = svm.predict_proba(X_test)
        infer_time = (time.monotonic() - t0) / len(X_test) * 1000

        return self._make_result(
            model_name="Classical SVM (RBF)",
            model_type="classical",
            y_true=y_test,
            y_pred=predictions,
            probs_list=[{"0": p[0], "1": p[1]} for p in probs],
            y_test=y_test,
            train_time=train_time,
            infer_time=infer_time,
            peak_mem=peak_mem / (1024 * 1024),
            metadata={"kernel": "rbf"},
        )

    def _run_random_forest(
        self,
        X_train: np.ndarray,
        y_train: np.ndarray,
        X_test: np.ndarray,
        y_test: np.ndarray,
        seed: int,
    ) -> ExperimentResult:
        if not _HAS_RF:
            return ExperimentResult(
                model_name="Random Forest (unavailable)",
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

        rf = RandomForestClassifier(n_estimators=100, random_state=seed)
        tracemalloc.start()
        t0 = time.monotonic()
        rf.fit(X_train, y_train)
        train_time = time.monotonic() - t0
        _, peak_mem = tracemalloc.get_traced_memory()
        tracemalloc.stop()

        t0 = time.monotonic()
        predictions = rf.predict(X_test)
        probs = rf.predict_proba(X_test)
        infer_time = (time.monotonic() - t0) / len(X_test) * 1000

        return self._make_result(
            model_name="Random Forest",
            model_type="classical",
            y_true=y_test,
            y_pred=predictions,
            probs_list=[{"0": p[0], "1": p[1]} for p in probs],
            y_test=y_test,
            train_time=train_time,
            infer_time=infer_time,
            peak_mem=peak_mem / (1024 * 1024),
            metadata={"n_estimators": 100},
        )

    def _run_xgboost(
        self,
        X_train: np.ndarray,
        y_train: np.ndarray,
        X_test: np.ndarray,
        y_test: list[int],
        seed: int,
    ) -> ExperimentResult:
        if not _HAS_XGB:
            return ExperimentResult(
                model_name="XGBoost (unavailable)",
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
                metadata={"error": "XGBoost not available"},
            )

        xgb = XGBClassifier(
            n_estimators=100,
            random_state=seed,
            eval_metric="logloss",
            verbosity=0,
        )
        tracemalloc.start()
        t0 = time.monotonic()
        xgb.fit(X_train, y_train)
        train_time = time.monotonic() - t0
        _, peak_mem = tracemalloc.get_traced_memory()
        tracemalloc.stop()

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
            peak_mem=peak_mem / (1024 * 1024),
            metadata={"n_estimators": 100},
        )

    def _make_result(
        self,
        model_name: str,
        model_type: str,
        y_true: list[int],
        y_pred: list[int],
        probs_list: list[dict],
        y_test: list[int],
        train_time: float,
        infer_time: float,
        peak_mem: float,
        circuit_depth: int = 0,
        qubit_count: int = 0,
        shot_count: int = 0,
        support_vectors: int = 0,
        num_params: int = 0,
        converged: bool = False,
        iterations: int = 0,
        final_loss: float = 0.0,
        metadata: dict | None = None,
    ) -> ExperimentResult:
        """Compute metrics and create ExperimentResult."""
        y_true_arr = np.array(y_test)
        y_pred_arr = np.array(y_pred)

        accuracy = accuracy_score(y_test, y_pred)
        precision = precision_score(y_test, y_pred, average="macro", zero_division=0)
        recall = recall_score(y_test, y_pred, average="macro", zero_division=0)
        f1 = f1_score(y_test, y_pred, average="macro", zero_division=0)

        # Compute ROC-AUC and PR-AUC from probabilities
        y_scores = np.array([p.get("1", p.get("1.0", 0.0)) for p in probs_list])
        try:
            roc_auc = roc_auc_score(y_test, y_scores)
        except ValueError:
            roc_auc = 0.0
        try:
            pr_auc = average_precision_score(y_test, y_scores)
        except ValueError:
            pr_auc = 0.0

        return ExperimentResult(
            experiment_id=f"{self.config.dataset_adapter}_{self.config.random_state}",
            dataset_name=self.config.dataset_adapter,
            model_name="",
            model_type="",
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
            num_params=num_params,
            converged=converged,
            iterations=iterations,
            final_loss=final_loss,
            metadata=metadata or {},
        )

    def run(
        self,
        feature_maps: list | None = None,
        include_vqc: bool = True,
    ) -> list[ExperimentResult]:
        """Run the full benchmark suite."""
        feature_maps = feature_maps or [AngleEncodingMap(num_qubits=self.config.num_qubits)]
        all_results = []

        for seed in range(self.config.random_state, self.config.random_state + self.config.num_seeds):
            # Load dataset
            adapter = self._create_dataset_adapter()
            X_train, X_test, y_train, y_test = adapter.get_splits(
                test_size=self.config.test_size,
                random_state=self.config.random_state + self.config.seed_offset * 1000,
            )

            # Cap training samples for quantum models (O(n^2) kernel)
            cap = min(len(X_train), 50)
            x_sub = X_train[:cap]
            y_sub = y_train[:cap]

            # QSVM with angle encoding
            for fm in feature_maps:
                logger.info(f"Running QSVM with {fm.name} (seed={seed})")
                results.append(self._run_qsvm(
                    X_train[:50], y_train[:50], X_test, y_test, fm, seed
                ))

            # Classical SVM
            results.append(self._run_classical_svm(X_train, y_train, X_test, y_test, seed))

            # Random Forest
            if _HAS_RF:
                results.append(self._run_random_forest(X_train, y_train, X_test, y_test, seed))

            # XGBoost
            if _HAS_XGB:
                results.append(self._run_xgboost(X_train, y_train, X_test, y_test, seed))

            # VQC
            if include_vqc:
                for fm in feature_maps:
                    results.append(self._run_vqc(X_train, y_train, X_test, y_test, fm, seed))

            all_results.extend(results)

        return all_results

    def aggregate_results(self) -> list:
        """Aggregate results across seeds."""
        if not self._results:
            return []

        grouped = {}
        for r in self._results:
            base_name = r.model_name.split(" (seed=")[0]
            grouped.setdefault(base_name, []).append(r)

        aggregated = []
        for model_name, results in grouped.items():
            def mean_std(vals):
                m = np.mean(vals)
                s = np.std(vals, ddof=1) if len(vals) > 1 else 0.0
                ci = self._confidence_interval(m, s, len(vals))
                return m, s, ci

            def mean_std(vals):
                m = np.mean(vals)
                s = np.std(vals, ddof=1) if len(vals) > 1 else 0.0
                ci = self._confidence_interval(m, s, len(vals))
                return m, s, ci

            accs = [r.accuracy for r in results]
            precs = [r.precision for r in results]
            recs = [r.recall for r in results]
            f1s = [r.f1 for r in results]
            roc_aucs = [r.roc_auc for r in results]
            pr_aucs = [r.pr_auc for r in results]

            agg = AggregatedResult(
                model_name=model_name,
                model_type=results[0].model_type,
                n_runs=len(results),
                accuracy_mean=mean_std(accs)[0],
                accuracy_std=mean_std(accs)[1],
                accuracy_ci=mean_std(accs)[2],
                precision_mean=mean_std(precs)[0],
                precision_std=mean_std(precs)[1],
                precision_ci=mean_std(precs)[2],
                recall_mean=mean_std(recs)[0],
                recall_std=mean_std(recs)[1],
                recall_ci=mean_std(recs)[2],
                f1_mean=mean_std(f1s)[0],
                f1_std=mean_std(f1s)[1],
                f1_ci=mean_std(f1s)[2],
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

        return aggregated

    def _confidence_interval(self, mean: float, std: float, n: int) -> tuple[float, float]:
        if n <= 1:
            return (mean, mean)
        alpha = 1 - 0.95
        t_val = stats.t.ppf(1 - 0.025, n - 1)
        margin = t_val * std / math.sqrt(n)
        return (mean - margin, mean + margin)

    def _confidence_interval(self, mean: float, std: float, n: int) -> tuple[float, float]:
        if n <= 1:
            return (mean, mean)
        alpha = 1 - 0.95
        t_val = stats.t.ppf(1 - alpha / 2, n - 1)
        margin = t_val * std / math.sqrt(n)
        return (mean - margin, mean + margin)

    def summary(self) -> dict:
        """Return summary of all results."""
        self.aggregate_results()
        return {
            "config": asdict(self.config),
            "individual_results": [asdict(r) for r in self._results],
            "aggregated": [asdict(a) for a in self._aggregated],
        }


# Export
__all__ = [
    "ExperimentConfig",
    "ExperimentResult",
    "AggregatedResult",
    "DatasetExperiment",
]
