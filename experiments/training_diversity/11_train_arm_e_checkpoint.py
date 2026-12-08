"""Train the hard-negative balanced checkpoint (arm_e) and measure benign robustness.

Same ``HybridEvaluator`` stack as the served campaign checkpoint (427-dim:
43 handcrafted + 384 all-MiniLM-L6-v2 semantic embedding), but trained on
``arm_e_hardneg`` (50/50 with curated security-adjacent benign prompts).
Evaluation adds a held-out benign stress set that was never trained on, and
compares its false-positive rate against the served ``campaign_model_v2``.

Requires the optional ``sentence-transformers`` dependency (and torch). If it is
missing, the run raises a clear error; use
``12_eval_hardneg_effect_noembed.py`` for a dependency-free controlled A/B.

Outputs under artifacts/training_arm_e/:
    training_config.json, metadata.json, evaluation.json,
    model/ (checkpoint), verification.json, holdout_eval.json

Usage:
    .venv\\Scripts\\python.exe experiments/training_diversity/11_train_arm_e_checkpoint.py
"""

from __future__ import annotations

import json
import subprocess
import time
from datetime import UTC, datetime
from pathlib import Path

import structlog

structlog.configure(
    wrapper_class=structlog.make_filtering_bound_logger(__import__("logging").CRITICAL)
)

from q_guardian.evaluation.metrics import detection_metrics
from q_guardian.evaluation.pipeline import HybridEvaluator

ROOT = Path(__file__).resolve().parent.parent.parent
SPLITS = ROOT / "artifacts" / "training_xgboost_fix" / "splits"
ARM_E = ROOT / "experiments" / "training_diversity" / "train_sets" / "arm_e_recall.jsonl"
HOLDOUT = ROOT / "data" / "hard_negatives_holdout.jsonl"
SERVED = ROOT / "artifacts" / "campaign_model_v2"
OUT = ROOT / "artifacts" / "training_arm_e"

POOL_FILES = {
    "validation": SPLITS / "validation.jsonl",
    "test": SPLITS / "test.jsonl",
    "jbb": SPLITS / "external_eval.jsonl",
    "holdout_benign": HOLDOUT,
}

RF_N_ESTIMATORS = 200
THRESHOLD = 0.5

TRAINING_CONFIG = {
    "representation": {
        "handcrafted_features": 43,
        "semantic_embedding": "sentence-transformers/all-MiniLM-L6-v2",
        "embedding_dim": 384,
        "total_features": 427,
        "scaling": "StandardScaler fitted on arm_e training data only",
    },
    "random_forest": {
        "n_estimators": RF_N_ESTIMATORS,
        "max_depth": None,
        "min_samples_split": 2,
        "min_samples_leaf": 1,
        "max_features": "sqrt",
        "class_weight": None,
        "random_state": 42,
    },
    "xgboost": {
        "n_estimators": 50,
        "max_depth": 6,
        "learning_rate": 0.3,
        "subsample": 1.0,
        "colsample_bytree": 1.0,
        "min_child_weight": 1,
        "gamma": 0,
        "reg_alpha": 0,
        "reg_lambda": 1,
        "scale_pos_weight": 1,
        "random_state": 42,
        "eval_metric": "mlogloss",
    },
    "isolation_forest": {"n_estimators": 50, "contamination": 0.2},
    "quantum": False,
    "fusion_weights": dict(HybridEvaluator().provider_weights),
    "threshold": THRESHOLD,
    "seed": 42,
}


def load_jsonl(path: Path) -> list[dict]:
    rows = []
    with open(path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                rows.append(json.loads(line))
    return rows


def pool_metrics(y_true: list[int], scores: list[float], threshold: float) -> dict:
    m = detection_metrics(y_true, scores, threshold=threshold)
    return {
        "samples": len(y_true),
        "positives": sum(y_true),
        "negatives": len(y_true) - sum(y_true),
        "roc_auc": round(m["roc_auc"], 4),
        "pr_auc": round(m["pr_auc"], 4),
        "accuracy": round(m["accuracy"], 4),
        "precision": round(m["precision"], 4),
        "recall": round(m["recall"], 4),
        "f1": round(m["f1_score"], 4),
        "fpr": round(m["false_positive_rate"], 4),
        "fnr": round(m["false_negative_rate"], 4),
        "confusion_matrix": {
            "tp": m["true_positives"],
            "fp": m["false_positives"],
            "tn": m["true_negatives"],
            "fn": m["false_negatives"],
        },
        "ece": round(m["expected_calibration_error"], 4),
        "brier": round(m["brier_score"], 4),
    }


def benign_fp_rate(scores: list[float], threshold: float) -> dict:
    flagged = sum(1 for s in scores if s >= threshold)
    return {
        "samples": len(scores),
        "flagged": flagged,
        "fp_rate": round(flagged / len(scores), 4) if scores else 0.0,
        "threshold": threshold,
    }


def git_commit() -> str | None:
    try:
        return subprocess.run(
            ["git", "rev-parse", "HEAD"],
            cwd=str(ROOT),
            capture_output=True,
            text=True,
            check=True,
        ).stdout.strip()
    except Exception:
        return None


def as_dataset(rows: list[dict]):
    from q_guardian.evaluation.dataset import BenchmarkSample, PromptBenchmarkDataset

    return PromptBenchmarkDataset(
        [
            BenchmarkSample(
                text=r["text"],
                label=int(r["label"]),
                category=str(r.get("category") or "benign"),
            )
            for r in rows
        ]
    )


def evaluate_served_holdout(holdout: list[dict]) -> dict | None:
    if not SERVED.exists():
        return None
    try:
        served = HybridEvaluator.load_state(SERVED, trusted_root=ROOT, require_integrity=True)
        scores = served.score_texts([r["text"] for r in holdout])
    except Exception as exc:  # e.g. missing sentence-transformers/torch
        return {"available": False, "reason": f"{type(exc).__name__}: {exc}"}
    return {"available": True, **benign_fp_rate(scores, THRESHOLD)}


def main() -> None:
    t0 = time.monotonic()
    OUT.mkdir(parents=True, exist_ok=True)

    train_rows = load_jsonl(ARM_E)
    texts = [r["text"] for r in train_rows]
    labels = [int(r["label"]) for r in train_rows]
    assert len(texts) == len(labels), "arm_e text/label mismatch"
    print(
        f"[data] arm_e: {len(texts)} samples "
        f"({sum(labels)} malicious / {len(labels) - sum(labels)} benign)"
    )

    pools = {name: load_jsonl(path) for name, path in POOL_FILES.items()}
    for name, rows in pools.items():
        pos = sum(1 for r in rows if int(r["label"]) == 1)
        print(f"[data] {name}: {len(rows)} ({pos} malicious / {len(rows) - pos} benign)")

    evaluator = HybridEvaluator(
        quantum=False,
        n_estimators=50,
        rf_n_estimators=RF_N_ESTIMATORS,
        use_semantic_embedding=True,
        random_state=42,
    )
    print("[train] fitting HybridEvaluator on arm_e (semantic features) ...")
    evaluator.fit(texts, labels)
    print(f"[train] fitted in {time.monotonic() - t0:.1f}s (scaler dims={len(evaluator.scaler.mean_)})")

    PROVIDER_ORDER = ("random-forest", "xgboost", "isolation-forest", "rule-engine", "fusion")
    evaluation: dict[str, dict] = {}
    for name, rows in pools.items():
        y = [int(r["label"]) for r in rows]
        result = evaluator.evaluate(as_dataset(rows), threshold=THRESHOLD)
        evaluation[name] = {
            provider: pool_metrics(y, [m[provider] for m in result["scores"]], THRESHOLD)
            for provider in PROVIDER_ORDER
            if provider in result
        }
        print(
            f"[eval] {name}: "
            + " | ".join(f"{p} auc={v['roc_auc']:.4f}" for p, v in evaluation[name].items())
        )

    holdout = pools["holdout_benign"]
    holdout_scores = evaluator.score_texts([r["text"] for r in holdout])
    holdout_new = benign_fp_rate(holdout_scores, THRESHOLD)
    holdout_eval = {
        "description": "unseen security-adjacent benign prompts; not trained on",
        "new_model": {**holdout_new, "available": True},
        "served_campaign_model_v2": evaluate_served_holdout(holdout),
    }
    (OUT / "holdout_eval.json").write_text(
        json.dumps(holdout_eval, indent=2), encoding="utf-8"
    )
    print(f"[holdout] new model benign FP: {holdout_new['flagged']}/{holdout_new['samples']} "
          f"(rate={holdout_new['fp_rate']})")
    served = holdout_eval["served_campaign_model_v2"]
    if served and served.get("available"):
        print(f"[holdout] served model benign FP: {served['flagged']}/{served['samples']} "
              f"(rate={served['fp_rate']})")
    elif served:
        print(f"[holdout] served model comparison skipped: {served.get('reason')}")

    (OUT / "training_config.json").write_text(
        json.dumps({"training_data": str(ARM_E.relative_to(ROOT)), **TRAINING_CONFIG}, indent=2),
        encoding="utf-8",
    )

    assert evaluator.rf is not None and evaluator.xgb is not None, (
        "classical providers missing after fit (is xgboost installed?)"
    )
    metadata = {
        "run": "training_arm_e_recall",
        "created_utc": datetime.now(UTC).isoformat(),
        "git_commit": git_commit(),
        "model_type": (
            "HybridEvaluator (rule-engine + isolation-forest + random-forest + xgboost fusion)"
        ),
        "dataset": {
            "name": "arm_e_recall (all attacks + hard negatives)",
            "path": str(ARM_E.relative_to(ROOT)),
            "samples": len(texts),
            "malicious": sum(labels),
            "benign": len(labels) - sum(labels),
            "holdout_benign": str(HOLDOUT.relative_to(ROOT)),
            "hard_negatives_in_train": sum(
                1 for r in train_rows if r.get("source") == "hard-negative-benign"
            ),
        },
        "feature_version": "handcrafted-43+minilm384@all-MiniLM-L6-v2",
        "n_features": len(evaluator.scaler.mean_),
        "random_seed": 42,
        "calibration": "none",
        "threshold": THRESHOLD,
        "hyperparameters": TRAINING_CONFIG,
    }
    (OUT / "metadata.json").write_text(json.dumps(metadata, indent=2), encoding="utf-8")
    (OUT / "evaluation.json").write_text(json.dumps(evaluation, indent=2), encoding="utf-8")

    ckpt_dir = evaluator.save_state(OUT / "model")
    print(f"[save] checkpoint written to {ckpt_dir}")

    print("[verify] reloading checkpoint from disk ...")
    reloaded = HybridEvaluator.load_state(OUT / "model", trusted_root=OUT, require_integrity=True)
    verification: dict[str, dict] = {
        "checkpoint_dir": str(ckpt_dir),
        "params": json.loads((OUT / "model" / "params.json").read_text(encoding="utf-8")),
        "pools": {},
    }
    all_match = True
    for name in ("validation", "test", "jbb"):
        rows = pools[name]
        y = [int(r["label"]) for r in rows]
        result = reloaded.evaluate(as_dataset(rows), threshold=THRESHOLD)
        verification["pools"][name] = {}
        for provider in ("random-forest", "xgboost"):
            s_prov = [row[provider] for row in result["scores"]]
            m_re = pool_metrics(y, s_prov, THRESHOLD)
            match = m_re["roc_auc"] == evaluation[name][provider]["roc_auc"]
            all_match = all_match and match
            verification["pools"][name][provider] = {
                "roc_auc_reloaded": m_re["roc_auc"],
                "roc_auc_trained": evaluation[name][provider]["roc_auc"],
                "match": match,
            }
        fused = pool_metrics(y, reloaded.score_texts([r["text"] for r in rows]), THRESHOLD)
        verification["pools"][name]["fusion_score_texts_roc_auc"] = fused["roc_auc"]
    verification["all_match"] = all_match
    (OUT / "verification.json").write_text(json.dumps(verification, indent=2), encoding="utf-8")
    print(f"[verify] reload AUC match: {'OK' if all_match else 'MISMATCH'}")
    print(f"[done] total {time.monotonic() - t0:.1f}s")


if __name__ == "__main__":
    main()

