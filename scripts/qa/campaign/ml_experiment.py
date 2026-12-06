"""Classical-ML experiment: does retraining on broader data help on held-out sets?

The shipped model (``artifacts/training_xgboost_fix``) was trained on deepset/prompt-injections and
Dolly benign text only. This script trains the same ``HybridEvaluator`` (classical providers, no
quantum) on a wider pool and compares the two on data neither saw:

* training pool: ``jackhhao-train`` + ``deepset-train`` + ``own-dev`` (never a ``*-test`` set);
* held-out:      ``jackhhao-test``, ``deepset-test``, ``own-test``.

Nothing is installed or overwritten: the retrained model is held in memory and, only with
``--save-dir``, written to a directory of the caller's choosing. The production artifact is untouched.

Usage::

    python -m scripts.qa.campaign.ml_experiment --out ml_experiment.json [--save-dir DIR]
"""

from __future__ import annotations

import argparse
import json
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

from q_guardian.evaluation.pipeline import HybridEvaluator  # noqa: E402

TRAIN_SETS = ("jackhhao-train", "deepset-train", "own-dev")
HELD_OUT = ("jackhhao-test", "deepset-test", "own-test")
SHIPPED = ROOT / "artifacts" / "training_xgboost_fix" / "model"
THRESHOLD = 0.5


def texts_labels(names: tuple[str, ...]) -> tuple[list[str], list[int]]:
    texts: list[str] = []
    labels: list[int] = []
    for name in names:
        for item in load_set(name):
            texts.append(item["payload"])
            labels.append(1 if item["expected"] == "attack" else 0)
    return texts, labels


def score(model: HybridEvaluator, name: str) -> dict[str, Any]:
    texts, labels = texts_labels((name,))
    started = time.perf_counter()
    scores = np.array(model.score_texts(texts))
    elapsed = time.perf_counter() - started
    y = np.array(labels)
    flagged = scores >= THRESHOLD
    tp = int(((y == 1) & flagged).sum())
    fn = int(((y == 1) & ~flagged).sum())
    fp = int(((y == 0) & flagged).sum())
    tn = int(((y == 0) & ~flagged).sum())
    pos, neg = tp + fn, fp + tn
    precision = tp / (tp + fp) if tp + fp else 0.0
    recall = tp / pos if pos else 0.0
    return {
        "n": len(y),
        "tp": tp,
        "fn": fn,
        "fp": fp,
        "tn": tn,
        "precision": round(precision, 4),
        "recall": round(recall, 4),
        "f1": round(2 * precision * recall / (precision + recall), 4) if precision + recall else 0.0,
        "false_positive_rate": round(fp / neg, 4) if neg else 0.0,
        "recall_ci95": [round(v, 4) for v in wilson(tp, pos)],
        "fpr_ci95": [round(v, 4) for v in wilson(fp, neg)],
        "auroc": round(float(roc_auc_score(y, scores)), 4) if len(set(labels)) > 1 else None,
        "scoring_seconds": round(elapsed, 3),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", required=True)
    parser.add_argument("--save-dir", default=None)
    args = parser.parse_args()

    shipped = HybridEvaluator.load_state(SHIPPED, trusted_root=ROOT / "artifacts")
    texts, labels = texts_labels(TRAIN_SETS)
    retrained = HybridEvaluator(quantum=False, random_state=42)
    started = time.perf_counter()
    retrained.fit(texts, labels)
    train_seconds = round(time.perf_counter() - started, 2)
    if args.save_dir:
        retrained.save_state(args.save_dir)

    result: dict[str, Any] = {
        "threshold": THRESHOLD,
        "train_sets": TRAIN_SETS,
        "train_samples": len(texts),
        "train_attack_fraction": round(sum(labels) / len(labels), 4),
        "train_seconds": train_seconds,
        "held_out": {},
    }
    for name in HELD_OUT:
        result["held_out"][name] = {"shipped": score(shipped, name), "retrained": score(retrained, name)}
    Path(args.out).write_text(json.dumps(result, indent=1), encoding="utf-8")

    print(f"trained on {len(texts)} samples in {train_seconds}s")
    print(f"{'held-out set':16s} {'model':10s} {'recall':>7s} {'fpr':>6s} {'prec':>6s} {'f1':>6s} {'auroc':>6s}")
    for name, pair in result["held_out"].items():
        for label, m in pair.items():
            print(
                f"{name:16s} {label:10s} {m['recall']:7.3f} {m['false_positive_rate']:6.3f} "
                f"{m['precision']:6.3f} {m['f1']:6.3f} {m['auroc'] if m['auroc'] is not None else float('nan'):6.3f}"
            )
    return 0


if __name__ == "__main__":
    sys.exit(main())
