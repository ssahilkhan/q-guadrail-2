"""Smoke test: time the real quantum path on the numpy LocalSimulatorBackend."""

from __future__ import annotations

import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "src"))

from q_guardian.evaluation import PromptBenchmarkDataset  # noqa: E402
from q_guardian.evaluation.pipeline import HybridEvaluator  # noqa: E402


def main() -> None:
    ds = PromptBenchmarkDataset.from_jsonl(ROOT / "data" / "benchmark_prompts.jsonl")
    print(f"dataset: {ds.describe()}")

    cap = int(sys.argv[1]) if len(sys.argv) > 1 else 20
    shots = int(sys.argv[2]) if len(sys.argv) > 2 else 128
    feats = int(sys.argv[3]) if len(sys.argv) > 3 else 5

    ev = HybridEvaluator(
        quantum=True,
        quantum_shots=shots,
        quantum_feature_count=feats,
        quantum_cap=cap,
        n_estimators=20,
        random_state=7,
    )
    t0 = time.perf_counter()
    ev.fit(ds.texts(), ds.labels())
    t_fit = time.perf_counter() - t0
    print(f"fit: {t_fit:.2f}s quantum_status={getattr(ev, 'quantum_status', None)}")
    print(f"providers: {ev.provider_ids()}")

    t0 = time.perf_counter()
    res = ev.evaluate(ds, threshold=0.5)
    t_eval = time.perf_counter() - t0
    print(f"eval: {t_eval:.2f}s")

    for name in ["fusion", "rule-engine", "isolation-forest", "random-forest", "xgboost", "qsvm"]:
        if name in res:
            m = res[name]
            print(
                f"{name:16s} acc={m.get('accuracy'):.4f} f1={m.get('f1_score'):.4f} "
                f"auc={m.get('roc_auc'):.4f} scored={m.get('scored_samples')}/{m.get('total_samples')}"
            )

    # per-sample error/execution report for two prompts
    import asyncio

    fusion = ev._build_fusion(include_providers=None)
    for text in [ds.texts()[0], ds.texts()[-1]]:
        scores, report = asyncio.run(ev._score_one_report(text, fusion))
        print("TEXT:", text[:50])
        print("SCORES:", scores)
        for r in report:
            print("  ", r)


if __name__ == "__main__":
    main()
