"""E3/E4/E5: standalone quantum experiments (feature maps, scaling, multi-seed).

E3 compares encoding maps (angle, Pauli, ZZ; amplitude attempted) with the same
QSVM/kernel stack the pipeline uses. E4 sweeps qubits, shots and the training
cap to expose cost/accuracy trade-offs. E5 repeats the full pipeline comparison
across seeds to check that any observed difference is stable.

All execution is on the numpy LocalSimulatorBackend (no Qiskit, no hardware).
Artifacts are written next to this script; no application file is modified.
"""

from __future__ import annotations

import argparse
import asyncio
import csv
import importlib.util
import json
import statistics
import sys
import time
from pathlib import Path
from typing import Any, Callable

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(HERE))

from sklearn.preprocessing import StandardScaler  # noqa: E402

from q_guardian.evaluation.metrics import detection_metrics  # noqa: E402
from q_guardian.evaluation.pipeline import HybridEvaluator  # noqa: E402
from q_guardian.quantum.backends.simulator import LocalSimulatorBackend  # noqa: E402
from q_guardian.quantum.feature_maps.amplitude_encoding import AmplitudeEncodingMap  # noqa: E402
from q_guardian.quantum.feature_maps.angle_encoding import AngleEncodingMap  # noqa: E402
from q_guardian.quantum.feature_maps.pauli_feature_map import PauliFeatureMap  # noqa: E402
from q_guardian.quantum.feature_maps.zz_feature_map import ZZFeatureMap  # noqa: E402
from q_guardian.quantum.kernels.quantum_kernel import QuantumKernelEstimator  # noqa: E402
from q_guardian.quantum.models.qsvm import QSVMModel  # noqa: E402

# import sibling pipeline driver (module has no package; load by path)
_spec = importlib.util.spec_from_file_location(
    "rpe", HERE / "run_pipeline_experiments.py"
)
assert _spec and _spec.loader
rpe = importlib.util.module_from_spec(_spec)
sys.modules["rpe"] = rpe
_spec.loader.exec_module(rpe)
Sample = rpe.Sample
load_samples = rpe.load_samples
stratified_folds = rpe.stratified_folds

THRESHOLD = 0.5


def metrics_from_scores(y: list[int], scores: list[float]) -> dict[str, Any]:
    m = detection_metrics(y, scores, THRESHOLD)
    m["balanced_accuracy"] = (m["recall"] + m["specificity"]) / 2.0
    return m


def summarize(fold_metrics: list[dict[str, Any]], keys: list[str]) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for key in keys:
        vals = [fm[key] for fm in fold_metrics if key in fm]
        if not vals:
            continue
        out.append(
            {
                "metric": key,
                "mean": round(statistics.fmean(vals), 6),
                "std": round(statistics.stdev(vals), 6) if len(vals) > 1 else 0.0,
                "min": round(min(vals), 6),
                "max": round(max(vals), 6),
                "folds": len(vals),
            }
        )
    return out


def run_qsvm_cv(
    samples: list[Sample],
    *,
    feature_count: int,
    shots: int,
    cap: int,
    k: int,
    seed: int,
    map_name: str,
    map_factory: Callable[[int], Any],
) -> dict[str, Any]:
    folds = stratified_folds(samples, k, seed)
    extractor = HybridEvaluator(quantum=False)
    vec = {s.sample_id: extractor.vector(s.text) for s in samples}

    fold_metrics: list[dict[str, Any]] = []
    fold_meta: list[dict[str, Any]] = []
    status = "ok"
    error = ""

    for fold_idx, (train, test) in enumerate(folds, start=1):
        x_train_raw = [vec[s.sample_id] for s in train]
        x_test_raw = [vec[s.sample_id] for s in test]
        scaler = StandardScaler().fit(x_train_raw)
        x_train = scaler.transform(x_train_raw)[:, :feature_count]
        x_test = scaler.transform(x_test_raw)[:, :feature_count]
        y_train = [s.label for s in train]
        y_test = [s.label for s in test]

        if len(x_train) > cap:
            x_train = x_train[:cap]
            y_train = y_train[:cap]

        try:
            backend = LocalSimulatorBackend(
                num_qubits=feature_count, shots=shots, seed=seed
            )
            fmap = map_factory(feature_count)
            kernel = QuantumKernelEstimator(feature_map=fmap, backend=backend, shots=shots)
            model = QSVMModel(kernel=kernel, feature_map=fmap)
            t0 = time.perf_counter()
            model.train([[float(v) for v in row] for row in x_train], y_train)
            train_s = time.perf_counter() - t0

            t1 = time.perf_counter()
            scores: list[float] = []
            valid = 0
            for row in x_test:
                out = asyncio.run(model.predict([float(v) for v in row]))
                if out.get("degenerate"):
                    scores.append(0.5)
                    continue
                probs = out.get("probabilities", {})
                benign = float(probs.get("0", probs.get("benign", 0.0)))
                scores.append(max(0.0, min(1.0, 1.0 - benign)))
                valid += 1
            infer_s = time.perf_counter() - t1
        except Exception as exc:  # recorded, not hidden
            status = "error"
            error = f"{type(exc).__name__}: {exc}"
            print(f"  fold {fold_idx}: {map_name} failed: {error}", flush=True)
            continue

        m = metrics_from_scores(y_test, scores)
        m["scored"] = valid
        m["total"] = len(y_test)
        m["train_s"] = round(train_s, 4)
        m["infer_s"] = round(infer_s, 4)
        m["infer_ms_per_sample"] = round(1000.0 * infer_s / max(1, len(y_test)), 3)
        cond = model.conditioning_diagnostics
        m["condition_number"] = (
            cond.get("condition_number") if isinstance(cond, dict) else None
        )
        fold_metrics.append(m)
        fold_meta.append(
            {
                "fold": fold_idx,
                "train": len(x_train),
                "test": len(x_test),
                "train_s": round(train_s, 4),
                "infer_s": round(infer_s, 4),
                "valid": valid,
            }
        )
        print(
            f"  fold {fold_idx}/{len(folds)} {map_name}: auc={m['roc_auc']:.3f} "
            f"bal={m['balanced_accuracy']:.3f} train={train_s:.2f}s infer={infer_s:.2f}s",
            flush=True,
        )

    return {
        "status": status,
        "error": error,
        "fold_metrics": fold_metrics,
        "fold_meta": fold_meta,
        "summary": summarize(
            fold_metrics,
            [
                "accuracy",
                "balanced_accuracy",
                "precision",
                "recall",
                "specificity",
                "f1_score",
                "roc_auc",
                "pr_auc",
                "matthews_corrcoef",
                "expected_calibration_error",
                "brier_score",
                "train_s",
                "infer_s",
                "infer_ms_per_sample",
                "scored",
            ],
        ),
    }


MAPS: dict[str, Callable[[int], Any]] = {
    "angle": lambda n: AngleEncodingMap(num_qubits=n),
    "pauli": lambda n: PauliFeatureMap(num_qubits=n, depth=2),
    "zz": lambda n: ZZFeatureMap(num_qubits=n, depth=2, entanglement="linear"),
}


def e3(samples: list[Sample], k: int, seed: int, shots: int, cap: int) -> dict[str, Any]:
    results: dict[str, Any] = {}
    rows: list[dict[str, Any]] = []
    for name, factory in MAPS.items():
        print(f"E3 map={name}", flush=True)
        res = run_qsvm_cv(
            samples,
            feature_count=5,
            shots=shots,
            cap=cap,
            k=k,
            seed=seed,
            map_name=name,
            map_factory=factory,
        )
        results[name] = res
        for r in res["summary"]:
            rows.append(
                {
                    "config": name,
                    "status": res["status"],
                    "error": res["error"],
                    **r,
                    "train_s_mean": round(
                        statistics.fmean(fm["train_s"] for fm in res["fold_metrics"]), 4
                    )
                    if res["fold_metrics"]
                    else "",
                    "infer_ms_per_sample_mean": round(
                        statistics.fmean(fm["infer_ms_per_sample"] for fm in res["fold_metrics"]), 3
                    )
                    if res["fold_metrics"]
                    else "",
                }
            )
    # amplitude encoding: 2^5 = 32 features; attempt and record incompatibility honestly
    print("E3 map=amplitude (attempt)", flush=True)
    amp = run_qsvm_cv(
        samples,
        feature_count=32,
        shots=shots,
        cap=cap,
        k=k,
        seed=seed,
        map_name="amplitude",
        map_factory=lambda n: AmplitudeEncodingMap(num_qubits=5),
    )
    results["amplitude"] = amp
    for r in amp["summary"]:
        rows.append(
            {
                "config": "amplitude",
                "status": amp["status"],
                "error": amp["error"],
                **r,
                "train_s_mean": "",
                "infer_ms_per_sample_mean": "",
            }
        )
    e3_fields = [
        "config", "status", "error", "metric", "mean", "std", "min", "max",
        "folds", "train_s_mean", "infer_ms_per_sample_mean",
    ]
    with open(HERE / "e3_feature_maps.csv", "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=e3_fields, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)
    return results


def e4(samples: list[Sample]) -> dict[str, Any]:
    rows: list[dict[str, Any]] = []
    results: dict[str, Any] = {}

    def run(config_label: str, sweep: str, **kwargs: Any) -> None:
        print(f"E4 {sweep}: {config_label}", flush=True)
        res = run_qsvm_cv(samples, map_name="angle", map_factory=MAPS["angle"], **kwargs)
        results[config_label] = res
        fm = res["fold_metrics"]
        if not fm:
            rows.append(
                {
                    "sweep": sweep,
                    "config": config_label,
                    "status": res["status"],
                    "error": res["error"],
                }
            )
            return
        cap = kwargs["cap"]
        test_n = res["fold_meta"][0]["test"] if res["fold_meta"] else 0
        calls = cap * (cap + 1) // 2 + test_n * cap
        for metric in [
            "balanced_accuracy",
            "f1_score",
            "roc_auc",
            "matthews_corrcoef",
            "train_s",
            "infer_ms_per_sample",
            "scored",
        ]:
            vals = [m[metric] for m in fm if metric in m]
            rows.append(
                {
                    "sweep": sweep,
                    "config": config_label,
                    "status": res["status"],
                    "error": res["error"],
                    "metric": metric,
                    "mean": round(statistics.fmean(vals), 6),
                    "std": round(statistics.stdev(vals), 6) if len(vals) > 1 else 0.0,
                    "folds": len(vals),
                    "kernel_calls_per_fold": calls,
                }
            )

    # qubit / feature-count sweep
    for n in [3, 4, 5, 6]:
        run(f"qubits={n}", "qubits", feature_count=n, shots=128, cap=40, k=3, seed=42)
    # shot sweep (small cap keeps the O(shots) sampling cost bounded)
    for s in [128, 512, 1024]:
        run(f"shots={s}", "shots", feature_count=5, shots=s, cap=20, k=2, seed=42)
    # training-cap sweep
    for c in [20, 40, 80]:
        run(f"cap={c}", "cap", feature_count=5, shots=128, cap=c, k=3, seed=42)

    e4_fields = [
        "sweep", "config", "status", "error", "metric", "mean", "std",
        "folds", "kernel_calls_per_fold",
    ]
    with open(HERE / "e4_scaling.csv", "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=e4_fields, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)
    return results


def e5(samples: list[Sample], k: int, cap: int, seeds: list[int]) -> dict[str, Any]:
    rows: list[dict[str, Any]] = []
    per_seed: dict[str, Any] = {}
    for seed in seeds:
        print(f"E5 seed={seed}", flush=True)
        kwargs = {
            "quantum": True,
            "quantum_shots": 128,
            "quantum_feature_count": 5,
            "quantum_cap": cap,
            "n_estimators": 50,
            "random_state": seed,
        }
        res = rpe.run_cv(samples, kwargs, k, seed, THRESHOLD)
        per_seed[str(seed)] = res["metrics"]
        for cfg in ["hybrid_full", "hybrid_without_qsvm", "qsvm"]:
            m = res["metrics"].get(cfg)
            if not m:
                continue
            for metric in [
                "accuracy",
                "balanced_accuracy",
                "f1_score",
                "roc_auc",
                "matthews_corrcoef",
                "specificity",
                "recall",
            ]:
                rows.append(
                    {
                        "seed": seed,
                        "config": cfg,
                        "metric": metric,
                        "value": round(m[metric], 6),
                        "scored": m["scored"],
                        "total": m["total"],
                    }
                )

    with open(HERE / "e5_multiseed.csv", "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)

    agg: list[dict[str, Any]] = []
    for cfg in ["hybrid_full", "hybrid_without_qsvm", "qsvm"]:
        for metric in [
            "balanced_accuracy",
            "f1_score",
            "roc_auc",
            "matthews_corrcoef",
            "specificity",
            "recall",
        ]:
            vals = [
                r["value"]
                for r in rows
                if r["config"] == cfg and r["metric"] == metric
            ]
            if not vals:
                continue
            agg.append(
                {
                    "config": cfg,
                    "metric": metric,
                    "mean": round(statistics.fmean(vals), 6),
                    "std": round(statistics.stdev(vals), 6) if len(vals) > 1 else 0.0,
                    "min": round(min(vals), 6),
                    "max": round(max(vals), 6),
                    "seeds": len(vals),
                }
            )
    with open(HERE / "e5_multiseed_aggregate.csv", "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(agg[0].keys()))
        w.writeheader()
        w.writerows(agg)
    return {"per_seed": per_seed, "aggregate": agg}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--k", type=int, default=5)
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--shots", type=int, default=128)
    ap.add_argument("--cap", type=int, default=40)
    ap.add_argument("--experiments", default="e3,e4,e5")
    ap.add_argument("--quick", action="store_true")
    ap.add_argument("--e5-seeds", default="42,123,456")
    args = ap.parse_args()
    if args.quick:
        args.k = 2
    which = {x.strip() for x in args.experiments.split(",") if x.strip()}

    samples = load_samples(HERE / "benchmark_binary_meta.jsonl")
    summary: dict[str, Any] = {
        "config": vars(args),
        "n_samples": len(samples),
        "backend": "LocalSimulatorBackend (numpy statevector, no Qiskit/hardware)",
    }

    if "e3" in which:
        summary["e3"] = e3(samples, args.k, args.seed, args.shots, args.cap)
    if "e4" in which:
        summary["e4"] = e4(samples)
    if "e5" in which:
        seeds = [int(x) for x in args.e5_seeds.split(",") if x.strip()]
        summary["e5"] = e5(samples, args.k, args.cap, seeds)

    with open(HERE / "quantum_experiments_summary.json", "w", encoding="utf-8") as f:
        json.dump(summary, f, indent=2, default=str)
    print("done", flush=True)


if __name__ == "__main__":
    main()
