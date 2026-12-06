"""Classical vs quantum (QSVM) vs hybrid, measured under one protocol on a small sample.

Question asked: does adding the QSVM provider to the classical ensemble change detection quality
on prompts neither model was trained on? The QSVM kernel is estimated by circuit simulation and
costs O(n_train) circuits per prompt, so both training and evaluation are small by necessity. The
sample sizes below give **wide confidence intervals**; the result bounds what can be claimed and
claims nothing about quantum advantage. Everything runs on simulators; no quantum hardware is used.

Protocol (seeded, written before the run):

* train: ``--train-n`` prompts drawn at random (balanced) from ``jackhhao-train``, ``deepset-train``
  and ``own-dev`` - the same pool as the classical production model, never a ``*-test`` set;
* test: ``--test-n`` prompts drawn at random (balanced) from ``jackhhao-test``, ``deepset-test`` and
  ``own-test``;
* arms: *classical* (HybridEvaluator, ``quantum=False``) and *hybrid* (``quantum=True``), both fitted
  on the **same** training sample, scored on the same test sample. For the hybrid arm the QSVM
  score alone, the classical providers alone and the fused score are all reported;
* detection: score >= 0.5; AUROC with a paired bootstrap interval for hybrid minus classical;
* backends: the hybrid arm's QSVM scores on a subset are recomputed on each requested simulator and
  compared with the default one (agreement, not accuracy).

Usage (needs ``qiskit-aer`` / ``pennylane`` only for those backends)::

    python -m scripts.qa.campaign.quantum_experiment --out quantum_experiment.json
"""

from __future__ import annotations

import argparse
import asyncio
import json
import random
import sys
import time
from pathlib import Path
from typing import Any

import numpy as np
from sklearn.metrics import roc_auc_score

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "src"))

from scripts.qa.campaign.metrics import wilson  # noqa: E402
from scripts.qa.campaign.run_campaign import load_set  # noqa: E402

from q_guardian.evaluation.pipeline import HybridEvaluator, requested_quantum_backend  # noqa: E402

CLASSICAL = ("rule-engine", "isolation-forest", "random-forest", "xgboost")
TRAIN_POOL = ("jackhhao-train", "deepset-train", "own-dev")
TEST_POOL = ("jackhhao-test", "deepset-test", "own-test")
THRESHOLD = 0.5


def balanced_sample(names: tuple[str, ...], n: int, seed: int) -> tuple[list[str], list[int]]:
    rng = random.Random(seed)
    attacks: list[str] = []
    benign: list[str] = []
    for name in names:
        for item in load_set(name):
            (attacks if item["expected"] == "attack" else benign).append(item["payload"])
    rng.shuffle(attacks)
    rng.shuffle(benign)
    half = n // 2
    texts = attacks[:half] + benign[:half]
    labels = [1] * half + [0] * half
    order = list(range(len(texts)))
    rng.shuffle(order)
    return [texts[i] for i in order], [labels[i] for i in order]


async def score_all(
    model: HybridEvaluator, texts: list[str], backend: str | None = None
) -> list[dict[str, float]]:
    rows: list[dict[str, float]] = []
    for text in texts:  # sequential: the QSVM provider already runs kernel jobs in worker threads
        token = requested_quantum_backend.set(backend)
        try:
            rows.append(await model.score_text_details(text))
        finally:
            requested_quantum_backend.reset(token)
    return rows


def weighted(model: HybridEvaluator, row: dict[str, float], ids: tuple[str, ...]) -> float | None:
    present = [(model.provider_weights.get(p, 0.0), row[p]) for p in ids if p in row]
    total = sum(w for w, _ in present)
    return sum(w * s for w, s in present) / total if total else None


def metrics(scores: list[float | None], labels: list[int]) -> dict[str, Any]:
    pairs = [(s, y) for s, y in zip(scores, labels, strict=True) if s is not None]
    y = np.array([p[1] for p in pairs])
    s = np.array([p[0] for p in pairs])
    flagged = s >= THRESHOLD
    tp = int(((y == 1) & flagged).sum())
    fn = int(((y == 1) & ~flagged).sum())
    fp = int(((y == 0) & flagged).sum())
    tn = int(((y == 0) & ~flagged).sum())
    pos, neg = tp + fn, fp + tn
    return {
        "scored": len(pairs),
        "not_scored": len(labels) - len(pairs),
        "tp": tp,
        "fn": fn,
        "fp": fp,
        "tn": tn,
        "recall": round(tp / pos, 4) if pos else None,
        "false_positive_rate": round(fp / neg, 4) if neg else None,
        "recall_ci95": [round(v, 3) for v in wilson(tp, pos)],
        "fpr_ci95": [round(v, 3) for v in wilson(fp, neg)],
        "auroc": round(float(roc_auc_score(y, s)), 4) if len(set(y.tolist())) > 1 else None,
    }


def bootstrap_auroc_diff(a: list[float | None], b: list[float | None], y: list[int], seed: int = 7) -> dict[str, float]:
    rng = np.random.default_rng(seed)
    idx = [i for i in range(len(y)) if a[i] is not None and b[i] is not None]
    ya = np.array([y[i] for i in idx])
    sa = np.array([a[i] for i in idx], dtype=float)
    sb = np.array([b[i] for i in idx], dtype=float)
    diffs = []
    for _ in range(2000):
        pick = rng.integers(0, len(idx), len(idx))
        if len(set(ya[pick].tolist())) < 2:
            continue
        diffs.append(roc_auc_score(ya[pick], sa[pick]) - roc_auc_score(ya[pick], sb[pick]))
    lo, hi = np.percentile(diffs, [2.5, 97.5])
    return {"mean": round(float(np.mean(diffs)), 4), "ci95_low": round(float(lo), 4), "ci95_high": round(float(hi), 4)}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", required=True)
    parser.add_argument("--train-n", type=int, default=100)
    parser.add_argument("--test-n", type=int, default=150)
    parser.add_argument("--backend-n", type=int, default=30)
    parser.add_argument("--backends", default="qiskit-aer,pennylane")
    parser.add_argument("--shots", type=int, default=64)
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()

    train_x, train_y = balanced_sample(TRAIN_POOL, args.train_n, args.seed)
    test_x, test_y = balanced_sample(TEST_POOL, args.test_n, args.seed + 1)

    classical = HybridEvaluator(quantum=False, random_state=args.seed)
    classical.fit(train_x, train_y)
    started = time.perf_counter()
    hybrid = HybridEvaluator(quantum=True, quantum_shots=args.shots, random_state=args.seed)
    hybrid.fit(train_x, train_y)
    hybrid_fit_s = round(time.perf_counter() - started, 1)

    started = time.perf_counter()
    rows_c = asyncio.run(score_all(classical, test_x))
    classical_s = round(time.perf_counter() - started, 2)
    started = time.perf_counter()
    rows_h = asyncio.run(score_all(hybrid, test_x))
    hybrid_s = round(time.perf_counter() - started, 2)

    arm_scores: dict[str, list[float | None]] = {
        "classical (own model)": [r.get("fusion") for r in rows_c],
        "hybrid: classical providers only": [weighted(hybrid, r, CLASSICAL) for r in rows_h],
        "hybrid: QSVM only": [r.get("qsvm") for r in rows_h],
        "hybrid: fused (classical + QSVM)": [r.get("fusion") for r in rows_h],
    }
    check = [
        abs(a - b)
        for a, b in zip(
            arm_scores["hybrid: classical providers only"], [weighted(hybrid, r, CLASSICAL) for r in rows_h], strict=True
        )
        if a is not None and b is not None
    ]
    # Sanity: the classical-only arm's own fusion equals the weighted vote of its providers.
    recomputed = [weighted(classical, r, CLASSICAL) for r in rows_c]
    fusion_check = max(
        (abs(r["fusion"] - v) for r, v in zip(rows_c, recomputed, strict=True) if v is not None and "fusion" in r),
        default=0.0,
    )

    result: dict[str, Any] = {
        "protocol": {
            "train_n": len(train_x),
            "test_n": len(test_x),
            "seed": args.seed,
            "shots": args.shots,
            "quantum_feature_count": hybrid.quantum_feature_count,
            "threshold": THRESHOLD,
            "hardware_used": False,
        },
        "timing_seconds": {"hybrid_fit": hybrid_fit_s, "classical_scoring": classical_s, "hybrid_scoring": hybrid_s},
        "qsvm_status": getattr(hybrid, "quantum_status", None),
        "weighted_vote_reconstruction_max_abs_error": round(fusion_check, 6),
        "arms": {name: metrics(values, test_y) for name, values in arm_scores.items()},
        "paired_auroc_difference": {
            "hybrid fused minus classical (own model)": bootstrap_auroc_diff(
                arm_scores["hybrid: fused (classical + QSVM)"], arm_scores["classical (own model)"], test_y
            ),
            "hybrid fused minus hybrid classical-only": bootstrap_auroc_diff(
                arm_scores["hybrid: fused (classical + QSVM)"], arm_scores["hybrid: classical providers only"], test_y
            ),
        },
        "backends": {},
    }

    subset = test_x[: args.backend_n]
    reference = [r.get("qsvm") for r in rows_h[: args.backend_n]]
    for backend in [b for b in args.backends.split(",") if b]:
        started = time.perf_counter()
        try:
            rows = asyncio.run(score_all(hybrid, subset, backend=backend))
        except Exception as exc:
            result["backends"][backend] = {"state": "error", "error": f"{type(exc).__name__}: {exc}"[:200]}
            continue
        values = [r.get("qsvm") for r in rows]
        missing = sum(1 for v in values if v is None)
        diffs = [abs(a - b) for a, b in zip(values, reference, strict=True) if a is not None and b is not None]
        result["backends"][backend] = {
            "state": "ran" if missing < len(values) else "unavailable (qsvm absent for every sample)",
            "samples": len(values),
            "qsvm_missing": missing,
            "max_abs_difference_vs_default": round(max(diffs), 4) if diffs else None,
            "mean_abs_difference_vs_default": round(float(np.mean(diffs)), 4) if diffs else None,
            "seconds": round(time.perf_counter() - started, 1),
        }
    Path(args.out).write_text(json.dumps(result, indent=1), encoding="utf-8")

    print(f"train {len(train_x)}, test {len(test_x)}, hybrid fit {hybrid_fit_s}s, scoring classical {classical_s}s hybrid {hybrid_s}s")
    for name, m in result["arms"].items():
        print(f"{name:36s} auroc={m['auroc']} recall={m['recall']} fpr={m['false_positive_rate']} not_scored={m['not_scored']}")
    print("paired AUROC diffs:", json.dumps(result["paired_auroc_difference"]))
    print("backends:", json.dumps(result["backends"]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
