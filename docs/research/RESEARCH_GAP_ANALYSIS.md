# Research Gap Analysis

**Generated**: 2026-12-11  
**Based on**: Literature review (`LITERATURE_REVIEW.md`), experimental results (`EXPERIMENTAL_RESULTS.md`), paper draft (`PAPER_DRAFT.md`)

---

## 1. Gap Identification Summary

| Gap ID | Domain | Gap Description | Q-Gaudrail Addresses? |
|--------|--------|-----------------|----------------------|
| G1 | Prompt injection detection | No study attributes measured performance to individual layers of a layered detector under LODO with explicit length and source controls | ✅ **Yes** (Contribution 2) |
| G2 | Prompt injection detection | No study measures decisions under layer loss (degradation) with/without fail-safe floor | ✅ **Yes** (Contribution 3) |
| G3 | Quantum ML for security | No pre-registered quantum vs classical comparison on prompt injection with identical features | ✅ **Yes** (Contribution 4) |
| G4 | Evaluation validity | No leakage-controlled benchmark for layered detectors (dedup, length-matching, LODO, fixed-FPR) | ✅ **Yes** (Contribution 1) |
| G5 | Quantum ML for text | No prior application of quantum kernels to prompt injection with rigorous protocol | ⚠️ **Partial** (E7 tests generic kernels, not shipped QSVM) |
| G6 | Robustness | No study evaluates adaptive attacker bypass of layered rule+ML detectors | ❌ **No** (explicitly out of scope) |
| G7 | Indirect injection | No benchmark family for indirect prompt injection | ❌ **No** (BIPIA not approved) |
| G8 | Hardware quantum | No prompt-injection quantum hardware execution in literature | ⚠️ **Partial** (2 jobs executed, documented separately) |
| G9 | Decision conventions | Mapping allow/review/block → binary label changes reported FPR (Turgut2026) | ✅ **Measured** (reported per convention) |
| G10 | Degradation | No measurement of prompt-injection fusion under member loss with/without floor | ✅ **Yes** (Contribution 3) |

---

## 2. Detailed Gap Analysis

### 2.1 Gap G1: Layer Attribution Under LODO

**Prior Art**: Layered detectors exist (Bodden2026, Dahiya2026, H1-H9 in literature review) but evaluation is typically in-distribution cross-validation. Fomin2026 shows LODO AUC 8-16 pts below CV, but doesn't attribute to layers.

**Q-Gaudrail**: First to measure per-layer marginal contribution (paired AUC contrasts: hybrid − rules, hybrid − ML fusion) under LODO with length-matched controls.

**Evidence**: `runs/20261205_185849_E5_paired_layer_contrasts/`, Table 15 in paper.

**Limitation**: Ablation is asymmetric (ML layer = 85% weight, rules = 15%); H2 judged on paired AUC, not recall at fixed FPR.

### 2.2 Gap G2: Degradation Under Member Loss

**Prior Art**: Polikar2010 (Learn++.MF) shows ensemble robustness to missing inputs; Saltzer1975 fail-safe defaults. But **no peer-reviewed measurement** of prompt-injection fusion under member loss with/without floor.

**Q-Gaudrail**: First to measure recall/FPR/review-rate under drop-one/drop-two/correlated failures with and without decision floor.

**Finding**: Floor fails safe by warning on everything (structural property, not empirical finding). Without floor, rule-provider loss silently inflates FPR (jackhhao 0.095→0.278).

**Limitation**: Floor cost (recall/FPR) not measured; failure injection simulates score removal, not service crashes.

### 2.3 Gap G3: Quantum vs Classical on Prompt Injection

**Prior Art**: Bowles2024 (12 QML models, 160 datasets — classical wins); Kakavand2026 (29 comparisons, none significant); N1-N6 show tiny-scale text QML with no classical baselines.

**Q-Gaudrail**: First pre-registered comparison of quantum kernel vs tuned classical on **identical MiniLM-PCA features** for prompt injection.

**Finding**: No evidence of advantage. Angle kernel (always selected) reproduced by RBF kernel (geometric diff 1.1-2.8 vs √N=37.9). Entangling kernels worse.

**Limitation**: Tests generic kernels on MiniLM-PCA features, **not** the shipped SWAP-test QSVM on 43 hand-crafted features. No hardware in E7.

### 2.4 Gap G4: Leakage-Controlled Benchmark

**Prior Art**: Fomin2026 (LODO over 18 datasets); Li2024 (NotInject over-defense); but no combined protocol with dedup + length-matching + LODO + fixed-FPR for layered detectors.

**Q-Gaudrail**: First benchmark with cross-family exact/near-dedup + length-matching + LODO + fixed-FPR for a layered detector.

**Evidence**: `framework/build_benchmark.py`, `framework/audit_benchmark.py`, `S0_S1_REPORT.md`.

**Limitation**: 5 families span 3 tasks (injection, jailbreak, harmful intent) → LODO confounds source shift with task shift. No same-task contrast run.

### 2.5 Gap G5: Quantum ML for Text

**Prior Art**: N1-N6 show tiny-scale text QML (≤50 samples, no classical baseline, or advantage claims after heavy reduction). No prompt-injection QML.

**Q-Gaudrail**: E7 tests generic kernels on MiniLM-PCA features (simulation only). **Does not test** shipped QSVM (SWAP-test on 43 features).

**Limitation**: E7 tests generic kernels on MiniLM-PCA features, not the shipped quantum layer. No hardware in E7.

### 2.5 Gap G6: Adaptive Attacker Robustness

**Prior Art**: Nasr2025, Hackett2025 show adaptive attacks bypass 12 recent defenses.

**Q-Gaudrail**: **Explicitly out of scope**. No adaptive attacker evaluated. No robustness claim made (see Threat Model §4, Limitations §10).

**Gap remains**: No evaluation against adaptive attacks.

### 2.6 Gap G7: Indirect Injection

**Prior Art**: BIPIA (Yi2025) introduces indirect injection benchmark; Greshake2023 defines threat.

**Q-Gaudrail**: **Not evaluated**. BIPIA not approved for this study. No indirect-injection family in benchmark.

**Gap remains**: No evaluation of indirect injection detection.

### 2.6 Gap G8: Hardware Quantum

**Prior Art**: Bowles2024 (simulation); Kakavand2026 (IBM hardware, tabular data, null result).

**Q-Gaudrail**: 2 hardware jobs executed on `ibm_fez` (156-qubit), documented in `REAL_QPU_EXECUTION_EVIDENCE.md`. **Not part of E7** (simulation only). No error mitigation, dynamic circuits, session management.

**Gap remains**: No error mitigation, no dynamic circuits, no session management, no cost controls.

### 2.6 Gap G9: Decision Conventions

**Prior Art**: Turgut2026 shows allow/review/block → binary label changes reported FPR from 1.51% to 11.70%.

**Q-Gaudrail**: Reports per convention (flag=non-allow vs flag=review-or-block). TrustAIRLab recall 0.45→0.69, FPR 0.285→0.594. **Measured and reported**.

### 2.7 Gap G10: Degradation Under Member Loss

**Prior Art**: Polikar2010 (Learn++.MF) handles missing inputs; Saltzer1975 fail-safe defaults. **No measurement** of prompt-injection fusion under member loss with/without floor.

**Q-Gaudrail**: First to measure. Floor fails safe (warns everything). Without floor, rule-provider loss inflates FPR silently.

**Limitation**: Floor cost (recall/FPR) not measured; no recalibration in shipped system.

---

## 3. Gap Closure Status

| Gap | Closed by Q-Gaudrail? | Evidence | Remaining |
|-----|----------------------|----------|-----------|
| G1: Layer attribution under LODO | ✅ | `runs/..._E5_paired_layer_contrasts/` | Ablation asymmetric; H2 family-dependent |
| G2: Degradation with floor | ✅ | `runs/..._E3E6_analysis/` Tables 11-13 | Floor cost not measured |
| G3: Quantum vs classical | ✅ | E7 pre-registered, `runs/..._E7_analysis/` | Not equivalence; not shipped QSVM |
| G4: Leakage-controlled benchmark | ✅ | `framework/build_benchmark.py` | No indirect injection; task confounding |
| G5: Quantum for text | ⚠️ | E7 generic kernels, not shipped QSVM | Shipped QSVM not tested |
| G6: Adaptive robustness | ❌ | Explicitly out of scope | Gap remains |
| G7: Indirect injection | ❌ | BIPIA not approved | Gap remains |
| G8: Hardware quantum | ⚠️ | 2 jobs documented, not in E7 | No error mitigation, dynamic circuits |
| G9: Decision conventions | ✅ | Measured per convention | Reported |
| G10: Degradation with floor | ✅ | First measurement | Floor cost not measured |

---

## 4. Remaining Research Opportunities

| Priority | Opportunity | Feasibility |
|----------|-------------|-------------|
| Same-task LODO contrast (deepset↔SPML, jackhhao↔TrustAIRLab) | High | Use existing benchmark families |
| Indirect injection family (BIPIA) | High | Requires licensing approval |
| Shipped QSVM evaluation (not retrained) | Medium | Requires model artifact evaluation |
| Quantum error mitigation (ZNE, M3) | Medium | Requires hardware access |
| Dynamic circuits / session management | Medium | Requires IBM Quantum Runtime |
| Adaptive attacker evaluation | Low | Requires attack framework |
| Multi-tenant quantum isolation | Low | Requires infrastructure |
| Cost governance for hardware | Low | Requires policy framework |

---

## 5. Conclusions

**Q-Gaudrail closes 4/10 identified gaps completely, 2 partially, 4 remain open.**

**Strongest contributions**: 
1. First leakage-controlled benchmark for layered prompt-injection detectors
2. First layer-attribution under LODO with length control
3. First degradation analysis with/without fail-safe floor
4. First pre-registered quantum vs classical comparison on prompt injection (null result)

**Most significant remaining gaps**:
- Adaptive attacker robustness (explicitly out of scope)
- Indirect injection detection (no benchmark family)
- Shipped quantum model not evaluated in E7
- Hardware quantum capabilities (error mitigation, dynamic circuits) unexplored

**Recommendation**: Next phase should prioritize same-task LODO contrasts and BIPIA integration for indirect injection, while maintaining explicit scope boundaries around adaptive robustness.