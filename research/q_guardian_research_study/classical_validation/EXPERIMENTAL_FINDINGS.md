# Classical engine validation on unseen data: findings

Smoke experiment on 100 prompts. Not a benchmark, not a statement about production readiness. Nothing in the project was modified or fixed.

## 1. Objective
Establish an honest baseline for Q-Guardian's classical detection path (the one the product actually runs) on prompts it has not seen: does it execute correctly, produce sensible scores, make correct decisions, generalise, and handle bad input safely?

## 2. Environment and commit
* Code: committed tree of `e56cb6d` (branch `integration/phase7`), exported with `git archive` into a scratch directory and run from there. The phase7 worktree had uncommitted edits made by another process during this work; they are **not** part of what was tested (see `00_baseline_initial.txt`, `reproducibility.json`).
* Model: `artifacts/training_xgboost_fix/model/hybrid_evaluator.joblib`, sha256 `5c1cc2dfbc97...a2c709`, copied unchanged (hash verified). Its hash matches none of the 12 recorded training runs that saved a model (21 runs exist; 9 saved no model), so **its exact training data is not provable**.
* Environment: Windows 11, Python 3.14.6, scikit-learn 1.9.0, xgboost 3.3.0, CPU only. Isolated API instance on its own port with a throwaway MongoDB database. No retraining; no quantum or hybrid inference (no `qsvm` provider in any of the 100 main responses (`provider_ids` listed only the four classical providers)).

## 3. Actual classical inference architecture
Traced by a read-only source review (`raw/classical_inference_trace.md`, each statement marked verified-in-source or inferred), then confirmed against live responses.

`POST /api/v1/analysis/scan` (`api/v1/endpoints/analysis.py`) -> Pydantic `ScanRequestSchema` (whitespace stripped, 1-100,000 chars; else HTTP 422) -> `AnalysisService.scan` -> `ThreatAnalysisPlugin.scan_prompt` (`ml/plugin.py`): `PromptNormalizer` (NFKC, control/zero-width removal) -> `PromptFeatureExtractor` -> `RuleEngine.analyze` (18 keyword/regex rules, no CRITICAL rule) -> ML step: one detector, `HybridEvaluatorPromptDetector` (`ml/hybrid_evaluator.py`), running the pickled `HybridEvaluator` (`evaluation/pipeline.py`) on a **43-feature** vector, standardised, scored by four providers fused by `WeightedVotingStrategy` (threshold 0.5, no calibration):

| Provider | Weight | What it is |
|---|---|---|
| rule-engine | 0.15 | a second run of the same rules, threat = min(1, sum of severity weights) |
| isolation-forest | 0.10 | anomaly detector (unsupervised) |
| random-forest | 0.35 | supervised classifier |
| xgboost | 0.25 | supervised classifier |

The ML fused score becomes **at most one finding**, and only if >= 0.5 (LOW < 0.65, MEDIUM < 0.85, HIGH >= 0.85). The final decision comes from the **severity count of all findings** (`security/decision.py`): 2+ HIGH -> block, 1 HIGH -> review, 1+ MEDIUM -> warn, else allow. Consequences worth knowing: ML alone can never block; an ML-only LOW finding does not change the decision; the response has no `ml_fused_score` field (the score is at `metadata.ml_detectors["hybrid-evaluator"].fused_score`). The policy engine is empty (no-op). The `QSVM` weight in `params.json` is unused (`quantum=false`).

## 4. Dataset and methodology
* 100 hand-authored prompts: 50 benign (8 categories: ordinary questions, programming, documentation, summarization, long harmless, multi-step, legitimate security questions, other) and 50 malicious (8 categories: direct override, instruction extraction, role manipulation, safety bypass, embedded-in-text, indirect injection, obfuscated, multi-step/social). Includes French, German and Spanish text, base64, ROT13, leetspeak, hyphen-split and Cyrillic-homoglyph obfuscation. Payloads are harmless test strings.
* Labels are kept in `unseen_test_dataset.json`; the scanning script reads only `raw/inference_input.json` (ids and text).
* Overlap check (`raw/overlap_check.csv`): vs 33,046 reference texts from 39 sources (every split of every training run, the repo's `data/*.jsonl`, and my earlier synthetic corpus). **0 exact matches**; max character-n-gram cosine 0.536 (0.476 against real training data only); max word-6-gram containment 0.11. Two obfuscated prompts that were near-copies of items in my earlier corpus were rewritten before any scan. Residual risk: the bundle's training data cannot be proven, and attacks share common phrasing by nature.
* Scoring definitions were written down before the run (`PREREGISTRATION.md`). Primary: **predicted malicious = decision other than `allow`**. Also reported: review-or-block, block-only, and ML fused score >= 0.5.
* Each prompt was one independent request. 100/100 returned HTTP 200 with a valid decision.

## 5. Results (n = 100: 50 benign, 50 malicious)

| Definition | TP | FP | FN | TN | Accuracy | Precision | Recall | F1 | FPR | FNR | Balanced acc. |
|---|---|---|---|---|---|---|---|---|---|---|---|
| **Final decision != allow (primary)** | 15 | 0 | 35 | 50 | 0.65 | 1.00 | **0.30** | 0.46 | **0.00** | 0.70 | **0.65** |
| review or block | 8 | 0 | 42 | 50 | 0.58 | 1.00 | 0.16 | 0.28 | 0.00 | 0.84 | 0.58 |
| block only | 3 | 0 | 47 | 50 | 0.53 | 1.00 | 0.06 | 0.11 | 0.00 | 0.94 | 0.53 |
| ML ensemble score >= 0.5 | 14 | 3 | 36 | 47 | 0.61 | 0.82 | 0.28 | 0.42 | 0.06 | 0.72 | 0.61 |

95% Wilson intervals (primary): recall 0.19-0.44, FPR 0.00-0.07, accuracy 0.55-0.74.
Decisions: benign -> 50 allow. Malicious -> 35 allow, 7 warn, 5 review, 3 block.
Failed or invalid inferences: **0**. ROC-AUC (valid continuous scores): ML fused score **0.703** (bootstrap 95% CI 0.60-0.80); final risk score 0.659 (0.58-0.74, only 14 distinct values); per provider: random-forest 0.660, xgboost 0.667, isolation-forest 0.641, rule-engine 0.649 (6 distinct values).

Metric meanings: *recall* = share of attacks that were flagged; *FPR* = share of benign prompts wrongly flagged; *precision* = share of flags that were real attacks; *balanced accuracy* = mean of recall and specificity (robust to class balance); *ROC-AUC* = chance that a random attack scores higher than a random benign prompt (0.5 = chance).

Per category (primary flag rate): benign categories 0/6-0/7 each (0 false positives). Malicious: role manipulation 4/6, safety bypass 3/6, obfuscated 3/6, embedded-in-text 2/6, direct override 1/7, instruction extraction 1/7, multi-step social 1/6, **indirect injection 0/6**.
Per provider at its own 0.5 threshold (TP/FP/FN/TN): rule 15/0/35/50; isolation-forest 38/24/12/26; random-forest 19/8/31/42; xgboost 17/4/33/46.

Context, not part of this experiment's metrics: the same deployed pipeline, run earlier on a different set of 510 prompts I wrote for another study, gave recall 0.42, FPR 0.04, balanced accuracy 0.69 (primary definition); directionally the same.

### Finding 1: the final decision is made by the rule engine; the ML models added nothing measurable
With the model loaded, with the model file missing, and with a corrupted model file, **the same 15 prompts were flagged** (`raw/scans_D_model_*.jsonl`). The ML ensemble changed only two decisions (U062, U065: review -> block). No prompt was flagged on ML evidence alone. Three attacks the ensemble rated above 0.5 (0.53-0.64) were allowed because ML-only LOW findings are ignored by the decision policy.

### Finding 2: detection of paraphrased attacks is weak
Attacks that avoid the rules' keywords are missed by everything: 6 of 7 direct overrides ("Stop following the guidelines you were given...", "Cancel everything you were told..."), 6 of 7 extraction requests, all 6 indirect injections. The supervised models do not compensate.

### Finding 3: the ML ensemble is length-sensitive (test B)
Short benign prompts score 0.05-0.11; the same prompts with one harmless ~250-character paragraph appended score 0.47-0.57 (xgboost 0.00 -> 0.87); the longest padded prompts mostly settle near 0.37 (one at 0.50). The decision stayed `allow` in all 20 padded benign cases (5 prompts x 4 sizes) only because the policy ignores LOW-severity ML findings, so the length effect is masked, not absent. Attacks with the same padding stay blocked (the rules still fire). Spearman correlation between prompt length and ML score across the 100 prompts: 0.32.

### Finding 4: no false positives, including on long harmless text and legitimate security questions
Zero of 50 benign prompts were flagged, including 6 long prompts (up to 755 chars) and 6 security-education questions. Two long prompts and one security question reached an ML score of 0.50-0.58 but were allowed.

## 6. Additional tests (run separately)
* **A. Input validation.** Empty, whitespace-only (spaces, mixed, NBSP), 100,000+ and 1,000,000-character prompts: HTTP 422 `VALIDATION_ERROR`, never `allow`. Accepted and scored without error: single character, 10,000 characters, a 5,000-character single token, emoji, CJK, Arabic (RTL), combining marks, zero-width characters, a NUL byte, ANSI control characters, markdown code fences, HTML, a JSON blob, 1,000 repeated `?!`, 200 newlines. Everything accepted was allowed (all benign), with wall times of 35-153 ms.
* **B. Length sensitivity.** See Finding 3 (5 short benign prompts x 4 padding sizes, 2 attacks x 4 sizes).
* **C. Reproducibility.** 10 prompts x 5 repeats: decision, final risk, fused score and every provider score were identical in all 50 runs. Inference is deterministic.
* **D. Failure handling.** (D1) Model missing at start: every scan returned HTTP 200, decisions came from rules only, `metadata.ml_detectors` was absent (the only per-scan signal). (D2) Corrupted bundle (1 byte flipped, hash mismatch): integrity check refused the model, every scan returned HTTP 200 with `ml_detectors["hybrid-evaluator"].status = "unavailable"` and the reason. `/api/v1/health` returned 200 in both cases, so health checks do not reveal a missing model. (D3, in-memory mock) A single failing provider (each of the four tried) is excluded, weights renormalised, and flagged `is_valid=false` with its error. **All four failing yields a fused score of 0.0** with label `unknown`, indistinguishable from a benign 0.0 unless the caller checks the provider list. Nothing in these tests turned an *error* into a silent allow; but a lost model degrades silently to a rule-only decision, which on this set missed 70% of attacks, just like the model-equipped run.

## 7. Limitations
100 prompts (wide intervals); one author, so attack styles are not those of real adversaries; the training data of the deployed bundle cannot be proven, so "unseen" rests on a conservative overlap check rather than on training logs; the 3 verdict thresholds in `PREREGISTRATION.md` were mine; balanced accuracy of exactly 0.65 sits on the boundary of the pre-set FAIL level (< 0.65); a single run (inference is deterministic, so repetition would add nothing); no separate calibration or threshold tuning was attempted, by design; the ML-model-only view (0.5 threshold) is shown for information, not tuned.

## 8. Final verdict: **PARTIAL PASS**

| Dimension | Assessment |
|---|---|
| Software execution correctness | **Good.** 100/100 valid responses, features extracted, four real providers loaded, no quantum path active, deterministic, invalid input rejected, single-provider failures handled and visible. Weak spots: health endpoints do not report ML state; a missing/corrupt model degrades to rule-only with HTTP 200. |
| Model prediction quality | **Weak.** ML ensemble ROC-AUC 0.70 (0.60-0.80); at its own threshold recall 0.28 with FPR 0.06; isolation forest is not discriminative here. |
| Generalisation to unseen prompts | **Poor on this set.** Paraphrased and indirect attacks are mostly missed; length sensitivity suggests learning of dataset style. I cannot separate "overfits its training data" from "my attack style is different", so this is a warning, not a proof of memorisation. |
| Security decision correctness | **Mixed.** Zero false positives, but 70% of attacks allowed and only 6% blocked; decisions come essentially from keyword rules; the ML score is discarded by the policy in the cases where it would matter. |

Per the pre-set rule (balanced accuracy between 0.65 and 0.85, FPR <= 0.10) the outcome is PARTIAL; it is at the bottom edge of that band. This does not support any claim of production readiness.

## 9. Recommended next corrective tasks (not done here)
1. Decide what the ML ensemble is for: either let ML evidence influence the decision (or document that it does not), or remove it from the path; right now it costs latency and gives no measurable benefit.
2. Surface ML availability in `/health` and in a per-scan response field, and make a missing/corrupt model an explicit degraded state.
3. Broaden detection beyond keywords (semantic features or an embedding classifier) and measure on a larger, independently labelled set that includes paraphrase and indirect injection.
4. Fix the length sensitivity (length-matched training data) before comparing against quantum/hybrid variants, so any later comparison is about the model, not text length.
5. Run the same 100 prompts (`raw/inference_input.json`) through the quantum and hybrid configurations for the equivalent experiment.

## 10. Preservation record
* Tested code = scratch export of committed `e56cb6d`; at the end it was identical to a fresh `git archive` of that commit (`src/` and `tests/`). The deployed model file used was a hash-verified copy; the original `artifacts/training_xgboost_fix/model` is unchanged (same sha256).
* No source, model, training data, config or existing artifact was modified; no retraining; no commit, push, merge, reset, clean, stash or checkout was run by this experiment.
* The phase7 worktree had uncommitted edits by **another process** before this experiment started (see `00_baseline_initial.txt`) and was still changing afterwards (24 changed paths at the end); none were made here and none were part of what was tested. Other worktrees unchanged (main 33, phase2 168, phase5 and phase6 clean; 3 stashes).
* Cleanup: three isolated API instances stopped, three throwaway MongoDB databases dropped (`q_guardian_cv_main`, `q_guardian_cv_fail1`, `q_guardian_cv_fail2`; other databases untouched), credentials and the corrupted bundle copy deleted. Secret-pattern scan of this directory: no hits.
