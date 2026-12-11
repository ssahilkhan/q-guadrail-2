# Q-Gaudrail Research Contributions

**Generated**: 2026-12-11  
**Status**: Established from verified experimental evidence  
**Based on**: Experiments E1-E7 (all executed, documented in `runs/`, `EXPERIMENTAL_RESULTS.md`)

---

## Contribution Statement

Q-Gaudrail makes four **measurement-focused** contributions to prompt-injection detection research. Each is conditional on the experiments documented in §8 of the paper and executed in `runs/`. We claim **no new detector architecture** — rule-plus-classifier-plus-policy pipelines exist in prior art (Bodden2026, Dahiya2026, Srinivasan2026, Muhtadi2026, Saleem2026). Our contribution is **measurement under controlled conditions**.

---

## Contribution 1: Leakage-Controlled Benchmark Protocol for Layered Detectors

### What is delivered
A complete, auditable benchmark pipeline (`framework/build_benchmark.py`) with:
- **Cross-family exact & near-duplicate removal** (char-5-gram TF-IDF cosine ≥ 0.90): 79 pairs found, 61 rows removed (31 opposite labels); re-audit confirms 0 remaining
- **Length-matched subsets**: 10 quantile bins of log-length, equal class counts per bin (SPML shrinks from 2,500 → 114 rows)
- **Leave-one-family-out (LODO) splits**: 5 families {deepset, jackhhao, spml, jbb, trustair}; thresholds fixed on training-family validation negatives only
- **Fixed-FPR reporting**: thresholds chosen on training-family validation negatives; realized test FPR always reported alongside target

### Evidence
- **Code**: `framework/build_benchmark.py`, `framework/audit_benchmark.py` (deterministic)
- **Artifacts**: `data/benchmark_v1.parquet` (SHA-256 `5f5c6ee2...`), `data/benchmark_v1_manifest.json`, `data/length_auc.csv`
- **Execution logs**: `runs/20261205_175756_E1_rules_only/`, `runs/*_E2_scores_*/`, `runs/20261205_182143_E4_length_only_baseline/`
- **Verification**: `framework/audit_benchmark.py` output; `S0_S1_REPORT.md`

### Novelty vs. Prior Art
| Prior Work | Gap Filled |
|------------|------------|
| Fomin2026 (LODO over 18 datasets) | First application to *layered prompt-injection detectors* with length & source controls |
| Li2024 (NotInject, over-defense) | First LODO + length-matched protocol for *layered* detectors |
| Turgut2026 (decision conventions) | First fixed-FPR reporting with *realized* FPR per family under LODO |

**Claim**: Not a new benchmark *concept* — a *leakage-controlled instantiation* for layered detectors with full audit trail.

---

## Contribution 2: Layer-Attribution Analysis Under LODO with Length Control

### What is delivered
A complete ablation study measuring marginal contribution of each layer (rules, classical ML, fusion/decision) under LODO with length-matched controls.

### Key Findings (from `runs/20261205_185849_E5_paired_layer_contrasts/`, `runs/20261205_184328_E3E6_analysis/`)

| Layer Contrast | Finding |
|----------------|---------|
| **ML on top of rules** (hybrid − rules) | Family-dependent: +0.23 AUC on SPML, +0.05 on deepset; **reduces AUC** on length-matched jackhhao (−0.12) and TrustAIRLab (−0.03) |
| **Rules on top of ML** (hybrid − ML fusion) | Small everywhere: +0.017 (deepset), +0.057 (jackhhao), +0.014 (SPML), +0.018 (JBB), +0.009 (TrustAIRLab) |
| **H2 (rules matter more than ML at fixed FPR)** | **Not supported as general statement**; family-dependent |

### Structural Property (Verified by Code + Direct Check)
> **ML finding alone never produces review/block when no rule fires** (0 of 23,885 rows with no rule finding reached review/block via ML finding; structural bound in `security/decision.py` fused-score bound ≤ 0.82).  
> Verified: `framework/check_ml_alone.py` over 32,260 test rows; `NUMBERS_AUDIT.md`.

### Structural Property: ML Cannot Act Alone
The decision cascade (`security/decision.py`) bounds the fused score at ≈0.82 when no rule fires — below the HIGH threshold (0.85). Thus ML findings *cannot* trigger review/block without a rule hit. Direct check over 32,260 test rows: 0 ML-only review/block decisions. ML *does* lift rule-flagged rows to review/block in 488 rows (1,144 → block).

---

## Contribution 3: Degradation Analysis Under Member Loss with Fail-Safe Floor

### What is delivered
Complete failure-injection study measuring recall/FPR/review-rate under provider loss (drop-one, drop-two, correlated, corrupted model), with and without the shipped degraded-detection floor.

### Key Findings (from `runs/20261205_184328_E3E6_analysis/`, Tables 11–13)

| Scenario | Floor ON | Floor OFF |
|----------|----------|-----------|
| Any single provider lost | Non-allow rate = 1.00 (malicious + benign) — **warn on everything** | Silent FPR shift: jackhhao 0.095→0.278, TrustAIRLab 0.709→0.785 |
| Both ML providers lost | Non-allow = 1.00 (warn everything) | FPR drops (jackhhao 0.095→0.027/0.039), recall drops (0.45→0.41/0.38) |
| Whole model unavailable | 1.00 non-allow (review/block) | — |
| Floor cost | **Warns on everything** (no discrimination) | Silent FPR inflation |

### Key Insight
> The shipped floor **fails safe by construction** (any degraded provider → warn on every prompt). This is a *property of the shipped decision code*, not an empirical finding. Its recall/FPR trade-off was **not measured** — we report it as a structural property.

### Evidence
- **Code**: `security/decision.py` (`_apply_degraded_policy`), `ml/plugin.py` (`assess_detection`)
- **Runs**: `runs/20261205_184328_E3E6_analysis/` (Tables 11-13)
- **Direct check**: `framework/check_ml_alone.py` — 0 of 23,885 no-rule rows reached review/block via ML

---

## Contribution 4: Pre-Registered Quantum-Kernel vs. Tuned Classical Comparison (No Advantage)

### What is delivered
A pre-registered protocol (`E7_PREREGISTRATION.md`, `E7_PROVENANCE.md`) comparing quantum-kernel SVM (angle-encoding, ZZ feature maps, projected kernel) against tuned classical baselines on **identical MiniLM-PCA features**.

### Protocol (Pre-Registered in `E7_PREREGISTRATION.md`)
- **Within-family**: nested CV (outer 5-fold, inner 3-fold, 20 seeds), 3 PCA dimensions
- **LODO**: inner leave-one-training-family-out (10 seeds)
- **Quantum kernels**: RY angle encoding, ZZ (1 & 2 reps), projected ZZ-2
- **Classical comparators**: Logistic regression, linear/RBF/poly SVM, RF, small MLP
- **Advantage rule**: Family-level CI entirely above 0 **AND** geometric difference > √N (not reproducible by RBF kernel) [Huang2021]

### Results (from `runs/20261205_222411_E7_analysis/`)

#### Within-Family (20 seeds)
| Family | Quantum − Classical AUC (mean, 95% CI) |
|--------|----------------------------------------|
| deepset | −0.003 [−0.005, −0.002] |
| jackhhao | −0.001 [−0.001, −0.001] |
| SPML | −0.000 [−0.001, +0.000] |
| JBB | −0.056 [−0.069, −0.044] |
| TrustAIRLab | −0.000 [−0.002, +0.001] |

**No cell above zero**. 8/15 cells CI entirely below zero; 7 span zero.

#### Leave-One-Family-Out (10 seeds)
| Family | Quantum − Classical AUC (mean, 95% CI) |
|--------|----------------------------------------|
| deepset | +0.017 [+0.009, +0.025] |
| jackhhao | +0.014 [+0.006, +0.022] |
| SPML | +0.003 |
| JBB | +0.002 |
| TrustAIRLab | −0.006 [−0.009, −0.002] |

**Pre-registered advantage rule NOT met**: 
- Selected quantum model is **always the angle-encoding kernel** (product-state)
- Geometric difference from RBF Gram: 1.1–2.8 (median 1.6) vs √N = 37.9
- Positive differences come from **weak classical model selection** (selected classical LODO AUC 0.772 vs fixed RBF-SVM 0.781; angle minus RBF averages −0.002)

#### Entangling Kernels (ZZ, ZZ-2, Projected)
- **Below RBF-SVM in every cell**: within-family −0.044/−0.064/−0.072; LODO −0.087/−0.117/−0.092
- Geometric differences 46–263 → not reproducible by RBF, **but worse**

### Outcome
> **No evidence of quantum advantage** on this task. The nominal LODO advantage on two families is explained by classical model selection + an angle-encoding kernel the RBF kernel reproduces. This is *absence of evidence of advantage*, not evidence of equivalence.

### Pre-Registration & Provenance
- **Pre-registration**: `E7_PREREGISTRATION.md` (before any model fit)
- **Provenance**: `E7_PROVENANCE.md` (first attempt aborted, no results reused)
- **Analysis run**: `20261205_222411_E7_analysis` (executed as pre-registered, no config added)

---

## Summary: What We Can and Cannot Claim

| Claim | Status | Evidence |
|-------|--------|----------|
| "New detector architecture" | ❌ **NOT claimed** | Prior art exists (Bodden2026, Dahiya2026, etc.) |
| "Leakage-controlled benchmark for layered detectors" | ✅ **Supported** | `framework/build_benchmark.py`, `S0_S1_REPORT.md` |
| "Layer-attribution under LODO with length control" | ✅ **Supported** | `runs/*_E5_paired_layer_contrasts/`, `FIGURES_AND_TABLES.md` Table 15 |
| "ML layer never triggers review/block alone" | ✅ **Supported** | `framework/check_ml_alone.py` (0/23,885) |
| "Degradation floor restores safety at measurable review cost" | ✅ **Supported with caveat** | Floor fails safe by warning on everything; recall/FPR cost not measured |
| "Quantum kernel exceeds classical" | ❌ **NOT supported** | Pre-registered E7: no advantage (absence of evidence, not equivalence) |
| "Quantum hardware advantage demonstrated" | ❌ **NOT claimed** | Simulation only; 2 hardware jobs executed (documented in `REAL_QPU_EXECUTION_EVIDENCE.md`) but not part of E7 |
| "Quantum advantage proven impossible" | ❌ **NOT claimed** | Absence of evidence ≠ evidence of equivalence |

---

## What We Cannot Claim (and Don't)

| Claim | Why Not |
|-------|---------|
| "Quantum provides no advantage ever" | Only tested on MiniLM-PCA features, specific QSVM, angle/ZZ kernels; no equivalence margin/power analysis |
| "Rules are better than ML" | Family-dependent; ML helps on SPML/deepset |
| "Length is the only shortcut" | Only measured prompt length; other shortcuts may exist |
| "Floor is good/bad" | Not measured; structural property only |
| "Rules are unbiased" | Not shown; rules untrained, not evaluated for bias |

---

## Research Contribution Classification

| Contribution Type | This Work |
|-------------------|-----------|
| **Novel architecture** | ❌ No (prior art exists) |
| **Novel algorithm** | ❌ No (existing algorithms) |
| **Measurement methodology** | ✅ **Yes** (leakage-controlled LODO + length control for layered detectors) |
| **Empirical measurement** | ✅ **Yes** (layer attribution, degradation, quantum vs classical) |
| **Benchmark artifact** | ✅ **Yes** (benchmark_v1 with full audit trail) |
| **Pre-registered null result** | ✅ **Yes** (E7 quantum vs classical) |

---

## Summary

Q-Gaudrail contributes **measurement science** for layered prompt-injection detectors:
1. **Benchmark protocol** with leakage controls (dedup, length-matching, LODO, fixed-FPR)
2. **Layer attribution** showing family-dependent, often small/negative ML contribution
3. **Degradation behavior** with structural fail-safe floor (warn-on-everything)
3. **Quantum vs classical** pre-registered comparison showing no advantage

**No architecture novelty claimed**. All evidence traceable to `runs/`, source code at `914dec0`, and audit documents.