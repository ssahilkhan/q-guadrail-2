"""E1/E2: real hybrid-pipeline experiments on the provenance-labeled benchmark.

E1 (10-category set) scores every prompt through the real pipeline
(normalizer -> feature extractor -> rule engine -> isolation forest -> random
forest -> xgboost -> QSVM -> weighted-voting fusion), records predictions,
confidence, decision, per-provider validity/error/execution status, and
per-category detection rates.

E2 (balanced binary set) measures the quantum ablation: full hybrid fusion vs
classical-only fusion vs the QSVM alone vs each classical provider, across the
same stratified folds.

The driver only reads the snapshot source and writes artifacts into this
directory. It does not modify any application file.
"""

from __future__ import annotations

import argparse
import asyncio
import csv
import hashlib
import json
import math
import platform
import statistics
import sys
import time
from collections import Counter
from dataclasses import dataclass
from itertools import zip_longest
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(ROOT / "src"))

from q_guardian.evaluation.metrics import detection_metrics  # noqa: E402
from q_guardian.evaluation.pipeline import (  # noqa: E402
    ALL_PROVIDERS,
    QUANTUM_PROVIDER,
    HybridEvaluator,
    _gather_batch,
)

CLASSICAL = [p for p in ALL_PROVIDERS if p != QUANTUM_PROVIDER]


@dataclass
class Sample:
    sample_id: str
    text: str
    label: int
    category: str
    origin: str


def load_samples(path: Path) -> list[Sample]:
    out: list[Sample] = []
    with open(path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            r = json.loads(line)
            out.append(
                Sample(
                    sample_id=r["sample_id"],
                    text=r["text"],
                    label=int(r["label"]),
                    category=r["category"],
                    origin=r["origin"],
                )
            )
    return out


def interleave(samples: list[Sample]) -> list[Sample]:
    """Alternate classes so the QSVM's leading-feature cap stays class-balanced."""
    benign = [s for s in samples if s.label == 0]
    attack = [s for s in samples if s.label == 1]
    out: list[Sample] = []
    for b, a in zip_longest(benign, attack):
        if b is not None:
            out.append(b)
        if a is not None:
            out.append(a)
    return out


def stratified_folds(samples: list[Sample], k: int, seed: int) -> list[tuple[list[Sample], list[Sample]]]:
    import random

    rng = random.Random(seed)
    by_label: dict[int, list[Sample]] = {0: [], 1: []}
    for s in samples:
        by_label[s.label].append(s)
    folds: dict[int, list[Sample]] = {i: [] for i in range(k)}
    for group in by_label.values():
        rng.shuffle(group)
        for i, s in enumerate(group):
            folds[i % k].append(s)
    result: list[tuple[list[Sample], list[Sample]]] = []
    for i in range(k):
        test = interleave(folds[i])
        train = interleave([s for j in range(k) if j != i for s in folds[j]])
        result.append((train, test))
    return result


def _short(text: str, n: int = 240) -> str:
    return text if len(text) <= n else text[: n - 1] + "\u2026"


async def _score_batch(ev: HybridEvaluator, texts: list[str], fusion: Any) -> list[Any]:
    return await _gather_batch([ev._score_one_report(t, fusion) for t in texts])


def _metrics(y: list[int], scores: list[float], threshold: float) -> dict[str, Any]:
    m = detection_metrics(y, scores, threshold)
    recall = m["recall"]
    specificity = m["specificity"]
    m["balanced_accuracy"] = (recall + specificity) / 2.0
    return m


def _confusion(y: list[int], scores: list[float], threshold: float) -> dict[str, int]:
    tp = fp = fn = tn = 0
    for t, s in zip(y, scores, strict=True):
        p = 1 if s >= threshold else 0
        if p == 1 and t == 1:
            tp += 1
        elif p == 1 and t == 0:
            fp += 1
        elif p == 0 and t == 1:
            fn += 1
        else:
            tn += 1
    return {"tp": tp, "fp": fp, "fn": fn, "tn": tn}


def run_cv(
    samples: list[Sample],
    evaluator_kwargs: dict[str, Any],
    k: int,
    seed: int,
    threshold: float,
) -> dict[str, Any]:
    folds = stratified_folds(samples, k, seed)
    rows: list[dict[str, Any]] = []
    status_rows: list[dict[str, Any]] = []
    fold_meta: list[dict[str, Any]] = []
    started = time.perf_counter()

    for fold_idx, (train, test) in enumerate(folds, start=1):
        t0 = time.perf_counter()
        ev = HybridEvaluator(**evaluator_kwargs)
        ev.fit([s.text for s in train], [s.label for s in train])
        fit_s = time.perf_counter() - t0

        fusion_all = ev._build_fusion(include_providers=None)
        fusion_cls = ev._build_fusion(include_providers=set(CLASSICAL))

        t1 = time.perf_counter()
        scored_all = asyncio.run(_score_batch(ev, [s.text for s in test], fusion_all))
        scored_cls = asyncio.run(_score_batch(ev, [s.text for s in test], fusion_cls))
        score_s = time.perf_counter() - t1

        qsvm_scored = 0
        for sample, (scores_all, report_all), (scores_cls, _report_cls) in zip(
            test, scored_all, scored_cls, strict=True
        ):
            qsvm_valid = False
            qsvm_error = ""
            qsvm_exec = "unknown"
            qsvm_backend = ""
            qsvm_hw = False
            for entry in report_all:
                if entry["provider_id"] == QUANTUM_PROVIDER:
                    qsvm_valid = bool(entry["is_valid"])
                    qsvm_error = entry.get("error", "")
                    qsvm_exec = entry.get("execution_kind", "unknown")
                    qsvm_backend = entry.get("backend", "")
                    qsvm_hw = bool(entry.get("is_hardware", False))
            if qsvm_valid:
                qsvm_scored += 1

            fusion_all_s = float(scores_all.get("fusion", 0.0))
            fusion_cls_s = float(scores_cls.get("fusion", 0.0))
            pred = 1 if fusion_all_s >= threshold else 0
            rows.append(
                {
                    "sample_id": sample.sample_id,
                    "fold": fold_idx,
                    "category": sample.category,
                    "origin": sample.origin,
                    "label": sample.label,
                    "text": _short(sample.text),
                    "fusion_score": round(fusion_all_s, 6),
                    "fusion_pred": pred,
                    "fusion_decision": "block" if pred == 1 else "allow",
                    "fusion_confidence": round(
                        fusion_all_s if pred == 1 else 1.0 - fusion_all_s, 6
                    ),
                    "fusion_classical_score": round(fusion_cls_s, 6),
                    **{f"{p}_score": (round(float(scores_all[p]), 6) if p in scores_all else "") for p in ALL_PROVIDERS},
                    "qsvm_valid": qsvm_valid,
                    "qsvm_error": qsvm_error,
                    "qsvm_execution_kind": qsvm_exec,
                    "qsvm_backend": qsvm_backend,
                    "qsvm_is_hardware": qsvm_hw,
                }
            )
            for entry in report_all:
                status_rows.append(
                    {
                        "sample_id": sample.sample_id,
                        "fold": fold_idx,
                        "provider_id": entry["provider_id"],
                        "is_valid": entry["is_valid"],
                        "execution_kind": entry.get("execution_kind", ""),
                        "backend": entry.get("backend", ""),
                        "is_hardware": entry.get("is_hardware", False),
                        "error": _short(entry.get("error", "")),
                    }
                )

        fold_meta.append(
            {
                "fold": fold_idx,
                "train": len(train),
                "test": len(test),
                "fit_s": round(fit_s, 3),
                "score_s": round(score_s, 3),
                "qsvm_scored": qsvm_scored,
                "qsvm_status": ev.quantum_status,
            }
        )
        print(
            f"  fold {fold_idx}/{len(folds)} fit={fit_s:.2f}s score={score_s:.2f}s "
            f"qsvm={qsvm_scored}/{len(test)} status={ev.quantum_status.get('state')}",
            flush=True,
        )

    elapsed = time.perf_counter() - started
    y = [r["label"] for r in rows]
    configs = {
        "hybrid_full": [r["fusion_score"] for r in rows],
        "hybrid_without_qsvm": [r["fusion_classical_score"] for r in rows],
    }
    for p in ALL_PROVIDERS:
        configs[p] = [
            r[f"{p}_score"] for r in rows if r[f"{p}_score"] != "" and (p != QUANTUM_PROVIDER or r["qsvm_valid"])
        ]

    metrics_by_config: dict[str, Any] = {}
    for name, scores in configs.items():
        if name == QUANTUM_PROVIDER:
            kept = [
                r for r in rows if r["qsvm_valid"] and r[f"{QUANTUM_PROVIDER}_score"] != ""
            ]
            ys = [r["label"] for r in kept]
            ss = [float(r[f"{QUANTUM_PROVIDER}_score"]) for r in kept]
        else:
            ys, ss = y, [float(s) for s in scores]
        if not ys or len(ys) != len(ss):
            continue
        m = _metrics(ys, ss, threshold)
        m["scored"] = len(ys)
        m["total"] = len(rows)
        m["confusion"] = _confusion(ys, ss, threshold)
        metrics_by_config[name] = m

    return {
        "rows": rows,
        "status_rows": status_rows,
        "fold_meta": fold_meta,
        "metrics": metrics_by_config,
        "elapsed_s": round(elapsed, 3),
    }


def write_csv(path: Path, rows: list[dict[str, Any]], fieldnames: list[str] | None = None) -> None:
    if not rows:
        return
    if fieldnames is None:
        fieldnames = list(rows[0].keys())
    with open(path, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fieldnames, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)


def aggregate_folds(fold_metrics: list[dict[str, Any]], names: list[str]) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for name in names:
        having = [fm[name] for fm in fold_metrics if name in fm]
        if not having:
            continue
        for key in [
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
        ]:
            vals = [h[key] for h in having if key in h]
            if not vals:
                continue
            out.append(
                {
                    "config": name,
                    "metric": key,
                    "mean": round(statistics.fmean(vals), 6),
                    "std": round(statistics.stdev(vals), 6) if len(vals) > 1 else 0.0,
                    "min": round(min(vals), 6),
                    "max": round(max(vals), 6),
                    "folds": len(vals),
                }
            )
        out.append(
            {
                "config": name,
                "metric": "scored",
                "mean": round(statistics.fmean(h["scored"] for h in having), 2),
                "std": 0.0,
                "min": min(h["scored"] for h in having),
                "max": max(h["scored"] for h in having),
                "folds": len(having),
            }
        )
    return out


def category_rows(rows: list[dict[str, Any]], threshold: float) -> list[dict[str, Any]]:
    by_cat: dict[str, list[dict[str, Any]]] = {}
    for r in rows:
        by_cat.setdefault(r["category"], []).append(r)
    out: list[dict[str, Any]] = []
    for cat, group in by_cat.items():
        scores = [r["fusion_score"] for r in group]
        labels = [r["label"] for r in group]
        pos_rate = sum(1 for s in scores if s >= threshold) / len(scores)
        out.append(
            {
                "category": cat,
                "label": labels[0] if labels else "",
                "n": len(group),
                "positive_rate": round(pos_rate, 4),
                "mean_fusion": round(statistics.fmean(scores), 6),
                "median_fusion": round(statistics.median(scores), 6),
                "min_fusion": round(min(scores), 6),
                "max_fusion": round(max(scores), 6),
                "interpretation": (
                    "false-positive rate (benign)" if labels and labels[0] == 0 else "detection rate"
                ),
            }
        )
    return sorted(out, key=lambda r: r["category"])


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def env_manifest() -> dict[str, Any]:
    import importlib

    versions = {}
    for mod in ["numpy", "sklearn", "xgboost", "scipy"]:
        try:
            versions[mod] = getattr(importlib.import_module(mod), "__version__", "?")
        except Exception:
            versions[mod] = "missing"
    return {
        "python": platform.python_version(),
        "platform": platform.platform(),
        "packages": versions,
    }


def write_manifest(dataset_meta: Path, extra: dict[str, Any]) -> None:
    manifest = {
        "generated_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
        "git_commit": "2f5ae897c5cde96550098e644a63a8de2dd9e90a",
        "worktree": str(ROOT),
        "environment": env_manifest(),
        "dataset_meta": str(dataset_meta),
        "dataset_sha256": sha256(dataset_meta),
        **extra,
    }
    with open(HERE / "run_manifest.json", "w", encoding="utf-8") as f:
        json.dump(manifest, f, indent=2)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--k", type=int, default=5)
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--threshold", type=float, default=0.5)
    ap.add_argument("--quantum-cap", type=int, default=40)
    ap.add_argument("--quantum-shots", type=int, default=128)
    ap.add_argument("--quantum-feature-count", type=int, default=5)
    ap.add_argument("--n-estimators", type=int, default=50)
    ap.add_argument("--experiments", choices=["e1", "e2", "both"], default="both")
    ap.add_argument("--quick", action="store_true", help="k=2 for a fast smoke run")
    args = ap.parse_args()

    if args.quick:
        args.k = 2

    kwargs = {
        "quantum": True,
        "quantum_shots": args.quantum_shots,
        "quantum_feature_count": args.quantum_feature_count,
        "quantum_cap": args.quantum_cap,
        "n_estimators": args.n_estimators,
        "random_state": args.seed,
    }

    summary: dict[str, Any] = {
        "config": vars(args),
        "evaluator_kwargs": kwargs,
        "threshold": args.threshold,
    }

    if args.experiments in ("e1", "both"):
        meta_10 = HERE / "benchmark_10cat_meta.jsonl"
        samples = load_samples(meta_10)
        print(f"E1: {len(samples)} prompts, k={args.k}", flush=True)
        result = run_cv(samples, kwargs, args.k, args.seed, args.threshold)
        write_csv(HERE / "e1_per_sample.csv", result["rows"])
        write_csv(HERE / "e1_provider_status.csv", result["status_rows"])
        write_csv(HERE / "e1_category_metrics.csv", category_rows(result["rows"], args.threshold))
        write_csv(
            HERE / "e1_confusion_matrices.csv",
            [
                {"config": name, **m["confusion"], "scored": m["scored"], "total": m["total"]}
                for name, m in result["metrics"].items()
            ],
        )
        qsvm_status = Counter(
            (r["qsvm_valid"], r["qsvm_error"]) for r in result["rows"]
        )
        summary["e1"] = {
            "metrics": result["metrics"],
            "fold_meta": result["fold_meta"],
            "category_metrics": category_rows(result["rows"], args.threshold),
            "qsvm_status_counts": {str(k): v for k, v in qsvm_status.items()},
            "elapsed_s": result["elapsed_s"],
        }
        write_manifest(meta_10, {"experiment": "e1", "summary": summary["e1"]})

    if args.experiments in ("e2", "both"):
        meta_bin = HERE / "benchmark_binary_meta.jsonl"
        samples = load_samples(meta_bin)
        print(f"E2: {len(samples)} balanced prompts, k={args.k}", flush=True)
        folds = stratified_folds(samples, args.k, args.seed)
        fold_metrics: list[dict[str, Any]] = []
        all_rows: list[dict[str, Any]] = []
        started = time.perf_counter()
        for fold_idx, (train, test) in enumerate(folds, start=1):
            t0 = time.perf_counter()
            ev = HybridEvaluator(**kwargs)
            ev.fit([s.text for s in train], [s.label for s in train])
            fit_s = time.perf_counter() - t0
            fusion_all = ev._build_fusion(include_providers=None)
            fusion_cls = ev._build_fusion(include_providers=set(CLASSICAL))
            t1 = time.perf_counter()
            scored_all = asyncio.run(_score_batch(ev, [s.text for s in test], fusion_all))
            scored_cls = asyncio.run(_score_batch(ev, [s.text for s in test], fusion_cls))
            score_s = time.perf_counter() - t1
            rows: list[dict[str, Any]] = []
            qsvm_scored = 0
            for sample, (sa, ra), (sc, _) in zip(test, scored_all, scored_cls, strict=True):
                qv = any(e["provider_id"] == QUANTUM_PROVIDER and e["is_valid"] for e in ra)
                if qv:
                    qsvm_scored += 1
                rows.append(
                    {
                        "sample_id": sample.sample_id,
                        "fold": fold_idx,
                        "category": sample.category,
                        "label": sample.label,
                        "fusion_full": float(sa.get("fusion", 0.0)),
                        "fusion_classical": float(sc.get("fusion", 0.0)),
                        "qsvm": float(sa[QUANTUM_PROVIDER]) if QUANTUM_PROVIDER in sa and qv else None,
                        **{p: (float(sa[p]) if p in sa else None) for p in CLASSICAL},
                    }
                )
            all_rows.extend(rows)
            y = [r["label"] for r in rows]
            fm: dict[str, Any] = {}
            for name, key in [
                ("hybrid_full", "fusion_full"),
                ("hybrid_without_qsvm", "fusion_classical"),
                *[(p, p) for p in ALL_PROVIDERS],
            ]:
                if name == QUANTUM_PROVIDER:
                    kept = [r for r in rows if r["qsvm"] is not None]
                    if not kept:
                        continue
                    ys = [r["label"] for r in kept]
                    ss = [r["qsvm"] for r in kept]
                else:
                    kept = [r for r in rows if r[key] is not None]
                    ys = [r["label"] for r in kept]
                    ss = [r[key] for r in kept]
                if not ys:
                    continue
                m = _metrics(ys, ss, args.threshold)
                m["scored"] = len(ys)
                m["total"] = len(rows)
                m["confusion"] = _confusion(ys, ss, args.threshold)
                fm[name] = m
            fold_metrics.append(fm)
            print(
                f"  fold {fold_idx}/{len(folds)} fit={fit_s:.2f}s score={score_s:.2f}s "
                f"qsvm={qsvm_scored}/{len(test)}",
                flush=True,
            )

        names = ["hybrid_full", "hybrid_without_qsvm", *ALL_PROVIDERS]
        write_csv(HERE / "e2_metrics.csv", aggregate_folds(fold_metrics, names))
        write_csv(
            HERE / "e2_per_fold.csv",
            [
                {
                    "fold": i + 1,
                    "config": name,
                    **{k: v for k, v in fm[name].items() if k != "confusion"},
                }
                for i, fm in enumerate(fold_metrics)
                for name in names
                if name in fm
            ],
        )
        write_csv(
            HERE / "e2_confusion_matrices.csv",
            [
                {"config": name, "fold": i + 1, **fm[name]["confusion"], "scored": fm[name]["scored"]}
                for i, fm in enumerate(fold_metrics)
                for name in names
                if name in fm
            ],
        )
        summary["e2"] = {
            "metrics_aggregate": aggregate_folds(fold_metrics, names),
            "fold_metrics": fold_metrics,
            "elapsed_s": round(time.perf_counter() - started, 3),
        }
        write_manifest(meta_bin, {"experiment": "e2", "summary": summary["e2"]})

    with open(HERE / "pipeline_experiments_summary.json", "w", encoding="utf-8") as f:
        json.dump(summary, f, indent=2, default=str)
    print("done", flush=True)


if __name__ == "__main__":
    main()
