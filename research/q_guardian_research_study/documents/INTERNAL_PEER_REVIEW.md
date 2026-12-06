# INTERNAL PEER REVIEW (adversarial) — PAPER_DRAFT.md

Reviewer scope: claims vs evidence, design weaknesses. Point estimates were NOT re-checked (NUMBERS_AUDIT.md covers them); bibliography not re-checked. E7 outcomes not judged. Read: PAPER_DRAFT, EXPERIMENTAL_RESULTS, FIGURES_AND_TABLES (Tables 1-15), S0_S1_REPORT, E7_PREREGISTRATION, NUMBERS_AUDIT, and `analyze_e2e6.py`, `exp02_score.py`, `exp03_length_baseline.py`, `data_utils.py`, `qg_adapter.py`, plus the pinned `decision.py`/`plugin.py`.

## Verdict

The measurements look careful and the draft is candid in §9-10. But the abstract and conclusion claim more than the design supports in four places: (i) "Q-Guardian" results are really a retrained reimplementation; (ii) the degradation result is partly a code identity and partly a mislabelled operating point; (iii) the H2/"layer contribution" answer is judged on a metric the hypothesis did not name, on one training scheme; (iv) "leakage-controlled LODO" measures task shift plus within-family leakage as well as source shift. Major revision. Two items are blocking for the abstract/conclusion wording.

## BLOCKING

**1. Retrained-vs-shipped caveat missing where it matters (Abstract, §1, §8.4, Table 9, §11).** Every E2-E6 number comes from `HybridEvaluator` retrained on <=600 rows per family x label (`exp02_score.py`, CAP=600, 20% val split, library-default n_estimators=50). The abstract says "one open-source detector, Q-Guardian" and "the shipped degraded-detection floor", and never says the classifiers were retrained. Table 9 and §8.4 label the retrained cascade "rules + ML (shipped)". The ML finding is emitted at fused score >= 0.5, so its effect (e.g. TrustAIRLab FPR 0.285 -> 0.594) depends on the calibration of a model the authors fitted. Only E1 and the structural facts concern the shipped artefact.
*Fix:* state "classifiers retrained from the shipped recipe on benchmark data; shipped model file not evaluated" in the abstract and conclusion. Relabel Table 9 "rules + retrained ML". Add one reference run of the shipped pickle on the all-family/special sets (Gandalf, NotInject, Dolly), explicitly flagged "possibly contaminated", to show how far the retrained model is from it. Not verified: whether n_estimators=50 matches the shipped model (`rf_n_estimators`/`xgb_n_estimators` overrides exist).

**2. Degradation/floor result is over-stated and partly mislabelled (Abstract, §8.5, H3, Tables 11-13).**
(a) With the floor on, "non-allow = 1.00 everywhere" is deterministic code: `_apply_degraded_policy` raises ALLOW to WARN whenever a required provider fails, and REVIEW when unavailable. That is a property read from source, not an experimental outcome, so "H3 partly supported", "measurable review cost" and the "Executed" label over-sell it. No recall/FPR trade-off of the floor is actually measured.
(b) "Loss of the rule provider" (`drop_rule`) removes only the rule score from fusion. `analyze_e2e6.py` still feeds the real rule severity counts into `decide_counts` for every scenario. A real rule-engine outage would also remove the findings. The scenario is "rule score missing from fusion", not rule loss.
(c) The abstract's "without it ... jackhhao FPR 0.095 -> 0.278" is the Table 13 score-level number, at a retuned 5%-FPR threshold the shipped system does not have. It has no "floor off" meaning. The shipped-cascade equivalent (Table 11, floor off) is benign non-allow 0.17 -> 0.33. §8.5 and the abstract present the 0.278 as the cost of lacking the floor.
(d) Renormalising weights when a provider is dropped (`fuse` divides by the sum of present weights) is what produces the score inflation (no-rule max 0.70/0.85 = 0.82 becomes up to 1.0). That the shipped failure path renormalises is NOT verified; only the `include_providers` ablation path was checked.
*Fix:* rewrite the abstract sentence ("by construction the floor warns on every prompt; we did not measure its recall/FPR cost"). Quote Table 11 numbers for the floor-off comparison, or keep 0.278 and say "score-level at the 5%-FPR threshold". Rename the scenario "rule score removed". Verify renormalisation in the pinned fusion code. Add one scenario where rule findings are also removed.

## MAJOR

**3. H2/RQ2 judged on the wrong estimand, an asymmetric ablation, one training scheme, no multiplicity control (§3, §8.4, Abstract, Table 15).**
- §3 defines the contribution as recall at fixed FPR and H2 as "removing rules changes recall more than removing ML". The verdict uses AUC. At the stated metric the comparison is not even available, because realized FPRs differ (rules 0.166 vs hybrid 0.709 on TrustAIRLab, Table 2).
- "Remove ML" deletes IF+RF+XGB (85% of weight); "remove rules" deletes one 0.15-weight provider. Effect sizes are not comparable by design. On natural AUC the ML-removal effect is larger in 4 of 5 families, so "family-dependent, not supported" is a softer reading than the numbers allow.
- Table 15 (LODO trained on length-matched pools) shows the sign of the ML effect on deepset flips (+0.053 -> -0.062 [-0.110, -0.019]) and ML lowers AUC vs rules in 4 of 5 families. The abstract quotes only the natural-trained scheme.
- Table 15 says "comparators were fixed in advance"; §8.4 calls the remove-RF contrast post hoc. No pre-registration exists for E1-E6 (grep of the tracker: none). Table 15 has ~120 uncorrected CIs; the abstract picks four.
- Removing RF raises AUC in 5/5 families when trained on matched pools, but in only 3/5 (natural); the draft reports only the latter.
*Fix:* restate H2 in terms of AUC/ΔAUC or report recall at a matched realized FPR. Add a symmetric ablation (equal-weight rules vs ML). Report both training schemes in the abstract claim or drop the "+0.05 deepset" figure. Delete "fixed in advance" unless a timestamped plan exists. State the number of contrasts.

**4. LODO measures more than dataset shift; "leakage-controlled" is too strong (Abstract, RQ1, §6.1, §9).** The in-family minus LODO gap conflates (i) source shift, (ii) task shift (injection/jailbreak/harmful intent, admitted only in §9(b)), (iii) smaller or different training pools, and (iv) within-family leakage. Near-duplicate auditing was cross-family only (char-5-gram cosine >= 0.90); within-family near-duplicates were not audited. SPML is LLM-templated, so in-family AUC 1.00 may include template leakage, not just length. Separately, the cross-family audit would miss paraphrase and translation duplicates (deepset is half German).
*Fix:* add same-task LODO (deepset<->SPML; jackhhao<->TrustAIRLab) as a contrast. Run a within-family near-duplicate check and report in-family AUC after removing such pairs. Soften "leakage-controlled" to "cross-family exact/near-duplicate controlled".

**5. "A length-only classifier beats the hybrid in every family" is an AUC-only statement (Abstract, §8.3, §9, §11).** At the paper's own fixed-FPR operating point the length-only LR has recall 0.00 (deepset, SPML, JBB) and 0.18 (jackhhao) versus the hybrid's 0.05/0.11/0.02/0.45 (Table 2), so it is operationally useless in four families. High AUC only shows the length direction is consistent across families (malicious longer everywhere), a property of how these datasets were built. The hybrid also directly contains `length`, `word_count` and `special_char_count` features (`ml/feature_pipeline.py`), so "length is a shortcut the model avoids/uses" is not separated from the feature set.
*Fix:* say "in AUC" every time. Report the length-feature ablation (hybrid with length-correlated features removed).

**6. Length-matching design: sample size, single draw, selection, residual signal (§8.1, §8.3, Tables 3/5/7).** Matched n: deepset 332/660, jackhhao 528/1240, SPML 114/2500 (4.6%), JBB 152/200, TrustAIRLab 1178/1852. The matching is drawn once (`DATA_SEED`), so matching randomness is outside every CI. Natural vs matched compares different sub-populations (the overlap region), not only "length removed". Residual length signal remains on SPML (length-only AUC 0.62 [0.53, 0.71]), yet §8.3(iii) says "at chance". The matched length-only AUC ~0.50 is true by construction and carries no information. "Training on length-matched pools did not improve cross-family AUC" is confounded by pool shrinkage (SPML contributes 114 rows instead of ~1,200) and by the changed family mix (Tables 6-7 show length-only LR at 0.24 AUC on SPML, i.e. an inverted length signal). "JBB is roughly length-matched" conflicts with its length AUC of 0.65 (LODO length-only CI [0.57, 0.71] excludes 0.5).
*Fix:* repeat matching over >=20 draws and include it in the CI. State the retained fraction in the abstract. Use a size-matched natural subsample as the control for the LM-pool training claim. Say "SPML retains residual length signal".

**7. Fixed-FPR claim is selectively framed and uncontrolled (Abstract, §8.3(v), §9).** The abstract cites only the 71% outcome. The other four families land at 0.000-0.095 (under target). The 71% is on a family where even the length-only LR realizes 0.454 (Table 2) and 0.734 matched (Table 3), which points to a benign-population shift (long "regular" prompts) not specific to the detector. The in-family control (Table 4: realized hybrid FPR 0.050-0.066 for a 5% target) is not reported in the text, nor is the fact that in-family matched tests already drift (SPML 0.498, deepset 0.113). Thresholds come from a random 20% holdout of the pooled training pool, so at the 1% target they rest on ~5 negatives. At the realized operating point the hybrid's recall (deepset 0.05 at 0.006 FPR) is below the untuned rules cascade (0.20 at 0.003), which the discussion does not note. The explanation "TrustAIRLab benign prompts contain jailbreak-style text that rules match" (§8.2) is not traceable to a run (no inspection of matched rule ids or labels was reported); label noise in "regular" prompts is an equally open explanation.
*Fix:* report the whole range (0.000-0.709) in the abstract and add the in-family control. Quantify the TrustAIRLab explanation with rule ids, or hedge. Replace "do not transfer" with "are not reliable under population shift".

**8. Uncertainty quantification covers prompts only (Abstract, §6.4, §9(d), Table 15).** §6.4 says 1,000 bootstrap resamples; AUC CIs use 200 (`B_AUC`) and Table 15 uses 400. 200-resample percentile CIs are coarse in the tails. Seeds are averaged but the CIs ignore training-sample variance (bootstrap holds seed fixed); per-seed SDs exist in the CSV and are not shown. There are five families and no across-family test, yet the abstract writes "(CIs exclude zero)" without the caveat from §9(d) and generalises to "this detector".
*Fix:* use >=1,000 resamples for all CIs and say which. Add seed SDs. Move the §9(d) caveat into the abstract ("per-family, prompt-level CIs").

**9. Discussion contradicts E1 and assumes rule independence (§9, §5).** "The rule layer is the only component whose behaviour is stable across families" conflicts with E1: recall 0.03-0.59, FPR 0.003-0.285, AUC 0.51-0.75 (Table 1). "Generalise by construction (untrained)" is not leakage-free either: the 19 rules were written by the same team, with unknown provenance relative to jackhhao/deepset/Gandalf phrasing ("ignore instructions" is Gandalf's own task name).
*Fix:* say "unfitted, so no in-family inflation, but not shown to be unbiased towards these datasets". Delete "stable".

**10. E7 framing and pre-registration gaps (§1, §6.3, `E7_PREREGISTRATION.md`).**
- Scope: the Q-Guardian quantum component is a SWAP-test kernel on the first 5 of 43 hand features (disabled). E7 tests different kernels on MiniLM-PCA features. Title/Intro ("optional quantum-kernel component") imply the shipped layer is evaluated. The prereg question says "prompt-family classification", which is not the task.
- Decision rule: no numeric criterion for the geometric difference (threshold, regulariser, or comparison to sqrt(N)) and it is measured only against one RBF Gram on the first outer fold; no rule for aggregating across 5 families x n in {3,5,8} x 2 settings.
- Multiplicity: the primary claim has no correction (Holm only for secondaries); ~30 (family, n, setting) cells give a family-wise false-claim risk of order one at one-sided 2.5% each. It is not stated which n is "the" primary.
- Inference unit: 20 seeds x 5 folds on <=800 prompts are not independent; seed-level bootstrap and Wilcoxon over seeds are anti-conservative. The CI should resample prompts/families or use a corrected resampled-CV test.
- Selection asymmetry: best-of ~80 quantum configs (4 kernels x grids) vs best-of fewer classical; grids are matched only for RBF-SVM (the draft's "grids of comparable size" for all classical models overstates the prereg). Winner's-curse selection on 3-fold inner AUC.
- No equivalence margin or power analysis, so "no evidence of advantage" cannot be distinguished from "underpowered"; the headline "classical matches quantum" cannot be claimed.
- No length control, although length is the paper's central confound (SPML length AUC 0.997). Truncation at 256 word-pieces affects 26% overall and certainly more of the long classes (jackhhao, TrustAIRLab); no per-class/family sensitivity analysis. PCA to 3-8 dims may keep mainly length/language/topic variance. Add a full-384-d LR reference anchor, state that PCA is refit within inner folds, and run natural plus length-matched.
- Provenance: the prereg has no hash or external timestamp; a first aborted attempt preceded the relaunch.
*Fix:* amend the prereg before unblinding (it is still running, so record the amendment with date and commit).

## MINOR

**11. Hybrid/ML-fusion/rules usage drifts.** The §8.3 table mixes "hybrid" AUC with an "ML fusion" gap; the abstract's 0.14-0.35 is ML-fusion (hybrid in-family minus LODO is 0.13-0.33). "Rules only" is the rule *score* in §8.3-8.4 (AUC) and the cascade without ML in E1/Table 9. Define three terms once and use suffixes (-score / -cascade).

**12. "0 of 23,885 rows" is an identity, not a finding (Abstract, §8.4).** With rule score 0, fused <= 0.70/0.85 = 0.82 < 0.85 (HIGH threshold), so the count must be 0. §5 says this; the abstract presents it as a measurement. Move to §5 as a derivation.

**13. "Class-balanced sampling" (§6.1)** is a per-(family, label) cap of 600, not balancing (deepset 399 benign vs 261 malicious; TrustAIRLab capped to 600 of 1,239 benign).

**14. [Thanasilp2022] is cited for the geometric difference (§6.3);** that concept is from [Huang2021]. Thanasilp is about concentration.

**15. Reproducibility.** The pinned source, `runs/`, and benchmark are local; no archive or DOI is stated. The embedding model revision/hash and torch version are not in the prereg (only the embeddings' sha256 is in `EXPERIMENTAL_RESULTS.md`). `runs/` cannot be re-run without the pinned tree. The study evaluates the authors' own detector and cannot establish its model-file provenance; say so.

## Could not verify
- That the shipped failure path renormalises weights (item 2d).
- Whether the shipped model's hyperparameters equal the library defaults used in the retrain (item 1).
- That any E1-E6 analysis plan pre-dates the results (no timestamped plan found; item 3).
- Whether the 43 features include other length-proxies beyond `length`, `word_count`, `special_char_count` (full list not inspected).
- E7 behaviour at all.
