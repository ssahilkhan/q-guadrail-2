"""Quantum kernel / feature-map experiment (public constructors of the baseline code only).

    python exp_kernel.py <config_name> <out_dir>

For a feature-map configuration it builds the project's SWAP-test fidelity kernel on the local simulator
and measures: symmetry error, positive-semidefiniteness, shot-noise stability and error vs a 65 536-shot
reference, kernel-target alignment, class separation, effective rank, and the classification performance of an
SVM on the precomputed kernel, next to classical baselines on the IDENTICAL input features. Three independent
data subsets (seeds 0-2) are used.  Nothing is written outside <out_dir>.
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
from sklearn.linear_model import LogisticRegression  # noqa: E402
from sklearn.metrics import accuracy_score, f1_score, roc_auc_score  # noqa: E402
from sklearn.preprocessing import StandardScaler  # noqa: E402
from sklearn.svm import SVC  # noqa: E402

from q_guardian.evaluation.pipeline import HybridEvaluator  # noqa: E402
from q_guardian.quantum.backends.simulator import LocalSimulatorBackend  # noqa: E402
from q_guardian.quantum.feature_maps.amplitude_encoding import AmplitudeEncodingMap  # noqa: E402
from q_guardian.quantum.feature_maps.angle_encoding import AngleEncodingMap  # noqa: E402
from q_guardian.quantum.feature_maps.pauli_feature_map import PauliFeatureMap  # noqa: E402
from q_guardian.quantum.feature_maps.zz_feature_map import ZZFeatureMap  # noqa: E402
from q_guardian.quantum.kernels.quantum_kernel import QuantumKernelEstimator  # noqa: E402

CONFIGS = {  # name -> (map factory, n_features_used, shots)
    "angle_n3": (lambda: AngleEncodingMap(num_qubits=3), 3, 128),
    "angle_n4": (lambda: AngleEncodingMap(num_qubits=4), 4, 128),
    "angle_n5": (lambda: AngleEncodingMap(num_qubits=5), 5, 128),  # the pipeline default
    "angle_n6": (lambda: AngleEncodingMap(num_qubits=6), 6, 128),
    "angle_n5_shots32": (lambda: AngleEncodingMap(num_qubits=5), 5, 32),
    "angle_n5_shots512": (lambda: AngleEncodingMap(num_qubits=5), 5, 512),
    "angle_n5_shots2048": (lambda: AngleEncodingMap(num_qubits=5), 5, 2048),
    "zz_n5_d1_linear": (lambda: ZZFeatureMap(num_qubits=5, depth=1, entanglement="linear"), 5, 128),
    "zz_n5_d2_linear": (lambda: ZZFeatureMap(num_qubits=5, depth=2, entanglement="linear"), 5, 128),
    "zz_n5_d2_full": (lambda: ZZFeatureMap(num_qubits=5, depth=2, entanglement="full"), 5, 128),
    "zz_n4_d2_linear": (lambda: ZZFeatureMap(num_qubits=4, depth=2, entanglement="linear"), 4, 128),
    "pauli_n5_d1": (lambda: PauliFeatureMap(num_qubits=5, depth=1), 5, 128),
    "pauli_n5_d2": (lambda: PauliFeatureMap(num_qubits=5, depth=2), 5, 128),
    "amplitude_n3": (lambda: AmplitudeEncodingMap(num_qubits=3), 5, 128),
}
name = sys.argv[1]
out_dir = Path(sys.argv[2])
out_dir.mkdir(parents=True, exist_ok=True)
factory, nfeat, shots = CONFIGS[name]

RUN = Path(r"D:\Projects\Quantum\Q_Gaudrail_phase7\artifacts\training\run-1796299164\splits")


def load(split):
    return [json.loads(line) for line in (RUN / f"{split}.jsonl").read_text(encoding="utf-8").splitlines() if line.strip()]


train, val, test = load("train"), load("validation"), load("test")
real = val + test
ev = HybridEvaluator(quantum=False)  # only used for its public feature extractor


def subset(seed, n_train_per_class=50, n_eval_per_class=50):
    r = random.Random(1000 + seed)
    pool = {1: [x for x in train if x["label"] == 1], 0: [x for x in train if x["label"] == 0]}
    ev_pool = {1: [x for x in real if x["label"] == 1], 0: [x for x in real if x["label"] == 0]}
    for d in (pool, ev_pool):
        for k in d:
            r.shuffle(d[k])
    tr = pool[1][:n_train_per_class] + pool[0][:n_train_per_class]
    te = ev_pool[1][:n_eval_per_class] + ev_pool[0][:n_eval_per_class]
    return tr, te


_MINMAX = {}


def feats(rows, scaler):
    X = scaler.transform(ev.feature_matrix([r["text"] for r in rows]))[:, :nfeat]
    if name.startswith("amplitude"):
        # Amplitude encoding refuses negative inputs (error preserved in raw/errors); the study's own
        # preprocessing maps standardised features into [0, 1] using TRAIN min/max, for every arm alike.
        if "lo" not in _MINMAX:
            _MINMAX["lo"], _MINMAX["hi"] = X.min(axis=0), X.max(axis=0)
        span = np.where(_MINMAX["hi"] - _MINMAX["lo"] > 0, _MINMAX["hi"] - _MINMAX["lo"], 1.0)
        X = np.clip((X - _MINMAX["lo"]) / span, 0.0, 1.0)
    return X


def spectrum(K):
    w = np.linalg.eigvalsh((K + K.T) / 2)
    pos = w[w > 1e-12]
    p = pos / pos.sum() if pos.size else pos
    return {"min_eig": float(w.min()), "max_eig": float(w.max()), "n_negative": int((w < -1e-9).sum()),
            "frac_negative": float((w < -1e-9).mean()),
            "effective_rank": float(np.exp(-(p * np.log(p)).sum())) if pos.size else 0.0}


def metrics(y_true, score, pred):
    return {"acc": accuracy_score(y_true, pred), "f1": f1_score(y_true, pred, zero_division=0),
            "auc": roc_auc_score(y_true, score)}


rows = []
t_start = time.perf_counter()
for sd in (0, 1, 2):
    tr, te = subset(sd)
    _MINMAX.clear()
    scaler = StandardScaler().fit(ev.feature_matrix([r["text"] for r in tr]))
    Xtr, Xte = feats(tr, scaler), feats(te, scaler)
    ytr = np.array([r["label"] for r in tr])
    yte = np.array([r["label"] for r in te])
    backend = LocalSimulatorBackend(num_qubits=max(nfeat, 3), shots=shots, seed=sd)
    fm = factory()
    kern = QuantumKernelEstimator(feature_map=fm, backend=backend, shots=shots)
    t0 = time.perf_counter()
    Ktr = np.array(kern.compute_kernel_matrix(Xtr.tolist()))
    t_gram = time.perf_counter() - t0
    t0 = time.perf_counter()
    Kte = np.array(kern.compute_kernel_matrix(Xte.tolist(), Xtr.tolist()))
    t_cross = time.perf_counter() - t0
    n_evals = len(Xtr) * (len(Xtr) + 1) // 2 + len(Xte) * len(Xtr)
    info = kern.get_circuit_info()
    row = {"config": name, "subset_seed": sd, "feature_map": fm.name, "n_features": nfeat, "shots": shots,
           "n_qubits_feature_map": fm.num_qubits, "kernel_circuit_qubits": 2 * fm.num_qubits + 1,
           "kernel_circuit_depth_reported": info.depth, "kernel_gate_count_reported": info.gate_count,
           "n_train": len(Xtr), "n_eval": len(Xte), "kernel_evaluations": n_evals,
           "time_gram_s": round(t_gram, 2), "time_cross_s": round(t_cross, 2),
           "time_per_eval_ms": round((t_gram + t_cross) / n_evals * 1000, 3)}
    kern.clear_cache()
    asym = [abs(kern.evaluate(Xtr[i].tolist(), Xtr[j].tolist()) - kern.evaluate(Xtr[j].tolist(), Xtr[i].tolist()))
            for i in range(30) for j in range(30) if i < j]
    row.update({"asym_mean_abs": float(np.mean(asym)), "asym_max_abs": float(np.max(asym))})
    row.update({f"gram_{k}": v for k, v in spectrum(Ktr).items()})
    off = ~np.eye(len(Ktr), dtype=bool)
    row.update({"gram_diag_min": float(np.diag(Ktr).min()), "gram_offdiag_mean": float(Ktr[off].mean()),
                "gram_offdiag_std": float(Ktr[off].std())})
    Y = np.outer(2 * ytr - 1, 2 * ytr - 1)
    row["kernel_target_alignment"] = float((Ktr * Y).sum() / (np.linalg.norm(Ktr) * np.linalg.norm(Y)))
    same = Y > 0
    row["sim_within_class"] = float(Ktr[same & off].mean())
    row["sim_between_class"] = float(Ktr[~same].mean())
    m1, m0 = ytr == 1, ytr == 0
    row["sim_malicious_malicious"] = float(Ktr[np.ix_(m1, m1)][~np.eye(m1.sum(), dtype=bool)].mean())
    row["sim_benign_benign"] = float(Ktr[np.ix_(m0, m0)][~np.eye(m0.sum(), dtype=bool)].mean())
    sub = Xtr[:40].tolist()
    ref_be = LocalSimulatorBackend(num_qubits=max(nfeat, 3), shots=65536, seed=777)
    ref = np.array(QuantumKernelEstimator(feature_map=factory(), backend=ref_be, shots=65536).compute_kernel_matrix(sub))
    rep_be = LocalSimulatorBackend(num_qubits=max(nfeat, 3), shots=shots, seed=sd + 50)
    rep = np.array(QuantumKernelEstimator(feature_map=factory(), backend=rep_be, shots=shots).compute_kernel_matrix(sub))
    first = Ktr[:40, :40]
    row["stability_rms_between_repeats"] = float(np.sqrt(np.mean((first - rep) ** 2)))
    row["shot_noise_rms_vs_65536shot_reference"] = float(np.sqrt(np.mean((first - ref) ** 2)))
    row["reference_kernel_offdiag_mean"] = float(ref[~np.eye(40, dtype=bool)].mean())
    svm = SVC(kernel="precomputed", C=1.0).fit(Ktr, ytr)
    s = svm.decision_function(Kte)
    row.update({f"qkernel_svm_{k}": v for k, v in metrics(yte, s, (s > 0).astype(int)).items()})
    w, V = np.linalg.eigh((Ktr + Ktr.T) / 2)
    Kc = (V * np.clip(w, 0, None)) @ V.T
    svm = SVC(kernel="precomputed", C=1.0).fit(Kc, ytr)
    s = svm.decision_function(Kte)
    row.update({f"qkernel_svm_psdclip_{k}": v for k, v in metrics(yte, s, (s > 0).astype(int)).items()})
    for bname, mdl in (("rbf_svm", SVC(kernel="rbf", gamma="scale", C=1.0)), ("linear_svm", SVC(kernel="linear", C=1.0)),
                       ("logreg", LogisticRegression(max_iter=2000))):
        mdl.fit(Xtr, ytr)
        sc = mdl.decision_function(Xte)
        row.update({f"{bname}_{k}": v for k, v in metrics(yte, sc, (sc > 0).astype(int)).items()})
    if name.startswith("angle"):
        def angles(X):
            return np.array([[g["params"][0] for g in fm.encode(x.tolist()).circuit["gates"]] for x in X])
        A, B = angles(Xtr), angles(Xte)

        def kern_exact(P, Q):
            return np.prod(np.cos((P[:, None, :] - Q[None, :, :]) / 2) ** 2, axis=2)

        Kex, Kex_te = kern_exact(A, A), kern_exact(B, A)
        row["measured_vs_closed_form_rms"] = float(np.sqrt(np.mean((Ktr - Kex) ** 2)))
        row["closed_form_gram_min_eig"] = float(np.linalg.eigvalsh(Kex).min())
        svm = SVC(kernel="precomputed", C=1.0).fit(Kex, ytr)
        s = svm.decision_function(Kex_te)
        row.update({f"closed_form_kernel_svm_{k}": v for k, v in metrics(yte, s, (s > 0).astype(int)).items()})
    rows.append(row)
    np.savez_compressed(out_dir / f"gram_{name}_subset{sd}.npz", Ktr=Ktr, Kte=Kte, ytr=ytr, yte=yte, ref40=ref, rep40=rep)
    print(name, "subset", sd, "done", round(time.perf_counter() - t_start, 1), "s", flush=True)

cols = []
for r in rows:
    for k in r:
        if k not in cols:
            cols.append(k)
with (out_dir / f"kernel_{name}.csv").open("w", encoding="utf-8", newline="") as fh:
    w = csv.DictWriter(fh, fieldnames=cols)
    w.writeheader()
    w.writerows(rows)
print("saved", name)
