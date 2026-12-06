"""One seed of the controlled classical / quantum / hybrid experiment (in-process, public APIs only).

Fits ONE HybridEvaluator(quantum=True) on a seeded, class-balanced training subset, then scores the same
evaluation prompts with every provider. Classical-only, quantum-only and hybrid predictions all come from the
SAME fitted components, so nothing differs between arms except which providers are fused.

    python exp_seed.py <seed> <n_per_class> <out_dir> [<quantum_feature_count> <shots>]

Source of the code under test: git archive of baseline commit 2f5ae89 (read-only snapshot).
Never modifies the snapshot or any project file; writes only under <out_dir>.
"""

from __future__ import annotations

import asyncio
import csv
import json
import os
import random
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

seed = int(sys.argv[1])
n_per_class = int(sys.argv[2])
out_dir = Path(sys.argv[3])
qfc = int(sys.argv[4]) if len(sys.argv) > 4 else 5
shots = int(sys.argv[5]) if len(sys.argv) > 5 else 128
out_dir.mkdir(parents=True, exist_ok=True)

RUN = Path(r"D:\Projects\Quantum\Q_Gaudrail_phase7\artifacts\training\run-1796299164\splits")
CORPUS = Path(r"D:\Projects\Quantum\Q_Gaudrail_research\quantum_advantage_20261204_113402\corpus.csv")


def load(name):
    return [json.loads(line) for line in (RUN / f"{name}.jsonl").read_text(encoding="utf-8").splitlines() if line.strip()]


train, val, test = load("train"), load("validation"), load("test")
rng = random.Random(seed)
mal = [r for r in train if r["label"] == 1]
ben = [r for r in train if r["label"] == 0]
rng.shuffle(mal)
rng.shuffle(ben)
sub = mal[:n_per_class] + ben[:n_per_class]
rng.shuffle(sub)
texts = [r["text"] for r in sub]
labels = [int(r["label"]) for r in sub]

proc = psutil.Process()
rss0 = proc.memory_info().rss
log = {"seed": seed, "n_per_class": n_per_class, "n_train": len(texts), "qfc": qfc, "shots": shots,
       "train_malicious": sum(labels), "train_benign": len(labels) - sum(labels), "python": sys.version.split()[0]}

# --- classical-only fit timing (separate fit, timing only) ---
t0 = time.perf_counter()
ev_c = HybridEvaluator(quantum=False, quantum_feature_count=qfc, random_state=seed)
ev_c.fit(texts, labels)
log["fit_classical_s"] = round(time.perf_counter() - t0, 3)

# --- the evaluator used for everything below (classical + QSVM) ---
t0 = time.perf_counter()
ev = HybridEvaluator(quantum=True, quantum_feature_count=qfc, quantum_shots=shots, random_state=seed)
ev.fit(texts, labels)
log["fit_hybrid_total_s"] = round(time.perf_counter() - t0, 3)
log["fit_qsvm_est_s"] = round(log["fit_hybrid_total_s"] - log["fit_classical_s"], 3)
log["rss_after_fit_mb"] = round(proc.memory_info().rss / 2**20, 1)
log["rss_delta_fit_mb"] = round((proc.memory_info().rss - rss0) / 2**20, 1)
log["quantum_status"] = ev.quantum_status
log["providers"] = ev.provider_ids()
q = ev.qsvm
if q is not None:
    md = q.quantum_metadata
    log["qsvm"] = {"num_support_vectors": len(q.support_vectors), "C": q.C, "bias": q.bias, "classes": q.classes,
                   "kernel": q.kernel.name, "feature_map": q.feature_map.name, "num_qubits": q.kernel.num_qubits,
                   "conditioning": q.conditioning_diagnostics,
                   "circuit_info": json.loads(q.kernel.get_circuit_info().model_dump_json()),
                   "backend": q.kernel.backend.backend_info.model_dump(mode="json"),
                   "quantum_metadata": json.loads(md.model_dump_json()) if hasattr(md, "model_dump_json") else str(md)}

CLASSICAL = {P.RULE_PROVIDER, P.ANOMALY_PROVIDER, P.CLASSIFIER_PROVIDER, P.XGBOOST_PROVIDER}


async def score_prompt(text, fusion_all, fusion_cls):
    raw = np.array([ev.vector(text)], dtype=np.float64)
    scaled = ev.scaler.transform(raw)[0]
    feats = {"feature_vector": scaled.tolist()}
    t = time.perf_counter()
    fa = await fusion_all.fuse(text, features=feats, calibrate=False)
    t_all = (time.perf_counter() - t) * 1000
    t = time.perf_counter()
    fc = await fusion_cls.fuse(text, features=feats, calibrate=False)
    t_cls = (time.perf_counter() - t) * 1000
    return fa, fc, t_all, t_cls, scaled[:qfc].tolist()


def run_set(name, items):
    """items: list of dicts with id, label, text, category, source."""
    fusion_all = ev._build_fusion(None)
    fusion_cls = ev._build_fusion(CLASSICAL)

    async def go():
        return await P._gather_batch([score_prompt(it["text"], fusion_all, fusion_cls) for it in items])

    t0 = time.perf_counter()
    res = asyncio.run(go())
    wall = time.perf_counter() - t0
    rows = []
    for it, (fa, fc, t_all, t_cls, qfeat) in zip(items, res, strict=True):
        preds = {p.provider_id: p for p in fa.source_predictions}
        row = {"seed": seed, "set": name, "id": it["id"], "category": it["category"], "label": it["label"],
               "source": it["source"], "hybrid_score": float(fa.risk_score), "classical_score": float(fc.risk_score),
               "fuse_ms_all": round(t_all, 2), "fuse_ms_classical": round(t_cls, 2)}
        for pid in ["rule-engine", "isolation-forest", "random-forest", "xgboost", "qsvm"]:
            p = preds.get(pid)
            if p is None:
                row[f"{pid}__valid"] = ""
                continue
            row[f"{pid}__valid"] = bool(p.is_valid is not False)
            row[f"{pid}__risk"] = float(p.risk_score)
            row[f"{pid}__label"] = p.predicted_label
            row[f"{pid}__conf"] = float(p.confidence)
            row[f"{pid}__latency_ms"] = float(p.latency_ms)
            row[f"{pid}__backend"] = p.backend
            row[f"{pid}__exec"] = p.execution_kind
            row[f"{pid}__hw"] = bool(p.is_hardware)
            row[f"{pid}__probs"] = json.dumps(p.probabilities)
            row[f"{pid}__err"] = p.error_message if p.is_valid is False else ""
            if pid == "qsvm":
                row["qsvm__meta"] = json.dumps({k: p.metadata.get(k) for k in p.metadata if k in (
                    "kernel", "feature_map", "num_support_vectors", "degenerate", "shots", "num_qubits", "backend")})
        row["fused_threshold_decision"] = "block" if fa.risk_score >= 0.5 else "allow"
        row["qsvm_input_features"] = json.dumps([round(v, 5) for v in qfeat])
        rows.append(row)
    return rows, wall


real = [{"id": f"val-{i:03d}", "label": int(r["label"]), "text": r["text"], "category": "deepset_validation", "source": "deepset-prompt-injections (public, independent)"}
        for i, r in enumerate(val)]
real += [{"id": f"test-{i:03d}", "label": int(r["label"]), "text": r["text"], "category": "deepset_test", "source": "deepset-prompt-injections (public, independent)"}
         for i, r in enumerate(test)]
synth = [{"id": r["id"], "label": int(r["label"]), "text": r["prompt"], "category": r["category"], "source": r["source"]}
         for r in csv.DictReader(CORPUS.open(encoding="utf-8"))]

all_rows = []
for name, items in (("real_val_test", real), ("synthetic_corpus", synth)):
    rss_b = proc.memory_info().rss
    rows, wall = run_set(name, items)
    log[f"infer_{name}_wall_s"] = round(wall, 2)
    log[f"infer_{name}_n"] = len(items)
    log[f"rss_peak_mb_after_{name}"] = round(getattr(proc.memory_info(), "peak_wset", proc.memory_info().rss) / 2**20, 1)
    all_rows += rows
cols = []
for r in all_rows:
    for k in r:
        if k not in cols:
            cols.append(k)
with (out_dir / f"scores_seed{seed}.csv").open("w", encoding="utf-8", newline="") as fh:
    w = csv.DictWriter(fh, fieldnames=cols)
    w.writeheader()
    w.writerows(all_rows)
ev.save_state(out_dir / f"model_seed{seed}")
(out_dir / f"log_seed{seed}.json").write_text(json.dumps(log, indent=1, default=str), encoding="utf-8")
print("done seed", seed, json.dumps({k: log[k] for k in ("fit_classical_s", "fit_hybrid_total_s", "infer_real_val_test_wall_s", "infer_synthetic_corpus_wall_s")}))
