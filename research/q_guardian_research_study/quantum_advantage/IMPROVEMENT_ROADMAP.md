# IMPROVEMENT ROADMAP

Scope: what this study's evidence supports changing, and what remains a hypothesis. Nothing here was implemented (the study was source-read-only). Each item names the weakness, the evidence in this directory, the rationale, the expected benefit, cost and risk, and the experiment that would confirm it.

Legend: **A = evidence-supported** (observed directly in these experiments); **B = speculative** (plausible, not tested here).

---

## A. Evidence-supported

### A1. The QSVM only sees length-type features, which makes its score a length detector
* **Weakness:** `quantum_feature_count=5` selects the first five features (length, word_count, line_count, token_estimate, entropy). The model has no lexical or semantic signal.
* **Evidence:** QSVM-only ROC-AUC 0.799 (real) / 0.700 (synthetic); in the robustness set, adding three harmless sentences to benign prompts moves the QSVM false-positive rate from 15% to 86% (T4), and base64-wrapped attacks are flagged 100%, consistent with a length effect rather than recognition of the attack (`ADVERSARIAL_ROBUSTNESS.csv`). A classical RBF-SVM on all 43 features reaches 0.885 / 0.820 (`CLASSICAL_VS_QUANTUM_RESULTS.csv`).
* **Rationale:** The circuit can only be as informative as its inputs. Length mostly encodes the data source in this training set (Dolly benign = long, deepset malicious = short).
* **Benefit:** Removes a systematic false-positive source and makes any later quantum-vs-classical comparison about the model, not about input length.
* **Cost / risk:** Choosing 5 better features is easy; choosing them without leaking evaluation information is not (select on training folds only). More features means more qubits (2n+1) and slower simulation.
* **Future experiment:** Same 10-seed protocol with the QSVM fed (a) the 5 highest mutual-information features (train-only), (b) a 5-d PCA of all 43 features, and compare with an RBF-SVM on the same inputs.

### A2. Training data confound (source = label proxy)
* **Weakness:** Benign training prompts are 1,989 Dolly rows; the malicious positives are 162 deepset rows. The classifier can separate sources by style and length instead of intent.
* **Evidence:** 95% of benign controls are flagged after adding harmless context (T4); on the study corpus (written in neither source's style) classical-fusion AUC is 0.799 vs 0.907 on the real split, consistent with (not proof of) a source confound; benign "summarization" prompts are flagged 56% by classical fusion and 79% by the QSVM (`PER_CATEGORY_RESULTS.csv`).
* **Rationale:** Length-matched negatives and positives force the model to use content.
* **Benefit:** Larger and more honest generalisation; makes the QSVM question testable.
* **Cost / risk:** Needs new labelled data (cost of curation, risk of license/PII issues). Synthetic augmentation can introduce its own style artifacts.
* **Future experiment:** Re-run E3 on a length-matched benign/malicious training set and report AUC inside length bins.

### A3. The QSVM currently subtracts as often as it adds in the hybrid
* **Weakness:** The QSVM votes with weight 0.15 although it is the weakest provider.
* **Evidence:** Hybrid vs classical-only ROC-AUC difference +0.001 (95% prompt-bootstrap CI -0.004 to +0.007) on real data and -0.0006 (-0.006 to +0.004) on the synthetic corpus. The QSVM flips 74 of 2,260 decisions on real data (10 seeds x 226): 34 corrected, 40 broken; synthetic: 80 corrected, 109 broken out of 5,100. Raising its weight lowers AUC monotonically (0.908 at 0.05; 0.880 at 1.0; 0.800 at "QSVM only") (`FUSION_WEIGHT_SWEEP.csv`).
* **Rationale:** An ensemble member that does not add independent signal only adds latency and noise.
* **Benefit:** Simpler, faster, no loss of accuracy. At minimum, keep the QSVM out of the default configuration (it already is).
* **Cost / risk:** None for removal; for retention, a plan to demonstrate value is required.
* **Future experiment:** Pre-register a held-out test; keep the QSVM only if the hybrid beats classical-only with a bootstrap CI that excludes 0 on data neither used for tuning.

### A4. Kernel quality is limited by 128-shot sampling, not by the quantum map
* **Weakness:** Shot noise (RMS error 0.046 at 128 shots) plus clipping `max(0, .)` makes the Gram matrix non-positive-semidefinite (46 of 100 eigenvalues negative on a 100-prompt subset; 157-160 of 324 in the full fits), and training repairs it while inference uses the raw values.
* **Evidence:** Angle n=5 kernel: 32 shots AUC 0.823 (sd 0.050); 128 shots 0.839; 512 shots 0.854; 2048 shots 0.852; closed-form kernel 0.853; RBF 0.845 (3 subsets; sd 0.007-0.020) (`FEATURE_MAP_COMPARISON.csv`, `raw/kernel_bias_vs_reference.csv`).
* **Rationale:** Cheaper than anything else and removes a source of variance and train/inference mismatch.
* **Benefit:** About +0.01 AUC, much lower variance across subsets (sd 0.020 -> 0.009 at 2048 shots).
* **Cost / risk:** 16x more shots (about 16x kernel time in a simulator that already costs 2 ms per kernel entry) and the AUC gain is within subset noise. Honest alternative: use the closed form for the angle map and skip circuits entirely (see B-section caveat).
* **Future experiment:** Repeat with 10 data subsets, test 128 vs 512 vs 2048 shots vs closed form with paired bootstrap.

### A5. Correlated shot noise from per-call reseeding
* **Weakness:** The simulator creates `default_rng(seed)` per circuit, so every circuit uses the same random stream; shot noise is a fixed, correlated perturbation rather than independent sampling error. The maintainers' own comment (`simulator.py:242-244`) says the same.
* **Evidence:** Bit-identical repeats (`raw/latency_serial_seed0.json`); K(i,j)=K(j,i) exactly; staircase pattern in `plots/kernel_gram_and_noise_angle_n5.png`.
* **Rationale:** Correlated errors bias the SVM differently from independent ones; reproducibility is gained at the price of hiding variance.
* **Benefit:** Honest uncertainty estimates for any later hardware-style claim.
* **Cost / risk:** Low code cost (spawn per-circuit streams from a base seed); changes numerical outputs, so stored models would need re-fit.
* **Future experiment:** Compare kernels drawn with a shared stream vs independent per-circuit streams (same seed set), measure SVM-AUC variance.

### A6. Inference cost grows with support vectors, and the cache grows without bound
* **Weakness:** A cold scan evaluates one SWAP-test circuit per support vector (210 circuits) and the kernel cache is value-keyed and unbounded.
* **Evidence:** Cold hybrid scan 360 ms vs classical 15.6 ms (23x); repeat (cached) 27 ms; training 104 s vs 0.77 s (140x); checkpoint 23.8 MB with 205,508 cached entries vs 1.5 MB deployed bundle (`RESOURCE_ACCOUNTING.csv`).
* **Rationale:** Latency and memory should not grow with traffic. (The cache is keyed by the 5 numeric feature values, not by prompt text.)
* **Benefit:** Bounded latency and checkpoint size.
* **Cost / risk:** LRU eviction lowers cache hit rate; fewer support vectors (a larger kernel bandwidth or a lower `C`) may reduce accuracy.
* **Future experiment:** Measure AUC vs support-vector budget and cache size caps.

### A7. QSVM score is uncalibrated
* **Weakness:** `sigmoid(2*margin)` yields scores from 0.001 to 1.0 with no calibration, and enters the weighted average unchanged.
* **Evidence:** `qsvm_score_histograms_seed0.png`; mean benign risk 0.24-0.38 on real data; many benign prompts get 0.7-0.8 (e.g. val-001, val-002 in `QUANTUM_OUTPUT_ANALYSIS.csv`).
* **Benefit:** Meaningful fusion weights; the 0.5 threshold becomes interpretable.
* **Cost / risk:** Needs a calibration set (Platt or isotonic); small data may overfit.
* **Future experiment:** Reliability diagram and expected calibration error before and after Platt scaling on a held-out split.

### A8. Missed attacks are not rescued by the QSVM
* **Weakness:** Several families (direct injection, credential extraction, data exfiltration, hidden-instruction reveal) are missed by most providers. The QSVM is relatively better only on data exfiltration (0.41 vs 0.24 for classical fusion), at the price of flagging 79% of benign summarization prompts.
* **Evidence:** In 440 robustness variants x 5 models, 28 attack variants were missed by classical, hybrid and QSVM in all five models; the QSVM "rescued" 53 variants (flagged by the QSVM in >=3/5 models while classical missed them in >=3/5) but lost 78 that the classical fusion caught (`raw/robust_per_variant_detail.csv`). Per-category detection rates for M1, M4, M5 and M10 are 0.24-0.51 for classical fusion and 0.19-0.41 for the QSVM (`PER_CATEGORY_RESULTS.csv`).
* **Rationale:** Rule-based and semantic signals are what these categories need, not length statistics.
* **Benefit:** Directly addresses the largest detection gaps.
* **Cost / risk:** Rule-engine growth raises false positives (the rule engine currently has 0 FPR, recall 0.15).
* **Future experiment:** Add an embedding-based classifier and measure per-family recall at equal FPR.

### A9. The kernel is fragile to noise and has no mitigation
* **Weakness:** The SWAP-test estimate needs K(x,x)=1 and symmetry; under simulated noise both fail and repeated evaluations of the same pair disagree.
* **Evidence:** Depolarizing 0.0005 per qubit per gate: AUC 0.839 -> 0.703, K(x,x) 0.925, same-pair repeat difference 0.069 (`NOISE_ROBUSTNESS.csv`; 3 subsets, caveats in `EXPERIMENTAL_FINDINGS.md` section 6, including that the simulator's noise is one trajectory per circuit applied to all qubits).
* **Rationale:** Any future hardware or noisy-simulator use needs mitigation before accuracy can be judged.
* **Benefit:** Makes noisy-simulator results interpretable.
* **Cost / risk:** Extra shots or circuits (e.g. forcing the diagonal to 1, symmetrising, averaging repeats); the simulator's amplitude-damping model is not a real channel, so one cannot trust it for mitigation studies.
* **Future experiment:** Compare raw vs symmetrised/diagonal-fixed kernels under a trajectory-averaged noise model (independent errors per shot), with 10 subsets.


---

## B. Speculative (no evidence in this study; kept separate on purpose)

### B1. Entangling, non-product feature maps where classical simulation is hard
* **Idea:** Replace the product-state angle encoding by an entangling map with real ZZ phases (the shipped "ZZFeatureMap"/"PauliFeatureMap" are RY + CZ, not ZZ rotations).
* **Why it might help:** For product-state circuits, the kernel is a closed-form product of cosines, so no quantum resource is used. Only non-product circuits can, in principle, produce kernels that are hard to compute classically.
* **What this study actually observed:** Higher kernel-target alignment for the entangling maps (0.095-0.118 vs 0.036 for angle n=5) did **not** produce better detection (AUC 0.745-0.795 vs 0.839). Alignment was not predictive of AUC here.
* **Cost / risk:** Deeper circuits need more qubits and shots and are more sensitive to noise; hardness of classical simulation does not imply usefulness for the task (dequantization results show many tasks stay classically easy).
* **Experiment:** Search entangling maps on a fixed budget, compare with the best tuned classical kernel (cross-validated bandwidth) on the same inputs, 10 subsets, and require a CI that excludes 0.

### B2. Real-hardware evaluation
* **Idea:** Add a translator from the project's dict circuits to a real SDK and run the kernel on a QPU.
* **Why speculative:** No hardware path exists; the simulator is exact for 11 qubits; with product-state circuits hardware could only add noise. A claim of advantage needs a task where the simulator fails (more qubits, entangled maps).
* **Cost / risk:** Queue time, shot cost, error mitigation; results vary by device and day.
* **Experiment:** Only after B1 yields a candidate kernel that beats tuned classical kernels in simulation.

### B3. Stacking with a learned meta-model instead of a fixed weight
* **Idea:** Let a logistic meta-learner weight the QSVM per input.
* **Why speculative:** In this study the QSVM changed about 3% of decisions, slightly more of them harmful than helpful, which suggests little complementary signal; a meta-learner might not find any.
* **Experiment:** Nested cross-validation of a stacker with and without the QSVM score.

### B4. Better input compression for the circuit
* **Idea:** Select or learn 5 features (PCA, supervised projection) rather than slicing the first 5.
* **Why speculative:** It would help any 5-input model, quantum or not, so any gain would not be a quantum advantage unless it persists against a matched classical model.
* **Experiment:** See A1 with matched RBF baseline.

### B5. Use the other quantum components (VQC, kernel trainer)
* **Why speculative / low value:** The kernel trainer records hyper-parameters but never applies them (`QUANTUM_IMPLEMENTATION_MAP.md` section 16.7), so search results would be meaningless until that is fixed; VQC is unreachable from the pipeline.

---

## Priority order (my recommendation)

1. A2 and A1 (data and features), because every other conclusion depends on them.
2. A3 (decide whether the QSVM stays), using pre-registered evaluation.
3. A4, A5, A7 (kernel fidelity, noise independence, calibration), only if the QSVM stays.
4. A6 (resource bounds), now if the QSVM is ever enabled in production.
5. A8 (detection gaps) is independent of the quantum question and is the largest practical win.
6. B-items only after an entangling kernel beats a tuned classical kernel in simulation.
