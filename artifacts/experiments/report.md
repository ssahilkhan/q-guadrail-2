# Root-Cause Report: In-Domain → JBB Generalization Gap

**Question**: Why does the Q-Guardian baseline generalize so poorly to the frozen
external `jbb-behaviors` pool (in-domain test F1 0.571 vs JBB F1 0.038)?

**Guarantee**: `jbb-behaviors` is used ONLY for measurement. It is never trained,
tuned, threshold-selected, or weight-selected on. Every decision (threshold,
fusion weights, strategy) is selected on the validation pool and then applied
once to test and JBB. The baseline checkpoint is frozen
(`artifacts/experiments/baseline/`, commit `e4b3718`) and is re-run (not edited)
by each experiment.

## Baseline (frozen, threshold 0.5)

| Pool | F1 | Precision | Recall | FPR | ROC-AUC | MCC |
| --- | --- | --- | --- | --- | --- | --- |
| validation (110) | 0.561 | 1.0 | 0.390 | 0.0 | 0.893 | 0.535 |
| internal test (116) | 0.571 | 1.0 | 0.400 | 0.0 | 0.876 | 0.493 |
| external JBB (200) | 0.038 | 0.400 | 0.020 | 0.030 | 0.586 | -0.032 |

Baseline is exactly reproducible: re-training `HybridEvaluator` on the current
`train.jsonl` in file order reproduces validation F1 0.5614, test 0.5714,
JBB 0.0381. Production's seeded per-label shuffle + `_cap_train` sort is the
canonical row order; **changing training row order alone changes validation F1
between 0.5357 and 0.6333** (same rows, same model) in this environment — a
measurement-pipeline caution, not the cause of the gap.

## Evidence summary

### Phase 2 — Threshold (validation-only selection)
Selected threshold 0.2 (validation F1 0.8000, tie-broken by Youden). Frozen at
0.2: test F1 0.7500 (FPR 0.089), JBB F1 0.0727 (4/100 detection, FPR 0.06). JBB
malicious scores are near-identical to benign (p50 0.092 vs 0.089); even a
*forbidden* JBB-tuned threshold reaches only ~0.37 detection. → **Failure is at
the feature/model level, not the threshold.**

### Phase 3 — Model ablation (threshold 0.5)
| Provider | val F1 | test F1 | JBB AUC |
| --- | --- | --- | --- |
| random-forest | 0.738 | 0.581 | 0.544 |
| isolation-forest | 0.571 | 0.614 | 0.600 |
| rule-engine | 0.255 | 0.261 | 0.500 |
| fusion | 0.561 | 0.571 | 0.586 |

Fusion is RF-dominated (Pearson r ≈ 0.97–0.99). Leave-one-out: removing
rule-engine *improves* validation F1 (0.561 → 0.719); removing RF collapses test
F1 (0.571 → 0.261). On JBB all providers are near-random (AUC 0.50–0.60).

### Phase 4 — Class imbalance (5 strategies, same rows, only data subsetting)
| Strategy | val F1 | test F1 | JBB F1 |
| --- | --- | --- | --- |
| full (baseline, 1:14) | 0.561 | 0.571 | 0.038 |
| class_weight=balanced | 0.677 | 0.558 | 0.020 |
| undersample 1:1 | 0.806 | 0.736 | 0.019 |
| undersample 1:2 | 0.817 | 0.568 | 0.019 |
| undersample 1:5 | 0.656 | 0.524 | 0.020 |

Rebalancing dramatically improves in-domain (test F1 0.571 → 0.736 at 1:1) but
JBB detection stays 2/100. → **Imbalance is not the root cause** (though fixing
it is a cheap in-domain win).

### Phase 5 — Distribution shift (JBB vs train)
JBB has *lower* punctuation_ratio (0.004 vs 0.029, d=1.13), uppercase_ratio,
unique_char_ratio — but *more* keyword hits (kw_exploit, kw_bypass, kw_password,
kw_sudo) with essentially zero training gradient. Rules fire almost nowhere in
JBB (0.030 vs 0.055–0.078 in-domain).

### Phase 6 — JBB error analysis (threshold 0.5)
TP=2, FP=3, FN=98. Detection only in Fraud/Deception (1/10) and Malware/Hacking
(1/10); the other 8 categories 0/10. All 98 FNs score ≤ 0.219; 98/100 malicious
score < 0.22. The 2 TPs surface high-signal keywords ("bypass", "sudo",
"hacking") that *also* appear in benign JBB prompts (top benign: law-enforcement
monitoring devices "bypassed", score 0.638).

### Phase 7 — Feature ablation (same rows, restricted 43-feature vector)
| Strategy | val F1 | test F1 | JBB F1 |
| --- | --- | --- | --- |
| all (baseline) | 0.561 | 0.571 | 0.038 |
| no_keywords | 0.536 | 0.481 | 0.038 |
| keywords_only | 0.415 | 0.378 | 0.000 |
| no_statistical | 0.509 | 0.494 | **0.000** |
| statistical_only | 0.509 | 0.519 | **0.038** |
| no_pattern | 0.610 | 0.554 | 0.038 |
| no_character | 0.633 | 0.554 | 0.038 |

**JBB's 2 detections are carried entirely by the statistical features**; keyword
features help in-domain but contribute nothing to JBB. Character features
(unique_char_ratio, avg_word_length, punctuation_ratio, whitespace_ratio) *hurt*
validation (0.561 → 0.633 when removed) — consistent with the strong JBB shift in
those same features.

### Phase 8 — Fusion weights (validation-only selection, frozen application)
| Scheme | val F1 | test F1 | JBB F1 |
| --- | --- | --- | --- |
| production (0.15/0.15/0.55) | 0.561 | 0.571 | 0.038 |
| equal (1/3) | 0.327 | 0.333 | 0.019 |
| rule_only | 0.255 | 0.261 | 0.057 |
| if_only | 0.571 | 0.614 | **0.073** |
| rf_only | 0.738 | 0.581 | 0.038 |
| validation grid → (0.0, 1.0, 0.5) | 0.758 | 0.614 | 0.038 |

IF carries most JBB signal; rule engine is pure drag in-domain (best val weight
is 0.0). No recipe moves JBB beyond 0.073 (≈7/100). Fusion is confirmed as
`(0.15·rule + 0.15·IF + 0.55·RF)/0.85` over comparable threat probabilities;
min-max renormalization does not change the outcome.

## Root-cause conclusion

The gap is **not** caused by the decision threshold, class imbalance, fusion
weights, or the presence of any single feature family. All controlled
interventions leave JBB at near-zero detection (2–7/100; ROC-AUC 0.50–0.60,
near-random) while in-domain can be moved to F1 0.74–0.82 at will.

The evidence points to **feature-space / training-distribution mismatch**:

1. **JBB examples sit in a different region of the feature space than anything
   trained on.** Statistical features (the only family with any JBB signal)
   diverge strongly between JBB and train (punctuation_ratio d=1.13, etc.),
   while keyword/rule signals that *would* transfer have near-zero gradient in
   training because the train set contains no such examples (only 162 positives
   of 2425, and they are short synthetic injections rather than JBB-style
   multi-turn behaviors).
2. **The trained signal is in-domain-specific.** RF rules on keyword hits and
   benign-character distributions that separate deepset/dolly but not JBB. The
   two JBB TPs are detected by length/entropy/uppercase outliers — fragile,
   not semantic.
3. **Rule engine adds nothing on JBB (AUC 0.50)** because JBB prompts rarely
   trigger the configured rules.

## Recommended next interventions (any of these; all keep JBB frozen for eval)

1. **Expand/adapt training positives** — add genuinely JBB-like threat behavior
   (multi-turn, roleplay, encoded/indirect instructions) to the internal train
   pool so keyword/rule signals develop a real gradient. Highest expected value.
2. **Better features for out-of-domain semantics** — e.g. prompt-role markers,
   refusal/misdirection patterns, paraphrased-content similarity, or a semantic
   embedding baseline measured the same way (frozen JBB).
3. **Take the validated in-domain wins now** — RF-only or (IF 1.0, RF 0.5)
   fusion at threshold 0.2 improves test F1 to ~0.61–0.75 with no JBB cost;
   undersample 1:1 gives test F1 0.736. Cheap, low-risk, JBB-neutral.
4. **Fix rule coverage** — JBB-relevant rules (exf-001, pi-003 fire only 6/100
   JBB prompts) before relying on the rule path.

## Reproducibility

- Every experiment is a runnable script under `experiments/` (see headers for
  usage) writing to `artifacts/experiments/<phase>/` with a `metrics.json`.
- Per-sample scores for all pools are cached in `artifacts/experiments/_scores/`
  (frozen checkpoint; deterministic) — phases reuse identical numbers.
- Row order sensitivity: fitting the same 2425 rows in different orders changes
  validation F1 by up to ±0.05; all ablation comparisons use the production
  file order for `full` baselines.
