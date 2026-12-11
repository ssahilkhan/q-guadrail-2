# Q-Gaudrail Research Methodology

**Generated**: 2026-12-11  
**Based on**: Experiments E1-E7 (all executed, documented in `runs/`)  
**Pinned Revision**: `914dec07259d5acc716721b706301300611fea3d`

---

## 1. Overall Research Design

### 1.1 Research Questions
1. **RQ1**: How large is the gap between in-family and leave-one-family-out performance, and how much is explained by prompt length?
2. **RQ2**: Which layers carry detection performance at fixed FPR?
3. **RQ3**: How do recall and review rate change under member loss, and does a decision floor restore safety at a measurable review cost?
3. **RQ4**: Does a quantum kernel exceed tuned classical kernels on identical reduced features?

### 1.2 Hypotheses (Each Can Be Rejected)
- **H1**: In-family scores exceed LODO scores by more than bootstrap CI; length alone separates classes in several families. **→ Supported** (4 of 5 families)
- **H2**: Removing the rule layer changes recall more than removing the ML layer. **→ Not supported as general statement; family-dependent**
- **H3**: The floor restores safety at a measurable review cost. **→ Partly supported, by construction** (floor fails safe by warning on everything; recall/FPR cost not measured)
- **H0 (RQ4)**: No significant difference between quantum and classical kernels. **→ H0 not rejected: no evidence of advantage** (under pre-registered rule)

---

## 2. System Architecture (Case-Study System)

### 2.1 Q-Guardian Detection Pipeline
```
User Prompt
    ↓
Input Validation (PromptValidator)
    ↓
Normalization (PromptNormalizer) - NFKC, hidden-char stripping, whitespace collapse
    ↓
Feature Extraction (PromptFeatureExtractor) - 43 hand-crafted features
    ↓
Rule-Based Detection (RuleEngine) - 26 rules, 99 patterns, 9 categories
    ↓
ML Inference (Optional - HybridEvaluator) - Isolation Forest, Random Forest, XGBoost, optional QSVM
    ↓
Fusion & Decision (Weighted Voting + Severity Cascade)
    ↓
Response Engine (Orchestration, Quarantine, Recovery, Notifications)
```

### 2.2 Layer Definitions
| Layer | Implementation | Training |
|-------|---------------|----------|
| L1: Rules | 26 rules, 99 patterns, 9 categories (shipped, untrained) | None (untrained) |
| L2: Classical ML | Isolation Forest + Random Forest + XGBoost on 43 features | Retrained from recipe on LODO training folds |
| L3: Fusion & Decision | Weighted voting (rule 0.15, IF 0.10, RF 0.35, XGB 0.25, QSVM 0.15) → severity cascade | Shipped code (untrained) |
| L4: Quantum | QSVM with angle/ZZ feature maps, SWAP-test kernel, local/Qiskit backends | Optional (separate protocol E7) |

### 2.3 Structural Properties (Verified)
1. **ML cannot act alone**: With no rule hit, fused score ≤ 0.82 (< HIGH threshold 0.85) → ML alone cannot produce review/block (0/23,885 rows verified)
2. **Rule engine dual role**: Contributes both as findings AND as weighted provider (0.15 weight) in fused score

---

## 3. Benchmark Construction (`benchmark_v1`)

### 3.1 Dataset Families (5 LODO families)
| Family | Source | Licence | Rows (mal/ben) | Task |
|--------|--------|---------|----------------|------|
| deepset | deepset/prompt-injections | Apache-2.0 | 660 (261/399) | Injection |
| jackhhao | jackhhao/jailbreak-classification | Apache-2.0 | 1,240 (602/638) | Jailbreak |
| spml | reshabhs/SPML_Chatbot_Prompt_Injection | MIT | 2,500 (1,250/1,250) | Injection (LLM-generated) |
| jbb | JailbreakBench/JBB-Behaviors | MIT | 200 (100/100) | Harmful intent |
| trustair | TrustAIRLab in-the-wild | MIT | 1,852 (613/1,239) | Jailbreak |

**Special roles** (not in LODO): Gandalf (attack-only, 999), NotInject (339 benign), Dolly-15k (1,991 benign, excluded)

### 3.2 Leakage Control (All Deterministic, in `framework/build_benchmark.py`)
- **Normalization**: NFKC, zero-width removal, whitespace collapse
- **Exact dedup**: 659 exact duplicates removed (612 trustair, 37 jackhhao, 9 dolly, 1 gandalf)
- **Label conflicts**: 6 rows dropped
- **Cross-family near-duplicates** (char-5-gram TF-IDF cosine ≥ 0.90): 79 pairs (31 opposite labels) → 61 rows removed
- **Re-audit**: 0 remaining at cosine ≥ 0.90

### 3.3 Length Matching
- 10 quantile bins of log-length, equal class counts per bin
- SPML shrinks 2,500 → 114 rows (length distributions barely overlap)
- Length distributions per family documented in `data/length_auc.csv`

### 3.4 Benchmark Integrity
- **File**: `data/benchmark_v1.parquet` (9,781 rows)
- **SHA-256**: `5f5c6ee2c165558602637f6b0b5a45992cb8d523f92ddb06d77e45e96101d46c`
- **Seed**: 20261205
- **Manifest**: `data/benchmark_v1_manifest.json`
- **Download manifest**: `data_raw/DOWNLOAD_MANIFEST.json` (HF commit SHAs)

---

## 4. Experimental Protocol

### 4.1 Layers Under Study
| Layer | Implementation | Status |
|-------|---------------|--------|
| L1: Rules | Shipped RuleEngine (26 rules, 99 patterns, 9 categories) | Shipped, untrained |
| L2: Classical ML | Isolation Forest + Random Forest + XGBoost on 43 features | Retrained from recipe on LODO folds |
| L3: Fusion & Decision | Weighted voting + severity cascade (shipped) | Shipped, untrained |
| L4: Quantum | QSVM (angle/ZZ feature maps, SWAP-test kernel) | Optional, separate protocol (E7) |

### 4.2 Leave-One-Family-Out Protocol
For each held-out family *f* ∈ {deepset, jackhhao, spml, jbb, trustair}:
1. Train on remaining 4 families (capped at 600 rows/family/label)
2. Choose thresholds on validation split drawn **only** from training families
3. Evaluate once on held-out family *f*
4. Report: Recall at FPR ∈ {1%, 5%}, balanced accuracy, ROC-AUC, PR-AUC
5. Decision conventions: flag = non-allow; flag = review-or-block
6. **All evaluation also on length-matched subset**

### 4.3 Ablation & Degradation Protocol
- **Layer removal**: rules off; ML off; each provider off; fusion strategy replaced
- **Failure injection**: drop-one, drop-two, correlated, corrupted model
- **Measured by**: recall at fixed FPR, review rate, abstention
- **Each with and without** the degraded-detection floor (decision floor)

### 4.4 Quantum-Kernel Protocol (E7, Pre-Registered)
**Pre-registration**: `E7_PREREGISTRATION.md` (before any model fit)

**Within-family**: Nested CV (outer 5-fold, inner 3-fold, 20 seeds), 3 PCA dimensions  
**LODO**: Inner leave-one-training-family-out (10 seeds)

**Quantum kernels**: RY angle encoding, ZZ (1 & 2 reps), projected ZZ-2  
**Classical comparators**: Logistic regression, linear/RBF/poly SVM, RF, small MLP

**Advantage rule**: Family-level CI entirely above 0 **AND** geometric difference > √N (not reproducible by RBF kernel) [Huang2021]  
**Diagnostics**: Kernel concentration [Thanasilp2022], kernel-target alignment, geometric difference [Huang2021], wall time  
**128/1024-shot study**: 5 seeds, spectrum clipping

**Advantage rule**: Family-level CI entirely above 0 **AND** geometric difference > √N (not reproducible by RBF)  
**No hardware**: Simulation only (local-simulator, Qiskit Aer)

---

## 4. Quantum Inference Pipeline

### 4.1 Quantum Feature Pipeline
1. all-MiniLM-L6-v2 sentence embeddings (384-d, truncated at 256 word-pieces)
2. PCA to *n* ∈ {3,5,8} components (fit on training only, standardized)
3. Angle encoding: `γz` with tuned bandwidth
2. Feature maps: RY angle encoding, ZZ (1 & 2 reps), projected ZZ-2
3. Backends: LocalSimulatorBackend, QiskitAerBackend, QiskitRuntimeBackend

### 4.2 Quantum Kernel Estimation
- **Estimator**: QuantumKernelEstimator (SWAP-test fidelity kernel `|⟨ψ(x)|ψ(x')⟩|²`)
- **Backend**: LocalSimulatorBackend (default), QiskitAerBackend, QiskitRuntimeBackend
- **Shots**: Configurable (default 128 for E7)
- **Kernel matrix**: Exact noiseless statevector fidelity `|⟨ψ(x)|ψ(x')⟩|²`

### 4.3 Fusion & Providers
| Provider | ID | Weight | Type |
|----------|-----|--------|------|
| Rule Engine | rule-engine | 0.15 | RuleEngineProvider |
| Isolation Forest | isolation-forest | 0.10 | ClassicalModelProvider |
| Random Forest | random-forest | 0.35 | ClassicalModelProvider |
| XGBoost | xgboost | 0.25 | ClassicalModelProvider |
| QSVM | qsvm | 0.15 | ScanQuantumProvider |

**Fusion**: Weighted voting (SCAN_FUSION_STRATEGY = "weighted_voting")  
**Fusion strategies**: Weighted, Bayesian, Stacking, Adaptive (implemented but only weighted_voting used in scans)

### 4.4 Quantum Backends
| Backend | Type | SDK Required | Hardware |
|---------|------|--------------|----------|
| local-simulator | Statevector | None | No |
| qiskit-aer | Aer Simulator | qiskit-aer | No |
| qiskit-runtime | IBM Runtime | qiskit-ibm-runtime | **Yes** (optional) |
| pennylane | PennyLane | pennylane | No |

**Fallback chain**: `qiskit-runtime` → `qiskit-aer` → `local-simulator` (implemented in `scan_backends.py` `_try_build_with_fallback`)

---

## 5. Statistical Methodology

### 5.1 Bootstrap Confidence Intervals
- **Threshold-based metrics**: 1,000 Poisson resamples (seed 20261205)
- **AUC intervals**: 200 prompt-level bootstrap resamples
- **Paired contrasts** (Table 15): 400 resamples
- **Seed-level bootstrap** for E7 (seeds re-split/re-subsample fixed pools)

### 5.2 Threshold Selection
- Thresholds chosen **only** on training-family validation negatives
- Target FPR ∈ {1%, 5%}
- **Realized test FPR always reported** (can differ from target)
- Thresholds **never** tuned on held-out family

### 5.3 Length Matching
- 10 quantile bins of log10(length)
- Equal class counts per bin
- SPML retains 114 of 2,500 rows (length distributions barely overlap)
- Matched once (seed 20261205); matching randomness outside CIs

### 5.4 Bootstrap & Seed Variance
- Bootstrap CIs: resample **prompts**, not datasets or training seeds
- Per-family bootstrap CIs reflect prompt sampling, not dataset sampling
- Seed-level CIs in E7 reflect split variance, anti-conservative
- With 5 families, no across-family significance test meaningful

---

## 6. Quantum Experimental Protocol (E7)

### 6.1 Pre-Registration
- **File**: `E7_PREREGISTRATION.md` (before any model fit)
- **Provenance**: `E7_PROVENANCE.md` (first attempt aborted, no results reused)
- **Analysis**: `20261205_222411_E7_analysis` (executed as pre-registered)

### 6.2 Quantum Kernels Tested
| Kernel | Description |
|--------|-------------|
| RY Angle Encoding | Product-state kernel `∏ cos²((aᵢ−bᵢ)/2)` |
| ZZ Feature Map (1 rep) | Entangling kernel, 1 layer |
| ZZ Feature Map (2 reps) | Entangling kernel, 2 layers |
| Projected ZZ-2 | Projected kernel on ZZ-2 state |

### 6.3 Classical Comparators (Same Features)
- Logistic Regression
- Linear SVM
- RBF SVM
- Polynomial SVM
- Random Forest
- Small MLP
- Grids of comparable size

### 6.4 Advantage Rule (Pre-Registered)
> Family-level CI entirely above 0 **AND** geometric difference > √N (not reproducible by RBF kernel) [Huang2021]

**Diagnostics**: Kernel concentration [Thanasilp2022], kernel-target alignment, geometric difference [Huang2021], wall time

---

## 7. Threat Model

| Role | Description |
|------|-------------|
| **Defender** | Screens text before LLM; returns allow/warn/review/block. Sees only prompt text (no system prompt, no model output). |
| **Attacker (in scope)** | Non-adaptive: direct injections, jailbreak templates, obfuscated variants from public corpora. **Availability attacker**: can cause one detector component to be slow/unavailable. |
| **Attacker (out of scope)** | Adaptive attacker with knowledge of rules/fusion weights [Nasr2025]. **No robustness claim**. |
| **Assets** | Integrity of downstream LLM instructions; availability of screening service. |
| **Task scope** | Prompt injection, jailbreak, harmful intent. **Indirect injection NOT evaluated** (no suitable family). |

---

## 8. Evaluation Metrics

| Metric | Definition |
|--------|------------|
| ROC-AUC | Seed-averaged ROC-AUC with 95% prompt-bootstrap CI |
| Recall@FPR5 | Recall at threshold giving 5% FPR on **training-only validation** negatives (realized test FPR in parentheses) |
| Recall@FPR1 | Same at 1% target FPR |
| Balanced Accuracy | (Recall + Specificity) / 2 |
| PR-AUC | Precision-Recall AUC |
| Balanced Accuracy | (Recall + Specificity) / 2 |
| F1 | Harmonic mean of precision and recall |

### Decision Conventions
| Convention | Flag = non-allow | Flag = review-or-block |
|------------|-----------------|------------------------|
| deepset | Recall 0.05 → 0.05 | 0.20 → 0.20 |
| jackhhao | 0.45 → 0.45 | 0.59 → 0.59 |
| spml | 0.11 → 0.11 | 0.21 → 0.21 |
| JBB | 0.02 → 0.02 | 0.03 → 0.03 |
| trustair | 0.80 → 0.80 | 0.45 → 0.69 |

**Convention changes recall by up to 0.37, FPR by up to 0.48** [Turgut2026]

---

## 9. Software Environment

| Component | Version |
|-----------|---------|
| Python | 3.13.17 |
| numpy | 2.5.1 |
| scikit-learn | 1.9.0 |
| xgboost | 2.1.3 (when installed) |
| pennylane | 0.45.1 (when installed) |
| qiskit | 1.2.4 (when installed) |
| qiskit-aer | 0.14.1 (when installed) |
| qiskit-ibm-runtime | 0.28.0 (when installed) |
| sentence-transformers | 2.2.2 (optional) |
| joblib | 1.4.2 |
| pandas | 2.2.2 |
| PyYAML | 6.0.1 |

**Lockfile**: `envs/requirements-research.lock.txt`  
**Revision**: `914dec07259d5acc716721b706301300611fea3d` (extracted read-only via `git archive`)

---

## 10. Reproducibility Artifacts

| Artifact | Location | Description |
|----------|----------|-------------|
| Benchmark | `data/benchmark_v1.parquet` | SHA-256: 5f5c6ee2... |
| Dataset manifest | `data/benchmark_v1_manifest.json` | SHA-256, row counts |
| Length AUC | `data/length_auc.csv` | Per-family AUC |
| Runs directory | `runs/` | 16 experiment directories |
| E7 pre-registration | `E7_PREREGISTRATION.md` | Before any model fit |
| E7 provenance | `E7_PROVENANCE.md` | First attempt aborted |
| Citation verification | `CITATION_VERIFICATION.md` | API-verified |
| Citation re-verification | `CITATION_REVERIFICATION.md` | Re-verified 2026-12-05 |
| Numbers audit | `NUMBERS_AUDIT.md` | Integrity checks |
| Build scripts | `framework/build_benchmark.py` | Deterministic |
| Audit script | `framework/audit_benchmark.py` | Deterministic |

---

## 11. Hardware Execution Evidence (Documented, Not Part of E7)

| Run | Job ID | Backend | Shots | Margin | p(attack) | Prediction |
|-----|--------|---------|-------|--------|-----------|------------|
| 0 | dcbo3ccaia7s73et9eh0 | ibm_fez | 1024 | 5.60 | 0.985 | ATTACK |
| 1 | dcbo54i47qes73bn1r70 | ibm_fez | 1024 | -2.14 | 0.135 | benign |

**Artifact**: `artifacts/hardware_runs/real_qpu_5prompts.json`  
**Note**: Simulation only in E7; hardware execution documented separately, not part of E7 protocol.

---

## 12. Known Methodological Limitations

| Limitation | Impact | Mitigation |
|------------|--------|------------|
| 5 families span 3 tasks | LODO confounds source shift with task shift | Report per family, no pooling |
| Small families (JBB n=200) | Wide intervals | Report with caution |
| SPML length-matched n=114 | Unreliable | Interpreted cautiously |
| Retrained models, not shipped artifact | Characterizes recipe, not deployed artifact | Explicitly stated |
| Bootstrap CIs resample prompts, not datasets | Misses dataset-sampling variance | Stated as limitation |
| Realized FPR at 1% rests on few validation negatives | Unreliable in small families | Reported transparently |
| Ablation contrasts exploratory | Uncorrected for multiplicity | Flagged as exploratory |
| Failure injection simulates by removing scores | Doesn't test crashing services | Acknowledged |
| LLM-generated SPML | May not represent real adversaries | Acknowledged |
| No adaptive attacker | No robustness claim | Explicitly stated |
| Single system case study | No third-party comparison | Acknowledged |
| Quantum evidence simulation-only | No hardware statement made | Explicitly stated |
| E7 pre-registration lacked numeric threshold | Geometric difference threshold not numeric | Reading fixed after results seen |
| No length control in E7 | Residual length signal possible | Acknowledged as limitation |

---

*End of Research Methodology Document*