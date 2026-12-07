"""Quantum v3 study: does a better-engineered quantum kernel close the gap to classical models?

What changed versus the shipped QSVM (5 hand-made features, fixed kernel width):
  1. features: 384-d MiniLM sentence embedding -> PCA(n) fitted on TRAINING rows only -> min-max to [0, pi]
  2. kernel width (bandwidth) and SVM C are TUNED by inner cross-validation (not fixed)
  3. optional hybrid score: rank-average of quantum-kernel SVM and classical logistic regression

Everything is evaluated on IDENTICAL features for quantum and classical arms, in-family (stratified 5-fold,
2 seeds) and leave-one-family-out (LODO). Quantum kernels are exact statevector fidelities (simulation).
Nothing here touches quantum hardware. Read-only inputs: benchmark parquet + cached embeddings.

usage: python qv3_experiment.py <benchmark.parquet> <embeddings.npz> <outdir>
"""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.stats import rankdata
from sklearn.decomposition import PCA
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import roc_auc_score
from sklearn.model_selection import GridSearchCV, StratifiedKFold
from sklearn.svm import SVC

sys.path.insert(0, str(Path(__file__).parent))
import qkernels as qk  # noqa: E402

FAMILIES = ["deepset", "jackhhao", "spml", "jbb", "trustair"]
CAP = 600           # rows per family and class-balanced where possible
SEEDS = [0, 1]
N_QUBITS = [5, 8]
BANDWIDTHS = [0.25, 0.5, 1.0, 2.0]
CS = [0.1, 1.0, 10.0]


def load(bench, emb):
    d = pd.read_parquet(bench)
    z = np.load(emb, allow_pickle=True)
    pos = {str(i): k for k, i in enumerate(z["ids"])}
    d = d[d["id"].astype(str).isin(pos) & d["family"].isin(FAMILIES)].copy()
    d = d[d["label"].notna()].copy()
    d["row"] = d["id"].astype(str).map(pos)
    return d.reset_index(drop=True), z["X"].astype(np.float64)


def cap_family(d, rng):
    out = []
    for f in d["family"].unique():
        g = d[d["family"] == f]
        if len(g) > CAP:
            parts = []
            for lab in g["label"].unique():
                h = g[g["label"] == lab]
                parts.append(h.sample(min(len(h), CAP // 2), random_state=int(rng.integers(1e9))))
            g = pd.concat(parts)
        out.append(g)
    return pd.concat(out).reset_index(drop=True)


def features(Xtr, Xte, n):
    p = PCA(n_components=n, random_state=0).fit(Xtr)
    A, B = p.transform(Xtr), p.transform(Xte)
    lo, hi = A.min(0), A.max(0)
    sc = lambda M: np.clip((M - lo) / np.where(hi - lo == 0, 1, hi - lo), 0, 1) * np.pi  # noqa: E731
    return sc(A), sc(B)


def tuned_quantum(Atr, ytr, Ate, feature_map, seed):
    """Tune (bandwidth, C) by inner 3-fold CV AUC on the training rows; return test scores + chosen params."""
    best = (-1, None, None)
    skf = StratifiedKFold(3, shuffle=True, random_state=seed)
    grams = {}
    for s in BANDWIDTHS:
        psi = (qk.state_angle(Atr * s) if feature_map == "angle" else qk.state_zz(Atr * s, reps=1))
        grams[s] = (psi, qk.fidelity_gram(psi))
    for s in BANDWIDTHS:
        K = grams[s][1]
        for C in CS:
            aucs = []
            for a, b in skf.split(K, ytr):
                m = SVC(kernel="precomputed", C=C).fit(K[np.ix_(a, a)], ytr[a])
                aucs.append(roc_auc_score(ytr[b], m.decision_function(K[np.ix_(b, a)])))
            if np.mean(aucs) > best[0]:
                best = (float(np.mean(aucs)), s, C)
    _, s, C = best
    psi_tr = grams[s][0]
    psi_te = qk.state_angle(Ate * s) if feature_map == "angle" else qk.state_zz(Ate * s, reps=1)
    m = SVC(kernel="precomputed", C=C).fit(grams[s][1], ytr)
    return m.decision_function(qk.fidelity_gram(psi_te, psi_tr)), {"bandwidth": s, "C": C}


def default_quantum(Atr, ytr, Ate):
    """The 'before' configuration: angle map, bandwidth 1, C 1, no tuning."""
    ptr, pte = qk.state_angle(Atr), qk.state_angle(Ate)
    m = SVC(kernel="precomputed", C=1.0).fit(qk.fidelity_gram(ptr), ytr)
    return m.decision_function(qk.fidelity_gram(pte, ptr))


def classical(Atr, ytr, Ate, seed):
    out = {}
    g = GridSearchCV(SVC(kernel="rbf"), {"C": CS, "gamma": [0.03, 0.1, 0.3, 1.0]}, cv=3, scoring="roc_auc").fit(Atr, ytr)
    out["rbf_svm"] = g.decision_function(Ate)
    g = GridSearchCV(LogisticRegression(max_iter=2000), {"C": CS}, cv=3, scoring="roc_auc").fit(Atr, ytr)
    out["logreg"] = g.decision_function(Ate)
    return out


def rank01(v):
    return (rankdata(v) - 1) / max(len(v) - 1, 1)


def score_all(Atr, ytr, Ate, yte, seed):
    res = {}
    res["quantum_default"] = roc_auc_score(yte, default_quantum(Atr, ytr, Ate))
    qa, pa = tuned_quantum(Atr, ytr, Ate, "angle", seed)
    qz, pz = tuned_quantum(Atr, ytr, Ate, "zz1", seed)
    res["quantum_angle_tuned"] = roc_auc_score(yte, qa)
    res["quantum_zz1_tuned"] = roc_auc_score(yte, qz)
    cl = classical(Atr, ytr, Ate, seed)
    res["rbf_svm"] = roc_auc_score(yte, cl["rbf_svm"])
    res["logreg"] = roc_auc_score(yte, cl["logreg"])
    res["hybrid_quantum_plus_logreg"] = roc_auc_score(yte, rank01(qa) + rank01(cl["logreg"]))
    res["classical_rbf_plus_logreg"] = roc_auc_score(yte, rank01(cl["rbf_svm"]) + rank01(cl["logreg"]))
    return res, {"angle": pa, "zz1": pz}


def main(bench, emb, outdir):
    out = Path(outdir)
    out.mkdir(parents=True, exist_ok=True)
    d, X = load(bench, emb)
    rows, t0 = [], time.time()
    for seed in SEEDS:
        rng = np.random.default_rng(seed)
        dd = cap_family(d, rng)
        y_all = dd["label"].astype(int).to_numpy()
        E = X[dd["row"].to_numpy()]
        for n in N_QUBITS:
            # in-family 5-fold
            for f in FAMILIES:
                idx = np.where(dd["family"].to_numpy() == f)[0]
                if len(set(y_all[idx])) < 2:
                    continue
                skf = StratifiedKFold(5, shuffle=True, random_state=seed)
                fold = []
                for a, b in skf.split(idx, y_all[idx]):
                    Atr, Ate = features(E[idx[a]], E[idx[b]], n)
                    r, _ = score_all(Atr, y_all[idx[a]], Ate, y_all[idx[b]], seed)
                    fold.append(r)
                for k in fold[0]:
                    rows.append(dict(setting="in_family", family=f, n_qubits=n, seed=seed, arm=k, auc=float(np.mean([r[k] for r in fold]))))
                print(f"in-family {f} n={n} seed={seed} {time.time()-t0:.0f}s", flush=True)
            # LODO
            for f in FAMILIES:
                te = np.where(dd["family"].to_numpy() == f)[0]
                tr = np.where(dd["family"].to_numpy() != f)[0]
                if len(set(y_all[te])) < 2:
                    continue
                Atr, Ate = features(E[tr], E[te], n)
                r, p = score_all(Atr, y_all[tr], Ate, y_all[te], seed)
                for k, v in r.items():
                    rows.append(dict(setting="lodo", family=f, n_qubits=n, seed=seed, arm=k, auc=float(v)))
                print(f"LODO {f} n={n} seed={seed} {p} {time.time()-t0:.0f}s", flush=True)
    df = pd.DataFrame(rows)
    df.to_csv(out / "results.csv", index=False)
    summ = df.groupby(["setting", "n_qubits", "arm"])["auc"].agg(["mean", "std", "count"]).round(4).reset_index()
    summ.to_csv(out / "summary.csv", index=False)
    json.dump({"seconds": round(time.time() - t0), "n_rows_total": int(len(d)), "families": FAMILIES, "cap_per_family": CAP,
               "seeds": SEEDS, "n_qubits": N_QUBITS, "bandwidths": BANDWIDTHS, "Cs": CS}, open(out / "meta.json", "w"), indent=1)
    print(summ.to_string())


if __name__ == "__main__":
    main(*sys.argv[1:4])
