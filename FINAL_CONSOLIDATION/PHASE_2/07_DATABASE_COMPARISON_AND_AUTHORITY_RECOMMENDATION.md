# Phase 2 — Report 07: Database Comparison & Authority Recommendation

**Mode:** Analysis only. No DB mutated, no data promoted, no connection changed.
**Question answered:** *Which database (or combination) holds the most useful, valid, unique, well-provenanced training data?*

---

## 1. Direct answer

**None of the databases is a training-data authority — every database holds zero ground-truth labels.** They store runtime inference logs (prompt → decision/score), with heavy duplication. The **training-data authority is the file-based dataset tree** (Reports 05/06). The databases' correct role is **operational state** (users, API keys, history), not model training.

## 2. Comparison table

| Source | Docs | Unique prompts | Unique (prompt,decision) | Labels | Provenance | Verdict |
|---|---:|---:|---:|---|---|---|
| `q_guardian` (live 27017) | 177 | 17 | 18 | 0 | runtime logs, ML metadata on 148 | operational log |
| `q_guardian_test` (live) | 569 | 14 | 15 | 0 | test logs | test noise |
| `q_guardian_ui_verify_20261204` | 32 | 6 | 8 | 0 | UI-verify | noise |
| `q_guardian_ui_verify_quantum_20261204` | 9 | 1 | 2 | 0 | quantum UI-verify | noise |
| Backup `q_guardian.json` (27117-era) | **435** | **51** | **90** | 0 | JSON export, has `detection`+quantum telemetry | **richest DB (still unlabeled)** |
| Backup `persist_check.json` | 1 | 1 | 1 | 0 | persist smoke test | noise |
| Orphan `mongodb_data_27017/` | unverified | — | — | unknown | WiredTiger, `q_guardian.analysis_history` (966 KB) | **unverified, potential recovery** |
| Orphan `test_mongodb_data/` | unverified | — | — | unknown | WiredTiger, `q_guardian_test` (1.16 MB) | unverified |

**Most useful *database*:** backup `q_guardian.json` (51 unique prompts, 90 unique pairs, richest telemetry) — but it remains **unlabeled**, so it contributes **0** supervised examples.

**Most useful *data overall*:** file datasets — `arm_d` (6,269 labeled rows) is the richest assembled labeled set; JBB 200 is the clean external eval; deepset 662 is the canonical in-domain set.

## 3. Recommended authority model (for Phase 3 approval, not execution)

- **Training-data authority:** the file tree `experiments/training_diversity/` + `artifacts/training_xgboost_fix/` + `artifacts/datasets/` + `data/`, with `arm_d` as the assembled corpus and deepset/JBB as canonical in-domain/external splits. Record the manifest (`benchmark_v1`) as *aspirational/unverified* until its data file is located.
- **Operational-state authority:** MongoDB `q_guardian` (users, api_keys, analysis_history). Do **not** mine it for training labels.
- **If any DB-derived signal is ever used:** treat `decision`/`risk_score` as *pseudo-labels* only, explicitly flagged, never as ground truth (Phase-1 already found ML changes few decisions and is fail-open; model hash unmatched).
- **Port authority:** `27017` is the only live Mongo; `27117` is reserved/legacy (`.env` mismatch must be resolved by owner).

## 4. Ranking (usefulness × validity × uniqueness × provenance)

1. **File corpus — arm_d** (6,269 labeled, explicit) — best balance, but length confound + arm overlap.
2. **File corpus — deepset (662) + JBB (200)** — clean, small, well-provenanced; canonical for reproducible eval.
3. **benchmark_v1 manifest (9,781)** — largest *claimed*, **unverified** (data file missing).
4. **Backup q_guardian.json (435 docs / 51 unique)** — best DB telemetry, **0 labels**.
5. **Live q_guardian / q_guardian_test** — operational logs, heavily duplicated, **0 labels**.
6. **Orphaned WiredTiger dirs** — unknown; require sandbox attach to assess.
7. **UI-verify DBs** — noise.

## 5. Mindful of Phase-1 honesty baseline

- Consistent with Phase 1: ML changes only 2/100 and 22/510 decisions, is fail-open, and its model hash is unmatched → DB logs are not trustworthy labels.
- Quantum advantage remains **not demonstrated**; the `quantum` metadata in backups is telemetry, not evidence of advantage.
- Do **not** present DB volume as dataset size. State plainly: databases = 0 labeled examples.

## 6. Decision requested from owner (Phase 3 gate)

Choose the intended authority:
- **(A) File corpus is training authority; DB is ops-only** *(recommended)*, or
- **(B) Attempt DB recovery** (sandbox-attach the orphaned dirs + import `q_guardian.json`) to *merge operational history*, still not for labels, or
- **(C) Treat DB `decision` as pseudo-labels** (not recommended; high contamination).
