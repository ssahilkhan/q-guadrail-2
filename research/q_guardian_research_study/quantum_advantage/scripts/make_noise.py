"""Aggregate the noisy-kernel runs (raw/noise/noise_*.csv) into NOISE_ROBUSTNESS.csv and a plot."""

from __future__ import annotations

import glob
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd

RD = Path(r"D:\Projects\Quantum\Q_Gaudrail_research\quantum_advantage_20261204_113402")
D = pd.concat([pd.read_csv(p) for p in sorted(glob.glob(str(RD / "raw" / "noise" / "noise_*.csv")))], ignore_index=True)
agg = D.groupby(["noise_model", "prob"]).agg(
    n_subsets=("subset_seed", "count"),
    time_per_kernel_eval_ms=("time_per_eval_ms", "mean"),
    gram_diag_mean=("gram_diag_mean", "mean"),
    gram_offdiag_mean=("gram_offdiag_mean", "mean"),
    closed_form_offdiag_mean=("closed_form_offdiag_mean", "mean"),
    bias_vs_closed_form=("bias_vs_closed_form", "mean"),
    rms_vs_closed_form=("rms_vs_closed_form", "mean"),
    frac_negative_eigenvalues=("gram_frac_negative_eig", "mean"),
    kernel_target_alignment=("kernel_target_alignment", "mean"),
    svm_auc_noisy_mean=("qkernel_svm_auc_noisy", "mean"),
    svm_auc_noisy_sd=("qkernel_svm_auc_noisy", "std"),
    svm_auc_closed_form_same_subsets=("qkernel_svm_auc_noiseless_closed_form", "mean"),
    same_pair_repeat_mean_abs_diff=("repeat_same_pair_mean_abs_diff", "mean"),
    swapped_argument_mean_abs_diff=("swap_order_mean_abs_diff", "mean"),
).reset_index()
agg["auc_drop_vs_noiseless_closed_form"] = agg.svm_auc_closed_form_same_subsets - agg.svm_auc_noisy_mean
agg.round(4).to_csv(RD / "NOISE_ROBUSTNESS.csv", index=False)
D.round(5).to_csv(RD / "raw" / "noise_per_subset.csv", index=False)

fig, axes = plt.subplots(1, 2, figsize=(12, 4.4))
lab = [f"{m}\n{p:g}" for m, p in zip(agg.noise_model, agg.prob, strict=True)]
axes[0].bar(range(len(agg)), agg.svm_auc_noisy_mean, yerr=agg.svm_auc_noisy_sd, color="tab:green", capsize=3, label="noisy quantum kernel SVM")
axes[0].plot(range(len(agg)), agg.svm_auc_closed_form_same_subsets, "k_", ms=26, mew=2, label="closed-form kernel (classical, noiseless)")
axes[0].axhline(0.5, color="r", ls=":", lw=0.8)
axes[0].set_ylim(0.4, 0.95)
axes[0].set_xticks(range(len(agg)), lab, fontsize=7)
axes[0].set_ylabel("ROC-AUC (mean +/- sd, 3 subsets)")
axes[0].set_title("Effect of simulated hardware noise on the kernel SVM", fontsize=9)
axes[0].legend(fontsize=7)
axes[1].bar(range(len(agg)), agg.rms_vs_closed_form, color="tab:orange")
axes[1].set_xticks(range(len(agg)), lab, fontsize=7)
axes[1].set_ylabel("RMS error vs closed-form kernel")
axes[1].set_title("Kernel error (shot noise + simulated hardware noise)", fontsize=9)
fig.tight_layout()
fig.savefig(RD / "plots" / "noise_robustness.png", dpi=130)
print(agg.round(4).to_string(index=False))
