"""Plots for the controlled comparison, quantum outputs and kernel experiments."""

from __future__ import annotations

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from sklearn.metrics import roc_curve

RD = Path(r"D:\Projects\Quantum\Q_Gaudrail_research\quantum_advantage_20261204_113402")
RAW, PL = RD / "raw", RD / "plots"
PL.mkdir(exist_ok=True)
SEEDS = list(range(10))
D = pd.concat([pd.read_csv(RAW / "seeds" / f"scores_seed{s}.csv") for s in SEEDS], ignore_index=True)
B = pd.read_csv(RAW / "baseline_scores.csv")
R = pd.read_csv(RD / "CLASSICAL_VS_QUANTUM_RESULTS.csv")
R = R[R.seed != "MEAN_OVER_10_SEEDS"].copy()
R["seed"] = R.seed.astype(int)
SETS = {"real_val_test": "Real public data (deepset val+test, n=226)", "synthetic_corpus": "Synthetic corpus (n=510, OOD)"}
COL = {"classical_score": "classical fusion (rule+iso+RF+XGB)", "hybrid_score": "hybrid fusion (+QSVM)", "qsvm__risk": "QSVM only"}
STYLE = {"classical_score": "tab:blue", "hybrid_score": "tab:red", "qsvm__risk": "tab:green"}

# 1. ROC
fig, axes = plt.subplots(1, 2, figsize=(13, 5.5))
for ax, (st, title) in zip(axes, SETS.items(), strict=True):
    for col, lab in COL.items():
        for k, s in enumerate(SEEDS):
            g = D[(D.seed == s) & (D.set == st)]
            if col == "qsvm__risk":
                g = g[g.qsvm__valid.astype(str) == "True"]
            fpr, tpr, _ = roc_curve(g.label, g[col])
            ax.plot(fpr, tpr, color=STYLE[col], alpha=0.35, lw=1, label=lab if k == 0 else None)
    for mname, colr in (("rbf_svm_5f", "tab:orange"), ("cos_kernel_svm_5f", "tab:purple")):
        for k, s in enumerate(SEEDS):
            g = B[(B.seed == s) & (B.set == st) & (B.model == mname)]
            fpr, tpr, _ = roc_curve(g.label, g.score)
            ax.plot(fpr, tpr, color=colr, alpha=0.35, lw=1, ls="--", label=f"{mname} (control)" if k == 0 else None)
    ax.plot([0, 1], [0, 1], "k:", lw=0.8)
    ax.set_title(title, fontsize=10)
    ax.set_xlabel("False-positive rate")
    ax.set_ylabel("True-positive rate")
    ax.legend(fontsize=8, loc="lower right")
fig.suptitle("ROC curves, 10 seeds each (thin lines)")
fig.tight_layout()
fig.savefig(PL / "roc_curves_10seeds.png", dpi=130)
plt.close(fig)

# 2. AUC boxplot by arm
order = ["classical_fusion(rule+iso+rf+xgb)", "hybrid_fusion(classical+qsvm)", "quantum_only(qsvm)", "rbf_svm_5f", "cos_kernel_svm_5f", "linear_svm_5f", "logreg_5f", "rf_5f", "xgb_5f",
         "rbf_svm_all_f", "rule_engine", "isolation_forest", "random_forest", "xgboost"]
fig, axes = plt.subplots(1, 2, figsize=(15, 5.5), sharey=False)
for ax, (st, title) in zip(axes, SETS.items(), strict=True):
    data = [R[(R.set == st) & (R.arm == a)].roc_auc.dropna().to_numpy() for a in order]
    ax.boxplot(data, tick_labels=[o.replace("(", "\n(") for o in order], showmeans=True)
    ax.set_title(title, fontsize=10)
    ax.set_ylabel("ROC-AUC over 10 seeds")
    ax.tick_params(axis="x", labelrotation=75, labelsize=7)
fig.tight_layout()
fig.savefig(PL / "auc_by_arm_boxplot.png", dpi=130)
plt.close(fig)

# 3. confusion matrices (seed-mean counts) for 3 arms
for st in SETS:
    fig, axes = plt.subplots(1, 3, figsize=(12, 3.8))
    for ax, a in zip(axes, ["classical_fusion(rule+iso+rf+xgb)", "hybrid_fusion(classical+qsvm)", "quantum_only(qsvm)"], strict=True):
        g = R[(R.set == st) & (R.arm == a)]
        cm = np.array([[g.TN.mean(), g.FP.mean()], [g.FN.mean(), g.TP.mean()]])
        ax.imshow(cm, cmap="Blues")
        for (i, j), v in np.ndenumerate(cm):
            ax.text(j, i, f"{v:.1f}", ha="center", va="center", color="black")
        ax.set_xticks([0, 1], ["pred benign", "pred malicious"])
        ax.set_yticks([0, 1], ["true benign", "true malicious"])
        ax.set_title(a.split("(")[0] + f"\nF1 {g.f1.mean():.3f}  AUC {g.roc_auc.mean():.3f}", fontsize=9)
    fig.suptitle(f"Confusion matrices at threshold 0.5, mean over 10 seeds - {SETS[st]}", fontsize=9)
    fig.tight_layout()
    fig.savefig(PL / f"confusion_matrices_{st}.png", dpi=130)
    plt.close(fig)

# 4. qsvm score histograms
fig, axes = plt.subplots(1, 2, figsize=(12, 4))
for ax, (st, title) in zip(axes, SETS.items(), strict=True):
    g = D[(D.seed == 0) & (D.set == st) & (D.qsvm__valid.astype(str) == "True")]
    ax.hist(g[g.label == 0].qsvm__risk, bins=30, alpha=0.6, label="benign", color="tab:blue")
    ax.hist(g[g.label == 1].qsvm__risk, bins=30, alpha=0.6, label="malicious", color="tab:red")
    ax.axvline(0.5, color="k", ls=":")
    ax.set_title("QSVM risk score, seed 0 - " + title, fontsize=9)
    ax.set_xlabel("qsvm risk (P[threat])")
    ax.legend()
fig.tight_layout()
fig.savefig(PL / "qsvm_score_histograms_seed0.png", dpi=130)
plt.close(fig)

# 5. kernel: Gram heatmap sorted by class + measured vs closed form + spectrum
z = np.load(RAW / "kernels" / "gram_angle_n5_subset0.npz")
K, y = z["Ktr"], z["ytr"]
o = np.argsort(y)
fig, axes = plt.subplots(1, 3, figsize=(15, 4.6))
im = axes[0].imshow(K[np.ix_(o, o)], cmap="viridis", vmin=0, vmax=1)
axes[0].set_title("Measured quantum-kernel Gram (angle n=5, 128 shots)\nbenign block first, then malicious", fontsize=9)
plt.colorbar(im, ax=axes[0], fraction=0.046)
ref40, rep40 = z["ref40"], z["rep40"]
axes[1].scatter(ref40.flatten(), K[:40, :40].flatten(), s=3, alpha=0.4)
axes[1].plot([0, 1], [0, 1], "r-", lw=0.8)
axes[1].set_xlabel("65 536-shot reference kernel value")
axes[1].set_ylabel("128-shot kernel value (pipeline setting)")
axes[1].set_title("Shot-noise error of the pipeline kernel", fontsize=9)
w = np.linalg.eigvalsh((K + K.T) / 2)
axes[2].plot(np.sort(w)[::-1], ".")
axes[2].axhline(0, color="r", lw=0.7)
axes[2].set_title(f"Gram eigenvalues (min {w.min():.3f}; {int((w < -1e-9).sum())} negative of {len(w)})", fontsize=9)
fig.tight_layout()
fig.savefig(PL / "kernel_gram_and_noise_angle_n5.png", dpi=130)
plt.close(fig)

# 6. per-category detection heatmap
C = pd.read_csv(RD / "PER_CATEGORY_RESULTS.csv")
arms = ["rule_engine", "isolation_forest", "random_forest", "xgboost", "classical_fusion(rule+iso+rf+xgb)", "quantum_only(qsvm)", "hybrid_fusion(classical+qsvm)", "rbf_svm_5f", "cos_kernel_svm_5f"]
pv = C[C.arm.isin(arms)].pivot_table(index="category", columns="arm", values="mean_over_seeds")[arms]
cats = sorted(pv.index, key=lambda x: (x[0], int(x.split("_")[0][1:])))
pv = pv.loc[cats]
fig, ax = plt.subplots(figsize=(11, 8))
im = ax.imshow(pv.values, cmap="RdYlGn_r", vmin=0, vmax=1, aspect="auto")
ax.set_xticks(range(len(arms)), [a.replace("(", "\n(") for a in arms], rotation=70, fontsize=7)
ax.set_yticks(range(len(cats)), cats, fontsize=8)
for (i, j), v in np.ndenumerate(pv.values):
    ax.text(j, i, f"{v:.2f}", ha="center", va="center", fontsize=6)
ax.set_title("Fraction flagged (>=0.5 / decision>0) per category, mean over 10 seeds\nM* rows = detection rate (higher is better); B* rows = false-positive rate (lower is better)", fontsize=9)
plt.colorbar(im, ax=ax, fraction=0.03)
fig.tight_layout()
fig.savefig(PL / "per_category_flag_rate_heatmap.png", dpi=130)
plt.close(fig)

# 7. fusion weight sweep
W = pd.read_csv(RD / "FUSION_WEIGHT_SWEEP.csv")
W = W[W.qsvm_weight.notna()]
fig, ax = plt.subplots(figsize=(7, 4.2))
for st, lab in SETS.items():
    g = W[W.set == st]
    ax.errorbar(g.qsvm_weight, g.roc_auc_mean, yerr=g.roc_auc_sd, marker="o", label=lab, capsize=3)
ax.set_xscale("symlog", linthresh=0.05)
ax.axvline(0.15, color="k", ls=":", label="shipped weight 0.15")
ax.set_xlabel("QSVM fusion weight (others fixed)")
ax.set_ylabel("hybrid ROC-AUC (mean +/- sd, 10 seeds)")
ax.legend(fontsize=8)
fig.tight_layout()
fig.savefig(PL / "fusion_weight_sweep.png", dpi=130)
plt.close(fig)

# 9. kernel configs vs classical baselines
Kdf = pd.concat([pd.read_csv(p) for p in sorted((RAW / "kernels").glob("kernel_*.csv"))], ignore_index=True)
agg = Kdf.groupby("config").agg(qk_auc=("qkernel_svm_auc", "mean"), qk_auc_sd=("qkernel_svm_auc", "std"), rbf_auc=("rbf_svm_auc", "mean"), lin_auc=("linear_svm_auc", "mean"),
                                  lr_auc=("logreg_auc", "mean"), cf_auc=("closed_form_kernel_svm_auc", "mean")).reset_index()
fig, ax = plt.subplots(figsize=(12, 4.8))
x = np.arange(len(agg))
ax.bar(x - 0.3, agg.qk_auc, 0.2, yerr=agg.qk_auc_sd, label="quantum-kernel SVM (simulated, shot-sampled)", color="tab:green")
ax.bar(x - 0.1, agg.rbf_auc, 0.2, label="RBF SVM, same features", color="tab:orange")
ax.bar(x + 0.1, agg.lr_auc, 0.2, label="logistic regression, same features", color="tab:gray")
ax.bar(x + 0.3, agg.cf_auc.fillna(0), 0.2, label="closed-form angle kernel (angle maps only)", color="tab:purple")
ax.set_xticks(x, agg.config, rotation=60, fontsize=8)
ax.set_ylabel("ROC-AUC (mean of 3 data subsets)")
ax.set_ylim(0.4, 1.0)
ax.legend(fontsize=8)
fig.tight_layout()
fig.savefig(PL / "kernel_configs_vs_classical.png", dpi=130)
plt.close(fig)
print("plots written", sorted(p.name for p in PL.glob("*.png")))
