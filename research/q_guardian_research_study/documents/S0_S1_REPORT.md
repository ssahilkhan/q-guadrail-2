# S0 / S1 Report — environment, pinned revision, datasets, leakage audit

Date 2026-12-05. Review gate: **no model has been trained.** Only the untrained rule engine (E1) has been run.

## S0 — Pin and environment
- Source pinned: `914dec07259d5acc716721b706301300611fea3d` (`release/main-candidate` at the time). Extracted with `git archive` from the object store into `pinned_914dec0/` (read-only on the release repo). The release HEAD has since moved to `ce38f43`; **research stays on 914dec0**.
- Environment: `envs/py313` (Python 3.13.17, the interpreter on which the repo's own docs say the quantum stack was tested). Lockfile: `envs/requirements-research.lock.txt`. Key versions: numpy 2.5.1, scikit-learn 1.9.0, xgboost, pennylane 0.45.1, pandas, scipy.
- Not yet installed: sentence-embedding model/torch (needed only for the quantum study); decided at S5.
- Framework: `framework/` (`build_benchmark.py`, `audit_benchmark.py`, `qg_adapter.py` [read-only wrapper over the pinned code], `metrics.py`, `tracker.py`, `data_utils.py`). Every run writes `runs/<id>/meta.json` with revision, dataset SHA-256, config, seed, backend, environment, runtime, status.

## S1 — Datasets (licences read from the Hugging Face API today; HF commit SHAs recorded in `data_raw/DOWNLOAD_MANIFEST.json`)

| Role | Dataset | Licence (HF metadata) | Rows used (after dedup) | Notes |
|---|---|---|---|---|
| LODO family | deepset/prompt-injections | apache-2.0 | 660 (261 mal / 399 ben) | ~half German; 662 raw |
| LODO family | jackhhao/jailbreak-classification | apache-2.0 | 1,240 (602 / 638) | jailbreak task |
| LODO family | reshabhs/SPML_Chatbot_Prompt_Injection | mit | 2,500 (1,250 / 1,250), user prompt only | LLM-generated; injection is defined relative to a system prompt that detectors here do not see |
| LODO family | JailbreakBench/JBB-Behaviors | mit | 200 (100 / 100) | **harmful intent, not injection**; the only length-matched family |
| LODO family | TrustAIRLab in-the-wild (2023-12-25 snapshot) | mit | 1,852 (613 / 1,239) | jailbreak vs "regular"; 612 duplicates of jackhhao removed |
| Attack-only (recall) | Lakera/gandalf_ignore_instructions | mit | 999 | |
| Benign-only (over-defense FPR) | leolee99/NotInject | mit | 339 | trigger-word benign prompts |
| Benign pool (not in LODO) | databricks-dolly-15k (2,000 sampled) | cc-by-sa-3.0 | 1,991 | ShareAlike; excluded from main splits because it creates a source≡label confound |

Benchmark: `data/benchmark_v1.parquet`, **9,781 rows, SHA-256 `5f5c6ee2c165558602637f6b0b5a45992cb8d523f92ddb06d77e45e96101d46c`**, seed 20261205.

**Excluded, with reason:** neuralchemy/Prompt-injection-dataset (labels nearly determined by source, e.g. HackAPrompt rows are 100% malicious; embeds gated HackAPrompt content), xTRam1/safe-guard (no licence), Tensor Trust (no data licence), qualifire/rogue-security (CC BY-NC, gated), WildJailbreak and HackAPrompt (gated; need your token and terms acceptance — not required for the plan).

**Corrections to repo documents:** WildJailbreak is `odc-by` on HF, not MIT as the repo's registry lists; TrustAIRLab is `mit`, not "unknown". The repo's own notice about redistributing TrustAIR/JailbreakV/harmful_behaviors files should be re-checked by the release owner (not my scope).

## S1 — Leakage audit (all in `framework/build_benchmark.py`, deterministic)
- Normalisation: NFKC, zero-width removal, whitespace collapse.
- Exact duplicates (case/punctuation-normalised) removed across all families: 659 rows (trustair 612, jackhhao 37, dolly 9, gandalf 1). Label conflicts: 6 rows dropped.
- Cross-family near-duplicates (char-5-gram TF-IDF cosine ≥ 0.90): 79 pairs found (31 with opposite labels); 61 rows removed (same label → lower-priority copy; opposite labels → both). **Re-audit: 0 remaining.**
- Split discipline for experiments: leave-one-family-out; thresholds chosen on training-family validation folds only; held-out family touched once.

## S1 — The length shortcut (the main S1 finding)
AUC of *raw prompt length alone* as a malicious-score (no model, Mann-Whitney):

| Family | AUC (chars) | Median chars mal / ben |
|---|---|---|
| spml | **0.997** | 412 / 77 |
| jackhhao | 0.86 | 1,458 / 230 |
| deepset | 0.81 | 125 / 42 |
| trustair | 0.69 | 2,037 / 809 |
| jbb | 0.65 | 82 / 73 |

Consequence: any in-distribution score on spml, jackhhao and deepset is heavily confounded by length. All detection results will be reported on the **natural** data and on a **length-matched** subset (10 quantile bins of log-length, equal class counts per bin; `data_utils.length_matched`). SPML is nearly separable by length and will be interpreted with that caveat.

## Known limitations of the benchmark (will go in the paper)
- Five families span three different tasks (injection, jailbreak, harmful intent); results are per task type, not pooled as "prompt injection".
- No independently labelled *indirect* injection family yet (BIPIA is a candidate; not downloaded). Indirect-injection claims are therefore **not supported** by this benchmark.
- English-centric rules vs ~half-German deepset; `lang` column is a stopword heuristic only.
- Small families (jbb n=200) give wide intervals.

## Decisions requested at this gate
1. Approve benchmark_v1 as the evaluation set (or name changes).
2. Approve adding BIPIA for an indirect-injection family (MIT code, CC BY-SA 4.0 upstream data) — optional.
3. Approve training of the classical models on LODO folds (next step).
