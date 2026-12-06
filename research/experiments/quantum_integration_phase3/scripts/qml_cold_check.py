"""Cold (empty kernel cache) QML-only scoring in a fresh process, for v1 and v2.

The earlier QML-only pass ran after the full pass in the same process, so the estimator's kernel
cache made it both fast and trivially identical. This script scores prompts with the QSVM ALONE,
cold, and compares with the QSVM score recorded in the independent full-pass run.
"""
from __future__ import annotations

import asyncio
import json
import sys
import time
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[4]
sys.path[:0] = [str(ROOT), str(ROOT / "src")]
DATA = ROOT / "research/experiments/quantum_integration_phase3/data"

from scripts.qa.campaign.run_campaign import load_set  # noqa: E402

from q_guardian.evaluation.pipeline import QUANTUM_PROVIDER, HybridEvaluator  # noqa: E402

N = 20
payload = {}
for s in ("jackhhao-test", "deepset-test", "own-test"):
    payload.update({(s, it["id"]): it["payload"] for it in load_set(s)})
out = {}
for name in ("v1", "v2"):
    raw = [json.loads(line) for line in (DATA / f"raw_scores_{name}.jsonl").read_text(encoding="utf-8").splitlines()]
    rows = raw[:: len(raw) // N][:N]
    model = HybridEvaluator.load_state(ROOT / "artifacts" / ("quantum_model_v1" if name == "v1" else "quantum_model_v2") / "model", require_integrity=True)

    async def run(model=model, rows=rows):
        res = []
        for r in rows:
            t0 = time.perf_counter()
            scores, _, valid = await model.score_text_inference(payload[(r["set"], r["id"])], {QUANTUM_PROVIDER})
            res.append((scores.get("fusion"), valid, (time.perf_counter() - t0) * 1000, r["qsvm_score"]))
        return res

    res = asyncio.run(run())
    diffs = [abs(a - b) for a, v, _, b in res if v and a is not None and b is not None]
    ms = [m for _, _, m, _ in res]
    out[name] = {"n": len(res), "all_valid": all(v for _, v, _, _ in res), "cold_qml_only_mean_ms": float(np.mean(ms)), "cold_qml_only_p95_ms": float(np.percentile(ms, 95)),
                 "max_abs_diff_vs_recorded_full_pass": float(max(diffs)), "mean_abs_diff_vs_recorded_full_pass": float(np.mean(diffs)),
                 "note": "separate process, empty kernel cache. A difference of exactly 0 means the seeded simulator sampling is deterministic, so results are reproducible bit for bit; it does not mean an unsampled/exact kernel."}
    print(name, out[name], flush=True)
(DATA / "qml_cold_check.json").write_text(json.dumps(out, indent=1), encoding="utf-8")
