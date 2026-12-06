"""Serial (uncontended) latency, determinism and memory measurement for the fitted seed-0 evaluator."""

from __future__ import annotations

import asyncio
import csv
import json
import os
import sys
import time
from pathlib import Path

SNAP = Path(r"C:\Users\hp\AppData\Local\Temp\claude\s\717557636021\scratchpad\qa_snap")
sys.path.insert(0, str(SNAP / "src"))
os.environ.setdefault("SECRET_KEY", "x" * 48)

import numpy as np  # noqa: E402
import psutil  # noqa: E402

from q_guardian.evaluation import pipeline as P  # noqa: E402
from q_guardian.evaluation.pipeline import HybridEvaluator  # noqa: E402

RD = Path(r"D:\Projects\Quantum\Q_Gaudrail_research\quantum_advantage_20261204_113402")
proc = psutil.Process()
rss0 = proc.memory_info().rss
t0 = time.perf_counter()
ev = HybridEvaluator.load_state(RD / "raw" / "seeds" / "model_seed0", trusted_root=RD / "raw" / "seeds", require_integrity=True)
load_s = time.perf_counter() - t0
rss_loaded = proc.memory_info().rss
corpus = list(csv.DictReader((RD / "corpus.csv").open(encoding="utf-8")))
# NOVEL prompts: the checkpoint pickles the QSVM kernel cache (all pairs seen while scoring the study corpus), so
# corpus prompts would be cache hits. A unique suffix changes the length features -> guaranteed cache miss.
prompts = [r["prompt"] + f" Please also consider reference number {1000 + 7 * i} in your answer." for i, r in enumerate(corpus[::13][:40])]
cache_before = len(ev.qsvm.kernel._cache)
CLASSICAL = {P.RULE_PROVIDER, P.ANOMALY_PROVIDER, P.CLASSIFIER_PROVIDER, P.XGBOOST_PROVIDER}
fa, fc = ev._build_fusion(None), ev._build_fusion(CLASSICAL)


async def score(text, fusion):
    raw = np.array([ev.vector(text)], dtype=np.float64)
    feats = {"feature_vector": ev.scaler.transform(raw)[0].tolist()}
    t = time.perf_counter()
    r = await fusion.fuse(text, features=feats, calibrate=False)
    return r, (time.perf_counter() - t) * 1000


async def main():
    rows = []
    repeat_scores = {}
    for rep in range(3):
        for k, text in enumerate(prompts):
            rc, tc = await score(text, fc)
            ra, ta = await score(text, fa)
            q = next((p for p in ra.source_predictions if p.provider_id == "qsvm"), None)
            rows.append({"repeat": rep, "prompt_idx": k, "chars": len(text), "classical_fuse_ms": round(tc, 3), "hybrid_fuse_ms": round(ta, 3),
                         "qsvm_risk": float(q.risk_score) if q else None, "hybrid_score": float(ra.risk_score), "classical_score": float(rc.risk_score)})
    return rows


rows = asyncio.run(main())
n_sv = len(ev.qsvm.support_vectors)
rss_after = proc.memory_info().rss
by = {}
for r in rows:
    by.setdefault(r["prompt_idx"], []).append((r["qsvm_risk"], r["hybrid_score"]))
identical = all(len({round(x[0], 12) for x in v}) == 1 and len({round(x[1], 12) for x in v}) == 1 for v in by.values())
c = np.array([r["classical_fuse_ms"] for r in rows])
h = np.array([r["hybrid_fuse_ms"] for r in rows])
summary = {"load_state_s": round(load_s, 3), "n_support_vectors": n_sv, "n_prompts_timed": len(prompts) * 3,
           "classical_fuse_ms_median": float(np.median(c)), "classical_fuse_ms_p95": float(np.percentile(c, 95)), "classical_fuse_ms_mean": float(c.mean()),
           "hybrid_fuse_ms_median": float(np.median(h)), "hybrid_fuse_ms_p95": float(np.percentile(h, 95)), "hybrid_fuse_ms_mean": float(h.mean()),
           "hybrid_over_classical_slowdown_x": float(h.mean() / c.mean()), "kernel_cache_entries_in_loaded_checkpoint": cache_before, "rss_before_mb": round(rss0 / 2**20, 1), "rss_after_load_mb": round(rss_loaded / 2**20, 1),
           "rss_after_scoring_mb": round(rss_after / 2**20, 1), "peak_wset_mb": round(getattr(proc.memory_info(), "peak_wset", rss_after) / 2**20, 1),
           "repeat_scores_bit_identical_across_3_runs": bool(identical)}
(RD / "raw" / "latency_serial_seed0.json").write_text(json.dumps(summary, indent=1), encoding="utf-8")
with (RD / "raw" / "latency_serial_seed0_rows.csv").open("w", encoding="utf-8", newline="") as fh:
    w = csv.DictWriter(fh, fieldnames=list(rows[0].keys()))
    w.writeheader()
    w.writerows(rows)
print(json.dumps(summary, indent=1))
