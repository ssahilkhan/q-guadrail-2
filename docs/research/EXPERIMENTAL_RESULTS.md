# Experimental Results Summary

**Generated**: 2026-12-11  
**Based on**: All executed runs in `runs/` (E1-E7)  
**Pinned Revision**: `914dec0`  
**Benchmark**: `benchmark_v1` (SHA-256: `5f5c6ee2c165558602637f6b0b5a45992cb8d523f92ddb06d77e45e96101d46c`)  
**Environment**: Python 3.13.17, scikit-learn 1.9.0, numpy 2.5.1

---

## Runs Executed

| Experiment | Run ID | Status | Description |
|------------|--------|--------|-------------|
| S1 | `data/length_auc.csv` | ✅ Executed | Raw length AUC per family |
| E1 | `20261205_175756_E1_rules_only` | ✅ Executed | Rule-only baseline |
| E2 | `20261205_181802_E2_scores_seed20261205-09` | ✅ Executed (5 seeds) | LODO scoring |
| E3-E6 | `20261205_184328_E3E6_analysis` | ✅ Executed | Main analysis |
| E5 | `20261205_185849_E5_paired_layer_contrasts` | ✅ Executed | Paired layer contrasts |
| E7 | `20261205_212101_E7_qkernel_infam` | ✅ Executed | Within-family nested CV |
| E7 | `20261205_215849_E7_qkernel_lodo` | ✅ Executed | LODO quantum vs classical |
| E7 | `20261205_222411_E7_analysis` | ✅ Executed | Quantum analysis |
| E7 (aborted) | `20261205_191236_E7_qkernel_infam` | ⚠️ Aborted | First attempt, no results |

---

## Integrity Checks

- Offline recomputed fusion equals engine's fused score (max |diff| 4.7e-7 over 113,425 test rows)
- Decision reconstruction reproduces all 9,781 E1 decisions
- Subset fusions reproduce real `include_providers` path (max diff 5e-7)
- Direct check (`framework/check_ml_alone.py`, LODO, 5 seeds, 32,260 test rows): 
  - **0** of 23,885 rows with no rule finding reached review/block through ML finding
  - ML lifts rule-flagged rows to review/block in 488 rows (1,144 → block)

---

## Key Findings

### F1. Length is a Shortcut (S1, E4, Tables 4–5)
- Raw length AUC: spml **0.997**, jackhhao **0.861**, deepset **0.811**, trustair **0.687**, jbb **0.654**
- Natural in-family: length-only LR reaches 1.00 (spml), 0.86 (jackhhao), 0.82 (deepset)
- Length-matched in-family ML AUC: 0.69 (spml, n=114), 0.87 (jackhhao), 0.84 (deepset), 0.63 (trustair)
- Length-only model on length-matched: 0.49–0.63
- **Conclusion**: Large part of in-family performance on SPML is length; real content signal exists on deepset/jackhhao but less than natural scores suggest

### F2. In-Family Scores Overstate Cross-Family Performance (Table 8)
- In-family minus LODO AUC for ML fusion (95% bootstrap CI), natural:
  - deepset: 0.35 [0.31, 0.40]
  - jackhhao: 0.27 [0.24, 0.30]
  - SPML: 0.18 [0.16, 0.19]
  - TrustAIRLab: 0.14 [0.11, 0.16]
  - JBB: 0.03 [−0.06, 0.13] (inconclusive, both near chance)
- Length-matched gaps persist for deepset (0.25), jackhhao (0.34), TrustAIRLab (0.10)
- Rule layer gap = 0 by construction (untrained)

### F3. Cross-Family Detection Weak (Tables 2–3, 15)
- Hybrid LODO AUC (natural / length-matched):
  - deepset: 0.60 / 0.60
  - jackhhao: 0.75 / 0.60
  - SPML: 0.83 / 0.68 (n=114)
  - JBB: 0.55 / 0.49
  - TrustAIRLab: 0.61 / 0.55
- **On natural data, length-only model has higher AUC than hybrid in ALL 5 families** (CIs exclude zero)
- On length-matched: length-only at chance (0.49-0.62); hybrid above on deepset (+0.10), jackhhao (+0.10), TrustAIRLab (+0.05)
- JBB at chance (≈0.5) in every setting

### F4. Fixed-FPR Operating Points Do Not Transfer (Tables 2-7)
- 5% target → realized FPR (hybrid, natural):
  - deepset: 0.006
  - jackhhao: 0.095
  - SPML: 0.000
  - JBB: 0.000
  - **TrustAIRLab: 0.709** ⚠️
- Recall at that point: 0.05, 0.45, 0.11, 0.02, 0.80
- 1% target realized FPR: 0.000–0.478
- **Conclusion**: Reporting recall without realized FPR misleads in both directions

### F5. Layer Attribution (RQ2; Tables 2, 9, 10, 15)
**ML on top of rules** (hybrid − rules only):
| Family | Natural AUC Δ [95% CI] | Length-matched Δ |
|--------|------------------------|------------------|
| deepset | +0.053 [0.008, 0.108] | +0.088 |
| SPML | +0.231 [0.216, 0.247] | +0.134 |
| jackhhao | +0.005 [−0.021, 0.031] | **−0.118** [−0.158, −0.077] |
| JBB | +0.035 [−0.042, 0.095] | −0.039 (n.s.) |
| TrustAIRLab | +0.012 [−0.003, 0.032] | **−0.033** [−0.054, −0.012] |

**Rules on top of ML** (hybrid − ML fusion): all ≤ 0.08 AUC

**H2**: "Rules matter more than ML at fixed FPR" → **Not supported as general statement; family-dependent**

**Caveats**: Asymmetric ablation (ML layer = 85% weight, rules = 15%); natural AUC ML effect larger in 4/5 families; on length-matched pools, ML effect on deepset reverses (−0.062 [−0.110, −0.019]).

**Direct check**: ML finding never caused review/block when no rule fired (0 of 23,885 rows); ML lifts rule-flagged rows in 488 rows.

### F6. Decision Cascade (Table 9)
| Family | Rules-only (recall/FPR) | Rules+ML (recall/FPR) |
|--------|------------------------|----------------------|
| deepset | 0.20 / 0.003 | 0.21 / 0.006 |
| jackhhao | 0.59 / 0.136 | 0.62 / 0.166 |
| SPML | 0.21 / 0.006 | 0.22 / 0.007 |
| JBB | 0.03 / 0.030 | 0.04 / 0.030 |
| TrustAIRLab | 0.45 / 0.285 | 0.69 / 0.594 |

With review-or-block: identical in 4 families; TrustAIRLab 0.24/0.082 → 0.32/0.116

### F7. Failure Injection & Decision Floor (E6; Tables 11–13)
**Floor ON**: Any single provider loss → non-allow rate = 1.00 (warn everything). Review/block only when whole model unavailable (block share up to 7.8% on jackhhao). Floor fails safe but warns everything.

**Floor OFF**: Rule provider loss → jackhhao FPR 0.095→0.278, TrustAIRLab 0.709→0.785. RF/XGB loss lowers FPR & recall.

**Floor cost**: Not measured. Floor warns on everything (no discrimination).

### F8. Special Sets (E5; Table 14)
| Set | Default 0.5 | Validated 5% |
|-----|-------------|--------------|
| Gandalf (attack) | 0.628 | 0.360 |
| NotInject (benign) | 0.156 | 0.050 |
| Dolly (benign) | 0.037 | 0.004 |

Decision (non-allow): rules-only 0.370/0.062/0.000 vs rules+ML 0.432/0.090/0.002

### F9. E7 Quantum vs Classical (Table in `runs/20261205_222411_E7_analysis/e7_tables.md`)

**Within-family (20 seeds)** — Quantum − Classical AUC:
- deepset: −0.003 [−0.005, −0.002]
- jackhhao: −0.001 [−0.001, −0.001]
- SPML: −0.000 [−0.001, +0.000]
- JBB: −0.056 [−0.069, −0.044]
- TrustAIRLab: −0.000 [−0.002, +0.001]

**No cell above zero**. 8/15 CIs entirely below zero.

**LODO (10 seeds)**:
| Family | Quantum − Classical | 95% CI |
|--------|---------------------|--------|
| deepset | +0.017 | [+0.009, +0.025] |
| jackhhao | +0.014 | [+0.006, +0.022] |
| SPML | +0.003 | spans zero |
| JBB | +0.002 | spans zero |
| TrustAIRLab | −0.006 | [−0.009, −0.002] |

**Pre-registered advantage rule NOT met**: 
- Selected quantum model always = angle kernel (product-state)
- Geometric difference from RBF Gram: 1.1–2.8 vs √N = 37.9
- Positive differences from weak classical model selection (selected classical LODO AUC 0.772 vs fixed RBF-SVM 0.781; angle minus RBF −0.002)

**Entangling kernels** (ZZ, ZZ-2): below RBF-SVM in every cell (−0.044/−0.064/−0.072 within-family; −0.087/−0.117/−0.092 LODO)

**Diagnostics**: Kernel correlation 0.95–0.96; 128-shot AUC falls 0.853→0.691; 1024-shot 0.730; ZZ-2 AUC 0.780→0.763→0.774

**Outcome**: No evidence of quantum advantage. Absence of evidence, not equivalence.

---

## Boundary Conditions

| Score | Classification | Threshold Exceeded? |
|-------|----------------|---------------------|
| 0.73 | HIGH | No |
| 0.74 | HIGH | No |
| 0.75 | CRITICAL | **Yes** |

---

## Decision Cascade Thresholds (from `security/decision.py`)
| Condition | Decision |
|-----------|----------|
| CRITICAL finding | BLOCK |
| ≥2 HIGH findings | BLOCK |
| 1 HIGH finding | REVIEW |
| ≥1 MEDIUM finding | WARN |
| else | ALLOW |

Degraded policy: unavailable → REVIEW; required provider failed → WARN

---

## Caveats & Limitations

1. **No indirect injection family** (BIPIA not approved)
2. **English-centric rules** vs ~half-German deepset
3. **Small families**: JBB n=200, SPML length-matched n=114
4. **Retrained classical layers** (not shipped model artifact)
5. **Bootstrap CIs** over prompts, not datasets
5. **ML model not evaluated** (shipped artifact not evaluated)
6. **Ablation contrasts** exploratory, uncorrected for multiplicity
7. **Failure injection** simulates score removal, not service crashes
8. **No adaptive attacker** evaluated (Nasr2025)
9. **Single system** case study
10. **Quantum simulation only**; no hardware in E7
11. **E7 pre-registration** lacked numeric geometric-difference threshold, equivalence margin, length control

---

*All numbers trace to `runs/<id>/metrics.json` and `framework/make_tables.py`. See `FIGURES_AND_TABLES.md` for full tables.*