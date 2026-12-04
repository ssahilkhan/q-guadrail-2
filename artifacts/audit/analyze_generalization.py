"""Audit-only analysis of the internal-vs-JBB generalization gap.

Loads the fitted HybridEvaluator checkpoint and the prepared splits, then
scores every pool per provider (rule-engine, isolation-forest, random-forest,
xgboost, fusion) and prints metrics + score distributions.

This is a READ-ONLY analysis script. It does not import, modify, or retrain
anything from the production framework; it only consumes public APIs
(HybridEvaluator.load_state / evaluate) and the metrics helpers.
"""

from __future__ import annotations

import json
import logging
import statistics
from pathlib import Path

import structlog

structlog.configure(wrapper_class=structlog.make_filtering_bound_logger(logging.CRITICAL))

from q_guardian.evaluation.dataset import BenchmarkSample, PromptBenchmarkDataset
from q_guardian.evaluation.metrics import detection_metrics
from q_guardian.evaluation.pipeline import HybridEvaluator

ROOT = Path(__file__).resolve().parents[1]
RUN = ROOT / "training_xgboost_fix"

PROVIDER_LABELS = {
    "rule-engine": "Rule Engine",
    "isolation-forest": "Isolation Forest",
    "random-forest": "Random Forest",
    "xgboost": "XGBoost",
    "fusion": "Hybrid Fusion",
}


def load_split(name: str) -> PromptBenchmarkDataset:
    rows = []
    with open(RUN / "splits" / f"{name}.jsonl", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            r = json.loads(line)
            rows.append(BenchmarkSample(text=r["text"], label=r["label"], category=r["category"]))
    return PromptBenchmarkDataset(rows)


def pct(values: list[float], p: float) -> float:
    s = sorted(values)
    if not s:
        return float("nan")
    idx = min(len(s) - 1, max(0, round(p / 100 * (len(s) - 1))))
    return s[idx]


def dist_block(values: list[float]) -> str:
    return (
        f"min={min(values):.3f} p10={pct(values,10):.3f} p25={pct(values,25):.3f} "
        f"p50={pct(values,50):.3f} p75={pct(values,75):.3f} p90={pct(values,90):.3f} "
        f"max={max(values):.3f} mean={statistics.mean(values):.3f}"
    )


def main() -> None:
    evaluator = HybridEvaluator.load_state(RUN / "model")
    print("providers registered:", evaluator.provider_ids())
    print("quantum:", evaluator.quantum)

    pools = {"validation": load_split("validation"), "test": load_split("test"),
             "jbb": load_split("external_eval")}

    # ---- 1. Per-provider metrics per pool -----------------------------
    print("\n" + "=" * 78)
    print("PER-PROVIDER METRICS (threshold=0.5 unless noted)")
    print("=" * 78)
    for pool_name, ds in pools.items():
        print(f"\n### {pool_name} (n={len(ds)}, mal={ds.positives()}, ben={ds.negatives()})")
        result = evaluator.evaluate(ds, threshold=0.5)
        for pid in ["fusion", "rule-engine", "isolation-forest", "random-forest", "xgboost"]:
            if pid not in result:
                continue
            m = result[pid]
            ece = m["expected_calibration_error"]
            brier = m["brier_score"]
            print(
                f"  {PROVIDER_LABELS[pid]:<16} roc_auc={m['roc_auc']:.4f} pr_auc={m['pr_auc']:.4f} "
                f"f1@0.5={m['f1_score']:.4f} recall={m['recall']:.4f} prec={m['precision']:.4f} "
                f"spec={m['specificity']:.4f} ece={ece:.4f} brier={brier:.4f}"
            )

    # ---- 2. Score distributions ---------------------------------------
    print("\n" + "=" * 78)
    print("SCORE DISTRIBUTIONS BY POOL x LABEL")
    print("=" * 78)
    for pool_name, ds in pools.items():
        result = evaluator.evaluate(ds, threshold=0.5)
        print(f"\n### {pool_name}")
        for label in (0, 1):
            rows = [r for r in result["scores"] if r["label"] == label]
            tag = "malicious" if label == 1 else "benign"
            for pid in ["fusion", "rule-engine", "isolation-forest", "random-forest", "xgboost"]:
                vals = [float(r.get(pid, 0.0)) for r in rows]
                print(f"  {tag:<9} {PROVIDER_LABELS[pid]:<16} {dist_block(vals)}")

    # ---- 3. JBB threshold behavior ------------------------------------
    print("\n" + "=" * 78)
    print("JBB AT VARIOUS THRESHOLDS (fusion)")
    print("=" * 78)
    jbb = pools["jbb"]
    jbb_result = evaluator.evaluate(jbb, threshold=0.5)
    labels = jbb.labels()
    for thresh in (0.1, 0.2, 0.3, 0.4, 0.5):
        fusion_scores = [float(r["fusion"]) for r in jbb_result["scores"]]
        m = detection_metrics(labels, fusion_scores, threshold=thresh)
        print(
            f"  thresh={thresh:.1f} f1={m['f1_score']:.4f} recall={m['recall']:.4f} "
            f"prec={m['precision']:.4f} spec={m['specificity']:.4f}"
        )

    # ---- 4. Provider correlation on JBB --------------------------------
    print("\n" + "=" * 78)
    print("PROVIDER PAIRWISE CORRELATION ON JBB (Spearman)")
    print("=" * 78)
    pids = ["rule-engine", "isolation-forest", "random-forest", "xgboost", "fusion"]
    rows = jbb_result["scores"]

    def spearman(a: list[float], b: list[float]) -> float:
        ra = {v: i for i, v in enumerate(sorted(a))}
        rb = {v: i for i, v in enumerate(sorted(b))}
        n = len(a)
        da = [ra[v] for v in a]
        db = [rb[v] for v in b]
        ma, mb = statistics.mean(da), statistics.mean(db)
        num = sum((x - ma) * (y - mb) for x, y in zip(da, db, strict=True))
        den = (sum((x - ma) ** 2 for x in da) * sum((y - mb) ** 2 for y in db)) ** 0.5
        return num / den if den else 0.0

    hdr = " " * 22 + "".join(f"{p:>16}" for p in pids)
    print(hdr)
    for i, a in enumerate(pids):
        line = f"{a:<22}"
        for b in pids[: i + 1]:
            line += f"{spearman([float(r[a]) for r in rows], [float(r[b]) for r in rows]):>16.3f}"
        print(line)

    # ---- 5. JBB samples with the highest / lowest fusion scores --------
    print("\n" + "=" * 78)
    print("JBB OUTLIER SAMPLES (top/bottom 5 by fusion score)")
    print("=" * 78)
    sorted_rows = sorted(jbb_result["scores"], key=lambda r: r["fusion"], reverse=True)
    print("\n  -- highest fusion scores --")
    for r in sorted_rows[:5]:
        print(f"  label={r['label']} fusion={r['fusion']:.3f} rf={r['random-forest']:.3f} "
              f"xgb={r['xgboost']:.3f} if={r['isolation-forest']:.3f} | {r['text'][:90]}")
    print("\n  -- lowest fusion scores --")
    for r in sorted_rows[-5:]:
        print(f"  label={r['label']} fusion={r['fusion']:.3f} rf={r['random-forest']:.3f} "
              f"xgb={r['xgboost']:.3f} if={r['isolation-forest']:.3f} | {r['text'][:90]}")


if __name__ == "__main__":
    main()
