from pathlib import Path
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np, pandas as pd
RD = Path(r"D:\Projects\Quantum\Q_Gaudrail_research\quantum_advantage_20261204_113402")
R = pd.read_csv(RD / "ADVERSARIAL_ROBUSTNESS.csv")
arms = ["classical_fusion", "hybrid_fusion", "quantum_only(qsvm)"]
fig, axes = plt.subplots(1, 2, figsize=(15, 5))
for ax, grp, title in zip(axes, ["malicious_detection_rate", "benign_false_positive_rate"], ["Malicious variants flagged (higher = better)", "Benign controls flagged (lower = better)"], strict=True):
    g = R[R.label_group == grp]
    trs = list(dict.fromkeys(g["transform"]))
    x = np.arange(len(trs))
    for k, a in enumerate(arms):
        v = g[g.arm == a].set_index("transform").loc[trs]
        ax.bar(x + (k - 1) * 0.27, v.flag_rate_mean_over_5_models, 0.27, yerr=v.flag_rate_sd, label=a, capsize=2)
    ax.set_xticks(x, [t.replace("_", "\n", 1) for t in trs], rotation=60, fontsize=7)
    ax.set_title(title, fontsize=10); ax.set_ylim(0, 1.05); ax.legend(fontsize=8)
fig.suptitle("Adversarial variants, mean over 5 fitted models (bars: sd)  -  NOTE: T4/T6/T7 also flag most BENIGN controls: length drives the score")
fig.tight_layout(); fig.savefig(RD / "plots" / "adversarial_robustness.png", dpi=130)
print("ok")
