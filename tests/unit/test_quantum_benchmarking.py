"""Tests for QuantumBenchmark framework."""

from __future__ import annotations

import math

import pytest

from q_guardian.quantum.benchmarking import BenchmarkResult, BenchmarkConfig, QuantumBenchmark


class TestBenchmarkResult:
    def test_creation(self) -> None:
        r = BenchmarkResult(
            model_name="TestModel",
            model_type="quantum",
            accuracy=0.85,
            precision=0.80,
            recall=0.90,
            f1=0.85,
            training_time_s=1.5,
            inference_time_ms=2.5,
            circuit_depth=10,
            qubit_count=4,
            shot_count=1024,
        )
        assert r.model_name == "TestModel"
        assert r.model_type == "quantum"
        assert r.accuracy == 0.85


class TestQuantumBenchmark:
    def setup_method(self) -> None:
        self.bench = QuantumBenchmark(BenchmarkConfig(num_qubits=2, shots=512, seed=42, n_seeds=1))

    def test_defaults(self) -> None:
        assert self.bench.config.num_qubits == 2
        assert self.bench.config.shots == 512
        assert self.bench.config.seed == 42
        assert self.bench.config.test_size == 0.3
        assert self.bench._results == []

    def test_prepare_data(self) -> None:
        X = [[0.1, 0.2], [0.3, 0.4], [0.5, 0.6], [0.7, 0.8], [0.9, 1.0], [1.1, 1.2]]
        y = [0, 0, 0, 1, 1, 1]
        X_train, X_test, y_train, y_test = self.bench._prepare_data(X, y)
        assert len(X_train) + len(X_test) == len(X)
        assert len(y_train) + len(y_test) == len(y)

    def test_run_full_benchmark(self) -> None:
        # Generate simple separable data
        X = []
        y = []
        for i in range(40):
            if i < 20:
                X.append([0.1 * i, 0.1 * i])
                y.append(0)
            else:
                X.append([math.pi - 0.1 * i, math.pi - 0.1 * i])
                y.append(1)

        results = self.bench.run(X, y, include_vqc=True)
        assert len(results) == 5  # QSVM angle, Classical SVM, Random Forest, XGBoost, VQC

        model_names = [r.model_name for r in results]
        assert any("QSVM" in n for n in model_names)
        assert any("Classical SVM" in n for n in model_names)
        assert any("Random Forest" in n for n in model_names)
        assert any("XGBoost" in n for n in model_names)
        assert any("VQC" in n for n in model_names)

        for r in results:
            assert 0.0 <= r.accuracy <= 1.0
            assert 0.0 <= r.precision <= 1.0
            assert 0.0 <= r.recall <= 1.0
            assert 0.0 <= r.f1 <= 1.0
            assert r.training_time_s >= 0.0
            assert r.inference_time_ms >= 0.0

    def test_run_without_vqc(self) -> None:
        X = [[0.1, 0.2], [0.3, 0.4], [0.5, 0.6], [0.7, 0.8]]
        y = [0, 0, 1, 1]
        results = self.bench.run(X, y, include_vqc=False)
        assert len(results) == 4  # QSVM angle, Classical SVM, Random Forest, XGBoost
        model_names = [r.model_name for r in results]
        assert "VQC" not in model_names

    def test_summary(self) -> None:
        X = [[0.1, 0.2], [0.3, 0.4], [0.5, 0.6], [0.7, 0.8]]
        y = [0, 0, 1, 1]
        self.bench.run(X, y, include_vqc=False)
        summary = self.bench.summary()
        assert "results" in summary
        assert summary["num_qubits"] == 2
        assert summary["shots"] == 512
        assert len(summary["results"]) == 4
        for r in summary["results"]:
            assert "model_name" in r
            assert "accuracy" in r
            assert "training_time_s" in r

    def test_empty_summary(self) -> None:
        summary = self.bench.summary()
        assert "message" in summary
