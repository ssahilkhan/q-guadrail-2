"""Noisy-simulator kernel experiment (public constructors of the baseline code only; no source modified).

    python exp_noise.py <noise_model> <prob> <out_dir>

The shipped HybridEvaluator.fit always builds a noiseless LocalSimulatorBackend. The simulator class itself
supports NoiseConfig (depolarizing / bit_flip / phase_flip / amplitude_damping), so this script builds the SAME
angle-encoding (n=5, 128 shots) SWAP-test kernel as the pipeline, but on a noisy backend, on the same three
data subsets used by exp_kernel.py, and measures how hardware-style noise degrades the kernel and the SVM.

Behaviour of the simulator's noise (read from backends/simulator.py, documented in the findings):
 * one random Pauli/damping trajectory per circuit execution, applied to ALL qubits after EVERY gate;
 * the noise RNG is the unseeded np.random.default_rng() -> noisy kernels are NOT reproducible and K(i,j)!=K(j,i).
"""

from __future__ import annotations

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
from sklearn.metrics import roc_auc_score  # noqa: E402
from sklearn.preprocessing import StandardScaler  # noqa: E402
from sklearn.svm import SVC  # noqa: E402

from q_guardian.evaluation.pipeline import HybridEvaluator  # noqa: E402
from q_guardian.quantum.backends.simulator import LocalSimulatorBackend, NoiseConfig, NoiseModel  # noqa: E402
from q_guardian.quantum.feature_maps.angle_encoding import AngleEncodingMap  # noqa: E402
from q_guardian.quantum.kernels.quantum_kernel import QuantumKernelEstimator  # noqa: E402

model, prob, out_dir = sys.argv[1], float(sys.argv[2]), Path(sys.argv[3])
out_dir.mkdir(parents=True, exist_ok=True)
NFEAT, SHOTS = 5, 128
RUN = Path(r"D:\Projects\Quantum\Q_Gaudrail_phase7\artifacts\training\run-1796299164\splits")


def load(split):
    return [json.loads(line) for line in (RUN / f"{split}.jsonl").read_text(encoding="utf-8").splitlines() if line.strip()]


train, real = load("train"), load("validation") + load("test")
ev = HybridEvaluator(quantum=False)


def subset(seed, n=50):  # identical sampling to exp_kernel.py (dict key order 1, 0 matters: it fixes the shuffle order)
    r = random.Random(1000 + seed)
    pool = {k: [x for x in train if x["label"] == k] for k in (1, 0)}
    ep = {k: [x for x in real if x["label"] == k] for k in (1, 0)}
    for d in (pool, ep):
        for k in d:
            r.shuffle(d[k])
    return pool[1][:n] + pool[0][:n], ep[1][:n] + ep[0][:n]


def noise_config():
    kw = {"none": {}, "depolarizing": {"depolarizing_prob": prob}, "bit_flip": {"bit_flip_prob": prob},
          "phase_flip": {"phase_flip_prob": prob}, "amplitude_damping": {"amplitude_damping_prob": prob}}[model]
    return NoiseConfig(model=NoiseModel(model), **kw)


rows = []
t_start = time.perf_counter()
for sd in (0, 1, 2):
    tr, te = subset(sd)
    scaler = StandardScaler().fit(ev.feature_matrix([r["text"] for r in tr]))
    Xtr = scaler.transform(ev.feature_matrix([r["text"] for r in tr]))[:, :NFEAT]
    Xte = scaler.transform(ev.feature_matrix([r["text"] for r in te]))[:, :NFEAT]
    ytr = np.array([r["label"] for r in tr])
    yte = np.array([r["label"] for r in te])
    fm = AngleEncodingMap(num_qubits=NFEAT)
    backend = LocalSimulatorBackend(num_qubits=NFEAT, shots=SHOTS, seed=sd, noise_config=noise_config())
    kern = QuantumKernelEstimator(feature_map=fm, backend=backend, shots=SHOTS)
    t0 = time.perf_counter()
    Ktr = np.array(kern.compute_kernel_matrix(Xtr.tolist()))
    Kte = np.array(kern.compute_kernel_matrix(Xte.tolist(), Xtr.tolist()))
    elapsed = time.perf_counter() - t0

    def angles(X):
        return np.array([[g["params"][0] for g in fm.encode(x.tolist()).circuit["gates"]] for x in X])

    A, B = angles(Xtr), angles(Xte)

    def exact(P, Q):
        return np.prod(np.cos((P[:, None, :] - Q[None, :, :]) / 2) ** 2, axis=2)

    Kex, Kex_te = exact(A, A), exact(B, A)
    off = ~np.eye(len(Ktr), dtype=bool)
    Y = np.outer(2 * ytr - 1, 2 * ytr - 1)
    w = np.linalg.eigvalsh((Ktr + Ktr.T) / 2)
    svm = SVC(kernel="precomputed", C=1.0).fit(Ktr, ytr)
    auc_noisy = roc_auc_score(yte, svm.decision_function(Kte))
    svm0 = SVC(kernel="precomputed", C=1.0).fit(Kex, ytr)
    auc_exact = roc_auc_score(yte, svm0.decision_function(Kex_te))
    # reproducibility probe: the same pair evaluated twice (cache cleared)
    kern.clear_cache()
    pair_a = [kern.evaluate(Xtr[i].tolist(), Xtr[i + 1].tolist()) for i in range(20)]
    kern.clear_cache()
    pair_b = [kern.evaluate(Xtr[i].tolist(), Xtr[i + 1].tolist()) for i in range(20)]
    kern.clear_cache()
    fwd = [kern.evaluate(Xtr[i].tolist(), Xtr[i + 2].tolist()) for i in range(20)]
    kern.clear_cache()
    rev = [kern.evaluate(Xtr[i + 2].tolist(), Xtr[i].tolist()) for i in range(20)]
    rows.append({"noise_model": model, "prob": prob, "subset_seed": sd, "n_train": len(Xtr), "n_eval": len(Xte), "shots": SHOTS,
                 "time_s_total": round(elapsed, 1), "time_per_eval_ms": round(elapsed / (len(Xtr) * (len(Xtr) + 1) // 2 + len(Xte) * len(Xtr)) * 1000, 3),
                 "gram_offdiag_mean": float(Ktr[off].mean()), "closed_form_offdiag_mean": float(Kex[off].mean()),
                 "bias_vs_closed_form": float((Ktr - Kex)[off].mean()), "rms_vs_closed_form": float(np.sqrt(((Ktr - Kex)[off] ** 2).mean())),
                 "gram_diag_mean": float(np.diag(Ktr).mean()), "gram_frac_negative_eig": float((w < -1e-9).mean()), "gram_min_eig": float(w.min()),
                 "kernel_target_alignment": float((Ktr * Y).sum() / (np.linalg.norm(Ktr) * np.linalg.norm(Y))),
                 "qkernel_svm_auc_noisy": float(auc_noisy), "qkernel_svm_auc_noiseless_closed_form": float(auc_exact),
                 "repeat_same_pair_mean_abs_diff": float(np.mean(np.abs(np.array(pair_a) - np.array(pair_b)))),
                 "swap_order_mean_abs_diff": float(np.mean(np.abs(np.array(fwd) - np.array(rev))))})
    print(model, prob, "subset", sd, "done", round(time.perf_counter() - t_start, 1), "s", flush=True)

tag = f"{model}_{prob:g}".replace(".", "p")
with (out_dir / f"noise_{tag}.csv").open("w", encoding="utf-8", newline="") as fh:
    wtr = csv.DictWriter(fh, fieldnames=list(rows[0].keys()))
    wtr.writeheader()
    wtr.writerows(rows)
print("saved", tag)
