# Phase 2 — Report 06: Data Quality, Duplication & Provenance Audit

**Mode:** Read-only. Exact duplicate detection via size-grouped SHA-256; dataset uniqueness via normalized-text hashing; no modification.
**Evidence:** `duplicate_analysis_summary.json`, `training_data_quality_comparison.csv`, `analysis_history_training_usefulness.json`.

---

## 1. Definition used — "valid training example"

A record is a **valid training example** only if it has (a) non-empty prompt text, (b) an explicit binary label, and (c) a traceable source. A record is **unique** if its lowercased, whitespace-normalized text hash is not duplicated. Database *documents* are **not** counted as examples unless they carry a label.

Under this definition:
- **`analysis_history` docs in every DB: 0 valid training examples** (no labels).
- **File datasets: labeled and countable** (Reports 05).

## 2. Database duplication (raw docs vs usable data)

| Source | Raw docs | Unique prompts | Valid labeled examples |
|---|---:|---:|---:|
| `q_guardian` (live) | 177 | 17 | **0** |
| `q_guardian_test` (live) | 569 | 14 | **0** |
| `q_guardian_ui_verify_20261204` | 32 | 6 | **0** |
| `q_guardian_ui_verify_quantum_20261204` | 9 | 1 | **0** |
| Backup `q_guardian.json` (27117-era) | 435 | 51 | **0** |

**Doc-count inflation:** 177 docs represent 17 prompts (≈10.4× redundancy); 569 → 14 (≈40.6×); 435 → 51 (≈8.5×). Any claim that a DB has "hundreds of training records" is false under the definition above.

## 3. File-level exact duplicates (project-owned)

| Metric | Value |
|---|---:|
| Exact duplicate hash groups | **937** |
| Files in duplicate groups | 2,519 |
| Redundant copies | **1,582** |
| Wasted bytes | **10,672,967 (~10.2 MB)** |

Material project duplicates (excluding `.venv` noise):
- `artifacts/training_xgboost_fix/splits/train.jsonl` == `experiments/training_diversity/train_sets/control.jsonl` — the **same 2,425-row training set duplicated across two trees** (2,315,268 B, identical SHA).
- `reports/research_results/pip_audit_2026-11-30.json` == `reports/security/pip_audit_2026-11-30.json`.
- `research/experiments/quantum_integration_phase3/.../publication_inventory.json` == `.../remediation/inventory_final.json`.
- `build/lib/q_guardian/security/pipeline.py` == `src/q_guardian/security/pipeline.py` — stale build copy will drift.
- Many `.venv` site-package/vendored duplicates (expected).

## 4. Dataset-level duplication

- **deepset is mirrored three ways:** `artifacts/campaign_cache/deepset__prompt-injections.*`, `artifacts/datasets/deepset-prompt-injections/splits/`, and `data/prompt_injections.jsonl`. Same 662 rows (399/263); unique within each file (0 exact dups).
- **jackhhao:** train 1,044 with **13 exact duplicates** (unique 1,031); test 262 unique.
- **Training arms overlap by construction** (control is a subset of every arm). `arm_a` has 4 exact dups (3,767 rows / 3,763 unique); `arm_d` has 4 (6,269 / 6,265). Control/train are fully unique (2,425/2,425).
- **benchmark_v1 manifest** reports dropping 659 exact duplicates (612 from trustair alone) + 61 near-duplicate rows + 6 label conflicts from ~12,101 rows → 9,781. This dedup is **asserted by manifest only**; the data file is missing, so it is **unverified**.

## 5. Near-duplicate / leakage observations

- JBB vs training: **0.0% overlap** (study-reported). Internal split leakage: 0.0%.
- harmful_behaviors vs JBB: **2.12% overlap** (documented).
- Cross-dataset duplicates: 2,741 (JBB ↔ split_external_eval; expected mirroring, not train leakage).
- **Length confound (dataset-level, verified):** malicious prompts are systematically longer — deepset benign med 42 vs malicious 125 chars; jackhhao 230 vs 1,458; trustair 809 vs 2,037. This is a label-correlated artifact that can inflate in-domain metrics and matches the Phase-1 direction erratum (benign short / malicious long).

## 6. Provenance & validity concerns

| Concern | Status |
|---|---|
| Labels in Mongo | **Absent** in all DBs/backup (schema-checked). |
| Validation discriminating | **No** — all docs `valid`/`is_valid=True` in every DB. |
| benchmark_v1 data file | **Missing**; only manifest + sha256. |
| Cached HF revisions | `campaign_cache` files carry `dataset`, `split`, `revision` metadata (traceable). |
| Dedup of raw jailbreakv/trustair | Raw files are **not deduped**; dedup only in arms/manifest. trustair has 612 dups per manifest. |
| Schema drift | Backup has `detection`; live DB does not. |
| Auth | Disabled on live server; seed users never logged in. |

## 7. Honest quality verdict

- **Databases are logging stores, not corpora.** Zero labelable examples; heavy prompt duplication (10–40×).
- **File datasets are the real corpus**, but the largest assembled arm is 6,269 rows and the 9,781-row benchmark is manifest-only/unverified.
- Exact duplicate waste is modest (~10 MB) and mostly `.venv`; the bigger risk is **semantic duplication across arms/mirrors** (control ⊂ every arm; deepset triplicated).
- **Do not claim** a "large, unique, labeled database corpus." The truthful statement is: ~662 in-domain labeled rows; up to ~6,269 in the richest assembled arm; ~9,781 asserted by an unverifiable manifest; databases contribute 0 labels.
