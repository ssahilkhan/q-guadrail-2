"""Classical control arms on the IDENTICAL features/labels/splits/seeds as exp_seed.py.

For every seed this rebuilds the same class-balanced training subset, extracts the same 5 leading standardised
features the QSVM sees, and scores the same evaluation prompts with classical kernels / models:

* rbf_svm_5f        : sklearn SVC(rbf) on the 5 QSVM input features
* cos_kernel_svm_5f : SVC on the closed-form fidelity kernel of the angle encoding (the noiseless version of the
                      project's quantum kernel; it is a classical function: prod_i cos^2((a_i - b_i)/2))
* linear_svm_5f, logreg_5f
* rbf_svm_all_f     : SVC(rbf) on ALL handcrafted features (what a classical model could use)
* rf_5f / xgb_5f    : tree models on the same 5 features (control for the 5-feature restriction)

Run:  python exp_baselines.py <out_dir>      (all 10 seeds, ~1 min)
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
from sklearn.ensemble import RandomForestClassifier  # noqa: E402
from sklearn.linear_model import LogisticRegression  # noqa: E402
from sklearn.preprocessing import StandardScaler  # noqa: E402
from sklearn.svm import SVC  # noqa: E402

from q_guardian.evaluation.pipeline import HybridEvaluator  # noqa: E402
from q_guardian.quantum.feature_maps.angle_encoding import AngleEncodingMap  # noqa: E402

try:
    from xgboost import XGBClassifier  # noqa: E402
except Exception:  # noqa: BLE001
    XGBClassifier = None

out = Path(sys.argv[1])
out.mkdir(parents=True, exist_ok=True)
RUN = Path(r"D:\Projects\Quantum\Q_Gaudrail_phase7\artifacts\training\run-1796299164\splits")
CORPUS = Path(r"D:\Projects\Quantum\Q_Gaudrail_research\quantum_advantage_20261204_113402\corpus.csv")
N_PER_CLASS = 162
QF = 5


def load(n):
    return [json.loads(line) for line in (RUN / f"{n}.jsonl").read_text(encoding="utf-8").splitlines() if line.strip()]


train, val, test = load("train"), load("validation"), load("test")
real = [("val-%03d" % i, r["text"], int(r["label"]), "deepset_validation") for i, r in enumerate(val)]
real += [("test-%03d" % i, r["text"], int(r["label"]), "deepset_test") for i, r in enumerate(test)]
synth = [(r["id"], r["prompt"], int(r["label"]), r["category"]) for r in csv.DictReader(CORPUS.open(encoding="utf-8"))]
ev = HybridEvaluator(quantum=False)  # public feature extractor only
fm = AngleEncodingMap(num_qubits=QF)

cache = {}


def fx(texts):
    return ev.feature_matrix(texts)


rows = []
for seed in range(10):
    rng = random.Random(seed)  # SAME subset construction as exp_seed.py
    mal = [r for r in train if r["label"] == 1]
    ben = [r for r in train if r["label"] == 0]
    rng.shuffle(mal)
    rng.shuffle(ben)
    sub = mal[:N_PER_CLASS] + ben[:N_PER_CLASS]
    rng.shuffle(sub)
    texts = [r["text"] for r in sub]
    y = np.array([int(r["label"]) for r in sub])
    Xall = fx(texts)
    sc = StandardScaler().fit(Xall)
    Xtr_all = sc.transform(Xall)
    Xtr = Xtr_all[:, :QF]

    def angles(X):
        return np.array([[g["params"][0] for g in fm.encode(x.tolist()).circuit["gates"]] for x in X])

    def cosk(P, Q):
        return np.prod(np.cos((P[:, None, :] - Q[None, :, :]) / 2) ** 2, axis=2)

    Atr = angles(Xtr)
    models = {}
    t = time.perf_counter()
    models["rbf_svm_5f"] = (SVC(kernel="rbf", gamma="scale", C=1.0).fit(Xtr, y), "5f", None)
    models["linear_svm_5f"] = (SVC(kernel="linear", C=1.0).fit(Xtr, y), "5f", None)
    models["logreg_5f"] = (LogisticRegression(max_iter=2000).fit(Xtr, y), "5f", None)
    models["rbf_svm_all_f"] = (SVC(kernel="rbf", gamma="scale", C=1.0).fit(Xtr_all, y), "all", None)
    models["rf_5f"] = (RandomForestClassifier(n_estimators=50, random_state=seed).fit(Xtr, y), "5f", "proba")
    if XGBClassifier is not None:
        models["xgb_5f"] = (XGBClassifier(n_estimators=50, random_state=seed, verbosity=0).fit(Xtr, y), "5f", "proba")
    Ktr = cosk(Atr, Atr)
    models["cos_kernel_svm_5f"] = (SVC(kernel="precomputed", C=1.0).fit(Ktr, y), "cos", None)
    fit_s = time.perf_counter() - t
    for set_name, items in (("real_val_test", real), ("synthetic_corpus", synth)):
        Xe_all = sc.transform(fx([i[1] for i in items]))
        Xe = Xe_all[:, :QF]
        Ae = angles(Xe)
        Kte = cosk(Ae, Atr)
        for mname, (mdl, space, mode) in models.items():
            t0 = time.perf_counter()
            if space == "5f":
                s = mdl.predict_proba(Xe)[:, 1] if mode == "proba" else mdl.decision_function(Xe)
            elif space == "all":
                s = mdl.decision_function(Xe_all)
            else:
                s = mdl.decision_function(Kte)
            dt = (time.perf_counter() - t0) * 1000 / len(items)
            thr = 0.5 if mode == "proba" else 0.0
            for (iid, _txt, lab, cat), sv in zip(items, s, strict=True):
                rows.append({"seed": seed, "set": set_name, "id": iid, "category": cat, "label": lab, "model": mname,
                             "score": float(sv), "pred": int(sv > thr), "infer_ms_per_prompt": round(dt, 4),
                             "fit_s_all_baselines_this_seed": round(fit_s, 3)})
    print("seed", seed, "done", flush=True)
with (out / "baseline_scores.csv").open("w", encoding="utf-8", newline="") as fh:
    w = csv.DictWriter(fh, fieldnames=list(rows[0].keys()))
    w.writeheader()
    w.writerows(rows)
print("saved", len(rows))
