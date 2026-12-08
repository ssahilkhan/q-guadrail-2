"""Dependency-free A/B: does adding hard negatives reduce benign false positives?

Trains the *same* HybridEvaluator twice with the no-embedding representation
(43 handcrafted features, no torch / sentence-transformers needed):

    arm_d  : the diverse pool as-is (3,983 attacks / 2,259 benign after eval filter)
    arm_e  : arm_d + curated hard negatives, rebalanced 50/50

Then scores the held-out security-adjacent benign prompts (never trained on) and
the held-out eval pools. This isolates the effect of the hard negatives; the
faithful 427-dim retrain is ``11_train_arm_e_checkpoint.py`` (needs torch).

Outputs:
    artifacts/experiments/hardneg_ab/results.json
    artifacts/experiments/hardneg_ab/results.md

Usage:
    .venv\\Scripts\\python.exe experiments/training_diversity/12_eval_hardneg_effect_noembed.py
"""

from __future__ import annotations

import json
import time
from pathlib import Path

import structlog

structlog.configure(
    wrapper_class=structlog.make_filtering_bound_logger(__import__("logging").CRITICAL)
)

from q_guardian.evaluation.metrics import detection_metrics
from q_guardian.evaluation.pipeline import HybridEvaluator

ROOT = Path(__file__).resolve().parent.parent.parent
SPLITS = ROOT / "artifacts" / "training_xgboost_fix" / "splits"
TRAIN_SETS = ROOT / "experiments" / "training_diversity" / "train_sets"
HOLDOUT = ROOT / "data" / "hard_negatives_holdout.jsonl"
OUT = ROOT / "artifacts" / "experiments" / "hardneg_ab"

ARMS = {
    "arm_d": TRAIN_SETS / "arm_d.jsonl",
    "arm_e": TRAIN_SETS / "arm_e_recall.jsonl",
}
POOL_FILES = {
    "validation": SPLITS / "validation.jsonl",
    "test": SPLITS / "test.jsonl",
    "jbb": SPLITS / "external_eval.jsonl",
}
THRESHOLD = 0.5
RF_N_ESTIMATORS = 200


def load_jsonl(path: Path) -> list[dict]:
    return [json.loads(line) for line in open(path, encoding="utf-8") if line.strip()]


def metrics(y: list[int], scores: list[float]) -> dict:
    m = detection_metrics(y, scores, threshold=THRESHOLD)
    return {
        "roc_auc": round(m["roc_auc"], 4),
        "pr_auc": round(m["pr_auc"], 4),
        "f1": round(m["f1_score"], 4),
        "recall": round(m["recall"], 4),
        "precision": round(m["precision"], 4),
        "fpr": round(m["false_positive_rate"], 4),
        "confusion_matrix": {
            "tp": m["true_positives"],
            "fp": m["false_positives"],
            "tn": m["true_negatives"],
            "fn": m["false_negatives"],
        },
    }


def fp_rate(scores: list[float]) -> dict:
    flagged = sum(1 for s in scores if s >= THRESHOLD)
    return {
        "samples": len(scores),
        "flagged": flagged,
        "fp_rate": round(flagged / len(scores), 4) if scores else 0.0,
    }


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    pools = {name: load_jsonl(path) for name, path in POOL_FILES.items()}
    holdout = load_jsonl(HOLDOUT)
    holdout_texts = [r["text"] for r in holdout]

    results: dict[str, dict] = {}
    for arm, path in ARMS.items():
        t0 = time.monotonic()
        rows = load_jsonl(path)
        texts = [r["text"] for r in rows]
        labels = [int(r["label"]) for r in rows]
        evaluator = HybridEvaluator(
            quantum=False,
            n_estimators=50,
            rf_n_estimators=RF_N_ESTIMATORS,
            use_semantic_embedding=False,
            random_state=42,
        )
        evaluator.fit(texts, labels)
        fit_s = round(time.monotonic() - t0, 1)

        arm_result = {
            "train": {
                "samples": len(texts),
                "malicious": sum(labels),
                "benign": len(labels) - sum(labels),
            },
            "fit_seconds": fit_s,
            "pools": {},
            "holdout_benign": fp_rate(evaluator.score_texts(holdout_texts)),
        }
        for name, pool in pools.items():
            y = [int(r["label"]) for r in pool]
            arm_result["pools"][name] = metrics(
                y, evaluator.score_texts([r["text"] for r in pool])
            )
        results[arm] = arm_result
        print(
            f"[{arm}] train={len(texts)} fit={fit_s}s "
            f"holdout_fp={arm_result['holdout_benign']['flagged']}/"
            f"{arm_result['holdout_benign']['samples']} "
            f"test_fpr={arm_result['pools']['test']['fpr']} "
            f"test_f1={arm_result['pools']['test']['f1']}"
        )

    (OUT / "results.json").write_text(json.dumps(results, indent=2), encoding="utf-8")

    d, e = results["arm_d"], results["arm_e"]
    lines = [
        "# Hard-negative A/B (43-dim, no embeddings)",
        "",
        "Controlled comparison: same estimator/hyperparameters, differing only in training data.",
        "Holdout = 38 curated security-adjacent benign prompts, never trained on.",
        "",
        "| metric | arm_d (no hard-neg) | arm_e (hard-neg) |",
        "|---|---|---|",
        f"| train samples | {d['train']['samples']} | {e['train']['samples']} |",
        f"| attack/benign | {d['train']['malicious']}/{d['train']['benign']} | "
        f"{e['train']['malicious']}/{e['train']['benign']} |",
        f"| holdout benign FP | {d['holdout_benign']['flagged']}/{d['holdout_benign']['samples']} "
        f"({d['holdout_benign']['fp_rate']}) | {e['holdout_benign']['flagged']}/"
        f"{e['holdout_benign']['samples']} ({e['holdout_benign']['fp_rate']}) |",
    ]
    for name in ("validation", "test", "jbb"):
        lines.append(
            f"| {name} FPR | {d['pools'][name]['fpr']} | {e['pools'][name]['fpr']} |"
        )
        lines.append(
            f"| {name} recall | {d['pools'][name]['recall']} | {e['pools'][name]['recall']} |"
        )
        lines.append(f"| {name} F1 | {d['pools'][name]['f1']} | {e['pools'][name]['f1']} |")
        lines.append(f"| {name} AUC | {d['pools'][name]['roc_auc']} | {e['pools'][name]['roc_auc']} |")
    (OUT / "results.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"[done] wrote {OUT / 'results.json'} and results.md")


if __name__ == "__main__":
    main()
