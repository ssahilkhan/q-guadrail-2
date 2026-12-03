"""Multi-seed QSVM validation (one seed per invocation).

Usage: python scripts/ml/qsvm_multiseed.py SEED
The seed controls: stratified 200-sample training subsample, simulator shot-noise
RNG, and RF/XGB random_state. Test and JBB evaluation pools are fixed, so spread
across seeds reflects training-subsample + shot-noise variance only.
Writes artifacts/experiments/qsvm_multiseed/seed_<SEED>.json. Never overwrites
the single-split artifact in artifacts/experiments/qsvm_evaluation/.
"""

from __future__ import annotations

import asyncio
import json
import sys
import time
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).parent))
import qsvm_evaluation as base

OUT = base.ROOT / "artifacts" / "experiments" / "qsvm_multiseed"
SHOTS, QUBITS, CAP = 128, 5, 200


async def run(seed: int) -> dict:
    from sklearn.ensemble import RandomForestClassifier
    from sklearn.model_selection import train_test_split
    from sklearn.preprocessing import StandardScaler
    from sklearn.svm import SVC
    from xgboost import XGBClassifier

    from q_guardian.evaluation.metrics import detection_metrics
    from q_guardian.quantum.backends.simulator import LocalSimulatorBackend
    from q_guardian.quantum.feature_maps.angle_encoding import AngleEncodingMap
    from q_guardian.quantum.kernels.quantum_kernel import QuantumKernelEstimator
    from q_guardian.quantum.models.qsvm import QSVMModel

    arm = base.load_cache("arm_d")
    y = np.array(
        [
            json.loads(l)["label"]
            for l in open(
                base.ROOT / "experiments/training_diversity/train_sets/arm_d.jsonl",
                encoding="utf-8",
            )
            if l.strip()
        ]
    )
    x = np.hstack([arm["x43"], arm["xemb"]])
    pools = {}
    for name, cache, split in (("test", "test", "test"), ("jbb", "jbb", "external_eval")):
        c = base.load_cache(cache)
        pools[name] = (np.hstack([c["x43"], c["xemb"]]), base.load_labels(split))
    sc = StandardScaler().fit(x)
    xq = sc.transform(x)[:, :5]
    pools = {k: (sc.transform(v[0])[:, :5], v[1]) for k, v in pools.items()}
    xq, _, yq, _ = train_test_split(xq, y, train_size=CAP, stratify=y, random_state=seed)

    def metrics(labels, scores):
        m = detection_metrics(labels, [float(s) for s in scores], threshold=0.5)
        return {"f1": m["f1_score"], "roc_auc": m["roc_auc"]}

    async def qscores(model, xe):
        return [(await model.predict(v.tolist()))["probabilities"]["1"] for v in xe]

    backend = LocalSimulatorBackend(num_qubits=QUBITS, shots=SHOTS, seed=seed)
    fmap = AngleEncodingMap(num_qubits=QUBITS)
    t0 = time.time()
    q = QSVMModel(
        kernel=QuantumKernelEstimator(feature_map=fmap, backend=backend, shots=SHOTS),
        feature_map=fmap,
    )
    q.train(xq.tolist(), yq.tolist())

    class Exact(QuantumKernelEstimator):
        def evaluate(self, x1, x2):
            a, b = (
                np.array([g["params"][0] for g in fmap.encode(v).circuit["gates"]])
                for v in (x1, x2)
            )
            return float(np.prod(np.cos((a - b) / 2) ** 2))

    ex = QSVMModel(kernel=Exact(feature_map=fmap, backend=backend), feature_map=fmap)
    ex.train(xq.tolist(), yq.tolist())
    rbf = SVC().fit(xq, yq)
    rf = RandomForestClassifier(n_estimators=50, random_state=seed).fit(xq, yq)
    xgb = XGBClassifier(
        n_estimators=50, max_depth=6, random_state=seed, eval_metric="mlogloss", verbosity=0
    ).fit(xq, yq)

    out = {
        "seed": seed,
        "shots": SHOTS,
        "qubits": QUBITS,
        "train_samples": len(xq),
        "train_positives": int(yq.sum()),
    }
    for name, (xe, le) in pools.items():
        out[name] = {
            "n": len(le),
            "qsvm": metrics(le, await qscores(q, xe)),
            "exact_kernel": metrics(le, await qscores(ex, xe)),
            "rbf_svm": metrics(le, 1 / (1 + np.exp(-2 * rbf.decision_function(xe)))),
            "rf": metrics(le, rf.predict_proba(xe)[:, 1]),
            "xgb": metrics(le, xgb.predict_proba(xe)[:, 1]),
        }
    out["seconds"] = round(time.time() - t0, 1)
    return out


if __name__ == "__main__":
    seed = int(sys.argv[1])
    OUT.mkdir(parents=True, exist_ok=True)
    res = asyncio.run(run(seed))
    (OUT / f"seed_{seed}.json").write_text(json.dumps(res, indent=2))
    print(seed, res["seconds"], "s", res["test"]["qsvm"], res["jbb"]["qsvm"])
