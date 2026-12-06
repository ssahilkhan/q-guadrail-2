# E7 pre-registration — quantum-kernel vs classical-kernel comparison

Written 2026-12-05, **before any E7 model was fit**. Simulation only (exact statevector, optionally shot-noise); no quantum hardware. A null result is an acceptable and expected outcome [Bowles2024, Kakavand2026].

**Question (RQ4).** On identical reduced features, does a quantum-kernel SVM achieve higher ROC-AUC than tuned classical models for prompt-family classification?  **H0:** no difference.

**Data.** `benchmark_v1`, five families with both classes (deepset, jackhhao, spml, jbb, trustair), natural data only. Sentence embeddings: all-MiniLM-L6-v2 (384-d, max 256 word-pieces, longer prompts truncated; L2-normalised). Per family, a seeded class-balanced subsample of at most 400 rows per class.

**Features (identical for every model in a cell).** PCA to n ∈ {3, 5, 8} components fit on the training portion only; each component standardised on training data; quantum feature = γ·z with bandwidth γ a tuned hyperparameter.

**Settings.** (a) Within-family nested CV: outer 5-fold stratified, inner 3-fold stratified for model selection, 20 seeds. (b) Leave-one-family-out: train on the other four families (≤200 rows per class each), inner selection by leave-one-training-family-out, 10 seeds.

**Models.** Classical: logistic regression (C), linear SVM (C), RBF-SVM (γ, C), polynomial-SVM (degree 2/3, C), random forest (depth), MLP (L2 α). Quantum kernels (noiseless fidelity kernel |⟨ψ(x)|ψ(x′)⟩|², exact statevector): RY angle encoding (product state), IQP/ZZ feature map [Havlíček2019] with 1 and 2 repetitions (linear entanglement), and a projected kernel on the ZZ-2 state [Huang2021]. Quantum SVMs use γ ∈ {0.25, 0.5, 1, 2}, C ∈ {0.1, 1, 10, 100}; the projected kernel adds a bandwidth grid of 3 values. Classical RBF-SVM gets a grid of equal size (5 γ × 4 C).

**Primary comparison.** Best quantum model vs best classical model, each chosen by inner-CV AUC within its group, on the outer test fold; paired by (family, n, seed, fold); statistic = mean AUC difference (quantum − classical) with a bootstrap 95% CI and Wilcoxon signed-rank over seed-level means. **Matched secondary comparison:** each quantum kernel vs the RBF-SVM on the same features.

**Decision rule.** "Quantum advantage on this task" is claimed only if, for a family, the 95% CI of the primary paired difference lies entirely above 0 **and** the geometric-difference diagnostic indicates the quantum kernel is not classically reproducible by the RBF kernel on those features. Otherwise the report states "no evidence of advantage". Secondary comparisons use Holm correction; no post-hoc configuration is added.

**Diagnostics (first outer fold of each cell).** Off-diagonal kernel mean/variance (concentration [Thanasilp2022]); kernel-target alignment; geometric difference between the RBF Gram and each quantum Gram; wall time and peak memory of kernel construction. **Shot noise (separate small study, 5 seeds):** 128 / 1024 shots with spectrum clipping of the training Gram.

**Validation of the simulator.** The numpy statevector kernels are checked against PennyLane circuits (same gates) on random inputs before use; a failed check blocks the run.

**Out of scope / limitations declared in advance.** Truncated embeddings; ≤8 qubits; simulation (noiseless statevector) says nothing about hardware; PCA discards information for all models equally; a different feature map or encoding might behave differently.
