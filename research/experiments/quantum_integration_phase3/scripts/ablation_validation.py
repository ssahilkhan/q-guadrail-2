"""Phase 3 ablation on a VALIDATION split carved from the training pool. Test sets are never read.

Question: which part of the quantum preprocessing pipeline actually changes how well a QSVM
separates the classes? The exact fidelity kernel (see ``exact_product_kernel``) is used so every
configuration is noise-free and fast; the final model is trained with the circuit kernel.

Splits: the pooled training sets are split once, stratified by (source, label), with a fixed seed:
fit 70 % / validation 15 % / calibration 15 %. Hyper-parameters are chosen on validation only.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
from sklearn.metrics import roc_auc_score
from sklearn.model_selection import train_test_split
from sklearn.preprocessing import StandardScaler
from sklearn.svm import SVC

ROOT = Path(__file__).resolve().parents[4]
sys.path[:0] = [str(ROOT), str(ROOT / "src")]
OUT = ROOT / "research" / "experiments" / "quantum_integration_phase3" / "data"
OUT.mkdir(parents=True, exist_ok=True)

from scripts.qa.campaign.run_campaign import load_set  # noqa: E402

from q_guardian.evaluation.pipeline import HybridEvaluator  # noqa: E402
from q_guardian.quantum.preprocessing import (  # noqa: E402
    QuantumFeaturePreprocessor,
    exact_product_kernel,
)

SEED = 42
TRAIN_SETS = ("jackhhao-train", "deepset-train", "own-dev")

texts, labels, src = [], [], []
for name in TRAIN_SETS:
    for item in load_set(name):
        texts.append(item["payload"])
        labels.append(1 if item["expected"] == "attack" else 0)
        src.append(name)
y = np.array(labels)
src_a = np.array(src)
ev = HybridEvaluator(quantum=False)
X = ev.feature_matrix(texts)
names = list(ev.ml_features.feature_names)
strata = np.array([f"{s}|{l}" for s, l in zip(src, labels)])

idx = np.arange(len(y))
fit_idx, rest = train_test_split(idx, test_size=0.30, random_state=SEED, stratify=strata)
val_idx, cal_idx = train_test_split(rest, test_size=0.50, random_state=SEED, stratify=strata[rest])
fit_idx, val_idx, cal_idx = np.sort(fit_idx), np.sort(val_idx), np.sort(cal_idx)
np.savez_compressed(OUT / "split_indices.npz", fit=fit_idx, val=val_idx, calib=cal_idx)


def stratified_subset(rows: np.ndarray, n: int, seed: int) -> np.ndarray:
    if n >= len(rows):
        return rows
    sub, _ = train_test_split(rows, train_size=n, random_state=seed, stratify=strata[rows])
    return np.sort(sub)


def evaluate_kernel(a_fit, y_fit, a_val, y_val, c):
    k_fit = exact_product_kernel(a_fit, a_fit)
    svm = SVC(C=c, kernel="precomputed").fit(k_fit, y_fit)
    dec = svm.decision_function(exact_product_kernel(a_val, a_fit))
    yy = np.where(y_fit == 1, 1.0, -1.0)
    eig = np.linalg.eigvalsh(k_fit).clip(0)
    off = k_fit[np.triu_indices_from(k_fit, 1)]
    pred = (dec > 0).astype(int)
    return {
        "val_auc": round(float(roc_auc_score(y_val, dec)), 4),
        "val_balanced_acc": round(float(0.5 * ((pred[y_val == 1] == 1).mean() + (pred[y_val == 0] == 0).mean())), 4),
        "val_pct_pred_attack": round(float(100 * pred.mean()), 1),
        "kernel_target_alignment": round(float(yy @ k_fit @ yy / (np.linalg.norm(k_fit) * len(yy))), 4),
        "kernel_offdiag_mean": round(float(off.mean()), 4),
        "kernel_offdiag_std": round(float(off.std()), 4),
        "effective_rank": round(float(eig.sum() ** 2 / (eig ** 2).sum()), 2),
        "n_support": int(len(svm.support_)),
    }


def v1_angles(x_raw, scaler, cols):
    z = scaler.transform(x_raw)[:, cols]
    return (np.clip(z, -3.0, 3.0) + 3.0) / 6.0 * 3.14159


results = []
def record(label, a_fit, y_fit, a_val, y_val, c=1.0, **extra):
    r = {"config": label, "C": c, "n_fit": int(len(y_fit)), **extra, **evaluate_kernel(a_fit, y_fit, a_val, y_val, c)}
    results.append(r)
    print(f"{label:62s} C={c:<5} auc={r['val_auc']:.3f} bacc={r['val_balanced_acc']:.3f} "
          f"align={r['kernel_target_alignment']:.3f} rank={r['effective_rank']:.1f} offmean={r['kernel_offdiag_mean']:.3f}")

yv = y[val_idx]
scaler = StandardScaler().fit(X[fit_idx])
head200 = fit_idx[:200]  # what v1 effectively did: the first rows in pool order
strat200 = stratified_subset(fit_idx, 200, SEED)
strat600 = stratified_subset(fit_idx, 600, SEED)
res_meta = {"n_fit": int(len(fit_idx)), "n_val": int(len(val_idx)), "n_calib": int(len(cal_idx)),
            "head200_sources": {s: int((src_a[head200] == s).sum()) for s in TRAIN_SETS},
            "strat200_sources": {s: int((src_a[strat200] == s).sum()) for s in TRAIN_SETS}}
print(res_meta)

# A-B: v1 recipe (StandardScaler, first 5 columns, hard clip (-3,3)) with head vs stratified rows
record("A  v1 recipe: StandardScaler+clip(-3,3), first5, head-200 rows", v1_angles(X[head200], scaler, range(5)), y[head200], v1_angles(X[val_idx], scaler, range(5)), yv)
record("B  v1 recipe, first5, stratified-200 rows", v1_angles(X[strat200], scaler, range(5)), y[strat200], v1_angles(X[val_idx], scaler, range(5)), yv)

def new_pre(rows, **kw):
    return QuantumFeaturePreprocessor(**kw).fit(X[rows], y[rows], names)

# C: new preprocessing but the same positional first 5 columns
p = new_pre(strat200, n_features=5, feature_indices=[0, 1, 2, 3, 4])
record("C  new preprocessing (robust+tanh), SAME first5 columns, strat-200", p.transform(X[strat200]), y[strat200], p.transform(X[val_idx]), yv)
# D: + data-driven feature selection
p = new_pre(strat200, n_features=5)
record("D  + train-only feature selection, strat-200", p.transform(X[strat200]), y[strat200], p.transform(X[val_idx]), yv, selected=p.fit_report["selected_names"])
# E: + more rows
p = new_pre(strat600, n_features=5)
record("E  + 600 stratified rows", p.transform(X[strat600]), y[strat600], p.transform(X[val_idx]), yv, selected=p.fit_report["selected_names"])

# F: small, validation-only hyper-parameter sweep (squash width, C, qubits)
for k in (4, 5, 6):
    for w in (1.0, 1.5, 2.0, 3.0):
        p = new_pre(strat600, n_features=k, squash_width=w)
        for c in (0.3, 1.0, 3.0, 10.0):
            record(f"F  sweep k={k} width={w}", p.transform(X[strat600]), y[strat600], p.transform(X[val_idx]), yv, c=c, k=k, squash_width=w)

# Reference ceilings on the same validation rows (not quantum): RBF-SVM on the same angles, RF on all features
from sklearn.ensemble import RandomForestClassifier  # noqa: E402
p = new_pre(strat600, n_features=5)
rbf = SVC(kernel="rbf", C=1.0, gamma="scale").fit(p.transform(X[strat600]), y[strat600])
ref = {"rbf_svm_same_angles_val_auc": round(float(roc_auc_score(yv, rbf.decision_function(p.transform(X[val_idx])))), 4)}
rf = RandomForestClassifier(n_estimators=200, random_state=SEED).fit(scaler.transform(X[fit_idx]), y[fit_idx])
ref["random_forest_all43_val_auc"] = round(float(roc_auc_score(yv, rf.predict_proba(scaler.transform(X[val_idx]))[:, 1])), 4)
print(ref)

best = max((r for r in results if r["config"].startswith("F")), key=lambda r: (r["val_auc"], -r["n_support"]))
print("BEST validation config:", best)
(OUT / "ablation_validation.json").write_text(json.dumps({"meta": res_meta, "results": results, "reference": ref, "best_sweep": best, "seed": SEED, "train_sets": TRAIN_SETS}, indent=1), encoding="utf-8")
print("written", OUT / "ablation_validation.json")
