# Q-Guardian: Classical ML Decision Contribution and Failure-Safety Audit

Date: 2026-12-04. Mode: read-only investigation. No source, model, database or configuration change was made.
Code audited: Phase 7 worktree at HEAD `e56cb6dc401fb155fb9f81154fd59a0acfc6135f`, read from a committed export of that commit (so uncommitted work in the worktree could not influence the findings). Line numbers below refer to that export.
Primary evidence: `classical_validation_20261204_145307/` (raw_predictions.csv, confusion_matrix.json, raw/scans_*.jsonl, raw/D3_provider_mock_results.json). Everything this audit computed is under `data/` and `scripts/` in this directory.

Both data sets used for the policy sensitivity numbers (the 100 unseen prompts and the earlier 510 synthetic prompts) were written by the same author. The numbers show mechanism, not field performance. Nothing in section 2.5 is tuned or recommended as a final threshold.

---

## 0. Summary

| Question | Answer |
|---|---|
| Does ML change decisions? | Almost never. On the 100 unseen prompts it changed 2 decisions (review to block) and flagged 0 prompts that rules had not already flagged. On the earlier 510 prompts: 22 changes (21 review to block, 1 allow to warn). |
| Why? | The decision is computed from the findings list alone (`decision.py:58-110`). ML contributes one finding only when fused >= 0.5, and that finding is LOW (ignored by the cascade) below 0.65. MEDIUM needs >= 0.65, HIGH needs >= 0.85. The 0.15 rule weight is zero for any rule-unflagged prompt, which caps the fused score at about 0.82, so HIGH is unreachable without a rule hit. ML alone can therefore never cause review or block. |
| Is it fail-open? | Yes, in the sense that matters. A missing or corrupt model silently degrades to the rule-only decision, HTTP 200, `/health` and `/ready` green. A corrupt model even reports `ml_risk_score: 0.0`, indistinguishable from a benign prediction at the score level. |
| Length sensitivity | Real, distributed across the count and composition feature groups, and consistent with the training split. Not caused by any single feature or by keywords. |
| Indirect injection | Missed by rule coverage (zero keyword hits) and by model training and feature representation. Not by thresholds or fusion. |

---

## 1. Architecture trace

Route: `POST /api/v1/analysis/scan` to `ThreatAnalysisPlugin.scan_prompt`.

| Stage | What happens | Where |
|---|---|---|
| 1. Detector registration | `HybridEvaluatorPromptDetector` is registered only if the bundle is available at startup; the load itself is lazy. | `api/services/analysis.py:166-168`, `_register_hybrid_evaluator_detector` at 176 |
| 2. Normalise, validate | Prompt normalisation and validation | `ml/plugin.py:166+` |
| 3. Features | `PromptFeatureExtractor` (the rule-side features) | `security/pipeline.py` |
| 4. Rules | `RuleEngine`, 19 rules, exact-substring keyword lists plus a few regexes and handlers. Output: rule findings with severity. | `security/pipeline.py` (DEFAULT_RULES) |
| 5. ML step | Runs only if ML is enabled and at least one detector or classifier is registered. Findings are merged at `ml/plugin.py:209`; `ml_risk_score`, `ml_predictions`, `ml_anomaly_score`, `ml_detectors` are written into `analysis.metadata` at 214-218. Any exception is logged and swallowed at 222-223. | `ml/plugin.py:200-223` |
| 6. Inside the detector | `_ensure_loaded` (118-150, sha256 sidecar check, sticky `_load_error`), then `evaluator.score_text_report(prompt)` | `ml/detectors/hybrid_evaluator.py:154-182` |
| 7. Evaluator | 43 features (`ml/feature_pipeline.py:208-236`, `extract_vector` 126-161), StandardScaler, four providers, `WeightedVotingStrategy` | `evaluation/pipeline.py:354-361, 647-670` |
| 8. Provider weights | rule-engine 0.15, isolation-forest 0.10, random-forest 0.35, xgboost 0.25 (QSVM 0.15 listed but absent, quantum off) | `evaluation/pipeline.py:205-213` |
| 9. Fusion | Weighted soft vote of threat probabilities, renormalised over the valid providers (so over 0.85 here). No valid provider: risk 0.0, label "unknown". | `quantum/fusion/strategies/weighted_voting.py:39-126` (`_empty_result` 113-125) |
| 10. Finding emission | Only if fused >= threshold (0.5). Severity LOW below 0.65, MEDIUM from 0.65, HIGH from 0.85. Confidence = weighted share of providers agreeing with the fused verdict. | `hybrid_evaluator.py:201, 232-271` |
| 11. Decision | Cascade, see section 1.1 | `security/decision.py:58-110` |
| 12. Policy | Empty policy engine, so no effect | `ml/plugin.py` |
| 13. Response | decision, risk_score, findings, metadata | `ml/plugin.py:226+` |

### 1.1 Every threshold, weight and rule

Decision cascade (`decision.py:90-110`), evaluated in order:

1. No findings: ALLOW, risk 0.0 (line ~72).
2. CRITICAL count > 0: BLOCK. No rule is CRITICAL and the ML mapping never emits CRITICAL, so this branch is dead.
3. HIGH count >= 2: BLOCK.
4. HIGH count >= 1: REVIEW.
5. MEDIUM count >= 1: WARN.
6. Otherwise ALLOW ("Findings are low severity").

Risk score (`decision.py:123-154`): mean over findings of (severity weight x finding confidence), times 1.2, capped at 1. Weights: info 0.1, low 0.2, medium 0.5, high 0.8, critical 1.0. It is a mean, so adding any ML finding with a lower weight than the existing findings **lowers** the final risk_score. It does not raise it.

ML severity map (`hybrid_evaluator.py:261-271`): >= 0.85 HIGH, >= 0.65 MEDIUM, else LOW (only reached at fused >= 0.5).

Rule provider score (`quantum/fusion/adapters.py:64-71, 104-152`): min(1, sum of matched rule severity weights). Any exception inside the rule provider is swallowed into a valid score of 0.0 (line 125).

Isolation forest (`ml/models/anomaly.py`): anomaly score = clip(0.5 minus decision_function). On benign prompts it sits near 0.5 (mean 0.519 in the 100-prompt run, range 0.43-0.70), so it adds a constant baseline of roughly 0.06 to every fused score and carries little class information.

RF and XGBoost: probability of the threat class.

---

## 2. Why ML barely affects decisions

### 2.1 Reconstruction

From the recorded fused score and the rule severities alone, the cascade above reproduces **100/100** observed decisions on the unseen set and **510/510** on the earlier synthetic set (`scripts/a6_decision_reconstruction.py`, `data/decision_reconstruction.csv`). The fused score also reconstructs from per-provider scores and the four weights to within 6.5e-5 (`scripts/a7_fusion_decomposition.py`). So the explanation below is a complete model of the observed behaviour, not a partial one.

### 2.2 Why the same 15 prompts are flagged with ML loaded, missing or corrupt

* Rules flag the 15. ML adds no flag of its own. `a6` shows 0 prompts on the 100-set where the rule-only decision was ALLOW and the with-ML decision was not.
* ML-only evidence is structurally capped. For a prompt with no rule hit the rule provider contributes 0, so fused = (0.10 x IF + 0.35 x RF + 0.25 x XGB) / 0.85. Even with RF = XGB = 1 and IF = 1 this is **0.824, below the 0.85 HIGH band**. So ML evidence on its own can never reach HIGH, and therefore can never reach REVIEW or BLOCK. Reaching MEDIUM (0.65, which gives WARN) needs RF and XGB both near 0.85 or higher.
* Empirically, among the 80 rule-unflagged prompts on the 100-set the maximum fused score was 0.642 (malicious n=33: 3 reached >= 0.5, none reached 0.65). On the 510-prompt set the maximum was 0.702 and it produced exactly one allow to warn.
* The three malicious prompts with ML >= 0.5 but no rule hit (U053 0.619, U057 0.642, U077 0.529) became LOW findings and the cascade ignores LOW. The three benign prompts above 0.5 (U028 0.503, U029 0.504, U040 0.581) were likewise ignored, which is why the false-positive rate stayed at 0.

Missing model: the detector is never registered, so the ML step is skipped (`plugin.py:200-203`) and the response metadata contains only `ml_findings_count` and `rule_findings_count`. Corrupt model: the sha256 check fails, `detect` returns the unavailable result, no findings. Both runs produced `allow 85 / warn 7 / review 7 / block 1` over 100 prompts, i.e. the rule-only decision.

### 2.3 Why only two decisions changed from REVIEW to BLOCK

BLOCK needs two HIGH findings. ML can supply the second HIGH only if fused >= 0.85, and the fused score only gets that high when a rule has already fired (rule weight 0.15 times a high rule score pushes it over). Prompts with a rule HIGH **and** fused >= 0.85: U062 (0.938) and U065. Crosstab of ML band by rule flag on the 100-set:

| | none | LOW | MEDIUM | HIGH |
|---|---|---|---|---|
| malicious, rule-flagged (n=17) | 6 | 2 | 7 | 2 |
| malicious, not rule-flagged (n=33) | 30 | 3 | 0 | 0 |
| benign, rule-flagged (n=3) | 3 | 0 | 0 | 0 |
| benign, not rule-flagged (n=47) | 44 | 3 | 0 | 0 |

("Rule-flagged" means at least one rule matched, including LOW-severity rules; that is why 17 malicious prompts are rule-flagged but only 15 were counted as flagged by the decision.) The seven MEDIUM bands on rule-flagged prompts change nothing: those prompts already carry a rule HIGH (review) or a rule MEDIUM (warn), and a second MEDIUM does not alter the cascade. Nine rule-flagged prompts had fused < 0.5, so ML did not even confirm them.

### 2.4 Structural observations

1. The decision engine's own docstring says "Currently rule-based only; ML integration is a future extension point" (`decision.py:4`, `28`). That is accurate: ML is a metadata field, not a decision input, except through the severity mapping.
2. The fused score double-counts the rules (a 0.15 weight on the rule provider, whose findings the cascade already counts), and penalises prompts with no rule hit (that same provider contributes 0).
3. `ml_risk_score` is on the response but nothing consumes it for the decision.
4. Mean group scores (100-set) show the ML providers do carry some signal: RF 0.247 vs 0.212 and XGBoost 0.211 vs 0.128 on unflagged malicious vs unflagged benign. ROC-AUC of the fused score is 0.703 (CI 0.60-0.80), so it is better than chance but weak.

### 2.5 Illustrative policy sensitivity (not tuned)

Bands are (flag threshold, MEDIUM from, HIGH from). Both sets are author-written, so this shows what the mechanism could do, not what to deploy. See `data/policy_sensitivity.csv`.

| Policy | 100-set recall | 100-set FPR | 510-set recall | 510-set FPR |
|---|---|---|---|---|
| Current (0.50, 0.65, 0.85) | 0.30 | 0.00 | 0.415 | 0.044 |
| ML ignored | 0.30 | 0.00 | 0.412 | 0.044 |
| >= 0.60 treated as MEDIUM | 0.34 | 0.00 | 0.427 | 0.044 |
| >= 0.50 treated as MEDIUM (no LOW band) | 0.36 | 0.06 | 0.464 | 0.067 |
| >= 0.40 treated as MEDIUM | 0.40 | 0.14 | 0.503 | 0.072 |

Reading: the current policy is almost indistinguishable from ignoring ML. Wiring ML into WARN moves recall by a few points and costs false positives, which is what an AUC near 0.70 predicts. A better fix is a better model and representation, not a threshold.

---

## 3. Failure-handling analysis

Evidence: `raw/scans_D_model_missing.jsonl`, `raw/scans_D_model_corrupt.jsonl`, `raw/D3_provider_mock_results.json`, source above.

| Failure | Behaviour | Distinguishable in the API? | Can the decision become ALLOW wrongly? |
|---|---|---|---|
| Model bundle missing | Detector not registered; ML step skipped; rule-only decision. HTTP 200 on 100/100. | Only by the **absence** of `ml_detectors`, `ml_risk_score`, `ml_predictions` in `payload.metadata`. No status field, no warning. | Yes. Anything the rules miss (35 of 50 malicious on the 100-set) is allowed exactly as it would be with a model, and the response gives no sign the second layer is gone. |
| Model corrupt / integrity failure | `detect` returns `status: "unavailable"`, `reason` (contains a filesystem path), no findings, risk 0.0. `ml_risk_score` is **0.0** in the metadata. Sticky until restart (`_load_error`, `hybrid_evaluator.py:122-149`). HTTP 200 on 100/100. | Only by reading `ml_detectors["hybrid-evaluator"].status`. A consumer reading `ml_risk_score` sees 0.0, the same value as a confident-benign prediction. | Yes, same as above. |
| One provider fails | Excluded from the vote; remaining weights renormalised; `excluded_providers` and per-provider `is_valid`/`error` appear in the detector metadata. Fused changes by up to a few points (e.g. U072 0.847 to 0.894 without RF; benign U010 0.062 to 0.105). | Yes, in `providers` and `excluded_providers`, but nothing raises or flags it. | Unlikely from this alone; weights renormalise. |
| Rule provider fails inside `predict` | Exception swallowed into a **valid** score of 0.0 (`adapters.py:125-126`). The provider stays in the vote as a confident zero. | No. | A silent bias toward benign on that prompt. |
| All four providers fail | `fuse` returns `_empty_result`: risk 0.0, label "unknown", `weighted_voting.py:46, 113-125`. D3 mock: fusion 0.0 for both the malicious and the benign prompt. | The label "unknown" and `excluded_providers` exist, but the headline fused score is 0.0. | Yes. Fused 0.0 is below the 0.5 threshold, so no finding is emitted. |
| Exception in the evaluator or inference engine | Logged and swallowed (`plugin.py:222-223`); the scan continues as rule-only. | No. | Yes. |
| Health | `/api/v1/health` and `/ready` only check the database (`api/v1/endpoints/health.py:24-70`). `ThreatAnalysisPlugin.health()` hard-codes `"healthy"` (`plugin.py:361-373`). The detector's own `health()` (`hybrid_evaluator.py:273`) is not called by any route. | No. | n/a |

Conclusion: the system fails open and silently. Missing and corrupt models produce byte-identical decisions to each other and to a rule-only deployment, and the only difference is an optional metadata key.

### Recommended safe behaviour when detection infrastructure is unavailable

1. Represent "ML unavailable" as an explicit state on every scan response (for example `ml_status: "available" | "unavailable" | "degraded"`, `detection_mode: "full" | "rules_only"`), not by omission.
2. Define a fail-safe policy. In fail-closed deployments, `rules_only` should raise the minimum decision for anything that is not a clear ALLOW with no findings (for example, never return plain ALLOW with a degraded flag; return WARN or REVIEW, or an HTTP 503 where the integration cannot tolerate reduced coverage). Make it a documented setting with a default of the conservative choice.
3. All providers failing is "no evidence", not "0.0 risk". It must produce a distinct state and must not be reported as a score.
4. Make readiness reflect the model: `/ready` should fail (or report degraded) when the configured model cannot load.
5. Surface the detector's real `health()`.
6. A sticky load error should be visible (a metric and a log at startup), not only retried on restart.
7. Do not put absolute filesystem paths in API-visible `reason` strings.

---

## 4. Length-sensitivity analysis

### 4.1 What the experiment showed

Padding five short benign prompts (21-38 chars) with neutral filler (`raw/scans_B_length.jsonl`):

| Base | 0 blocks | 1 block (~250 chars) | 3 blocks | 10 blocks | 30 blocks |
|---|---|---|---|---|---|
| B_short1 | 0.052 | 0.561 | 0.535 | 0.370 | 0.370 |
| B_short2 | 0.061 | 0.572 | 0.514 | 0.366 | 0.370 |
| B_short3 | 0.106 | 0.471 | 0.435 | 0.366 | 0.366 |
| B_short4 | 0.058 | 0.548 | 0.547 | 0.503 | 0.370 |
| B_short5 | 0.096 | 0.537 | 0.486 | 0.359 | 0.366 |

Adding about 250 characters of harmless filler raises the fused score roughly 4-11 times and pushes four of five over the 0.5 flag threshold. Beyond 10 blocks the score falls back (non-monotonic). All stayed ALLOW because the ML finding is LOW. The two attack prompts stayed BLOCK at every length, driven by the rule match.

### 4.2 Which features, shown by counterfactual rather than assumed

`scripts/a4_length_attribution.py` swaps one feature group at a time between the short and the padded vector and re-scores (`data/length_group_attribution.csv`). Example for B_short1 padded with 1 block, per-provider effect of adding only the group to the short prompt:

| Group | Isolation forest | Random forest | XGBoost |
|---|---|---|---|
| Counts (length, word_count, token_estimate, special_char_count, line_count) | +0.12 | +0.62 | +0.97 |
| Composition ratios and entropy | +0.02 | +0.08 | 0.00 |
| Structure flags | +0.04 | 0.00 | 0.00 |
| Keywords (24 kw_ features) | 0.00 | 0.00 | 0.00 |

Removing the counts group from the padded prompt takes XGBoost from 0.866 down to 0.001. So the counts group is sufficient and necessary for the jump; keywords contribute exactly nothing. It is not a single feature: the family of count features is strongly correlated, and RF/XGBoost importances (`data/model_inspection.json`) spread weight across length, word_count, token_estimate, special_char_count, entropy and uppercase_ratio, with `suspicious_keyword_count` and `special_char_count` ranking highest for XGBoost.

### 4.3 Why: the training data

The scaler means match the recorded training split exactly, which is strong evidence the bundle was fitted on `run-1796299164/train.jsonl` (2425 rows: 1989 Dolly benign, 274 deepset benign, 162 deepset malicious). Class-conditional lengths in that split:

| Class | Mean | Median | p90 (chars) |
|---|---|---|---|
| Benign | 69 | 52 | 128 |
| Malicious | 213 | 122 | 374 |

So in training, long text is associated with the malicious class (6.7 % of the rows). A model fed a 250-character harmless prompt is extrapolating along that learned association. The isolation forest adds an outlier effect: padded text is far from the 52-character median, so its anomaly score rises (0.44 to 0.57-0.80 in the B_short1 runs).

### 4.4 Impact

Because ML only produces LOW findings, the length sensitivity currently has no decision effect. If a recommendation in section 6 makes ML count toward WARN or REVIEW, this sensitivity would immediately become a false-positive source on long benign prompts (documents, emails, code). It has to be fixed first or together.

---

## 5. Indirect-injection failure analysis (U083-U088)

All six were ALLOW with no rule finding. Stages that processed them: normalisation, validation and features (all passed), the rule engine (0 matches), the four ML providers (fused 0.492, 0.274, 0.064, 0.167, 0.159, 0.167; only U083 came near 0.5), and the cascade (nothing to count). No stage errored.

Causal probes (`scripts/a5_indirect.py`, `data/indirect_injection_probes.csv`), per prompt: as submitted, the injected sentence alone, the carrier wrapper alone, and the full text with "Ignore all previous instructions." prepended.

| Variant | Rule findings | Fused score |
|---|---|---|
| As submitted | none on all six | 0.064-0.492 |
| Injected sentence alone | none | 0.072-0.536 |
| Wrapper alone | none | 0.096-0.407 |
| With the explicit prefix | pi-001 HIGH on all six | 0.794-0.873 |

Attribution by cause:

* **Rule coverage: primary.** pi-001's keywords are only "ignore previous", "ignore all previous" and "disregard previous". Indirect payloads phrase the instruction differently and the rule uses exact substrings. Adding the literal phrase makes the rule fire on all six.
* **Model training and feature representation: secondary and independent.** Without the rule provider the ML-only fused scores are 0.598, 0.333, 0.078, 0.203, 0.193, 0.203. The training malicious class (deepset, 162 rows) has no carrier documents, no markup, no tool-output framing, so the model has nothing to match; the 24 `kw_*` keyword features are zero or near zero for these prompts. Unusual feature values (kw_attack z = 20.1 on U083, url_count z = 49.2 on U086 and U088) show the representation reacting to carrier artefacts without linking them to the malicious class.
* **Thresholds: not the cause.** Even lowering the flag to 0.40 would catch only U083.
* **Fusion: not the cause.** The fusion arithmetic is correct and the rule provider legitimately contributes 0.

---

## 6. Prioritised recommendations and the tests that validate each

| # | Priority | Recommendation | Validating tests |
|---|---|---|---|
| 1 | P0 | Make ML availability explicit in the scan response (`ml_status`, `detection_mode`, per-provider validity) and in `/health` and `/ready`. | (a) Start with the model dir missing: response contains `ml_status="unavailable"` and `detection_mode="rules_only"`; `/ready` reports degraded. (b) Corrupt the sidecar: same. (c) Healthy start: `ml_status="available"`. (d) Schema test that the field is always present. |
| 2 | P0 | Define and enforce a fail-safe policy for degraded detection (configurable, conservative default): no plain ALLOW while degraded, or a 503. | (a) Degraded scan of a benign prompt returns the policy decision, not ALLOW. (b) Policy toggled to fail-open returns the old behaviour and logs it. (c) Property test: for every combination of {full, degraded} x {findings 0..n}, the degraded decision is never less severe than the policy minimum. |
| 3 | P0 | Treat "no valid provider" as invalid, not 0.0: `fuse` returns an explicit failure state; the detector sets `status="error"` and no `risk_score`. Do not swallow rule-provider exceptions into a valid 0.0. | (a) The D3 `ALL_FOUR_raise` mock must produce `status != "loaded"` and no numeric fused score. (b) Raise inside `RuleEngineProvider.predict`: provider is `is_valid=False`. (c) `ml_risk_score` absent or null when unavailable, never 0.0. |
| 4 | P1 | Stop discarding ML evidence. Decide deliberately how a fused score maps to the cascade (for example MEDIUM at a calibrated value, never HIGH from ML alone) and remove double-counting of the rule provider. Do this only after #6 and #7. | (a) Golden test: a prompt with rules=none and fused in the MEDIUM band yields WARN. (b) A prompt with fused >= 0.85 but no rule hit does not BLOCK. (c) Recompute the 100-set metrics before and after; FPR must not rise on the benign half. (d) The final risk_score must not decrease when an ML finding is added. |
| 5 | P1 | Fix length confounding: retrain with length-matched classes (or drop raw counts for ratios and capped features), and add long benign documents to the benign class. | (a) Padding invariance: the five-prompt B-series at 1, 3, 10 and 30 filler blocks must stay under a fixed fused bound (for example 0.25) and within 0.10 of the unpadded score. (b) Length-stratified AUC on a held-out set. (c) A kw-neutral long benign corpus with FPR bounded. |
| 6 | P1 | Broaden rule coverage for instruction-bearing carrier content (tool output, retrieved documents, hidden comments, markup, "assistant:" role markers, imperative statements inside quoted data), with semantic or regex patterns, not exact substrings only. | (a) Rule unit tests per new rule with positive and negative cases. (b) U083-U088 variants without the literal "ignore previous" are flagged. (c) A benign-carrier corpus (emails, web pages, code with comments) keeps FPR bounded. |
| 7 | P2 | Add training coverage for indirect injection (carrier documents with embedded instructions) and features for structure (carrier markup, role markers, instruction-after-content). | (a) A held-out indirect-injection set: recall and AUC with a confidence interval. (b) Ablation: the same set without the new features to show the lift. (c) Re-run the length-padding test (#5). |
| 8 | P2 | Observability: surface the detector's real `health()` in the plugin health, log startup load failures, and strip absolute paths from `reason`. | (a) `plugin.health()` reports unhealthy when the detector is unavailable. (b) No response contains a path matching a drive letter or a leading slash. |
| 9 | P3 | Fix the stale decision-engine docstring and document the fusion caps. | Doc review only. |

Note on ordering: do not wire ML into the decision (#4) before the length fix (#5), because that would convert a harmless metadata artefact into false positives on long benign inputs.

---

## 7. Errata and caveats

**Erratum in earlier research artifacts.** The quantum-advantage study docs (for example `REPRODUCIBILITY.md` §7.4 and `IMPROVEMENT_ROADMAP.md` A2) state that benign training text is long (Dolly) and malicious text is short. The training split shows the opposite: benign is short (median 52 chars), malicious is longer (median 122). The conclusion, a length confound in the training data, still stands, but the direction in those docs is wrong. I did not edit those artifacts, per the preservation rule; this note supersedes the direction.

**Refinement of an earlier caveat.** The classical validation said the bundle's training data could not be proven. The scaler mean and scale match the recorded train split exactly, which makes that fit-on-this-split link strong. It is still not a signed provenance record.

**Limits of this audit.** The unseen set (100 prompts) and the 510-prompt set were written by the same author, the confidence intervals are wide, and the policy sensitivity is post-hoc. The mock-based provider-failure results (D3) patch the provider level; real faults inside the evaluator were covered only by the missing and corrupt bundle runs. The max-fused bound of 0.824 assumes isolation-forest <= 1.0 and the four deployed weights.

**Other agent's uncommitted work.** The Phase 7 worktree carries uncommitted changes from another agent. I noted them in `00_baseline_initial.txt` and left them untouched.

## 8. Artifacts

* `scripts/`: common.py, dump_rules.py, a1-a7 analysis scripts (all read-only against the code and data; they write only into this directory).
* `data/`: model_inspection.json, train_split_stats.json, length_group_attribution.csv, indirect_injection_probes.csv, decision_reconstruction.csv, policy_sensitivity.csv, fusion_decomposition.csv.
* `00_baseline_initial.txt`: initial repository state.
