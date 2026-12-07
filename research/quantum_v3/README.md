# Quantum v3 study — can a better-engineered quantum kernel do better?

**Short answer:** the quantum model's *absolute* performance improves a lot when it is given better input. It then **matches** classical models when the test data looks like the training data, and is **slightly worse** on data from a new source. **No quantum advantage.** Simulator only; no hardware was used.

## What was changed (versus the shipped QSVM)
| | Shipped QSVM | v3 study |
|---|---|---|
| Input | 5 hand-made text statistics | 384-d MiniLM sentence embedding, reduced by PCA to 5 or 8 numbers (PCA fitted on training rows only) |
| Kernel width | fixed | tuned by inner 3-fold cross-validation (4 widths x 3 C values) |
| Extra | none | ZZ (entangling) feature map tried; a hybrid score (quantum + logistic regression, rank-averaged) |
| Quantum and classical inputs | different | **identical** features for every arm |

Data: `benchmark_v1` (deduplicated, 5 families: deepset, jackhhao, spml, jbb, trustair), max 600 rows per family. Quantum kernels are exact statevector fidelities (the same code validated against PennyLane in the research workspace). Two seeds. Metric: ROC-AUC.

Run it: `python qv3_experiment.py <benchmark_v1.parquet> <embeddings_minilm_l6_v2.npz> results` (about 4 minutes). Raw output: `results/results.csv`, `summary.csv`, `paired_differences.csv`, `meta.json`.

## Results (mean AUC over 5 families x 2 seeds = 10 pairs)

**Same-source test (in-family, 5-fold)**

| Qubits | Quantum angle (tuned) | RBF-SVM | Logistic regression | Quantum ZZ (entangling) |
|---|---|---|---|---|
| 5 | 0.856 | 0.848 | 0.851 | 0.835 |
| 8 | 0.861 | 0.854 | 0.858 | 0.821 |

Quantum minus RBF-SVM: +0.008 (95% bootstrap CI -0.001 to +0.019), +0.007 at 8 qubits (CI -0.001 to +0.022). Both intervals include zero. Versus logistic regression: +0.005 (CI +0.000 to +0.011), +0.004 (CI +0.001 to +0.006). That is tiny, and the five families moved together, so it should not be read as a win. The hybrid is +0.003 over the best classical pair (CI includes zero).

**New-source test (leave-one-family-out)**

| Qubits | Quantum angle (tuned) | RBF-SVM | Logistic regression | Hybrid | Classical pair |
|---|---|---|---|---|---|
| 5 | 0.763 | 0.790 | 0.782 | 0.784 | 0.791 |
| 8 | 0.756 | 0.779 | 0.773 | 0.780 | 0.785 |

Quantum minus RBF-SVM: -0.027 (CI -0.049 to -0.007) and -0.023 (CI -0.050 to -0.003). Quantum is worse here. Tuning the kernel on the training sources also made quantum **worse** on a new source (-0.020 vs the untuned kernel).

## What this means
- **Improved:** the quantum component now scores about 0.86 AUC same-source (the shipped 5-feature QSVM scored about 0.73 on its own, smaller, different test set, so that comparison is indicative only). The gain comes from the better features, and classical models gain the same amount.
- **Not improved:** no quantum advantage. In-family it is a tie. Under shift it loses by about 0.02 to 0.03 AUC. The entangling ZZ map is the worst arm.
- **Honest limits:** simulator only; two seeds; at most 600 rows per family; JBB is near chance for every model; confidence intervals are over family x seed pairs, so they reflect split variance, not sampling variance of the benchmark. This is exploratory, not pre-registered.
- Using these embeddings in the live scan would need a sentence-embedding model at inference time, which the shipped package does not bundle. So this study is **not** wired into the product.

Companion evidence: the pre-registered E7 study in the paper reaches the same conclusion on the same data.
