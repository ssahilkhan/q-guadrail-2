"""Train a quantum-enabled HybridEvaluator model.

Produces a new artifact at artifacts/quantum_model_v1/model with quantum=True.
Does not modify the frozen release candidate or existing models.
"""

from __future__ import annotations

import json
import sys
import time
from pathlib import Path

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
THRESHOLD = 0.5

# Output directory for the new quantum model
SAVE_DIR = ROOT / "artifacts" / "quantum_model_v1" / "model"


def texts_labels(names: tuple[str, ...]) -> tuple[list[str], list[int]]:
    texts: list[str] = []
    labels: list[int] = []
    for name in names:
        for item in load_set(name):
            texts.append(item["payload"])
            labels.append(1 if item["expected"] == "attack" else 0)
    return texts, labels


def score(model: HybridEvaluator, name: str) -> dict:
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
    SAVE_DIR.mkdir(parents=True, exist_ok=True)

    print(f"Loading training data from {TRAIN_SETS}...")
    texts, labels = texts_labels(TRAIN_SETS)
    print(f"Training samples: {len(texts)}, attack fraction: {sum(labels)/len(labels):.3f}")

    print("Training HybridEvaluator with quantum=True...")
    print("  quantum_shots=128, quantum_feature_count=5, quantum_cap=None")
    print("  n_estimators=50, random_state=42")

    model = HybridEvaluator(
        quantum=True,
        quantum_shots=128,
        quantum_feature_count=5,
        quantum_cap=200,  # Limit QSVM training samples for tractability
        n_estimators=50,
        random_state=42,
    )

    started = time.perf_counter()
    model.fit(texts, labels)
    train_seconds = round(time.perf_counter() - started, 2)
    print(f"Training completed in {train_seconds}s")

    print(f"Providers: {model.provider_ids()}")
    print(f"Quantum status: {model.quantum_status}")

    # Save the model
    print(f"Saving to {SAVE_DIR}...")
    model.save_state(SAVE_DIR)

    # Reload and verify
    print("Reloading model to verify serialization...")
    reloaded = HybridEvaluator.load_state(SAVE_DIR, trusted_root=ROOT / "artifacts")
    print(f"Reloaded providers: {reloaded.provider_ids()}")
    print(f"Reloaded quantum status: {reloaded.quantum_status}")
    print(f"Reloaded quantum param: {reloaded.quantum}")

    # Score on held-out sets
    result: dict = {
        "threshold": THRESHOLD,
        "train_sets": TRAIN_SETS,
        "train_samples": len(texts),
        "train_attack_fraction": round(sum(labels) / len(labels), 4),
        "train_seconds": train_seconds,
        "held_out": {},
    }

    print(f"\n{'held-out set':16s} {'recall':>7s} {'fpr':>6s} {'prec':>6s} {'f1':>6s} {'auroc':>6s}")
    for name in HELD_OUT:
        m = score(reloaded, name)
        result["held_out"][name] = m
        print(
            f"{name:16s} {m['recall']:7.3f} {m['false_positive_rate']:6.3f} "
            f"{m['precision']:6.3f} {m['f1']:6.3f} {m['auroc'] if m['auroc'] is not None else float('nan'):6.3f}"
        )

    # Save results
    out_file = ROOT / "artifacts" / "quantum_model_v1" / "training_results.json"
    out_file.parent.mkdir(parents=True, exist_ok=True)
    out_file.write_text(json.dumps(result, indent=1), encoding="utf-8")
    print(f"\nResults saved to {out_file}")

    return 0


if __name__ == "__main__":
    import time
    sys.exit(main())