# Q-Guardian — Research Feasibility Assessment (Milestone 1)

Date: 2026-12-05. Status: assessment only. **No new experiments have been run for this document and no result below is new.**
Pinned subject: branch `release/main-candidate`, HEAD `914dec0` (read-only; nothing in that worktree was modified).

Evidence labels used throughout: **Implemented** (traced in code) / **Tested** (a test exercises it) / **Demonstrated** (an executed experiment with recorded outputs) / **Hypothesized** / **Planned** / **Unsupported**.

Sources:
- Code trace: `research/PROJECT_TECHNICAL_BASELINE.md` (subagent-written; key claims re-verified by me, listed in §1).
- Literature: `research/LITERATURE_REVIEW_DRAFT.md`, `research/RESEARCH_GAP_CANDIDATES.md` (subagent-written; 4 load-bearing entries re-fetched and confirmed: arXiv 2602.14161, 2610.20907, 2606.14517, 2403.07059. The remaining ~90 entries are NOT yet independently re-verified; entries tagged [S] must not be cited until checked).
- Prior experiments (earlier sessions, in this workspace): `classical_validation_20261204_145307/`, `ml_contribution_audit_20261204_151222/`, `quantum_advantage_20261204_113402/`. These ran on **other revisions** (`e56cb6d`, `2f5ae89`), on author-written prompt sets, and are **pilot evidence only**.

---

## 1. Actual technical architecture

Scan path (`POST /api/v1/analysis/scan`): validation → normalisation → `RuleEngine` (19 substring/regex rules) → one ML detector (`HybridEvaluatorPromptDetector`) running a pickled `HybridEvaluator` on 43 hand-crafted features → four providers (rule-engine 0.15, isolation-forest 0.10, random-forest 0.35, xgboost 0.25) fused by `weighted_voting` → ML emits **at most one finding**, only if fused ≥ 0.5 (LOW <0.65, MEDIUM <0.85, HIGH ≥0.85) → `security/decision.py` severity-count cascade → (empty) policy engine → response with availability state.

Re-verified by me in source: `SCAN_FUSION_STRATEGY = "weighted_voting"` hard-coded (`evaluation/pipeline.py:65`, used at `:718`); shipped `params.json` has `"quantum": false`; QSVM input = `q_x[:, :quantum_feature_count]` with default 5 (`pipeline.py:455`); `angle_encoding.py` contains no entangling gate; decision cascade counts severities (`security/decision.py:156-176`).

| Component | Status |
|---|---|
| Rule engine (19 rules, substring matching; also re-used as a 0.15-weight provider, so a rule hit can count twice) | Implemented + wired |
| RF / XGBoost / IsolationForest on 43 features | Implemented + wired (shipped bundle) |
| Weighted-voting fusion | Implemented + wired (only strategy reachable from scans) |
| Bayesian / stacking / adaptive / confidence fusion | Implemented, unit-tested, **unreachable from any scan** |
| QSVM (SWAP-test fidelity kernel, 5 qubits, angle encoding, simulator) | Implemented; **inert in shipped model** (`quantum:false`); only quantum bundle is stale/unusable |
| Quantum hardware execution | **Unsupported** (no path in code; none run) |
| Availability states + degraded-decision floor (REVIEW/WARN) | Implemented + wired; operator config (`degraded_policy`, `enabled`) has no env/settings wiring |
| Policy engine | Called on every scan, **no policy registered → no-op** |
| `risk/` incl. `risk/explainability`, `response/`, `embeddings/` | Not on the scan path |
| Explanation returned by API | Matched rules, per-provider scores/weights, recomputed fusion only; no attribution |
| Agent-framework adapters | 6 of 7 are `NotImplementedError` stubs |

Answers to the ten baseline questions are in `PROJECT_TECHNICAL_BASELINE.md`. The distinctive part of the system is **engineering (explicit availability reporting, honest provider participation report)**, not detection: detection is a conventional keyword + classical-ML ensemble.

Structural facts that constrain any paper (code-verified by the trace and reproduced in earlier executed pilots):
1. ML can never produce BLOCK/REVIEW on its own (fused ceiling ≈ 0.824 without a rule hit; HIGH needs ≥ 0.85). ML influences decisions only through a synthetic severity finding.
2. `risk_score` is a mean of severity×confidence, so extra low-severity findings dilute it; "confidence" for the ML finding is provider agreement, not a probability.

---

## 2. Five candidate contributions (ranked by defensibility)

| # | Candidate | Verdict |
|---|---|---|
| 1 | **Layer-contribution attribution under leakage/shortcut-controlled evaluation** (what do rules, classical ML and quantum add, at fixed FPR, under leave-one-dataset-out, with length/source controls?) | **Best supported.** Evaluation-validity gap is strongly supported by verified literature; Q-Guardian pilots already show a length shortcut, source/label confounding and ML contributing ~nothing. |
| 2 | **Measured degradation behaviour of a multi-detector pipeline** (drop-one-member, correlated outage, timeout; coverage / recall@fixed-FPR / abstention; fail-closed floor vs none) | Defensible **only as a measurement study**. Concept is classical (Learn++.MF, fail-safe defaults); SCOUT does routing. No peer-reviewed injection-specific study found (absence of search hits only). |
| 3 | **Pre-registered, null-capable quantum-kernel benchmark** for prompt-injection detection (embedding→PCA→n qubits, tuned classical kernels on identical features) | Honest negative-result paper material. No prior application found, but all verified literature predicts no advantage. Do not use "quantum" as a selling point. |
| 4 | Decision-layer information loss / calibration of fused scores (score AUC vs decision-level recall; two decision-to-binary conventions, cf. CASCADE audit 1.51%→11.70% FPR swing) | Supporting analysis, not standalone (overlaps C9 "From Detection to Decision"). |
| 5 | "Hybrid rule+ML detector with policy and explanations" as an architecture | **Rejected as a contribution.** ≥8 published 2025–26 hybrids; Q-Guardian's detector is weak; explanations are rule hits only; explanations can aid evasion (Outeda et al. 2026, [S]-unchecked). |

**Recommendation: 1 as the single central contribution, 2 and 3 as supporting studies within one thread** ("what do the layers contribute, and what happens when they are absent or wrong"), with 4 as analysis. They share one framework, one dataset protocol and one set of baselines; they are not unrelated ideas.

---

## 3. Literature landscape (verified-at-abstract-level; see literature files)

- Attacks/benchmarks: Greshake et al. 2023 (preprint), Liu et al. USENIX Sec 2024, AgentDojo, InjecAgent, BIPIA.
- Detection weaknesses: DataSentinel and its critique (known-answer detection can fail), "The Attacker Moves Second" (adaptive attacks beat 12 defenses), guardrail evasion (Hackett et al. 2025), over-defense (InjecGuard/NotInject).
- Evaluation validity: Fomin 2026 — leave-one-dataset-out AUC 8.0–16.5 points below ordinary CV; datasets identifiable at 96.6% (confirmed by me at the abstract). PIDS-Bench, "Confidently Wrong", CASCADE audit.
- Decisions: Lan et al. 2026 — at a 1% FNR target, gate-reviewer systems escalate >91.8% of inputs (confirmed at abstract).
- Availability: Zhou et al. 2026 — DoS on LLM-based guardrails, up to 148× latency (confirmed at abstract).
- Quantum: Bowles, Ahmed & Schuld 2024 — classical models generally beat 12 quantum models on 160 datasets; entanglement often unnecessary (confirmed); Kakavand et al. 2026 (29 comparisons, none significant — unconfirmed by me); Havlíček 2019; Thanasilp et al. (concentration); Tang (dequantization).
- Competing hybrids: IEEE GAISS 2026, SSRN 2026, Sci. Rep. 2026, MIPIAD, CASCADE, SCOUT. Full texts of two (blocked) still need reading.

## 4. Research gaps the literature supports

| Gap | Strength |
|---|---|
| Hybrid detectors are commonly reported on one in-distribution split; LODO + fixed-FPR + over-defense + decision-convention reporting is rare | Strong (but the *problem* is known; contribution is applying it to layered attribution) |
| Prompt-injection fusion behaviour under member loss/timeout | Weak–moderate (absence of hits; requires full-text checks) |
| Fusion-level (not single-model) calibration under shift | Moderate |
| Quantum kernels on injection data | Factually unexplored; scientifically low prior |

Not gaps: hybrid architecture, policy-driven decisions, rule explanations, "availability-aware" as design novelty.

## 5. Central research question and hypotheses

**RQ (central).** In a layered prompt-injection detector, how much of the measured detection performance is attributable to each layer (rules, classical ML, quantum kernel) once evaluation controls for dataset-source and length shortcuts, uses leave-one-dataset-out splits, and fixes the false-positive rate?

Supporting:
- RQ2. How much layer-level evidence is lost between score and final decision (score-level AUC vs decision-level recall)?
- RQ3. How do coverage, recall at fixed FPR and abstention degrade under single-member loss, correlated outage and timeout, with and without a fail-closed floor?
- RQ4 (pre-registered, null-capable). Does a quantum kernel on identical reduced embedding features outperform tuned classical kernels (RBF, linear, polynomial) under nested CV?

Falsifiable hypotheses (each may be rejected):
- H1. In-distribution F1 overstates LODO performance by a margin exceeding the paired-bootstrap CI; a length-only classifier reaches non-trivial AUC on the current train/test splits. *(Pilot supports a length effect; not yet shown at the pinned revision.)*
- H2. Removing the ML layer changes decision-level recall at fixed FPR by less than the bootstrap CI; removing the rule layer changes it substantially. *(Pilot: rules decide; ML changed 2 of 100 decisions.)*
- H3. Under single-member loss the fused score shifts modestly, but a missing rule layer causes the largest recall loss; the REVIEW floor restores safety at a measured review-rate cost.
- H0-Q. Quantum-kernel AUC equals tuned classical-kernel AUC on identical features (difference CI includes 0). Reported as null if confirmed.

## 6. Required experiments (outline; full design in later deliverables)

1. Re-baseline the pinned revision on a fixed, versioned benchmark (not author-written prompts).
2. Leakage controls: exact + near-duplicate removal across all pools; source-identifiability test; length-only and source-only baselines; length-matched benign/malicious subsets.
3. LODO evaluation across ≥4 dataset families; thresholds chosen on validation folds only; report recall @ FPR ∈ {1%, 5%}, balanced accuracy, PR-AUC, per-category results, both decision→binary conventions.
4. Ablations: rules off / ML off / each provider off / fusion strategy (use only strategies reachable via an offline harness, labelled "not shipped") / policy floor off / quantum on-off.
5. Failure injection: drop-one, drop-two, correlated, timeout (latency injected), corrupted/missing model.
6. Quantum study: embedding→PCA(n∈{3..8})→feature maps (angle, ZZ, Pauli, projected kernel) vs RBF/linear/poly/LR/RF/MLP on identical features; nested CV, ≥20 seeds, shot noise, kernel concentration and geometric-difference diagnostics, wall-time/memory.
7. Operational: latency/throughput/RSS per configuration on one pinned machine.

## 7. Datasets and licensing (from the literature agent's table; **re-verify each card before use**)

| Dataset | Licence per source | Use / concern |
|---|---|---|
| deepset/prompt-injections | apache-2.0 (card is an unfilled template; 662 rows) | In-domain; small; only 162 malicious in current training |
| databricks-dolly-15k | CC BY-SA 3.0 | Benign pool; ShareAlike; **source ≡ label confound** in current training |
| JailbreakBench JBB-Behaviors | MIT (card) | **Harmful-intent requests, not injections** — task mismatch with "injection" claims |
| WildJailbreak | gated; registry lists MIT — **unverified, treat as unknown** | Gated; do not redistribute |
| TrustAIRLab in-the-wild jailbreaks, JailbreakV-28K, mlabonne harmful_behaviors | Unknown | Do not use until licences verified |
| BIPIA | repo MIT; upstream data CC BY-SA 4.0; partial distribution | Indirect injection; usable with attribution |
| HackAPrompt | MIT, gated, uncurated/offensive | Possible, with handling care |
| Tensor Trust data | **no data licence found** | Avoid / ask maintainers |
| xTRam1/safe-guard-prompt-injection | no licence; GPT-3.5-generated | Avoid |
| qualifire/prompt-injections-benchmark | CC BY-NC 4.0, gated | Non-commercial only |
| NotInject (InjecGuard) | to verify | Over-defense evaluation |

Existing repository notice (`docs/release/THIRD_PARTY_DATA_NOTICE.md`) itself flags unverified redistribution of TrustAIR/JailbreakV/harmful_behaviors files. That is a release-team matter; research must not depend on those.

## 8. Missing experimental capabilities

- No benchmark with independently labelled, length- and topic-matched benign counterparts; thin indirect-injection data.
- No research Python environment (system Python 3.13.17 has none of numpy/sklearn/xgboost/qiskit/pennylane/sentence-transformers). Earlier pilots used Python 3.14.6 / scikit-learn 1.9.0 / xgboost 3.3.0; qiskit/pennylane compatibility with 3.13/3.14 is **unchecked**.
- Shipped model provenance is unprovable (its hash matches none of 12 recorded training runs); training must be re-run from versioned splits for any attribution claim.
- No offline harness exposing non-shipped fusion strategies; `experiments/_common.py` loads an uncommitted model path.
- No quantum hardware access or credentials (the code has no hardware path anyway).
- No trained quantum bundle usable by current runtime.
- No unified experiment tracker (planned: experiment ID, source revision, dataset hash, config, seed, model hash, backend, environment, metrics, runtime, status).

## 9. Risks that could make the paper scientifically weak

1. **Single-system case study**: reviewers may see a weak detector measured by its authors. Mitigation: make the protocol and findings system-agnostic; include at least one independent open baseline detector (e.g. a public fine-tuned classifier, licence permitting).
2. **Small data**: 162 malicious training rows, 662 deepset total → wide intervals; many LODO folds will be tiny. Report CIs; avoid per-category claims at n<30.
3. **Task mismatch**: jailbreak/harmful-intent ≠ prompt injection; labels and "external" sets must be mapped honestly.
4. **Novelty**: evaluation-validity argument already exists (Fomin 2026, PIDS-Bench); contribution must be layered-attribution + degradation, not "LODO is better".
5. **Quantum**: all priors say null; a 5-length-feature product-state kernel is classically computable in closed form, so the *existing* implementation cannot support any quantum claim. A fair study needs new features (embeddings) and entangling/projected kernels — which the shipped pipeline cannot reach, so it would run in the separate research framework.
6. **Self-authored stimuli**: earlier pilots used author-written prompts; no headline claim may rest on them.
7. **Stale internal numbers**: the repo's draft paper's headline figures (test AUC 0.931, JBB AUC 0.783) describe the unpublished `arm_d` model; the shipped model is reported at 0.895 / 0.602 by the trace. Existing internal docs (e.g. QV5 "PASS", test counts that disagree) are not evidence.
8. **Moving target**: the release team is still changing the worktree; every result must pin a commit hash.
9. **Literature coverage**: absence-of-hits claims ("first quantum prompt-injection work") need a documented systematic search before any "first" claim.
10. **Adaptive attackers**: any robustness claim without an attacker aware of the fusion rule will be rejected ("The Attacker Moves Second").

## 10. Recommended title (provisional)

"What Do the Layers Contribute? Leakage-Controlled Attribution and Degradation Analysis of Rule, Classical-ML and Quantum-Kernel Components in Prompt-Injection Detection"

(Rejected: "Q-Guardian: A Transparent Hybrid AI Framework…" — promises a detector contribution the evidence does not support.)

## 11. Staged execution plan

| Stage | Output | Gate |
|---|---|---|
| S0 | Pin revision; build isolated research venv (versions recorded); confirm 3.13/3.14 compatibility of qiskit/pennylane | Environment reproducible from lockfile |
| S1 | Dataset acquisition + licence verification + dedup/leakage audit + source-identifiability and length-only baselines | Written dataset card per source |
| S2 | Experiment framework (config-driven, seeds, tracker, result export), validated by reproducing pilot numbers on pilot data | Reproduces prior pilot within tolerance |
| S3 | Pre-registration of H1–H3, H0-Q (analysis plan, metrics, thresholds chosen on validation only) | Frozen before test-set runs |
| S4 | Run detection + ablation + failure-injection experiments | Every number traceable to a tracker row |
| S5 | Quantum study (separate pre-registration) | Null result reported if obtained |
| S6 | Paper draft (results sections filled only from tracker), internal hostile review, revision | Reviewer checklist cleared or limitations stated |

## 12. Decisions needed from the user

1. Accept the recommended re-scoping (central contribution = layer attribution under controlled evaluation; quantum as null-capable ablation; no "hybrid detector" novelty claim)?
2. Authorise downloading public datasets and installing a pinned research venv (network + disk) in `D:\Projects\Quantum\Q_Gaudrail_research`.
3. Gated datasets (WildJailbreak, HackAPrompt) require a Hugging Face token and accepting terms — only the user can do that.
