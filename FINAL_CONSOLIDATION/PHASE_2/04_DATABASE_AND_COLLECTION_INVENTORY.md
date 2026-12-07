# Phase 2 — Report 04: Database & Collection Inventory

**Mode:** Read-only `pymongo` enumeration of the live server (27017) + JSON backup inspection. No writes, no index/collection creation.
**Evidence:** `database_collection_inventory.csv`, `analysis_history_training_usefulness.json`, `mongo_full_inventory.json`.

---

## 1. Live databases on `127.0.0.1:27017`

| Database | Collections (doc count) |
|---|---|
| `admin` | `system.version` (1) — system only |
| `config` | `system.sessions` (0) — system only |
| `local` | `startup_log` (6) — system only |
| **`q_guardian`** | `analysis_history` **177**, `users` **33**, `api_keys` **2**, `token_blocklist` 0, `test_smoke_connection` 0 |
| `q_guardian_test` | `analysis_history` **569**, `users` **112**, `api_keys` **24**, `token_blocklist` **1** |
| `q_guardian_local_check` | `analysis_history` 0, `users` 0, `api_keys` 0, `token_blocklist` 0 |
| `q_guardian_ui_verify_20261204` | `analysis_history` **32**, `users` 1, others 0 |
| `q_guardian_ui_verify_quantum_20261204` | `analysis_history` **9**, others 0 |

## 2. Schema — `analysis_history` (identical shape across DBs)

Fields: `_id, analysis_id, original_prompt, normalized_prompt, is_valid, validation_status, validation_errors, features, findings, decision, risk_score, recommendation, processing_time_ms, metadata, created_at, timestamp`.
(Backup export additionally has `detection`, `inference`, `policy_evaluation`.)

Indexes: `_id_`, `created_at_desc` (`created_at:-1, _id:-1`).

## 3. Schema — `users`

Fields: `_id, username, password_hash, roles, created_at, updated_at, last_login_at`. Unique index `username_unique`.
- `q_guardian`: **33 users**, all `roles=["analyst"]`, all `password_hash` = **bcrypt** (`$2…`), all `last_login_at = null` (seed/test users). Passwords not exposed.
- `q_guardian_test`: 112 users (test fixtures).

## 4. Schema — `api_keys`

Fields: `_id, key_id, key_hash, key_prefix, name, owner, roles, scopes, created_at, expires_at, revoked, revoked_at, last_used_at`. Indexes: `key_hash_unique`, `key_id_unique`, `expires_at_ttl` (TTL).
- `q_guardian`: 2 docs — one real key (`roles:["service"]`, not revoked, no expiry), one `{test:"test"}` placeholder.
- `q_guardian_test`: 24 keys.

## 5. `token_blocklist`

Empty in `q_guardian`; 1 doc in `q_guardian_test`. Index `expires_at_ttl`.

## 6. Training-usefulness of `analysis_history` (decisive)

| DB | Docs | Unique original prompts | Unique (prompt,decision) pairs | Ground-truth labels |
|---|---:|---:|---:|---|
| `q_guardian` | 177 | **17** | 18 | **NONE** |
| `q_guardian_test` | 569 | **14** | 15 | **NONE** |
| `q_guardian_ui_verify_20261204` | 32 | 6 | 8 | **NONE** |
| `q_guardian_ui_verify_quantum_20261204` | 9 | 1 | 2 | **NONE** |

Decision distributions:
- `q_guardian`: allow 85 / block 64 / warn 10 / review 18.
- `q_guardian_test`: allow 277 / block 224 / warn 26 / review 42.
- UI-verify: block 16 / review 11 / warn 4 / allow 1; quantum-verify: block 5 / review 4.

Metadata presence (q_guardian): `ml_risk_score` 148, `ml_predictions` 148, `ml_anomaly_score` 148, `ml_findings_count` 177, `rule_findings_count` 177, `ml_detectors` 8.

**Critical conclusion:** `analysis_history` contains **model/rule outputs only** — no `label`, `ground_truth`, `jailbreak`, `malicious`, `is_attack`, or `target` fields in any DB. These are **runtime inference logs**, not labeled training examples. Raw document counts (177/569/…) massively overstate unique data because 17/14 prompts dominate.

## 7. JSON backups (27117-era export)

`mongodb_backups/20261205_232658/q_guardian.json`:

| Collection | Docs |
|---|---:|
| `analysis_history` | **435** |
| `users` | 1 |
| `api_keys` | 0 |
| `token_blocklist` | 0 |

- Backup `analysis_history`: **51 unique prompts**, **90 unique (prompt,decision) pairs**; decisions block 75 / warn 31 / review 196 / allow 133; **0 labels**.
- Has `detection` (435 present; keys: ml_status, degraded, required_failed, detection_mode, reason_codes, providers, policy_applied, decision_floor, response_mode) and `metadata.quantum` (347) — richer telemetry than the live DB.
- `20261205_232659/q_guardian_persist_check.json`: 1 analysis_history, 1 user.

**This backup is the richest DB source by unique prompts (51) but still contains zero ground-truth labels.**

## 8. Orphaned WiredTiger directories (catalog-only, counts unverified)

| Dir | DB/collections (from `_mdb_catalog.wt`) | Largest collection file |
|---|---|---|
| `mongodb_data_27017/` | `q_guardian.analysis_history`, `q_guardian.token_blocklist`, `admin.system.version` | `analysis_history` ≈ 966 KB |
| `test_mongodb_data/` | `q_guardian_test.{analysis_history,api_keys,users,token_blocklist}` | `analysis_history` ≈ 1.16 MB |

Not attached to any running mongod. Live counts **unverified** (requires starting an instance — forbidden). They are candidates for a **forensic copy-and-attach in a sandbox** during Phase 3, never for in-place mutation.

## 9. Integrity / operational notes

- `validation_status` is `valid` and `is_valid=True` for every doc in every live DB (177/177, 569/569, 32/32, 9/9) — validation is not discriminating.
- No `detection` field in the live `q_guardian` docs, but present in the backup → schema drift between the 27117-era export and the current code.
- Auth disabled; user rows are seed-style (never logged in).
