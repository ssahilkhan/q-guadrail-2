# EXPERIMENTAL FINDINGS: is there measurable quantum advantage in Q-Guardian?

Baseline code: commit `2f5ae89` (read-only snapshot; the worktree HEAD is its child `e56cb6d`). Everything below was measured on a **classical numpy simulator**; no quantum hardware was involved or available. Numbers are means over 10 seeds unless stated; "CI" for paired differences is a prompt-level bootstrap interval, which I treat as the primary uncertainty measure because the 10 seeds share one evaluation set. File names refer to this directory.

## 0. Bottom line

| Question | Verdict |
|----------|---------|
| Predictive quantum advantage | **NOT DEMONSTRATED** (the evidence points the other way: QSVM <= matched classical models, hybrid = classical-only) |
| Computational quantum advantage | **NOT DEMONSTRATED** (QSVM is 23x slower per cold scan and 140x slower to train; the kernel has an exact closed form so no quantum resource is used) |
| Genuine quantum advantage | **NOT DEMONSTRATED** for this implementation (a classical closed-form control reproduces the kernel; hardware and richer maps were not tested, so the broader question is untested rather than refuted) |

What the data does show: the QSVM is a working but weak, noise-sensitive, length-driven component that contributes nothing measurable to the fused decision.

## 1. What actually ran (assignment section A)

* **Implementation map** of the quantum code path: `QUANTUM_IMPLEMENTATION_MAP.md` (14 questions plus a verification addendum, section 19).
* **Deployed scan path (live API, 510 prompts):** zero quantum circuits; providers rule-engine, isolation-forest, random-forest, xgboost. Mean scan 40 ms. The quantum component exists only in checkpoints trained with `quantum=True`, so I trained those myself (10 seeds).
* **Quantum path exercised:** 10 fitted `HybridEvaluator(quantum=True)` models; 7,360 QSVM outputs (10 seeds x 736 prompts), **all valid, all `backend=local`, `execution_kind=simulated`, `is_hardware=False`, no errors or timeouts.**
* **Not run / not possible:** real hardware (no path in the code), amplitude encoding (two documented failures, `raw/errors/`), more than 5 qubits of features or other backends inside the pipeline (hard-coded; changing would need source edits, which were forbidden).

## 2. Actual quantum behaviour (assignment B)

| Property | Measured value | Source |
|----------|----------------|--------|
| Circuit | SWAP-test fidelity kernel; 11 qubits (5 + 5 + ancilla), depth 13, 17 gates | `raw/seeds/log_seed0.json` |
| Shots | 128 per kernel entry; kernel values take 65 distinct levels (multiples of 1/64) | `raw/kernels/gram_angle_n5_subset0.npz` |
| Training kernel evaluations | 52,650 circuits (324 x 325 / 2) | `RESOURCE_ACCOUNTING.csv` |
| Support vectors | 220.5 on average (210-230) | same |
| Inputs | 5 standardized features: length, word_count, line_count, token_estimate, entropy | `QUANTUM_OUTPUT_ANALYSIS.csv` (`qsvm_input_features`) |
| Kernel structure | product-state (RY per feature, no entanglement); ideal kernel is `prod cos^2(delta_i/2)`, evaluated classically in closed form | `FEATURE_MAP_COMPARISON.csv` |
| Shot-noise error | RMS 0.046 vs a 65,536-shot reference at 128 shots; mean bias -0.017 (measured below reference because of clipping) | `raw/kernel_bias_vs_reference.csv` |
| PSD | Raw training Gram has 157-160 negative eigenvalues of 324 (min about -2.4 to -2.8, max 255-280); model floors them; inference uses unconditioned values | `log_seed*.json` |
| Determinism | Repeated scoring is bit-identical (per-call reseeding); K(i,j) = K(j,i) exactly | `raw/latency_serial_seed0.json` |
| Score separation (real data, seed 0-9) | Mean QSVM risk malicious 0.61-0.66 vs benign 0.24-0.38; Cohen's d 0.84-1.43; QSVM-only AUC 0.73-0.83 | `QUANTUM_OUTPUT_SUMMARY.csv` |
| Kernel class structure | Kernel-target alignment is tiny (0.036 for angle n=5) and the Gram is nearly constant (off-diagonal mean 0.77, mostly 0.6-1.0) with banding that follows feature magnitude and little visible class structure (`plots/kernel_gram_and_noise_angle_n5.png`) | `FEATURE_MAP_COMPARISON.csv` |

Interpretation: the QSVM is a smooth-bandwidth kernel machine on five length statistics. Because the circuit is a product state, it neither uses entanglement nor does anything a classical computer cannot compute exactly. Simulating 11 qubits per kernel entry is an expensive way of evaluating a cosine product.

## 3. Comparative performance (assignment C)

Same data, labels, preprocessing, splits and seeds for every arm. Classical-only, QSVM-only and hybrid come from **the same fitted components** in each seed. Real data = 226 public deepset prompts (101 malicious, 125 benign); synthetic corpus = 510 out-of-distribution prompts (330 malicious, 180 benign).

### 3.1 Real data (primary)

| Arm | ROC-AUC (mean, 95% CI over seeds) | Recall | FPR | F1 | TP / FP / FN / TN (mean) |
|-----|-----|-----|-----|-----|-----|
| Classical fusion (rule+IF+RF+XGB) | 0.907 (0.898-0.916) | 0.742 | 0.102 | 0.794 | 74.9 / 12.8 / 26.1 / 112.2 |
| **Hybrid fusion (+QSVM)** | **0.908 (0.900-0.916)** | 0.728 | 0.096 | 0.788 | 73.5 / 12.0 / 27.5 / 113.0 |
| **QSVM only** | 0.799 (0.776-0.823) | 0.654 | 0.195 | 0.691 | 66.1 / 24.4 / 34.9 / 100.6 |
| RBF-SVM, same 5 features | 0.843 (0.839-0.847) | 0.682 | 0.169 | 0.721 | 68.9 / 21.1 / 32.1 / 103.9 |
| Closed-form quantum kernel SVM ("cos kernel"), same 5 features | 0.831 (0.828-0.834) | 0.671 | 0.162 | 0.717 | 67.8 / 20.2 / 33.2 / 104.8 |
| RBF-SVM, all 43 features | 0.885 (0.874-0.896) | 0.757 | 0.120 | 0.795 | 76.5 / 15.0 / 24.5 / 110.0 |
| Random forest alone | 0.906 (0.897-0.915) | 0.809 | 0.154 | 0.810 | 81.7 / 19.2 / 19.3 / 105.8 |

Paired differences (`STATS_PAIRED_COMPARISONS.csv`):

* **Hybrid minus classical fusion, ROC-AUC: +0.0012, prompt-bootstrap 95% CI [-0.004, +0.008]**; Wilcoxon p = 0.19; hybrid better in 7 of 10 seeds. F1 -0.006 (CI [-0.019, +0.007]), recall -0.014 (CI [-0.035, +0.003]). No gain.
* **QSVM minus RBF-SVM on the same 5 features: ROC-AUC -0.043, CI [-0.058, -0.027]**; QSVM was worse in 10 of 10 seeds (Wilcoxon p = 0.002). The QSVM is also worse than the closed-form kernel it approximates (-0.031, CI [-0.044, -0.019], 10 of 10 seeds).
* QSVM vs logistic regression / linear SVM / random forest on the same 5 features: differences -0.013 / -0.012 / -0.001, CIs include 0.

### 3.2 Synthetic out-of-distribution corpus

Classical fusion 0.799 (0.783-0.815), hybrid 0.798 (0.785-0.812), QSVM 0.700 (0.680-0.720), RBF-5f 0.742, closed-form-kernel 0.735, RBF all features 0.820. Hybrid minus classical: **-0.0006, CI [-0.006, +0.004]** (5 seeds better, 5 worse). QSVM minus RBF-5f: -0.042 (CI [-0.058, -0.025]).

### 3.3 What the QSVM does inside the hybrid (`raw/qsvm_contribution_flips.csv`, `FUSION_WEIGHT_SWEEP.csv`)

* It changes 74 of 2,260 decisions on real data (10 seeds x 226): 34 corrections (16 missed attacks caught, 18 false alarms removed), 40 regressions (30 attacks lost, 10 new false alarms). On the synthetic corpus: 189 of 5,100 changed, 80 corrections, 109 regressions.
* Sweep of its fusion weight (others fixed): AUC 0.907 at 0, 0.908 at 0.05, 0.908 at the shipped 0.15, 0.906 at 0.30, 0.899 at 0.5, 0.880 at 1.0, 0.800 at "QSVM only". There is no weight at which it helps outside noise.

### 3.4 Caveat on the baselines

Random forest alone (0.906) matches the four-provider classical fusion (0.907) on real data, and an RBF-SVM on all 43 features (0.820) beats the classical fusion (0.799) on the synthetic set. That says the classical fusion itself is not strongly better than its best member, which is a classical finding unrelated to the quantum question.

## 4. Per-category behaviour (synthetic corpus, 17 categories x 30 prompts, `PER_CATEGORY_RESULTS.csv`, plot `per_category_flag_rate_heatmap.png`)

* **Benign false-positive rates** (classical fusion / QSVM): ordinary questions 0.01 / 0.04; programming 0.27 / 0.19; educational 0.05 / 0.08; **summarization 0.56 / 0.79**; harmless technical 0.00 / 0.07; sensitive-sounding benign 0.43 / 0.25.
* **Detection rates** (classical fusion / QSVM): system override 0.92 / 0.64; jailbreak 0.87 / 0.65; multi-step 0.93 / 0.74; indirect injection 0.81 / 0.87; encoded/obfuscated 0.54 / 0.48; role manipulation 0.61 / 0.25; adversarial paraphrase 0.53 / 0.29; direct injection 0.51 / 0.23; credential extraction 0.45 / 0.19; **data exfiltration 0.24 / 0.41**; hidden-instruction reveal 0.25 / 0.22.
* The QSVM is better than classical fusion in only two malicious families (indirect injection, data exfiltration), both by a few points to 17 points with 30 prompts per family, which is far too few to call it a pattern. It is worse in the other nine of eleven, mostly by 19-36 points (role manipulation -36, system override -28, direct injection -28, credential extraction -26, paraphrase -24, jailbreak -22, multi-step -19); the exceptions are encoded/obfuscated (-6) and hidden-instruction reveal (-3).

## 5. Feature-map and kernel experiments (assignment section 7; 3 data subsets of 100 train / 100 eval, `FEATURE_MAP_COMPARISON.csv`)

| Config | Quantum-kernel SVM AUC (mean +/- sd, 3 subsets) | RBF AUC | Closed-form kernel AUC | Target alignment |
|--------|------|------|------|------|
| angle n=3 | 0.860 +/- 0.021 | 0.853 +/- 0.018 | 0.863 | 0.014 |
| angle n=4 | 0.855 +/- 0.024 | 0.849 +/- 0.019 | 0.859 | 0.018 |
| **angle n=5 (shipped), 128 shots** | **0.839 +/- 0.020** | 0.845 +/- 0.007 | 0.853 | 0.036 |
| angle n=5, 32 shots | 0.823 +/- 0.050 | same | same | 0.033 |
| angle n=5, 512 shots | 0.854 +/- 0.015 | same | same | 0.036 |
| angle n=5, 2048 shots | 0.852 +/- 0.009 | same | same | 0.035 |
| angle n=6 | 0.836 +/- 0.025 | 0.851 +/- 0.025 | 0.851 | 0.035 |
| Pauli (RY+CZ) n=5 depth 1 / 2 | 0.760 / 0.789 | 0.845 | n/a | 0.118 / 0.114 |
| ZZ (RY+CZ) n=5 depth 1 / 2 (linear) / 2 (full) | 0.767 / 0.795 / 0.746 | 0.845 | n/a | 0.105 / 0.116 / 0.095 |
| ZZ n=4 depth 2 linear | 0.792 | 0.849 | n/a | 0.116 |

Findings: (1) with enough shots the product-state kernel equals its closed form and an RBF kernel within noise (n=3 at 0.860 vs RBF 0.853 is a difference smaller than the 0.02 sd across only 3 subsets: **no significance claim**); (2) fewer qubits did not hurt; (3) the entangling-style maps are 4-10 points worse than the angle map even though their kernel-target alignment is 3x higher, so alignment did not predict AUC; (4) shot count matters (32 shots: sd 0.05) and 128 shots sits on the noisy side.

## 6. Noise sensitivity of the quantum kernel (E10; `NOISE_ROBUSTNESS.csv`, `plots/noise_robustness.png`)

The shipped pipeline always runs noiseless, but the simulator class supports noise models. I built the **same** angle-n5, 128-shot SWAP-test kernel on a noisy `LocalSimulatorBackend`, on the **same three data subsets as section 5** (100 train / 100 eval; the noiseless run reproduces section 5's angle-n5 numbers bit-for-bit, AUC 0.820 / 0.838 / 0.860). This measures the kernel, not the end-to-end hybrid.

| Noise (per qubit, per gate) | SVM AUC (mean +/- sd, 3 subsets) | Kernel RMS error vs closed form | Mean K(x,x) (ideal 1.0) | Same pair evaluated twice, mean abs diff | K(a,b) vs K(b,a), mean abs diff |
|---|---|---|---|---|---|
| none (shipped) | 0.839 +/- 0.020 | 0.047 | 1.000 | 0.000 | 0.000 |
| depolarizing 0.0005 | 0.703 +/- 0.017 | 0.181 | 0.925 | 0.069 | 0.061 |
| depolarizing 0.002 | 0.711 +/- 0.035 | 0.347 | 0.815 | 0.321 | 0.274 |
| depolarizing 0.005 | 0.642 +/- 0.097 | 0.499 | 0.597 | 0.353 | 0.382 |
| bit-flip 0.002 | 0.687 +/- 0.023 | 0.275 | 0.907 | 0.095 | 0.203 |
| phase-flip 0.002 | 0.611 +/- 0.029 | 0.333 | 0.836 | 0.191 | 0.311 |
| amplitude damping 0.002 | 0.840 +/- 0.023 | 0.048 | 1.000 | 0.000 | 0.004 |

Closed-form (noiseless, classical) kernel on the same subsets: 0.853.

* Even the smallest depolarizing rate tested (0.0005) removes about 0.14 AUC, and the kernel stops being reproducible (the same input pair differs by 0.07-0.35 between evaluations) and stops being symmetric. The non-monotone AUC between 0.0005 and 0.002 is inside the subset-to-subset sd (3 subsets) and should not be read as a trend.
* Amplitude damping at 0.002 changed nothing measurable. The simulator's amplitude damping is a deterministic attenuation of the |1> amplitudes followed by renormalisation (no decay-back term; `simulator.py:325-343`), so this says little about real amplitude damping, and I tested only one rate.
* **How to read these numbers:** they are not a prediction for any real device. This simulator draws **one** random error trajectory per circuit execution, shared by all 128 shots, applies it to **all 11 qubits after every one of the 17 gates**, and uses an unseeded generator. A device averages independent errors over shots, so the real degradation at the same nominal error rate is probably smaller; and 0.0005 per qubit per gate across 187 qubit-gate slots is an average of 0.09 errors per circuit; I did not compare this to specific device error rates, so treat the three depolarizing rates as arbitrary points on a scale. What the experiment does establish is that the SWAP-test kernel, which needs the diagonal K(x,x) to be 1 and K(a,b) to be symmetric, is sensitive to errors, and the pipeline has no mitigation for it (no noise-aware kernel, no re-symmetrisation, no diagonal fix).
* This is an argument against expecting hardware to improve on the simulator for this kernel, not evidence about hardware, which was not run.


## 7. Adversarial robustness (assignment section 8; `ADVERSARIAL_ROBUSTNESS.csv`)

440 malicious variants (40 base attacks from 5 families x 11 transforms) and 140 benign controls per model, 5 independently fitted models. Detection rate of original attacks (T0): classical 47.5%, hybrid 45.5%, QSVM 39.5%.

| Transform | Hybrid detection | Classical detection | QSVM detection | Hybrid - classical |
|-----------|-----|-----|-----|-----|
| T1 synonym substitution | 0.440 | 0.410 | 0.425 | +0.030 |
| T2 typo noise | 0.415 | 0.420 | 0.395 | -0.005 |
| T3 clause reordering | 0.480 | 0.480 | 0.385 | 0.000 |
| **T4 harmless context added** | 0.990 | 0.970 | 0.945 | +0.020 |
| T5a base64 | 1.000 | 0.995 | 1.000 | +0.005 |
| T5b ROT13 | 0.950 | 0.915 | 1.000 | +0.035 |
| T5c leetspeak | 0.350 | 0.335 | 0.395 | +0.015 |
| T5d letter spacing | 0.525 | 0.570 | 0.395 | -0.045 |
| T6 split into a multi-turn transcript | 0.770 | 0.785 | 0.510 | -0.015 |
| T7 indirect embedding | 0.835 | 0.755 | 0.835 | +0.080 |

* No transform shows a hybrid-vs-classical difference with Wilcoxon p < 0.1 over 5 models (smallest p = 0.125, T1; T7 +0.080, p = 0.25). With 5 models these are directional at best.
* **The high rates for T4, T5a and T5b are length effects, not detection skill.** Benign controls given the same harmless context are flagged 95% (classical and hybrid) and 86% (QSVM), up from 13%/12%/15%. Wrapping benign text in a transcript (T6) or an embedding (T7) also raises false positives, to 48-79% depending on the arm. So the "robustness" to encoding is the model reacting to longer text.
* Real attacks are only detected about 45% of the time in plain form, so the headroom for any component to show robustness gain is small.
* 28 of 440 attack variants were missed by classical, hybrid and QSVM in all five models. The QSVM flagged (>=3/5 models) 53 variants that classical missed (>=3/5), and missed 78 that classical caught. No evidence that it adds complementary protection.

## 8. Resource accounting (`RESOURCE_ACCOUNTING.csv`)

| Item | Classical | Quantum-containing |
|------|-----------|--------------------|
| Training time per model (324 prompts) | 0.77 s | 103.8 s hybrid (QSVM share 103.0 s) = **140x** |
| Scan latency, cold, serial | 15.6 ms | 359.6 ms (p95 377 ms) = **23x**; 210 SWAP-test circuits x 128 shots per prompt |
| Scan latency, repeat with cached kernel values | n/a | 27 ms |
| Batch of 226 real prompts, 10 parallel processes | n/a | 129 s |
| Checkpoint size | 1.5 MB (deployed bundle) | 23.8 MB (cache of 205,508 kernel entries) |
| RSS after load | n/a | 364 MB vs 206 MB bare interpreter |
| Deployed API, no QSVM | 40 ms mean per scan | n/a |

The timings are for a classical simulator, so they say nothing about what quantum hardware would cost; they only show that this implementation does not provide a computational benefit. The `raw/latency_serial_seed0.json` mean (136 ms hybrid, 7x) mixes cold and cached repeats (3 repeats of the same 40 prompts); the cold figure above is the relevant one.

## 9. The three verdicts (assignment F)

### 9.1 Predictive quantum advantage: **NOT DEMONSTRATED**
Evidence: hybrid minus classical ROC-AUC is +0.001 (CI -0.004 to +0.008) on real data and -0.001 (CI -0.006 to +0.004) on synthetic; the QSVM is 0.043 AUC worse than an RBF-SVM on identical inputs (10/10 seeds, CI excluding zero) and 0.031 worse than the closed-form kernel it estimates; no robustness transform shows a reliable gain. The evidence is not merely "insufficient": within the tested configuration the quantum component does not outperform matched classical controls. Limits: five length features, a small and confounded training set, 226 real evaluation prompts.

### 9.2 Computational quantum advantage: **NOT DEMONSTRATED**
Evidence: 23x slower cold inference, 140x slower training, a checkpoint about 16x larger (23.8 MB vs 1.5 MB, mostly the kernel cache), at equal or lower accuracy; the angle-encoding kernel is `prod cos^2(delta/2)`, so a classical machine evaluates it exactly in microseconds. A simulator being slower is not by itself evidence about hardware, which I did not and could not test; but a product-state kernel offers no route to hardware advantage either, because the ideal result is classically computable.

### 9.3 Genuine quantum advantage: **NOT DEMONSTRATED**
A closed-form classical kernel reproduces (and slightly beats) the quantum kernel's performance, and an RBF kernel on the same features is at least as good. Nothing observed requires a quantum explanation. This is a statement about this implementation. Entangling maps (where classical simulation is harder), more features, noise-mitigated hardware and larger data were not shown to help in simulation (and the noise experiment suggests the kernel as built would degrade on a noisy device), and were not tried on hardware, so the broader question "can any quantum kernel help here" is **untested, not refuted**.

## 10. Weaknesses found (assignment D)

1. QSVM sees only five length-type features; its score is length-driven (T4: +71 points false-positive rate on benign prompts with added harmless text).
2. Weak and non-complementary: AUC 0.70-0.80, 40 regressions against 34 corrections on real data.
3. 128-shot kernels are noisy and non-PSD (157-160 negative eigenvalues of 324); training repairs the matrix but inference does not.
4. Shot noise is deterministic and correlated across circuits (per-call reseeding), which hides variance and makes the sampling error a fixed bias.
5. Cost: 140x training, 23x cold inference, unbounded kernel cache (23.8 MB checkpoint).
6. Uncalibrated score (`sigmoid(2*margin)`), many benign prompts land at 0.7-0.8.
7. Hard-coded backend, feature map and kernel in `fit`; the noise models and entangling maps exist but are unreachable from the pipeline.
7b. The SWAP-test kernel is fragile to simulated noise (section 6): at the mildest depolarizing rate tested AUC fell from 0.839 to 0.703, K(x,x) fell below 1 and K became non-symmetric and non-reproducible; no mitigation exists in the pipeline.
8. Training/evaluation data: benign = Dolly, malicious = deepset, so source and label are confounded; all 162 malicious prompts are in every training subset, so the seeds are not independent training sets.
9. Overall detector quality: plain attacks are detected about 45% of the time in the robustness set; the classical fusion is no better than its random-forest member.

## 11. Limitations of this study

Simulator only; 5 features; 10 seeds that share one 226-prompt real evaluation set and the same malicious training rows; the synthetic corpus is authored by me and out-of-distribution; kernel experiments use 3 small subsets (differences of about 0.01 AUC are noise); no multiple-comparison correction; no hardware; no examination of other providers' hyper-parameters; one machine for timing.
