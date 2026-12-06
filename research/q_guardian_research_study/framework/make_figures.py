"""Paper figures from tracked analysis outputs only (no new computation of results). Palette: validated categorical slots blue/orange/aqua (dataviz skill, light mode);
contrast vs white is < 3:1 for orange/aqua, so every series is also direct-labelled and uses a distinct marker. Outputs research/figures/*.png|pdf."""
import glob, sys
from pathlib import Path
import numpy as np, pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

ROOT = Path(__file__).resolve().parents[1]; OUT = ROOT / "research" / "figures"; OUT.mkdir(exist_ok=True)
BLUE, ORANGE, AQUA, INK, MUTE, GRID = "#257de0", "#f47230", "#00b894", "#191919", "#666666", "#e6e6e6"
FAM = ["deepset", "jackhhao", "spml", "jbb", "trustair"]; LAB = {"deepset": "deepset", "jackhhao": "jackhhao", "spml": "SPML", "jbb": "JBB", "trustair": "TrustAIRLab"}
plt.rcParams.update({"font.size": 9, "axes.edgecolor": MUTE, "axes.labelcolor": INK, "xtick.color": INK, "ytick.color": INK, "axes.spines.top": False, "axes.spines.right": False, "font.family": "DejaVu Sans"})
A = Path(sorted(glob.glob(str(ROOT / "runs" / "*E3E6_analysis")))[-1]); R = pd.read_csv(A / "results_long.csv")
P = pd.read_csv(sorted(glob.glob(str(ROOT / "runs" / "*E5_paired_layer_contrasts" / "paired_contrasts.csv")))[-1])


def auc(scheme, fam, subset, v): return float(R[(R.scheme == scheme) & (R.fam == fam) & (R.subset == subset) & (R.variant == v) & (R.op == "auc")].roc_auc.iloc[0])


def save(fig, name):
    fig.savefig(OUT / f"{name}.png", dpi=200, bbox_inches="tight"); fig.savefig(OUT / f"{name}.pdf", bbox_inches="tight"); plt.close(fig)


# ---- Fig 1: in-family vs LODO AUC (hybrid) with length-only LODO reference, natural vs length-matched
fig, axs = plt.subplots(1, 2, figsize=(7.2, 3.1), sharey=True)
for ax, subset, title in zip(axs, ("natural", "length_matched"), ("Natural data", "Length-matched data")):
    y = np.arange(len(FAM))[::-1]
    for yi, f in zip(y, FAM):
        a, b, c = auc("infam", f, subset, "hybrid"), auc("lodo", f, subset, "hybrid"), auc("lodo", f, subset, "len_lr")
        ax.plot([b, a], [yi, yi], color=GRID, lw=3, zorder=1, solid_capstyle="round")
        ax.scatter(a, yi, s=34, color=BLUE, marker="o", zorder=3); ax.scatter(b, yi, s=34, color=ORANGE, marker="s", zorder=3); ax.scatter(c, yi, s=34, color=MUTE, marker="^", zorder=3)
    ax.axvline(0.5, color=MUTE, lw=0.8, ls=":"); ax.set_yticks(y); ax.set_yticklabels([LAB[f] + (" (n=114)" if (f == "spml" and subset == "length_matched") else "") for f in FAM]); ax.set_title(title, loc="left", fontsize=9.5, color=INK)
    ax.set_xlim(0.38, 1.03); ax.set_xlabel("ROC-AUC"); ax.xaxis.grid(True, color=GRID, lw=0.6); ax.set_axisbelow(True)
axs[0].scatter([], [], s=34, color=BLUE, marker="o", label="hybrid, in-family"); axs[0].scatter([], [], s=34, color=ORANGE, marker="s", label="hybrid, leave-one-family-out"); axs[0].scatter([], [], s=34, color=MUTE, marker="^", label="length-only LR, LODO")
fig.legend(loc="lower center", ncol=3, frameon=False, bbox_to_anchor=(0.5, -0.1), fontsize=8.5)
fig.suptitle("In-family AUC overstates cross-family detection; length alone beats the hybrid on natural data", x=0.01, ha="left", fontsize=10, color=INK)
fig.tight_layout(rect=(0, 0, 1, 0.93)); save(fig, "fig1_infamily_vs_lodo")

# ---- Fig 2: realized FPR for a 5% target (hybrid, LODO, natural vs length-matched)
fig, ax = plt.subplots(figsize=(5.4, 3.0)); x = np.arange(len(FAM)); w = 0.36
for k, (subset, col, lab) in enumerate((("natural", BLUE, "natural"), ("length_matched", ORANGE, "length-matched"))):
    v = [float(R[(R.scheme == "lodo") & (R.fam == f) & (R.subset == subset) & (R.variant == "hybrid") & (R.op == "fpr5")].fpr.iloc[0]) for f in FAM]
    bars = ax.bar(x + (k - 0.5) * w, v, w * 0.92, color=col, label=lab)
    for xi, vi in zip(x + (k - 0.5) * w, v): ax.text(xi, vi + 0.012, f"{vi:.2f}", ha="center", va="bottom", fontsize=7.5, color=INK)
ax.axhline(0.05, color=MUTE, lw=1, ls="--"); ax.text(2.5, 0.062, "target 5%", ha="center", fontsize=8, color=MUTE)
ax.set_xticks(x); ax.set_xticklabels([LAB[f] for f in FAM]); ax.set_ylabel("Realized FPR on held-out family"); ax.set_ylim(0, 0.9); ax.legend(frameon=False, fontsize=8.5, loc="upper left"); ax.yaxis.grid(True, color=GRID, lw=0.6); ax.set_axisbelow(True)
ax.set_title("Thresholds fixed on training families do not transfer (hybrid, LODO)", loc="left", fontsize=9.5, color=INK); fig.tight_layout(); save(fig, "fig2_realized_fpr")

# ---- Fig 3: layer attribution contrasts (paired AUC differences, LODO), natural and length-matched
fig, axs = plt.subplots(1, 2, figsize=(7.2, 3.2), sharey=True)
for ax, subset, title in zip(axs, ("natural", "length_matched"), ("Natural data", "Length-matched data")):
    for j, (b, col, mk, lab, off) in enumerate((("rules", BLUE, "o", "ML layer added to rules", 0.17), ("ml_only", ORANGE, "s", "rule layer added to ML", -0.17))):
        for i, f in enumerate(FAM):
            r = P[(P.scheme == "lodo") & (P.fam == f) & (P.subset == subset) & (P.a == "hybrid") & (P.b == b)].iloc[0]; yy = len(FAM) - 1 - i + off
            ax.plot([r.lo, r.hi], [yy, yy], color=col, lw=1.6); ax.scatter(r["diff"], yy, s=30, color=col, marker=mk, zorder=3, label=lab if i == 0 else None)
    ax.axvline(0, color=MUTE, lw=0.9); ax.set_yticks(range(len(FAM))); ax.set_yticklabels([LAB[f] for f in FAM][::-1]); ax.set_title(title, loc="left", fontsize=9.5, color=INK)
    ax.set_xlabel("Paired AUC difference (hybrid minus comparator)"); ax.xaxis.grid(True, color=GRID, lw=0.6); ax.set_axisbelow(True)
h, l = axs[0].get_legend_handles_labels(); fig.legend(h, l, loc="lower center", ncol=2, frameon=False, bbox_to_anchor=(0.5, -0.07), fontsize=8.5)
fig.suptitle("Layer contributions are family-dependent and often small (95% paired-bootstrap CI)", x=0.01, ha="left", fontsize=10, color=INK)
fig.tight_layout(rect=(0, 0, 1, 0.93)); save(fig, "fig3_layer_attribution")

# ---- Fig 4: E7 primary comparison (only if E7 analysis exists)
E = sorted(glob.glob(str(ROOT / "runs" / "*E7_analysis" / "*_primary.csv")))
if E:
    fig, axs = plt.subplots(1, len(E), figsize=(3.6 * len(E) + 0.8, 3.2), sharey=True, squeeze=False)
    for ax, f in zip(axs[0], sorted(E)):
        D = pd.read_csv(f); D = D[D.n_qubits.astype(str) == "all"]; scheme = Path(f).name.split("_")[0]
        for i, fam in enumerate(FAM):
            r = D[D.fam == fam]
            if r.empty: continue
            r = r.iloc[0]; yy = len(FAM) - 1 - i; ax.plot([r.lo, r.hi], [yy, yy], color=BLUE, lw=1.8); ax.scatter(r.mean_diff, yy, s=34, color=BLUE, zorder=3)
        ax.axvline(0, color=MUTE, lw=0.9); ax.set_yticks(range(len(FAM))); ax.set_yticklabels([LAB[f] for f in FAM][::-1]); ax.xaxis.grid(True, color=GRID, lw=0.6); ax.set_axisbelow(True)
        ax.set_title({"infam": "Within-family nested CV", "lodo": "Leave-one-family-out"}.get(scheme, scheme), loc="left", fontsize=9.5, color=INK); ax.set_xlabel("Best quantum − best classical, AUC")
    fig.suptitle("Quantum-kernel SVM vs tuned classical models on identical features (simulation; CI over seeds)", x=0.01, ha="left", fontsize=10, color=INK)
    fig.tight_layout(rect=(0, 0, 1, 0.93)); save(fig, "fig4_e7_primary")
print("figures:", sorted(p.name for p in OUT.glob("*.png")))
