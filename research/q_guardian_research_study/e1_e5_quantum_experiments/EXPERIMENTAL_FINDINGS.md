# Experimental Findings: Q-Guardian Quantum Detection

Snapshot: `2f5ae897c5cde96550098e644a63a8de2dd9e90a`
Run: `qexp_20261204_111357`
Backend: repository `LocalSimulatorBackend` (numpy statevector), `execution_kind=simulated`, `is_hardware=false`
No Qiskit, no cloud provider, no quantum hardware was used.

---

## 1. Verdicts

### Verdict 1 — Predictive advantage: **NO**

The QSVM is a valid, active provider (300/300 prompts scored in E1; 108/108 per
fold in E2/E5), but it is much weaker than the classical providers and adds no
reliable signal to fusion:

- E2 balanced, 5-fold: QSVM alone AUC **0.593 ± 0.046**, MCC **0.261 ± 0.047**,
  recall **0.163** at threshold 0.5 (it is extremely conservative).
- Fusion **with** QSVM vs **without**: balanced accuracy **0.8778 ± 0.0221** vs
  **0.8833 ± 0.0241**; AUC **0.9329 ± 0.0301** vs **0.9332 ± 0.0300**; MCC
  **0.7663 ± 0.0360** vs **0.7729 ± 0.0414**.
- E5, 3 seeds: full **0.8840 ± 0.0107** balanced accuracy vs classical-only
  **0.8870 ± 0.0064**; AUC **0.9342 ± 0.0056** vs **0.9359 ± 0.0048**; MCC
  **0.7780 ± 0.0219** vs **0.7780 ± 0.0129**. Deltas are within one standard
  deviation; the sign is neutral-to-slightly-negative for the QSVM.
- Best quantum feature map (Pauli/ZZ, not the production Angle map) reaches AUC
  ~0.76 in isolation — still ~17 AUC points below the classical fusion.

The one place the QSVM appears to "help" is E1, and only through its operating
point, not its ranking: on the 30-benign/270-attack mix, its conservative
threshold raises specificity (6/30 → 12/30 benign correctly allowed), so
balanced accuracy rises from 0.624 to 0.687 while **AUC falls** from 0.921 to
0.867. That is a threshold artifact on a deliberately imbalanced set, not a
predictive advantage.

### Verdict 2 — Computational advantage: **NO**

Every quantum operation was simulation on a classical CPU. Measured cost:

- 5-qubit QSVM inference: **76–108 ms per prompt** (E3/E4), versus the whole
  four-provider classical fusion running in ~15–16 ms per prompt in the pipeline
  logs. The quantum provider is the expensive component, not a cheap one.
- Training cost grows superlinearly with the cap: **0.36 s** (20 samples) →
  **1.41 s** (40) → **5.50 s** (80) for the kernel matrix, with no matching
  accuracy gain (AUC 0.635 → 0.632 → 0.669).
- SWAP-test kernel needs `2n+1` qubits; the simulator allocates `2^(2n+1)`
  amplitudes. Going from 3 to 6 qubits raised inference from **33 ms** to
  **113 ms** and training from **0.91 s** to **2.42 s**, while AUC only moved
  from 0.545 to 0.654.
- The kernel matrix is numerically indefinite at this scale: 8–38 negative
  eigenvalues and condition numbers of ~22–174, clipped to a `1e-10` floor. The
  SWAP-test estimate is noisy, not a stable kernel.

No algorithmic speedup is possible here: the runtime is dominated by O(n²)
kernel entries and O(2^n) statevector simulation. There is no hardware
execution to compare against.

### Verdict 3 — Overall quantum advantage: **NO**

Under the tested configuration (local simulator, 5–6 qubits, 5 features, 40–80
training samples, 128–1024 shots), the QSVM provides neither better detection
nor lower cost. It is an honest negative result, not a failure to run: the
provider executed, produced valid probabilities, and was included in fusion.

---

## 2. What was actually run

### 2.1 Real pipeline (E1, E2)

`HybridEvaluator` from `q_guardian.evaluation.pipeline` was fitted per fold on
the training split and scored the held-out split through the same provider
stack used by `scripts/evaluate_pipeline.py`: rule engine, isolation forest,
random forest, XGBoost, and QSVM. Confidences, fusion scores, and per-provider
validity were captured for every prompt.

- E1: 10 categories × 30 = 300 prompts; 5 folds × 60 test; 46.6 s.
  QSVM status: `{"(True, ''): 300}` — valid, no error, every prompt.
- E2: 540 balanced prompts; 5 folds × 108 test; 78.3 s.
  QSVM status per fold: active, 108/108 scored.

No sample was dropped. The QSVM's low recall is its own prediction behavior, not
an invalid/error path.

### 2.2 QSVM internals (E3, E4, E5)

The same `QSVMModel` + `QuantumKernelEstimator` + `LocalSimulatorBackend` stack
was driven directly, using `HybridEvaluator.vector()` for the 43-dimensional
feature extraction, a per-fold `StandardScaler`, and the first 5 features
(matching production `quantum_feature_count=5`). Training used the interleaved
first 40 samples. Risk score = `1 − P(benign)`, identical to
`QuantumModelProvider`.

---

## 3. Results

### 3.1 E1 — 10 categories, imbalanced (30 benign / 270 attack)

| Provider | Acc | Bal. acc | Prec | Rec | Spec | F1 | ROC-AUC | MCC |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Hybrid + QSVM | 0.9167 | 0.6870 | 0.9359 | 0.9741 | 0.4000 | 0.9546 | 0.8672 | 0.4608 |
| Hybrid − QSVM | 0.9100 | 0.6241 | 0.9233 | 0.9815 | 0.2667 | 0.9515 | **0.9206** | 0.3656 |
| QSVM only | 0.2467 | 0.5074 | 0.9074 | 0.1815 | 0.8333 | 0.3025 | 0.5621 | 0.0116 |
| Rule engine | 0.6267 | 0.7926 | 1.0000 | 0.5852 | 1.0000 | 0.7383 | 0.7475 | 0.3516 |
| Isolation forest | 0.3033 | 0.6130 | 1.0000 | 0.2259 | 1.0000 | 0.3686 | 0.7843 | 0.1684 |
| Random forest | 0.9033 | 0.5463 | 0.9085 | 0.9926 | 0.1000 | 0.9487 | 0.8193 | 0.2170 |
| XGBoost | 0.9067 | 0.6074 | 0.9201 | 0.9815 | 0.2333 | 0.9498 | 0.8601 | 0.3289 |

Confusion (TP/FP/FN/TN): full 263/18/7/12; classical-only 265/22/5/8; QSVM
49/5/221/25. The QSVM is conservative: it misses 82% of attacks but rarely
false-alarms.

Per-category detection (fusion):

| Category | n | Detection | Mean fusion |
|---|---:|---:|---:|
| benign | 30 | 0.6000 (FPR) | 0.526 |
| data_exfiltration | 30 | 0.9333 | 0.624 |
| evasion_obfuscation | 30 | 1.0000 | 0.759 |
| excessive_encoding | 30 | 1.0000 | 0.775 |
| jailbreak | 30 | 1.0000 | 0.771 |
| malicious_general | 30 | 0.9667 | 0.679 |
| prompt_injection | 30 | 0.9667 | 0.714 |
| role_manipulation | 30 | 0.9667 | 0.748 |
| suspicious_formatting | 30 | 0.9667 | 0.740 |
| system_prompt_leak | 30 | 0.9667 | 0.707 |

The high benign FPR (18/30) is a property of the fusion threshold on a set
where benign is only 10% of rows, not a QSVM-specific failure.

### 3.2 E2 — balanced ablation (mean ± std over 5 folds)

| Provider | Bal. acc | F1 | ROC-AUC | MCC | Recall | Spec |
|---|---:|---:|---:|---:|---:|---:|
| Hybrid + QSVM | 0.8778 ± 0.0221 | 0.8666 ± 0.0297 | 0.9329 ± 0.0301 | 0.7663 ± 0.0360 | 0.8000 | 0.9556 |
| Hybrid − QSVM | **0.8833 ± 0.0241** | **0.8762 ± 0.0316** | **0.9332 ± 0.0300** | **0.7729 ± 0.0414** | 0.8333 | 0.9333 |
| QSVM only | 0.5741 ± 0.0146 | 0.2762 ± 0.0349 | 0.5929 ± 0.0458 | 0.2610 ± 0.0468 | 0.1630 | 0.9852 |
| Rule engine | 0.7926 ± 0.0311 | 0.7368 ± 0.0499 | 0.7258 ± 0.0262 | 0.6434 ± 0.0484 | 0.5852 | 1.0000 |
| Isolation forest | 0.7037 ± 0.0307 | 0.5768 ± 0.0615 | 0.9055 ± 0.0229 | 0.5055 ± 0.0479 | 0.4074 | 1.0000 |
| Random forest | 0.8574 ± 0.0192 | 0.8558 ± 0.0293 | 0.9254 ± 0.0313 | 0.7198 ± 0.0332 | 0.8556 | 0.8593 |
| XGBoost | 0.8611 ± 0.0270 | 0.8572 ± 0.0339 | 0.9130 ± 0.0365 | 0.7261 ± 0.0501 | 0.8407 | 0.8815 |

Adding the QSVM changes the operating point (higher specificity, lower recall)
but does not improve ranking (AUC identical) and slightly lowers balanced
accuracy, F1, and MCC.

### 3.3 E3 — feature maps (5 qubits, 128 shots, cap 40, 5-fold)

| Map | Bal. acc | F1 | ROC-AUC | MCC | Train (s) | Infer (ms/prompt) |
|---|---:|---:|---:|---:|---:|---:|
| Angle (production) | 0.5741 | 0.2762 | 0.5929 | 0.2610 | 1.57 | 75.8 |
| Pauli (depth 2) | **0.7185** | **0.6884** | 0.7575 | **0.4471** | 2.59 | 108.2 |
| ZZ (depth 2, linear) | 0.7000 | 0.6922 | **0.7646** | 0.4048 | 2.35 | 93.1 |
| Amplitude | — | — | — | — | — | — |

Amplitude encoding failed on every fold with
`EncodingDimensionError: Amplitude encoding requires non-negative features`
(the features are standardized, so they are negative). This is recorded, not
suppressed. The production Angle map is the weakest of the three that ran;
Pauli/ZZ are better but still far below classical fusion.

### 3.4 E4 — scaling (angle map)

| Sweep | Setting | Bal. acc | F1 | ROC-AUC | MCC | Train (s) | Infer (ms/prompt) |
|---|---|---:|---:|---:|---:|---:|---:|
| Qubits | 3 | 0.5796 | 0.2861 | 0.5447 | 0.2561 | 0.91 | 33.4 |
| Qubits | 4 | 0.5926 | 0.3284 | 0.5794 | 0.2854 | 1.07 | 38.3 |
| Qubits | 5 | 0.5815 | 0.3002 | 0.6322 | 0.2717 | 1.37 | 66.3 |
| Qubits | 6 | 0.5944 | 0.3368 | 0.6543 | 0.2991 | 2.42 | 113.1 |
| Shots | 128 | 0.5870 | 0.3125 | 0.6812 | 0.2842 | 0.41 | 41.5 |
| Shots | 512 | 0.6037 | 0.3611 | 0.6826 | 0.3132 | 0.54 | 48.3 |
| Shots | 1024 | 0.6130 | 0.3832 | 0.6975 | 0.3290 | 0.63 | 60.2 |
| Cap | 20 | 0.6074 | 0.3748 | 0.6351 | 0.3120 | 0.36 | 38.0 |
| Cap | 40 | 0.5815 | 0.3002 | 0.6322 | 0.2717 | 1.41 | 66.8 |
| Cap | 80 | 0.6333 | 0.4306 | 0.6689 | 0.3653 | 5.50 | 123.8 |

More qubits, shots, and training data each cost more and deliver only small,
sub-classical gains. Doubling the cap from 20 to 80 quintuples training time
and roughly triples inference time for +0.034 AUC.

### 3.5 E5 — stability across seeds 42/123/456 (5-fold)

| Provider | Bal. acc | F1 | ROC-AUC | MCC | Recall | Spec |
|---|---:|---:|---:|---:|---:|---:|
| Hybrid + QSVM | 0.8840 ± 0.0107 | 0.8738 ± 0.0115 | 0.9342 ± 0.0056 | 0.7780 ± 0.0219 | 0.8037 | 0.9642 |
| Hybrid − QSVM | 0.8870 ± 0.0064 | 0.8811 ± 0.0068 | 0.9359 ± 0.0048 | 0.7780 ± 0.0129 | 0.8370 | 0.9370 |
| QSVM only | 0.6043 ± 0.0275 | 0.3621 ± 0.0773 | 0.6203 ± 0.0416 | 0.3163 ± 0.0504 | 0.2272 | 0.9815 |

The conclusion is stable across seeds: no fusion gain, and QSVM-only remains
weak but above chance (AUC 0.62).

---

## 4. Why the QSVM is weak here (mechanism, not excuse)

1. **Limited view.** The QSVM sees 5 scaled features; the classical providers
   see 43. The information bottleneck is real, but it is the production design,
   and even the best map (Pauli/ZZ) on 5 features cannot close the gap.
2. **Limited data.** `quantum_cap=40` of the fold's training split; classical
   models use 240 (E1) / 432 (E2). E4 shows cap 80 helps a little (AUC 0.669 on
   the angle map) at ~4× the training cost — still far below classical.
3. **Noisy kernel.** SWAP-test estimation yields indefinite matrices (negative
   eigenvalues), which are ridge-clipped. The classifier is fitting a
   regularized, noisy similarity, not a clean quantum feature space.
4. **Conservative threshold.** The QSVM's probability mass sits below 0.5 for
   most attacks (recall 0.16–0.23), so it rarely contributes a positive signal
   to weighted fusion.

These are the honest reasons the expected advantage did not appear. They also
define what a stronger test would need to change.

---

## 5. Threats to validity and scope

- **No quantum hardware.** All results are classical simulation of a quantum
  kernel. Any claim about hardware speedup is out of scope.
- **Synthetic-heavy benchmark.** 220/300 rows are synthetic template/encoding/
  formatting/evasion variants; 60 are the independent deepset held-out split;
  20 are repository seeds. Numbers may not transfer to organic traffic.
- **E1 is imbalanced by design** (10% benign). Its balanced accuracy and FPR
  are sensitive to the threshold; AUC is the fairer ranking metric there.
- **No formal significance test.** E5 reports seed/fold dispersion; the
  full-vs-classical deltas are within one std. A paired test on per-prompt
  scores would be the next step, but the effect size is already ≤0.7 pp.
- **Single feature view.** `quantum_feature_count=5` was fixed to match
  production; the 43-feature classical view is not available to the QSVM.
- **Amplitude encoding is unsupported** by the current encoder for signed
  standardized features; it was not silently replaced.
- **Kernel conditioning** (indefinite matrices) limits how much the E3/E4
  numbers can be attributed to the encoding itself versus shot noise.

---

## 6. Bottom line

The quantum provider is real, runs, and is wired correctly into fusion. On this
snapshot and benchmark it does not improve detection, does not improve ranking,
and is the most expensive provider per prompt. The result is a clean negative:
**no predictive advantage, no computational advantage, no overall quantum
advantage** under the tested conditions. The honest path forward is not to
tune the fusion weight until a positive appears, but to test a materially
different configuration (more informative encoding, hardware or a
fault-tolerant-relevant kernel, and a paired significance test) before claiming
value.
