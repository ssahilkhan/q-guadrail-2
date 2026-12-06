# What Do the Layers Contribute? Leakage-Controlled Attribution and Degradation Analysis of Rule, Classical-ML and Quantum-Kernel Components in Prompt-Injection Detection

*Working title. Manuscript status: DRAFT. Sections 1–7 are drafted from verified evidence. Section 8 contains experiments E1–E7 (executed; numbers from `runs/`, see `EXPERIMENTAL_RESULTS.md`). Citation metadata was re-verified against the arXiv and Crossref APIs on 2026-12-05 (`CITATION_REVERIFICATION.md`); claim-level support was checked against abstracts only.*

**Evidence labels used in this draft:** *Implemented* (traced in source) · *Executed* (a tracked run exists in `runs/`) · *PENDING* (planned, not run) · *Hypothesis*.

---

## Abstract (DRAFT; numbers from `runs/`)

Layered prompt-injection detectors are usually reported on one in-distribution split, so it is unclear what each layer contributes. We study one open-source detector, Q-Guardian (shipped rule engine, weighted fusion and severity-count decision cascade; tree-based classifiers retrained from the shipped recipe on benchmark data, the shipped model file not being evaluated), on a licence-checked benchmark de-duplicated within and across families by exact match and across families by near-duplicate match, covering five dataset families, using leave-one-family-out (LODO) evaluation, length-matched controls, training-only threshold selection and per-family reporting. Prompt length alone separates classes in several families (AUC 0.65–0.997). In-family AUC of the learned layers exceeds LODO AUC by 0.14–0.35 on four of five families (per-family, prompt-level bootstrap CIs exclude zero) and the gap persists after length matching on three; cross-family hybrid AUC is 0.55–0.83 (0.49–0.68 length-matched), and on natural data a length-only classifier has higher AUC than the hybrid in every family (an AUC-only statement). Fixed-FPR thresholds chosen on training families are not reliable under population shift: a 5% target yields realized held-out FPRs from 0.000 to 0.709 across the five families (0.709 on TrustAIRLab). Layer contributions are family-dependent: adding the ML layer to the rules raises AUC on deepset (+0.05) and SPML (+0.23) but lowers it on length-matched jackhhao (−0.12) and TrustAIRLab (−0.03); the ML finding alone never produced review or block when no rule fired (0 of 23,885 rows, as the structural bound in §5 implies). By construction the shipped degraded-detection floor warns on every prompt when any provider fails (its recall/FPR cost was not measured); without it, removing the rule score from fusion raises the benign non-allow rate of the shipped cascade on jackhhao from 0.17 to 0.33 and the score-level FPR at the full system's 5%-FPR threshold from 0.095 to 0.278. In a pre-registered simulation study on identical MiniLM-PCA features, quantum-kernel SVMs did not outperform tuned classical models within families, and the nominal leave-one-family-out advantage on two families is attributable to classical model selection and to a kernel the RBF kernel reproduces: no evidence of quantum advantage (not evidence of equivalence). We make no novelty claim for the architecture, no robustness claim against adaptive attackers, and evaluate no indirect injection.

**Keywords:** prompt injection; guardrails; hybrid detection; distribution shift; ablation; graceful degradation; quantum kernels; negative results.

---

## 1. Introduction

Large language model (LLM) applications that ingest untrusted text are exposed to prompt injection, in which instructions embedded in user or retrieved content override the developer's intent [Perez2022, Greshake2023, Liu2024]. A growing family of *detectors* screens inputs before they reach the model. Many published detectors are layered: a lexical rule filter, a learned classifier and sometimes an additional model are combined behind a decision policy [Bodden2026, Dahiya2026, Srinivasan2026, Muhtadi2026, Saleem2026]. Such systems commonly report high scores on a single in-distribution split.

Three observations make those scores hard to interpret. First, evaluation under true distribution shift is markedly less favourable: leave-one-dataset-out (LODO) AUC is 8.0–16.5 points below ordinary cross-validation across 18 datasets, and the source dataset can be identified from sparse-autoencoder features of internal activations with 96.6% accuracy [Fomin2026]. Second, a detector with F1 above 0.98 can still flag about a third of an external benign set [Shire2026], and benign prompts containing trigger words reduce guard-model accuracy to about 60% [Li2024]. Third, the mapping from a three-way decision (allow/review/block) to a binary label can move a reported false-positive rate from 1.51% to 11.70% [Turgut2026]. Layered detectors compound the problem: when several components feed one decision, it is rarely reported which component produces the measured performance.

This paper asks a narrow question about one layered detector, Q-Guardian, treated as a case study: **how much of the measured detection performance is attributable to each layer — rules, classical machine learning, and an optional quantum-kernel component — once evaluation controls for dataset-source and prompt-length shortcuts, uses leave-one-family-out splits, and fixes the false-positive rate?** We also measure what happens to decisions when layers are removed or fail, and we test the quantum-kernel component against tuned classical kernels on identical features under a protocol that treats "no difference" as an acceptable outcome [Bowles2024].

**Contributions (each conditional on the experiments in §8):**
1. A leakage-controlled benchmark protocol for layered detectors: cross-family exact and near-duplicate removal, length-matched subsets, leave-one-family-out splits, and fixed-FPR reporting. *(Benchmark built and audited, §7; LODO and length-matched evaluation executed, §8.)*
2. A layer-attribution analysis of the detector's rule, classical-ML and fusion/decision layers. *(Executed, §8.4; the quantum layer is evaluated separately, §8.7.)*
3. A degradation analysis under member loss and correlated failure, with and without a fail-safe decision floor. *(Executed, §8.5.)*
4. A pre-specified comparison of a quantum kernel against tuned classical kernels. *(Executed, §8.7: no evidence of advantage.)*

We do **not** claim a new detector architecture: rule-plus-classifier-plus-policy pipelines are already published (§2), and the evidence in this paper concerns measurement, not novelty of design.

## 2. Background and Related Work

**Attacks and benchmarks.** Prompt injection was characterised for goal hijacking and prompt leaking [Perez2022]; indirect injection through retrieved content was introduced as a distinct threat [Greshake2023]; structured attacks compromised 31 of 36 real applications [Liu2023]. Benchmarks include a formal attack/defense framework [Liu2024], BIPIA [Yi2025], InjecAgent [Zhan2024], AgentDojo [Debenedetti2024], and the Gandalf corpus with its security–utility framing [Pfister2025]. Jailbreak benchmarks such as JailbreakBench [Chao2024] concern a different task (eliciting harmful content) but are often pooled with injection data.

**Detection and layered detectors.** Detectors include classifiers, LLM judges and internal-feature probes. Hybrid rule-plus-learned pipelines have been published repeatedly: a three-layer gateway with YAML rules, BERT-embedding Random Forest and an LLM scorer [Bodden2026]; rules with TF-IDF similarity and policy-driven sanitisation [Dahiya2026]; a rule-based layer plus transformer hybrid on Hindi and Hinglish prompts [Srinivasan2026]; stacking and late fusion of a Qwen model and TF-IDF [Muhtadi2026]; and a layered RAG framework with a policy engine [Saleem2026]. Architecture alone is therefore not a contribution.

**Evaluation validity.** LODO evaluation exposes inflated cross-validation scores [Fomin2026]; over-defense benchmarks show high false-positive rates on benign trigger-word text [Li2024, Shire2026]; public-benchmark scores can collapse on unseen prompts [Young2025]; calibration can look acceptable overall while missed attacks carry confidence near 1.0 [Biswas2026]; and decision conventions alter reported error rates [Turgut2026]. Adaptive attackers bypassed twelve recent defenses, most of which had reported near-zero attack success [Nasr2025], and character-injection and adversarial-ML evasion tested against six guardrails reached up to 100% evasion in some instances [Hackett2025].

**Calibration, abstention and degradation.** Temperature scaling improves calibration but not discrimination in this setting, and at a 1% false-negative target gate-reviewer systems must escalate over 91.8% of inputs [Lan2026]. Reject options and selective classification are classical [Chow1970, Geifman2017]. Ensembles tolerant of missing inputs are classical [Polikar2010], fail-safe defaults are a standard design principle [Saltzer1975], and attacker-induced guardrail unavailability is documented (latency up to 148×) [Zhou2026]. We found no peer-reviewed measurement of prompt-injection fusion under member loss; this is an absence of search results, not proof of absence. (The Polikar2010 claim rests on the title only, as the abstract is closed access; the fail-safe-defaults attribution to Saltzer1975 rests on a secondary source, as the primary text was not read; see `CITATION_VERIFICATION.md`.)

**Quantum kernels.** Quantum-kernel classifiers were introduced for feature-Hilbert-space learning [Havlicek2019, Schuld2019]. Evidence for advantage on natural classical data is lacking: a benchmark of twelve quantum models on 160 datasets found that out-of-the-box classical models usually win and that removing entanglement often helps [Bowles2024]; a nested-CV study of 29 quantum-versus-classical comparisons found none significant [Kakavand2026]; under some conditions kernel values concentrate exponentially with qubit count [Thanasilp2022]; and advantage is expected mainly for data with quantum structure [Kubler2021, Huang2021]. We found no prior application of quantum kernels to prompt-injection detection in a limited web search; this is not a systematic review.

## 3. Research Gap and Problem Statement

**Gap.** Layered rule-plus-ML detectors exist and evaluation-validity problems are documented, but we found no study that (i) attributes measured performance to individual layers of such a detector under LODO with explicit length and source controls, or (ii) measures its decisions under layer loss. This is the gap addressed; it is a gap in application of known methods, and we claim no more than that.

**Problem.** Given a detector $D=(R,C,F,P)$ with a rule layer $R$, a classifier layer $C$, a fusion function $F$ and a decision policy $P$ mapping to {allow, warn, review, block}, and benchmark families $\mathcal{F}=\{f_1..f_k\}$, estimate for each layer $\ell$ the marginal contribution $\Delta_\ell(f)$ to recall at a fixed false-positive rate on a held-out family $f$, with training restricted to $\mathcal{F}\setminus\{f\}$.

**Research questions and hypotheses** (each can be rejected):
- **RQ1.** How large is the gap between in-family and leave-one-family-out performance, and how much of it is explained by length? *H1: in-family scores exceed LODO scores by more than the bootstrap CI; length alone separates classes in several families.* **Supported** for four of five families (§8.1, §8.3); not testable on JBB (both near chance).
- **RQ2.** Which layers carry detection performance at fixed FPR? *H2: removing the rule layer changes recall more than removing the ML layer.* **Not supported as a general statement; family-dependent** (§8.4).
- **RQ3.** How do recall and review rate change under member loss, and does a decision floor restore safety at a measurable review cost? *H3: the floor restores safety at a measurable review cost.* **Partly supported, by construction:** the floor fails safe by warning on every prompt, a property of the shipped code (§8.5); its recall/FPR trade-off was not measured.
- **RQ4.** Does a quantum kernel exceed tuned classical kernels on identical reduced features? *H0: no significant difference.* **H0 not rejected: no evidence of advantage** (§8.7), under the pre-registered rule.

## 4. Threat Model

*Defender:* screens text before it reaches an LLM and returns allow/warn/review/block. The detector sees only the prompt text (no system prompt, no model output). *Attacker (in scope):* non-adaptive attacker submitting direct injections, jailbreak templates and obfuscated variants drawn from public corpora; and an **availability attacker** who can cause one detector component to be slow or unavailable. *Attacker (out of scope):* an adaptive attacker with knowledge of the rules and fusion weights [Nasr2025]; we therefore make **no robustness claim** against adaptive attacks and discuss this as a limitation. *Assets:* the integrity of the downstream LLM's instructions and the availability of the screening service. *Task scope:* the benchmark mixes prompt injection, jailbreak and harmful-intent families; indirect injection through retrieved content is **not** evaluated (no suitable family in the benchmark yet).

## 5. Q-Guardian Architecture (case-study system; every statement traced in source at revision `914dec0`)

Detection path (`POST /api/v1/analysis/scan`): normalisation (NFKC, hidden-character removal; `security/pipeline.py: PromptNormalizer`) → 19 substring/regex rules (`RuleEngine`) → one ML detector running a pickled evaluator on 43 hand-crafted features (`ml/detectors/hybrid_evaluator.py`; `evaluation/pipeline.py`) → four providers (rule-engine 0.15, isolation-forest 0.10, random-forest 0.35, xgboost 0.25) fused by weighted voting (`SCAN_FUSION_STRATEGY = "weighted_voting"`, `evaluation/pipeline.py:65`; other strategies are implemented but unreachable from scans) → the ML result becomes at most one finding, emitted only if the fused score ≥ 0.5, with severity LOW/MEDIUM/HIGH at 0.5/0.65/0.85 → a severity-count cascade (`security/decision.py`: CRITICAL or ≥2 HIGH → block; 1 HIGH → review; ≥1 MEDIUM → warn; else allow) → an availability floor (`degraded_policy`: unavailable → review, required provider failed → warn). The policy engine is invoked but has no registered policy (no-op). A quantum SWAP-test kernel SVM on the first five of the 43 features exists but is disabled in the shipped model (`"quantum": false`). Quantum hardware execution is not implemented.

Two structural properties matter for the analysis: (a) with no rule hit the fused score is bounded near 0.82, below the HIGH threshold, so the ML layer cannot by itself produce review or block; (b) the rule engine contributes both as findings and as a weighted provider inside the fused score. Whether these properties change measured performance is an empirical question addressed in §8.4.

## 6. Proposed Methodology

**Layers under study:** L1 rules (shipped, untrained); L2 classical ML (random forest, XGBoost, isolation forest on the 43 features, retrained from scratch on LODO training folds, because the provenance of the shipped model file cannot be established); L3 fusion and decision cascade (shipped code); L4 quantum-kernel SVM (separate protocol, §6.3).

**6.1 Leave-one-family-out.** For each held-out family $f$ among {deepset, jackhhao, spml, jbb, trustair}, train on the remaining families (training pool capped at 600 rows per family and label so that a large family does not dominate), choose thresholds on a validation split drawn *only* from training families, and evaluate once on $f$. Report recall at FPR ∈ {1%, 5%} with thresholds fixed on validation, balanced accuracy, ROC-AUC, PR-AUC, and both decision conventions (flag = non-allow; flag = review-or-block). All evaluation also on the length-matched subset.

**6.2 Ablation and degradation.** Layer removal (rules off; ML off; each provider off; fusion strategy replaced by an offline harness, labelled *not shipped*); failure injection (drop-one, drop-two, correlated, corrupted model) measured by recall at fixed FPR, review rate, and abstention; each with and without the decision floor.

**6.3 Quantum-kernel protocol (pre-registered in `E7_PREREGISTRATION.md` before any model was fit; null result acceptable).** all-MiniLM-L6-v2 sentence embeddings (384-d; inputs truncated at 256 word-pieces, which affects 26% of a 1,000-prompt sample) are reduced by PCA to $n\in\{3,5,8\}$ components fit on the training portion only and standardised; the quantum feature is $\gamma z$ with tuned bandwidth. Per family at most 400 prompts per class. Quantum kernels are exact noiseless statevector fidelity kernels $|\langle\psi(x)|\psi(x')\rangle|^2$ — RY angle encoding, ZZ feature map with 1 and 2 repetitions [Havlicek2019], and a projected kernel on the ZZ-2 state [Huang2021] — validated against PennyLane circuits (max kernel difference 3.8e-15). Classical comparators on the *same* features: logistic regression, linear / RBF / polynomial SVM, random forest, small MLP, with grids of comparable size. Settings: within-family nested CV (outer 5-fold, inner 3-fold, 20 seeds) and leave-one-family-out (inner leave-one-training-family-out, 10 seeds). Primary statistic: best quantum minus best classical outer-fold AUC (each chosen by inner-CV AUC), paired by family, $n$, seed; seed-level bootstrap CI and Wilcoxon test. Advantage would be claimed only if the family-level CI lies entirely above 0 *and* the geometric-difference diagnostic shows the kernel is not reproducible by the RBF kernel [Huang2021]. Diagnostics: kernel concentration [Thanasilp2022], kernel-target alignment, geometric difference [Huang2021], wall time. A 128/1024-shot study with spectrum clipping uses 5 seeds. Simulation only; no hardware.

**6.4 Statistics.** Prompt-level bootstrap (1,000 Poisson resamples for threshold-based metrics, 200 resamples for AUC intervals, 400 for the paired contrasts of Table 15; these resample prompts, not datasets or training seeds) for point estimates; paired bootstrap for differences; no claim from differences within the CI; multiple comparisons stated as such. Thresholds are never tuned on a held-out family.

## 7. Experimental Setup (executed parts)

**Source and environment.** Revision `914dec07259d5acc716721b706301300611fea3d`, extracted read-only; Python 3.13.17, numpy 2.5.1, scikit-learn 1.9.0; full lockfile `envs/requirements-research.lock.txt`. Every run records revision, dataset hash, configuration, seed, backend, environment, runtime and status in `runs/<id>/meta.json`.

**Benchmark `benchmark_v1`** (9,781 rows; SHA-256 `5f5c6ee2…d46c`; seed 20261205). Five families with both classes: deepset/prompt-injections (Apache-2.0), jackhhao/jailbreak-classification (Apache-2.0), SPML Chatbot Prompt Injection (MIT; user prompt only), JailbreakBench JBB-Behaviors (MIT; harmful intent), TrustAIRLab in-the-wild jailbreaks 2023-12-25 (MIT). Special roles: Lakera Gandalf (MIT; attack-only, recall), NotInject (MIT; benign-only, over-defense FPR), Dolly-15k (CC BY-SA 3.0; benign pool, excluded from splits). Licences were read from the Hugging Face API on 2026-12-05. Preprocessing: NFKC, zero-width removal, whitespace collapse. De-duplication: 659 exact duplicates and 6 label conflicts removed; 79 cross-family near-duplicate pairs (character-5-gram TF-IDF cosine ≥ 0.90; 31 with opposite labels) led to removal of 61 rows; zero cross-family near-duplicates remain. Excluded datasets and reasons are in `S0_S1_REPORT.md`.

**Task heterogeneity.** The families cover prompt injection, jailbreak and harmful intent. Results are reported per family and per task type and are not pooled into a single "prompt injection" score.

## 8. Results

### 8.1 Executed: length is a shortcut in most families

AUC of raw prompt length (characters) used as a malicious score, with no model:

| Family | AUC (length) | Median chars malicious / benign |
|---|---|---|
| spml | 0.997 | 412 / 77 |
| jackhhao | 0.861 | 1,458 / 230 |
| deepset | 0.811 | 125 / 42 |
| trustair | 0.687 | 2,037 / 809 |
| jbb | 0.654 | 82 / 73 |

Source: `data/length_auc.csv` (Mann–Whitney AUC on `benchmark_v1`). Length alone nearly separates SPML and is a strong signal in jackhhao and deepset; JBB has the weakest length signal (AUC 0.654, still above chance). This motivates reporting every result on natural and length-matched data. Length-matching shrinks SPML to 114 rows because the length distributions barely overlap.

### 8.2 Executed: E1 rule-only baseline

Run `20261205_175756_E1_rules_only`. The shipped rule engine and decision cascade (no ML), untrained and untuned; flag = decision ≠ allow. Full table with 95% bootstrap intervals: `FIGURES_AND_TABLES.md`, Table 1. Point estimates:

| Subset | Recall | FPR | Balanced acc. |
|---|---|---|---|
| deepset (natural) | 0.20 | 0.003 | 0.60 |
| jackhhao (natural) | 0.59 | 0.136 | 0.73 |
| spml (natural) | 0.21 | 0.006 | 0.60 |
| jbb (natural) | 0.03 | 0.030 | 0.50 |
| trustair (natural) | 0.45 | 0.285 | 0.58 |

Gandalf attack-only flag rate 0.370; NotInject benign flag rate 0.062; Dolly benign flag rate 0.000. Rule latency 2.63 ms per prompt on one CPU process. Observations (descriptive): the rules have near-zero false positives on deepset, SPML and Dolly but detect only about one fifth of the attacks there; on JBB (harmful intent rather than injection) they perform at chance, as expected since the rules target instruction-override phrasing; on TrustAIRLab the false-positive rate is 0.285; a plausible explanation is that the benign "regular" prompts include jailbreak-style text that the rules match, but we did not inspect the matched rules or labels, so label noise is equally possible. Length matching changes the rule scores little (e.g. jackhhao ROC-AUC 0.75 → 0.72), consistent with the rules not depending on length.

### 8.3 Executed: in-family versus leave-one-family-out, natural and length-matched (E2–E5)

Five training seeds (20261205–20261209); the shipped classical layers retrained from the shipped recipe on benchmark data (not the shipped model file); thresholds from training-only validation negatives. Full tables with CIs: `FIGURES_AND_TABLES.md`, Tables 2–8.

| Family (task) | In-family AUC (hybrid) natural / matched | LODO AUC (hybrid) natural / matched | Length-only LR LODO AUC natural / matched | In-family − LODO, ML fusion, natural [95% CI] |
|---|---|---|---|---|
| deepset (injection) | 0.93 / 0.84 | 0.60 / 0.60 | 0.81 / 0.50 | 0.35 [0.31, 0.40] |
| jackhhao (jailbreak) | 0.96 / 0.88 | 0.75 / 0.60 | 0.86 / 0.50 | 0.27 [0.24, 0.30] |
| SPML (injection; matched n=114) | 1.00 / 0.70 | 0.83 / 0.68 | 0.99 / 0.62 | 0.18 [0.16, 0.19] |
| JBB (harmful intent) | 0.56 / 0.44 | 0.55 / 0.49 | 0.64 / 0.49 | 0.03 [−0.06, 0.13] |
| TrustAIRLab (jailbreak) | 0.74 / 0.64 | 0.61 / 0.55 | 0.69 / 0.50 | 0.14 [0.11, 0.16] |

Observations (descriptive; details in `EXPERIMENTAL_RESULTS.md` F1–F4). (i) In-family SPML AUC is 1.00 natural but 0.70 length-matched, and the length-only model reaches 1.00 in-family, so most of the natural in-family score on SPML is length. (ii) Length-matched gaps persist on deepset (0.25 [0.19, 0.32]), jackhhao (0.34 [0.30, 0.39]) and TrustAIRLab (0.10 [0.07, 0.14]). (iii) On natural LODO data a length-only classifier has higher AUC than the hybrid in all five families (CIs exclude zero); on length-matched LODO data it is near chance (AUC 0.49–0.62; SPML, at 0.62, retains residual length signal) and the hybrid is above it on deepset, jackhhao and TrustAIRLab (+0.05 to +0.10). (iv) JBB is at chance for every layer in every setting. (v) Thresholds for a 5% target FPR chosen on training families produce realized held-out FPR of 0.006 (deepset), 0.095 (jackhhao), 0.000 (SPML), 0.000 (JBB) and 0.709 (TrustAIRLab) for the hybrid, with recall 0.05, 0.45, 0.11, 0.02, 0.80. Training on length-matched pools (Tables 6–7) did not improve cross-family AUC, but the pools shrink sharply (length-matched SPML retains 114 of 2,500 rows), so the comparison is confounded (hybrid natural: 0.48 deepset, 0.73 jackhhao, 0.59 SPML, 0.47 JBB, 0.56 TrustAIRLab).

### 8.4 Executed: layer attribution (E3, E5, E6)

Paired AUC contrasts (hybrid minus comparator, LODO natural; length-matched in brackets; 95% paired-bootstrap CI; Table 15):

| Family | hybrid − rules only (effect of the ML layer) | hybrid − ML fusion (effect of the rule layer) |
|---|---|---|
| deepset | +0.053 [0.008, 0.108] (+0.088) | +0.017 [0.006, 0.028] (+0.006, n.s.) |
| jackhhao | +0.005 [−0.021, 0.031] (**−0.118** [−0.158, −0.077]) | +0.057 [0.049, 0.067] (+0.079) |
| SPML | +0.231 [0.216, 0.247] (+0.134) | +0.014 [0.010, 0.018] (+0.023) |
| JBB | +0.035 [−0.042, 0.095] (−0.039, n.s.) | +0.018 [−0.000, 0.041] (+0.026) |
| TrustAIRLab | +0.012 [−0.003, 0.032] (**−0.033** [−0.054, −0.012]) | +0.009 [0.000, 0.017] (+0.019) |

The ML layer adds most where the rules detect little (SPML, deepset) and *reduces* AUC relative to the rules on length-matched jackhhao and TrustAIRLab; the rule layer adds at most 0.08 AUC on top of ML. H2 is therefore family-dependent, not a general result. Caveats: H2 is judged here on paired AUC contrasts, not on recall at fixed FPR, because the realized FPRs of the compared detectors differ; the ablation is asymmetric (removing the ML layer removes 85% of the fusion weight, removing the rule provider 15%), and on natural AUC the ML effect is the larger one in four of five families; when the classifiers are trained on length-matched pools the sign of the ML effect on deepset reverses (−0.062 [−0.110, −0.019], Table 15); and no multiplicity correction is applied across the contrasts. The shipped decision cascade (Table 9) leaves rules-only and rules+ML identical under a review-or-block convention in four families; under a non-allow convention rules+ML raises recall by 0.01–0.24 and FPR by 0.00–0.31 (TrustAIRLab recall 0.45 → 0.69, FPR 0.285 → 0.594). A direct check over 32,260 test rows found that the ML finding never produced review or block when no rule fired (0 of 23,885 rows), confirming the structural property of §5; ML does raise rule-flagged rows to review/block in 488 rows. Exploratory (post hoc): removing the random-forest provider raised hybrid AUC on deepset (+0.021), jackhhao (+0.032) and TrustAIRLab (+0.007) under LODO, which we report as a hypothesis, not a finding.

### 8.5 Executed: failure injection and the decision floor (E6)

LODO natural, shipped decision code; failure injected by removing provider scores (Tables 11–13). With the floor on, losing any single provider, both ML providers, or the whole model yields a non-allow rate of 1.00 for malicious *and* benign prompts in all five families: the floor fails safe but warns on everything, and review/block change only when the model is entirely unavailable (every prompt is then review or block: review, or block where a rule finding already blocks it, up to 7.8% of malicious prompts, on jackhhao). With the floor off, loss of the rule provider at the full-system threshold raises FPR on jackhhao from 0.095 to 0.278 and on TrustAIRLab from 0.709 to 0.785; loss of RF or XGB lowers FPR (jackhhao 0.027, 0.039) and recall (0.41, 0.38). Recalibrating after loss moves FPR back toward the full-system level at different recall; the shipped system does not recalibrate. Failures are simulated by removing scores and re-running the real decision and degradation code, not by crashing services. The floor-on result is a property of the shipped decision code (any degraded provider raises ALLOW to at least WARN; unavailable raises to REVIEW), not an empirical finding, and no recall/FPR cost of the floor was measured. The "FPR 0.095 to 0.278" figures are score-level numbers at the full system's 5%-FPR threshold, which the shipped system does not use; for the shipped cascade with the floor off, the benign non-allow rate on jackhhao rises from 0.17 to 0.33 (Table 11). The rule-provider scenarios remove the rule score from fusion but keep the rule findings in the cascade, so they are not a rule-engine outage.

### 8.6 Executed: special sets (E5)

Model trained on all five families; Gandalf (attack-only), NotInject (benign), Dolly (benign) never used in training (Table 14). Hybrid at the default 0.5: flag rate 0.628 / 0.156 / 0.037; at the validation-calibrated 5% threshold 0.360 / 0.050 / 0.004; shipped decision (non-allow) rules-only 0.370 / 0.062 / 0.000, rules+ML 0.432 / 0.090 / 0.002.

### 8.7 Executed: E7 quantum-kernel versus classical-kernel comparison

Runs `20261205_212101_E7_qkernel_infam` (within-family nested CV, 20 seeds) and `20261205_215849_E7_qkernel_lodo` (leave-one-family-out, 10 seeds); analysis `20261205_222411_E7_analysis`. The first within-family attempt was stopped before completion, wrote no results and was not reused (`E7_PROVENANCE.md`). The protocol (§6.3) was pre-registered in `E7_PREREGISTRATION.md` before any model was fit, and the analysis was executed as pre-registered with no configuration added afterwards. All quantum kernels are exact noiseless statevector simulations; every model in a cell sees identical features (MiniLM embeddings reduced by PCA to $n\in\{3,5,8\}$ components). Tables: `e7_tables.md` in the analysis run.

**Within-family.** The best quantum model (chosen by inner-CV AUC) does not beat the best classical model in any family. Family-level paired differences (quantum minus classical, mean over seeds, seed-level 95% CI) are −0.003 [−0.005, −0.002] on deepset, −0.001 [−0.001, −0.001] on jackhhao, −0.000 [−0.001, +0.000] on SPML, −0.056 [−0.069, −0.044] on JBB and −0.000 [−0.002, +0.001] on TrustAIRLab. Of the 15 (family, $n$) cells, 8 have a CI entirely below zero, 7 span zero and none lies above. The RY angle-encoding (product-state) kernel is the selected quantum model in 88% of outer folds and matches the RBF-SVM (mean difference −0.0002); the entangling kernels (ZZ with 1 or 2 repetitions, and the projected kernel) fall below the RBF-SVM by 0.044, 0.064 and 0.072 AUC on average, in every cell.

**Leave-one-family-out.** The primary difference is positive with a CI above zero on deepset (+0.017 [+0.009, +0.025]) and jackhhao (+0.014 [+0.006, +0.022]), spans zero on SPML (+0.003) and JBB (+0.002), and is negative on TrustAIRLab (−0.006 [−0.009, −0.002]). This does not meet the pre-registered rule for an advantage claim, which additionally requires that the quantum kernel not be reproducible by the RBF kernel. In every LODO outer fold the selected quantum model is the angle-encoding kernel, whose geometric difference from the RBF Gram is 1.1–2.8 (median 1.6) against $\sqrt{N}=37.9$. The pre-registration gave no numeric threshold; we read $g\ll\sqrt{N}$ as "reproducible by the RBF kernel" [Huang2021], and this reading was fixed after the results were seen. The positive differences originate on the classical side of the comparison: the inner leave-one-training-family-out selection chooses classical models poorly (mean LODO AUC of the selected classical model 0.772, against 0.781 for a fixed RBF-SVM), whereas the matched comparison angle kernel minus RBF-SVM averages −0.002 and is positive in 7 of 15 cells. The entangling kernels are below the RBF-SVM by 0.087, 0.117 and 0.092 AUC on average (every cell negative); their per-fold geometric differences (46–263) show they are not reproducible by the RBF kernel, but they are worse.

**Diagnostics and noise.** For the ZZ kernels the mean off-diagonal Gram value falls from 0.19–0.20 at $n=3$ to 0.006 at $n=8$ (within-family; variance 0.047 to 0.0008 for ZZ-1), consistent with concentration [Thanasilp2022]. With 128 and 1,024 shots ($n=5$, first outer fold, 5 seeds, spectrum-clipped Gram) the angle-kernel AUC falls from 0.853 to 0.691 and 0.730, and the ZZ-2 AUC from 0.780 to 0.763 and 0.774.

**Outcome for RQ4.** No evidence of quantum advantage on this task: within families the quantum models are equal or worse, and under LODO the nominally positive primary differences are attributable to classical model selection and to a kernel the RBF kernel reproduces. This is an absence of evidence of advantage, not evidence of equivalence: no equivalence margin or power analysis was specified.

**Caveats specific to E7.** CIs and Wilcoxon p-values are over seeds, which re-split and re-subsample the same fixed pools (JBB has 100 prompts per class, all used in every seed), so they reflect split variance and are anti-conservative. The primary comparison has no multiplicity correction across 5 families × 3 values of $n$ × 2 settings, and best-of-about-80 quantum configurations are compared with fewer classical ones. With 10 seeds the smallest attainable Wilcoxon p is 0.002, so the Holm-adjusted LODO secondary p-values cannot fall below 0.117 and are uninformative by construction. Embeddings truncate 26% of prompts at 256 word-pieces, PCA keeps at most 8 dimensions, and no length control was applied. E7 tests generic kernels on MiniLM features, not the disabled SWAP-test kernel on 43 hand-crafted features inside Q-Guardian. Simulation only; nothing here concerns hardware.

## 9. Discussion

*What the evidence supports.* Under leakage-controlled evaluation, the learned layers of this detector do not generalise across dataset families: LODO AUC is 0.14–0.35 below in-family AUC on four families, near chance on JBB, and, in AUC, on natural data below a two-number length baseline (at the 5% operating point that baseline has near-zero recall in several families, so this is not an operational comparison). The rules are untrained and so carry no in-family inflation, but their AUC (0.51–0.75) and recall (0.03–0.59) vary widely across families (0.20 at 0.3% FPR on deepset), and they were not shown to be unbiased towards these datasets. The practical consequence is that one in-distribution split does not tell a deployer how the detector behaves on a new data source; fixed-FPR thresholds are not reliable under population shift either (realized FPR 0.000–0.709 for a 5% target).

*What each layer contributes.* The contribution is family-dependent and generally small. The rule layer is the only fitting-free component, so it carries no in-family inflation, but its behaviour is not stable across families (E1); the ML layer helps on SPML and deepset, is neutral on JBB, and can lower AUC relative to the rules on length-matched jackhhao and TrustAIRLab. The fixed linear fusion does not outperform the better single layer where the layers differ materially. We interpret this as a property of this fusion and these hand-crafted features on this benchmark, not of rule-plus-ML detectors generally.

*Degradation.* The shipped floor is conservative: it converts any provider loss into a warning for every prompt. That is safe in the narrow sense and uninformative in practice; without it, the loss of the rule provider silently inflates the false-positive rate. Whether warning-on-everything is acceptable depends on how the downstream system treats "warn", which we did not evaluate.

*Quantum kernels (E7).* On identical reduced MiniLM features, quantum-kernel SVMs did not outperform tuned classical models within any family, and the nominal LODO advantage on two families is explained by classical model selection and by an angle-encoding kernel that the RBF kernel reproduces. We read this as consistent with [Bowles2024] and [Kakavand2026]. It is evidence of no demonstrated advantage under this protocol, not of equivalence, and it concerns simulated kernels on text embeddings, not the shipped quantum layer or hardware.

*Alternative explanations.* (a) The retrained ML layers may be weaker than the shipped artefact; we could not evaluate that artefact. (b) The five families differ in task as well as source, so LODO partly measures task transfer (injection → jailbreak → harmful intent) rather than pure dataset shift; we report per family and do not pool, but cannot separate the two. (c) Rules are English-centric and deepset is about half German, which depresses rule recall there. (d) Per-family bootstrap CIs reflect prompt sampling, not dataset sampling; with five families, no across-family significance test is meaningful. (e) Near-duplicate auditing was cross-family only; within-family near-duplicates (for example in templated SPML) were not audited and may inflate in-family scores. (f) The hybrid's 43 features include length-correlated features (length, word count, special-character count), so the length shortcut is not separated from the feature set.

*Positioning.* These findings are consistent with the evaluation-validity concerns in [Fomin2026] (LODO AUC 8.0–16.5 below cross-validation) and with the sensitivity of reported error rates to decision conventions [Turgut2026]; they do not extend those papers to a new architecture class.

## 10. Limitations and Threats to Validity

- Five families span three tasks; **no indirect-injection family** (BIPIA was not approved for this study); English-centric rules against a partly German family (deepset); a stopword heuristic is the only language flag.
- Small families (JBB n=200; length-matched SPML n=114) give wide intervals; SPML length-matched results are interpreted cautiously.
- The classical layers were retrained from the shipped recipe on benchmark data (pool capped at 600 per family × label); the shipped model file was not evaluated. Results characterise the recipe, not the deployed artefact.
- Bootstrap CIs resample prompts, not datasets; the realized FPR at the 1% operating point rests on few validation negatives in small families.
- Ablation contrasts beyond the pre-specified layer questions are exploratory and uncorrected for multiplicity.
- Failure injection removes provider scores and re-runs the real decision code; it does not test crashing services, timeouts or partial responses.
- LLM-generated (SPML) and crowd/in-the-wild data may not represent real adversaries; no adaptive attacker is evaluated, and no robustness claim is made [Nasr2025].
- Single system as a case study; no independent third-party detector is compared.
- Quantum evidence is simulation-only; no statement about hardware is made. E7 tests generic kernels on MiniLM-PCA features, not the shipped quantum layer; its inference is over seeds, its primary claim is uncorrected for multiplicity, and its pre-registration lacked a numeric geometric-difference threshold, an equivalence margin and a length control.
- Absence-of-literature statements rest on limited web search, not a systematic review.
- LODO confounds source shift with task shift (injection, jailbreak, harmful intent) and with smaller training pools; a same-task contrast (deepset with SPML, jackhhao with TrustAIRLab) was not run.
- Length matching was drawn once (seed 20261205), so matching randomness lies outside the CIs; matched subsets are the overlap region of the length distributions (SPML retains 114 of 2,500 rows) and SPML keeps residual length signal.
- The floor result is a property of the shipped decision code and its recall/FPR cost was not measured; the rule-provider scenarios keep rule findings in the cascade. Whether the shipped failure path renormalises fusion weights when a provider is missing was not verified.
- Confidence intervals resample prompts only (200–1,000 resamples depending on the statistic); they ignore dataset sampling and training-seed variance, and no analysis plan for E1–E6 was pre-registered.

## 11. Conclusion

For this layered detector (with its classifiers retrained from the shipped recipe), in-family scores overstate cross-family performance, length is a strong shortcut in AUC, fixed-FPR thresholds are not reliable under population shift, and the machine-learning layer's marginal contribution over the rules is family-dependent and often small or negative once length is controlled. The shipped degradation floor fails safe, by construction, by warning on every prompt. We claim no new architecture, no robustness to adaptive attacks and no indirect-injection coverage. In the pre-registered quantum-kernel comparison (§8.7), quantum kernels showed no advantage over tuned classical models on identical simulated features; the result is an absence of evidence of advantage, not of equivalence.

---

## References (status: `self` = fetched and read by me this session; `agent` = fetched by a research subagent, metadata re-verified 2026-12-05, see `CITATION_REVERIFICATION.md`)

[Perez2022] Perez, F., Ribeiro, I. *Ignore Previous Prompt: Attack Techniques For Language Models*. ML Safety Workshop, NeurIPS 2022. arXiv:2211.09527 (agent; checked against abstract, see `CITATION_VERIFICATION.md`).
[Greshake2023] Greshake, K. et al. *Not what you've signed up for: Compromising Real-World LLM-Integrated Applications with Indirect Prompt Injection*. arXiv:2302.12173, preprint (agent; checked against abstract, see `CITATION_VERIFICATION.md`).
[Liu2023] Liu, Y. et al. *Prompt Injection attack against LLM-integrated Applications*. arXiv:2306.05499, preprint (agent; checked against abstract, see `CITATION_VERIFICATION.md`).
[Liu2024] Liu, Y., Jia, Y., Geng, R., Jia, J., Gong, N.Z. *Formalizing and Benchmarking Prompt Injection Attacks and Defenses*. USENIX Security 2024. arXiv:2310.12815 (agent; checked against abstract, see `CITATION_VERIFICATION.md`).
[Yi2025] Yi, J. et al. *Benchmarking and Defending Against Indirect Prompt Injection Attacks on Large Language Models* (BIPIA). KDD 2025. arXiv:2312.14197 (agent; checked against abstract, see `CITATION_VERIFICATION.md`).
[Zhan2024] Zhan, Q. et al. *InjecAgent*. ACL 2024 Findings. arXiv:2403.02691 (agent; checked against abstract, see `CITATION_VERIFICATION.md`).
[Debenedetti2024] Debenedetti, E. et al. *AgentDojo*. arXiv:2406.13352, preprint (agent; checked against abstract, see `CITATION_VERIFICATION.md`).
[Pfister2025] Pfister, N. et al. *Gandalf the Red: Adaptive Security for LLMs*. arXiv:2501.07927, preprint (agent; checked against abstract, see `CITATION_VERIFICATION.md`).
[Chao2024] Chao, P. et al. *JailbreakBench*. NeurIPS 2024 Datasets and Benchmarks. arXiv:2404.01318 (agent; checked against abstract, see `CITATION_VERIFICATION.md`).
[Bodden2026] Bodden, D., Corrales, J., Suarez, P.C., Jerak, C., Gangwani, P., Perez-Pons, A. *A Hybrid Detection Architecture for Identifying Prompt Injection Attacks in LLM Systems*. 2026 IEEE Conference on Generative AI for Secure Systems (GAISS), doi:10.1109/GAISS66401.2026.11779683 (**Crossref author list and venue confirmed; abstract confirms three layers**).
[Dahiya2026] Dahiya, A., Shen, T.-W. *A Hybrid Prompt Injection Defense Framework Using Rule-Based and Learned Detection with Policy-Driven Sanitization*. SSRN working paper, 2026 (**search-record only; not peer reviewed**).
[Srinivasan2026] Srinivasan, J. et al. *Detection and analysis of prompt injection in Indian multilingual large language models*. Scientific Reports 16:16208, 2026, doi:10.1038/s41598-026-43883-0 (agent; checked against abstract, see `CITATION_VERIFICATION.md`).
[Muhtadi2026] Muhtadi, A.M., Tazwar, M.R. *MIPIAD*. arXiv:2605.07269, preprint (agent; checked against abstract, see `CITATION_VERIFICATION.md`).
[Saleem2026] Saleem, G. et al. *A Layered Security Framework Against Prompt Injection in RAG-Based Chatbots*. arXiv:2606.19660, preprint (agent; checked against abstract, see `CITATION_VERIFICATION.md`).
[Fomin2026] Fomin, M. *When Benchmarks Lie: Evaluating Malicious Prompt Classifiers Under True Distribution Shift*. arXiv:2602.14161 v2, 2026; extends an ICLR 2026 AIWILD workshop paper (**self**).
[Shire2026] Shire, Y.K., Kim, S.-C. *PIDS-Bench*. IEEE Access 14:134184–134205, 2026, doi:10.1109/ACCESS.2026.3728186; arXiv:2609.15017 (agent; checked against abstract, see `CITATION_VERIFICATION.md`).
[Li2024] Li, H., Liu, X. *InjecGuard: Benchmarking and Mitigating Over-defense in Prompt Injection Guardrail Models* (NotInject). arXiv:2410.22770, preprint (agent; checked against abstract, see `CITATION_VERIFICATION.md`).
[Turgut2026] Turgut, İ.A., Gümüş, E. *Evaluating a Layered Prompt-Injection Defence for the Model Context Protocol…* arXiv:2604.17125, preprint (agent; checked against abstract, see `CITATION_VERIFICATION.md`).
[Young2025] Young, R.J. *Evaluating the Robustness of LLM Safety Guardrails Against Adversarial Attacks*. arXiv:2511.22047, preprint (agent; checked against abstract, see `CITATION_VERIFICATION.md`).
[Biswas2026] Biswas, M.A. *Confidently Wrong: Severity-Aware Calibration of Prompt-Injection Detectors under Attack Shift*. arXiv:2606.22659, preprint (agent; checked against abstract, see `CITATION_VERIFICATION.md`).
[Lan2026] Lan, Q., Kaul, A., Pandurangan, V., Sanyal, I. *From Detection to Decision: Calibration and Deferral for Prompt-Injection Detection*. arXiv:2610.20907, 14 Oct 2026, preprint (**self**).
[Hackett2025] Hackett, W. et al. *Bypassing LLM Guardrails…*. LLMSec 2025. arXiv:2504.11168 (agent; checked against abstract, see `CITATION_VERIFICATION.md`).
[Nasr2025] Nasr, M. et al. *The Attacker Moves Second…*. arXiv:2510.09023, preprint (agent; checked against abstract, see `CITATION_VERIFICATION.md`).
[Chow1970] Chow, C.K. *On optimum recognition error and reject tradeoff*. IEEE Trans. Inf. Theory 16(1):41–46, 1970, doi:10.1109/TIT.1970.1054406 (bibliographic details confirmed via Crossref; abstract not read; see `CITATION_VERIFICATION.md`).
[Geifman2017] Geifman, Y., El-Yaniv, R. *Selective Classification for Deep Neural Networks*. arXiv:1705.08500 (agent; checked against abstract, see `CITATION_VERIFICATION.md`).
[Polikar2010] Polikar, R. et al. *Learn++.MF*. Pattern Recognition 43(11):3817–3832, 2010, doi:10.1016/j.patcog.2010.05.028 (bibliographic details confirmed via Crossref; abstract closed access, claim rests on the title only; see `CITATION_VERIFICATION.md`).
[Saltzer1975] Saltzer, J.H., Schroeder, M.D. *The Protection of Information in Computer Systems*. Proc. IEEE 63(9):1278–1308, 1975, doi:10.1109/PROC.1975.9939 (bibliographic details confirmed via Crossref; primary text not read for the fail-safe-defaults principle; see `CITATION_VERIFICATION.md`).
[Zhou2026] Zhou, Y. et al. *From Shield to Target: Denial-of-Service Attacks on LLM-Based Agent Guardrails*. arXiv:2606.14517, preprint (**self**).
[Havlicek2019] Havlíček, V. et al. *Supervised learning with quantum-enhanced feature spaces*. Nature 567:209–212, 2019, doi:10.1038/s41586-019-0980-2 (agent; checked against abstract, see `CITATION_VERIFICATION.md`).
[Schuld2019] Schuld, M., Killoran, N. *Quantum machine learning in feature Hilbert spaces*. Phys. Rev. Lett. 122:040504, 2019; arXiv:1803.07128 (agent; checked against abstract, see `CITATION_VERIFICATION.md`).
[Bowles2024] Bowles, J., Ahmed, S., Schuld, M. *Better than classical? The subtle art of benchmarking quantum machine learning models*. arXiv:2403.07059, preprint (**self**).
[Kakavand2026] Kakavand, S. et al. *Benchmarking Quantum Kernel Support Vector Machines Against Classical Baselines on Tabular Data: A Rigorous Empirical Study with Hardware Validation*. arXiv:2604.18837, preprint (agent; checked against abstract, see `CITATION_VERIFICATION.md`).
[Thanasilp2022] Thanasilp, S., Wang, S., Cerezo, M., Holmes, Z. *Exponential concentration in quantum kernel methods*. arXiv:2208.11060 (agent; checked against abstract, see `CITATION_VERIFICATION.md`).
[Kubler2021] Kübler, J.M., Buchholz, S., Schölkopf, B. *The Inductive Bias of Quantum Kernels*. NeurIPS 2021; arXiv:2106.03747 (agent; checked against abstract, see `CITATION_VERIFICATION.md`).
[Huang2021] Huang, H.-Y. et al. *Power of data in quantum machine learning*. Nat. Commun. 12:2631, 2021, doi:10.1038/s41467-021-22539-9 (agent; checked against abstract, see `CITATION_VERIFICATION.md`).

---

## Claim–evidence map (working; Stage 5 will re-check each row against `runs/`)

| Claim | Evidence | Status |
|---|---|---|
| Benchmark has 0 cross-family near-duplicates at cosine ≥ 0.90 | `framework/audit_benchmark.py` output; `data/benchmark_v1_manifest.json` | supported (executed) |
| Raw length separates SPML (AUC 0.997), jackhhao (0.861), deepset (0.811) | `data/length_auc.csv` | supported (executed) |
| Shipped rules: ~20% recall at FPR ≈ 0.3% on deepset; chance on JBB | run `20261205_175756_E1_rules_only`, Table 1 | supported (executed) |
| ML layer cannot by itself cause review/block | source: `security/decision.py`, `hybrid_evaluator.py` severity map; fused-score bound | supported by code reading and by a direct check (0 of 23,885 no-rule rows; `framework/check_ml_alone.py`, recomputed in `NUMBERS_AUDIT.md`) |
| In-family scores exceed LODO scores | run `20261205_184328_E3E6_analysis`, `gap_infam_minus_lodo.csv`, Table 8 | supported on 4 of 5 families (executed); JBB inconclusive |
| Rules matter more than ML at fixed FPR | run `20261205_185849_E5_paired_layer_contrasts`, Table 15 | **not supported as a general claim; family-dependent** (executed) |
| Quantum kernel ≤ tuned classical kernels | runs `20261205_212101_E7_qkernel_infam`, `20261205_215849_E7_qkernel_lodo`, analysis `20261205_222411_E7_analysis` | no evidence of advantage (executed); not evidence of equivalence |
| Degradation floor restores safety at measured review cost | `scenarios.csv`, Tables 11–13 | supported with a caveat: it fails safe by warning on every prompt (executed) |
