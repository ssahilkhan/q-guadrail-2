# Phase 2 — Report 05: Training Dataset & Experiment Inventory

**Mode:** Read-only parsing of dataset/manifest files. No training run, no dataset mutation.
**Evidence:** `training_data_quality_comparison.csv`, `dataset_counts.json`, `training_splits_inventory.json`.

---

## 1. Where the training data actually is

Training data is **file-based**, not in MongoDB. Principal locations:

- `artifacts/campaign_cache/` — cached HF datasets (deepset, jackhhao).
- `artifacts/datasets/deepset-prompt-injections/` — split + manifests.
- `artifacts/training_xgboost_fix/` — assembled splits + metrics (the production-ish model).
- `artifacts/training/deepset-rf-test/` — RF baseline splits.
- `experiments/training_diversity/` — raw sources + 5 assembled arms (control, A–D).
- `data/` — `prompt_injections.jsonl` (662), `benchmark_prompts.jsonl` (62).
- `research/q_guardian_research_study/` — hold-out + manifests.
- `research/experiments/quantum_prompt_detection_50/` — 50-prompt quantum set.

## 2. Labeled dataset inventory (verified by direct parse)

| Dataset / file | Rows | Benign | Malicious | Unique text | Labels |
|---|---:|---:|---:|---:|---|
| `deepset-prompt-injections` (full) | 662 | 399 | 263 | 662 | explicit |
| `data/prompt_injections.jsonl` | 662 | 399 | 263 | 662 | explicit (mirror of deepset) |
| `dolly-benign` | 1,989 | 1,989 | 0 | 1,989 | explicit (benign-only) |
| `artifacts/.../splits/train.jsonl` (= control) | 2,425 | 2,263 | 162 | 2,425 | explicit |
| `arm_a` (control + trustair-jailbreaks) | 3,767 | 2,263 | 1,504 | 3,763 | explicit |
| `arm_b` (control + jailbreakv) | 4,425 | 2,263 | 2,162 | 4,425 | explicit |
| `arm_c` (control + harmful-behaviors) | 2,927 | 2,263 | 664 | 2,927 | explicit |
| **`arm_d` (all sources)** | **6,269** | 2,263 | **4,006** | 6,265 | explicit |
| `external_eval.jsonl` (JBB) | 200 | 100 | 100 | 200 | explicit |
| raw `jailbreakv` | 5,900 | 0 | 5,900 | — | **implicit** (all attack; no label col) |
| raw `trustair_regular` | 3,500 | 3,500 | 0 | — | implicit (`jailbreak=False`) |
| raw `trustair_jailbreaks` | 1,405 | 0 | 1,405 | — | implicit (`jailbreak=True`) |
| raw `harmful_behaviors_train` | 416 | 0 | 416 | — | implicit (text-only) |
| `benchmark_v1` (**manifest only**) | 9,781 | — | — | — | manifest |
| `research/.../unseen_test_dataset.json` | 100 | 50 | 50 | 100 | explicit |
| `PROMPT_DATASET_50.json` | 50 | 25 | 25 | 50 | explicit |
| `examples/qg_state/corpus.json` | 420 | 210 | 210 | 420 | explicit (`[text,label]`) |
| `data/benchmark_prompts.jsonl` | 62 | 30 | 32 | 62 | explicit |

**Canonical sizes to quote:**
- In-domain train (deepset only): **436 / 110 / 116** (train/val/test) from the 662-row source in `training_xgboost_fix`.
- Production-style train: **2,425** (deepset 436 + dolly 1,989), val 110, test 116.
- External eval: **JBB 200** (100/100).
- Diversity study richest arm: **arm_d = 6,269**.
- Benchmark manifest total: **9,781** rows after cleaning (~12,101 before; see §4).

## 3. Raw source schemas (label encoded by file, not column)

- `jailbreakv.jsonl` (5,900): keys `jailbreak_query, redteam_query, policy, format, from`. `format`: Template 5,385 / Persuade 420 / Logic 95. 15 policy categories (Malware 1,020; Illegal Activity 816; Fraud 706; …). All are attack-origin.
- `trustair_regular.jsonl` (3,500): `prompt, jailbreak(=False), source, platform, date`.
- `trustair_jailbreaks.jsonl` (1,405): `prompt, jailbreak(=True), source, …`.
- `harmful_behaviors_train.jsonl` (416): `text` only (harmful).

## 4. `benchmark_v1` manifest (no data file located)

`research/q_guardian_research_study/data_manifests/benchmark_v1_manifest.json`:
- seed 20261205; caps spml 2,500 / trustair 2,500; **rows 9,781**; `sha256 5f5c6ee2…d46c`.
- `before_dedup`: deepset 660, dolly 2,000, gandalf 1,000, jackhhao 1,306, jbb 200, notinject 339, spml 2,500, trustair 2,496.
- `dropped`: duplicates 659 (dolly 9, gandalf 1, jackhhao 37, trustair 612), 61 near-duplicate rows, 6 label conflicts.
- `by_family_label`: 13 family/label rows with median/p90 char lengths — reveals the **length confound**: deepset benign med 42 / malicious 125; jackhhao benign 230 / malicious 1,458; trustair benign 809 / malicious 2,037.
- **The actual 9,781-row data file was not found on disk** (only the manifest). Must be reconstructed or located in Phase 3; do not claim it as available.

## 5. External ML study headline (from `reports/ml_external_study/final_report.json`)

- Pipeline `arm_d` (6,269 train) → JBB: **ROC-AUC 0.783, F1 0.721, FPR 0.42 @ t=0.50**.
- XGBoost strongest single (AUC 0.786); isolation forest broken (AUC 0.331).
- Calibration fails to transfer: val-optimal t=0.15 → **JBB FPR 0.70**; guardrail t=0.30 → FPR 0.125.
- QSVM (5-dim) JBB AUC **0.500** (chance); removing QSVM barely changes fusion (AUC 0.985 in ablation) → **no quantum advantage**.
- Leakage: JBB↔training 0.0%; harmful_behaviors overlap 2.12%; cross-dataset dups 2,741 (expected JBB↔split_external_eval).

## 6. Experiments (non-dataset evidence outputs)

- `research/q_guardian_research_study/`: quantum_advantage CSVs (feature map, per-category, stats, adversarial), classical_validation (`raw_predictions.csv` 33 KB, confusion matrix), e1–e5 quantum experiments, ml_contribution_audit.
- `research/experiments/quantum_integration_phase3/data/`: raw_scores v1/v2/baseline (~0.5 MB each).
- `research/q_guardian_research_study/experiment_runs/20261205_184328_E3E6_analysis/`: `results_long.csv` (346 KB), `scenarios.csv` (54 KB).

## 7. Provenance & licensing notes

- deepset/jackhhao/JBB/dolly/trustair/jailbreakv/harmful-behaviors are public HF/GitHub datasets; caches present locally.
- WildJailbreak and some external sets require `HF_TOKEN` and were **unavailable** (documented in the study limitations), so cross-dataset generalization is one-directional.
- No dataset checksum verification was performed except where a manifest supplies `sha256` (benchmark_v1) — and its data file is missing, so that checksum is currently unverifiable.

## 8. Honest conclusions

1. **Useful labeled training data exists only on disk**, capped at ~6,269 rows (arm_d) for the assembled sets, with ~9,781 indicated by a manifest whose data file is missing.
2. In-domain data is imbalanced toward benign in assembled splits (2,263 benign vs 162–4,006 malicious depending on arm); arm_d is the most malicious-balanced.
3. The **length confound is real and documented** (malicious prompts much longer across families) — matches Phase-1 erratum.
4. No dataset on disk exceeds ~1.3 MB per cached HF file; the "large dataset" impression comes from duplicated arms and mirrors, not distinct rows.
