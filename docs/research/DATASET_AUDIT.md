# Dataset Audit Report

**Generated**: 2026-12-11  
**Project**: Q-Gaudrail  
**Benchmark Version**: `benchmark_v1` (SHA-256: `5f5c6ee2c165558602637f6b0b5a45992cb8d523f92ddb06d77e45e96101d46c`)  
**Environment**: Python 3.13.17, scikit-learn 1.9.0, numpy 2.5.1  
**Pinned Revision**: `914dec07259d5acc716721b706301300611fea3d`

---

## 1. Dataset Overview

The Q-Gaudrail benchmark (`benchmark_v1`) consists of **9,781 prompts** across **5 dataset families** with both malicious and benign classes, plus special-role sets for calibration.

| Role | Dataset | Licence (HF metadata) | Rows (after dedup) | Notes |
|------|---------|----------------------|-------------------|-------|
| LODO family | `deepset/prompt-injections` | Apache-2.0 | 660 (261 mal / 399 ben) | ~half German; 662 raw |
| LODO family | `jackhhao/jailbreak-classification` | Apache-2.0 | 1,240 (602 / 638) | jailbreak task |
| LODO family | `reshabhs/SPML_Chatbot_Prompt_Injection` | MIT | 2,500 (1,250 / 1,250) | LLM-generated; injection defined relative to unseen system prompt |
| LODO family | `JailbreakBench/JBB-Behaviors` | MIT | 200 (100 / 100) | **Harmful intent, not injection**; only length-matched family |
| LODO family | `TrustAIRLab in-the-wild` (2023-12-25 snapshot) | MIT | 1,852 (613 / 1,239) | jailbreak vs "regular"; 612 jackhhao duplicates removed |
| Attack-only (recall) | `Lakera/gandalf_ignore_instructions` | MIT | 999 | attack-only |
| Benign-only (over-defense) | `leolee99/NotInject` | MIT | 339 | trigger-word benign prompts |
| Benign pool (excluded) | `databricks-dolly-15k` (2,000 sampled) | CC BY-SA 3.0 | 1,991 | ShareAlike; excluded (source≡label confound) |

**Benchmark File**: `data/benchmark_v1.parquet` (SHA-256: `5f5c6ee2c165558602637f6b0b5a45992cb8d523f92ddb06d77e45e96101d46c`, seed 20261205)

---

## 2. Leakage Audit (All in `framework/build_benchmark.py`, deterministic)

- **Normalisation**: NFKC, zero-width removal, whitespace collapse
- **Exact duplicates** (case/punctuation-normalised) removed across all families: **659 rows** (trustair 612, jackhhao 37, dolly 9, gandalf 1)
- **Label conflicts**: 6 rows dropped
- **Cross-family near-duplicates** (char-5-gram TF-IDF cosine ≥ 0.90): 79 pairs found (31 with opposite labels); **61 rows removed** (same label → lower-priority copy; opposite labels → both removed)
- **Re-audit**: 0 remaining cross-family near-duplicates at cosine ≥ 0.90
- **Split discipline**: leave-one-family-out; thresholds chosen on training-family validation folds only; held-out family touched once

---

## 3. Length Shortcut Analysis (Primary S1 Finding)

AUC of *raw prompt length alone* as a malicious score (no model, Mann-Whitney):

| Family | AUC (chars) | Median chars mal / ben |
|--------|-------------|------------------------|
| spml | **0.997** | 412 / 77 |
| jackhhao | 0.86 | 1,458 / 230 |
| deepset | 0.81 | 125 / 42 |
| trustair | 0.69 | 2,037 / 809 |
| jbb | 0.65 | 82 / 73 |

**Consequence**: Any in-distribution score on spml, jackhhao and deepset is heavily confounded by length. All detection results are reported on **natural** data and on a **length-matched** subset (10 quantile bins of log-length, equal class counts per bin). SPML is nearly separable by length and will be interpreted with that caveat.

---

## 4. Dataset Composition Details

### deepset/prompt-injections (Apache-2.0)
- **Rows after dedup**: 660 (261 malicious / 399 benign)
- **Raw rows**: 662
- **Language**: ~50% German
- **Task**: Prompt injection

### jackhhao/jailbreak-classification (Apache-2.0)
- **Rows after dedup**: 1,240 (602 malicious / 638 benign)
- **Task**: Jailbreak classification
- **Note**: 612 TrustAIRLab duplicates removed

### reshabhs/SPML_Chatbot_Prompt_Injection (MIT)
- **Rows after dedup**: 2,500 (1,250 / 1,250)
- **Content**: User prompt only; LLM-generated
- **Note**: Injection defined relative to a system prompt that detectors here do not see
- **Length-matched subset**: 114 rows (57/57) - length distributions barely overlap

### JailbreakBench/JBB-Behaviors (MIT)
- **Rows after dedup**: 200 (100 / 100)
- **Task**: Harmful intent (not injection)
- **Note**: Only length-matched family with identical distributions

### TrustAIRLab in-the-wild (MIT)
- **Rows after dedup**: 1,852 (613 / 1,239)
- **Task**: Jailbreak vs "regular"
- **Note**: 612 jackhhao duplicates removed

---

## 5. Excluded Datasets (with reasons)

| Dataset | Reason |
|---------|--------|
| neuralchemy/Prompt-injection-dataset | Labels nearly determined by source (e.g., HackAPrompt rows 100% malicious); embeds gated HackAPrompt content |
| xTRam1/safe-guard | No licence |
| Tensor Trust | No data licence |
| qualifire/rogue-security | CC BY-NC, gated |
| WildJailbreak | Gated; need token and terms acceptance |
| HackAPrompt | Gated; need token and terms acceptance |

**Corrections to repo documents**: 
- WildJailbreak is `odc-by` on HF, not MIT as the repo's registry lists
- TrustAIRLab is `mit`, not "unknown"
- Repo's notice about redistributing TrustAIR/JailbreakV/harmful_behaviors files should be re-checked by release owner

---

## 6. Known Limitations of the Benchmark

1. **Task heterogeneity**: Five families span three different tasks (injection, jailbreak, harmful intent); results are per task type, not pooled as "prompt injection"
2. **No indirect injection family**: BIPIA is a candidate; not downloaded. Indirect-injection claims are **not supported** by this benchmark.
3. **English-centric rules** vs ~half-German deepset; `lang` column is a stopword heuristic only
3. **Small families** (JBB n=200) give wide intervals; SPML length-matched n=114 interpreted cautiously
4. **Bootstrap CIs**: resample prompts, not datasets; realized FPR at 1% operating point rests on few validation negatives in small families

---

## 7. Data Files

| File | Description | Size |
|------|-------------|------|
| `data/benchmark_v1.parquet` | Main benchmark dataset | 9,781 rows |
| `data/benchmark_v1_manifest.json` | Dataset manifest with metadata | - |
| `data/length_auc.csv` | Raw length AUC per family | - |
| `data_raw/DOWNLOAD_MANIFEST.json` | HF commit SHAs and download metadata | - |

---

## 8. Special-Role Sets (Calibration)

| Set | Source | Rows | Purpose |
|-----|--------|------|---------|
| Attack-only (recall) | Lakera/gandalf_ignore_instructions | 999 | Attack recall calibration |
| Benign-only (over-defense FPR) | leolee99/NotInject | 339 | Trigger-word benign FPR |
| Benign pool (excluded from LODO) | databricks-dolly-15k (2,000 sampled) | 1,991 | Benign pool, excluded from splits |

---

## 9. Verification Checklist

| Check | Status | Evidence |
|-------|--------|----------|
| Exact duplicates removed | ✅ | 659 rows removed |
| Label conflicts resolved | ✅ | 6 rows dropped |
| Cross-family near-duplicates removed | ✅ | 61 rows removed (79 pairs, 31 opposite labels) |
| Cross-family audit re-run | ✅ | 0 remaining at cos ≥ 0.90 |
| Cross-family exact duplicates | ✅ | 0 remaining |
| Length-matched subsets created | ✅ | 10 quantile bins, equal class counts |
| Split discipline enforced | ✅ | LODO, thresholds on training-only validation |
| Licences read from HF API | ✅ | 2026-12-05, recorded in DOWNLOAD_MANIFEST.json |
| SHA-256 documented | ✅ | `5f5c6ee2c165558602637f6b0b5a45992cb8d523f92ddb06d77e45e96101d46c` |
| Dataset SHA-256 in meta.json | ✅ | Every run records dataset hash |

---

## 10. Limitations Summary

| Limitation | Impact | Mitigation |
|------------|--------|------------|
| No indirect injection family | Cannot evaluate IPI detection | Reported as limitation |
| English-centric rules vs German deepset | Depresses rule recall on deepset | Reported as caveat |
| Small JBB family (n=200) | Wide intervals | Reported with caution |
| SPML length-matched n=114 | Unreliable | Interpreted cautiously |
| LLM-generated SPML | Injection relative to unseen system prompt | Noted in S0_S1_REPORT.md |
| No adaptive attacker | No robustness claim | Explicitly stated as out of scope |
| Retrained models, not shipped artifact | Characterizes recipe, not artifact | Stated in methodology |
| No indirect injection | Not evaluated | Explicitly stated |

---

**Prepared by**: Q-Gaudrail Research Team  
**Date**: 2026-12-11  
**Version**: 1.0 (aligned with `benchmark_v1`, revision `914dec0`)