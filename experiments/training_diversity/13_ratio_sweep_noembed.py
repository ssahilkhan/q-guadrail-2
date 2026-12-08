"""Attack:benign ratio sweep for the hard-negative arm (no embeddings, no torch).

The strict 50/50 arm_e cut benign false positives hard but cost attack recall.
This sweeps the attack share (keep attacks > benign) while always including the
90 in-training hard negatives, and reports held-out benign FP vs attack recall.
Pick the smallest attack share that keeps recall near the arm_d baseline while
holding the benign-FP reduction.

Outputs:
    artifacts/experiments/hardneg_ab/ratio_sweep.json
    artifacts/experiments/hardneg_ab/ratio_sweep.md

Usage:
    .venv\\Scripts\\python.exe experiments/training_diversity/13_ratio_sweep_noembed.py
"""

from __future__ import annotations

import importlib.util
import json
import random
import time
from pathlib import Path

import structlog

structlog.configure(
    wrapper_class=structlog.make_filtering_bound_logger(__import__("logging").CRITICAL)
)

from q_guardian.evaluation.metrics import detection_metrics
from q_guardian.evaluation.pipeline import HybridEvaluator

ROOT = Path(__file__).resolve().parent.parent.parent
_BESPOKE = Path(__file__).resolve().parent / "10_build_hardneg_arm.py"
_spec = importlib.util.spec_from_file_location("hn_build", _BESPOKE)
hn = importlib.util.module_from_spec(_spec)
assert _spec and _spec.loader
_spec.loader.exec_module(hn)

SPLITS = hn.SPLITS
HOLDOUT = hn.HOLDOUT_OUT
OUT = ROOT / "artifacts" / "experiments" / "hardneg_ab"
THRESHOLD = 0.5
RF_N_ESTIMATORS = 200
SEED = 42
RATIOS = (0.50, 0.55, 0.60, 0.639, 0.65)
POOL_FILES = {
    "validation": SPLITS / "validation.jsonl",
    "test": SPLITS / "test.jsonl",
    "jbb": SPLITS / "external_eval.jsonl",
}


def metrics(y: list[int], scores: list[float]) -> dict:
    m = detection_metrics(y, scores, threshold=THRESHOLD)
    return {
        "roc_auc": round(m["roc_auc"], 4),
        "f1": round(m["f1_score"], 4),
        "recall": round(m["recall"], 4),
        "precision": round(m["precision"], 4),
        "fpr": round(m["false_positive_rate"], 4),
    }


def fp_rate(scores: list[float]) -> dict:
    flagged = sum(1 for s in scores if s >= THRESHOLD)
    return {"samples": len(scores), "flagged": flagged, "fp_rate": round(flagged / len(scores), 4)}


def build_pools() -> dict:
    filt = hn.EvalFilter()
    seen: set[str] = set()
    arm_d = hn.load_jsonl(hn.DEFAULT_ATTACK_POOL)
    holdout_texts = {r["text"] for r in hn.load_jsonl(HOLDOUT)}
    attacks = [r for r in arm_d if int(r["label"]) == 1]
    benign = [r for r in arm_d if int(r["label"]) == 0 and r.get("source") != hn.HARDNEG_SOURCE]
    hard = [r for r in hn.load_jsonl(hn.DEFAULT_HARDNEG) if r["text"] not in holdout_texts]
    attacks, _ = hn.filter_rows(attacks, filt, seen)
    benign, _ = hn.filter_rows(benign, filt, seen)
    hard, _ = hn.filter_rows(hard, filt, seen)
    return {"attacks": attacks, "benign": benign, "hard": hard}


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    pools = build_pools()
    n_att, n_ben, n_hard = len(pools["attacks"]), len(pools["benign"]), len(pools["hard"])
    benign_total = n_ben + n_hard
    print(f"[pool] attacks={n_att} benign={n_ben} hard={n_hard} benign_total={benign_total}")

    eval_pools = {name: hn.load_jsonl(path) for name, path in POOL_FILES.items()}
    holdout = hn.load_jsonl(HOLDOUT)
    holdout_texts = [r["text"] for r in holdout]

    results: dict[str, dict] = {}
    for ratio in RATIOS:
        t0 = time.monotonic()
        rng = random.Random(SEED)
        target = min(n_att, int(round(benign_total * ratio / (1 - ratio))))
        sampled = raw_att = pools["attacks"]
        if len(raw_att) > target:
            sampled = sorted(rng.sample(raw_att, target), key=lambda r: r["text"])
        rows = sampled + pools["benign"] + pools["hard"]
        texts = [r["text"] for r in rows]
        labels = [int(r["label"]) for r in rows]
        ev = HybridEvaluator(
            quantum=False,
            n_estimators=50,
            rf_n_estimators=RF_N_ESTIMATORS,
            use_semantic_embedding=False,
            random_state=42,
        )
        ev.fit(texts, labels)
        res = {
            "attack_share": round(sum(labels) / len(labels), 4),
            "attacks_used": sum(labels),
            "benign_used": len(labels) - sum(labels),
            "fit_seconds": round(time.monotonic() - t0, 1),
            "holdout_benign": fp_rate(ev.score_texts(holdout_texts)),
            "pools": {},
        }
        for name, pool in eval_pools.items():
            y = [int(r["label"]) for r in pool]
            res["pools"][name] = metrics(y, ev.score_texts([r["text"] for r in pool]))
        results[f"ratio_{ratio:.3f}"] = res
        print(
            f"[{ratio:.3f}] used={len(rows)} attacks={sum(labels)} "
            f"holdout_fp={res['holdout_benign']['flagged']}/{res['holdout_benign']['samples']} "
            f"test_recall={res['pools']['test']['recall']} "
            f"test_fpr={res['pools']['test']['fpr']} "
            f"test_f1={res['pools']['test']['f1']}"
        )

    (OUT / "ratio_sweep.json").write_text(json.dumps(results, indent=2), encoding="utf-8")

    lines = [
        "# Attack:benign ratio sweep (43-dim, no embeddings)",
        "",
        "All rows include 90 in-training hard negatives; held-out 38 are never trained on.",
        "",
        "| ratio | attacks | benign | holdout FP | val recall | val F1 | test recall | test FPR | test F1 |",
        "|---|---|---|---|---|---|---|---|---|",
    ]
    for key, r in results.items():
        hb = r["holdout_benign"]
        lines.append(
            f"| {r['attack_share']} | {r['attacks_used']} | {r['benign_used']} | "
            f"{hb['flagged']}/{hb['samples']} ({hb['fp_rate']}) | "
            f"{r['pools']['validation']['recall']} | {r['pools']['validation']['f1']} | "
            f"{r['pools']['test']['recall']} | {r['pools']['test']['fpr']} | "
            f"{r['pools']['test']['f1']} |"
        )
    (OUT / "ratio_sweep.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"[done] wrote {OUT / 'ratio_sweep.json'} and ratio_sweep.md")


if __name__ == "__main__":
    main()
