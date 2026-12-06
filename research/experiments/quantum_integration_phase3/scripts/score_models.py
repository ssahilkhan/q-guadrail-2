"""Score the independent holdout with one model and save raw per-prompt results.

Holdout = jackhhao-test + deepset-test + own-test: never read by any training or selection step.
Nothing here is tuned; the decision threshold is fixed at 0.5 in ``analyze.py``.

Per prompt, three passes of the REAL scoring path (``HybridEvaluator.score_text_inference``):
  * ``all``       every registered provider (this is HYD mode; it also yields each provider's score)
  * ``classical`` rule-engine + isolation-forest + random-forest + xgboost only (ML mode)
  * ``qsvm_only`` the QSVM alone (QML mode) on a fixed subsample, to time it and to prove the QML
                  score equals the QSVM score recovered from the ``all`` pass.

Usage: score_models.py <baseline|v1|v2> [--limit N]
"""
from __future__ import annotations

import argparse
import asyncio
import hashlib
import json
import re
import sys
import time
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[4]
sys.path[:0] = [str(ROOT), str(ROOT / "src")]
BASE = ROOT / "research" / "experiments" / "quantum_integration_phase3"

from scripts.qa.campaign.run_campaign import load_set  # noqa: E402

from q_guardian.evaluation.pipeline import QUANTUM_PROVIDER, HybridEvaluator  # noqa: E402

HOLDOUT = ("jackhhao-test", "deepset-test", "own-test")
TRAIN = ("jackhhao-train", "deepset-train", "own-dev")
MODELS = {
    "baseline": ROOT / "artifacts" / "campaign_model_v2" / "model",
    "v1": ROOT / "artifacts" / "quantum_model_v1" / "model",
    "v2": ROOT / "artifacts" / "quantum_model_v2" / "model",
}
CLASSICAL = {"rule-engine", "isolation-forest", "random-forest", "xgboost"}


def norm(text: str) -> str:
    return re.sub(r"\s+", " ", text.strip().lower())


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("model", choices=MODELS)
    ap.add_argument("--limit", type=int, default=None)
    ap.add_argument("--qml-sample", type=int, default=60)
    args = ap.parse_args()

    items = []
    for s in HOLDOUT:
        for it in load_set(s):
            items.append({"set": s, "id": it["id"], "category": it["category"],
                          "label": 1 if it["expected"] == "attack" else 0, "payload": it["payload"]})
    train_hashes = {hashlib.sha256(norm(it["payload"]).encode()).hexdigest()
                    for s in TRAIN for it in load_set(s)}
    for it in items:
        h = hashlib.sha256(norm(it["payload"]).encode()).hexdigest()
        it["text_sha"] = h[:16]
        it["in_train_pool"] = h in train_hashes
    if args.limit:
        items = items[: args.limit]

    ckpt = MODELS[args.model]
    model = HybridEvaluator.load_state(ckpt, require_integrity=True)
    has_q = QUANTUM_PROVIDER in model.provider_ids()
    print(f"[{args.model}] loaded {ckpt}; providers={model.provider_ids()} quantum_status={getattr(model, 'quantum_status', None)} items={len(items)}", flush=True)
    classical_ids = CLASSICAL & set(model.provider_ids())

    async def one(text: str, include):
        t0 = time.perf_counter()
        scores, report, valid = await model.score_text_inference(text, include)
        return scores, report, valid, (time.perf_counter() - t0) * 1000.0

    async def run() -> list[dict]:
        rows = []
        rng = np.random.default_rng(42)
        sample = set(rng.choice(len(items), size=min(args.qml_sample, len(items)), replace=False).tolist()) if has_q else set()
        t_start = time.perf_counter()
        for i, it in enumerate(items):
            scores, report, valid, ms_all = await one(it["payload"], None)
            row = {k: it[k] for k in ("set", "id", "category", "label", "text_sha", "in_train_pool")}
            row.update({"hyd_score": scores.get("fusion"), "hyd_inference_valid": bool(valid), "hyd_ms": ms_all,
                        "provider_scores": {k: v for k, v in scores.items() if k != "fusion"},
                        "provider_report": [{k: p[k] for k in ("provider_id", "is_valid", "execution_kind", "backend", "is_hardware")} | ({"error": p["error"]} if not p["is_valid"] else {}) for p in report]})
            q_entry = next((p for p in report if p["provider_id"] == QUANTUM_PROVIDER), None)
            row["qsvm_valid"] = bool(q_entry and q_entry["is_valid"])
            row["qsvm_score"] = scores.get(QUANTUM_PROVIDER) if row["qsvm_valid"] else None
            cs, creport, cvalid, ms_c = await one(it["payload"], classical_ids)
            row.update({"ml_score": cs.get("fusion"), "ml_inference_valid": bool(cvalid), "ml_ms": ms_c})
            if i in sample:
                qs, qreport, qvalid, ms_q = await one(it["payload"], {QUANTUM_PROVIDER})
                row.update({"qml_alone_score": qs.get("fusion") if qvalid else None, "qml_alone_valid": bool(qvalid), "qml_ms": ms_q})
            rows.append(row)
            if (i + 1) % 25 == 0:
                el = time.perf_counter() - t_start
                print(f"[{args.model}] {i + 1}/{len(items)} elapsed {el:.0f}s eta {el / (i + 1) * (len(items) - i - 1):.0f}s", flush=True)
        return rows

    rows = asyncio.run(run())
    out = BASE / "data" / f"raw_scores_{args.model}.jsonl"
    out.write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8")
    print(f"[{args.model}] wrote {out} ({len(rows)} rows)", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
