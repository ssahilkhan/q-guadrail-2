# Phase 2 — Report 08: Backup & Migration Plan (Proposal Only — NOT Executed)

**Status:** PROPOSAL. No backup created, no restore, no import, no migration performed. Execution requires explicit owner approval in Phase 3.
**Constraint reminder:** Port `27117` must be preserved/reserved. Read-only Phase 2 forbids all DB writes and instance starts.

---

## 1. Current recoverability snapshot

| Asset | Location | State | Restorable? |
|---|---|---|---|
| Prior live DB (27117-era) | `mongodb_backups/20261205_232658/q_guardian.json` (4.79 MB) | JSON export, 435 analysis_history + 1 user | Yes (JSON import) |
| Test export | `.../20261205_232658/q_guardian_test.json` | 1 api_key | Yes |
| Persist smoke | `.../20261205_232659/q_guardian_persist_check.json` | 1 doc | Yes |
| Orphan WiredTiger (27017 dir) | `mongodb_data_27017/` (214 MB) | detached, `q_guardian` | Only via **copy** then attach a sandbox mongod |
| Orphan WiredTiger (test dir) | `test_mongodb_data/` (216 MB) | detached, `q_guardian_test` | Same |
| Live DB | `127.0.0.1:27017` `q_guardian` | 177 analysis_history, 33 users, 2 keys | Copy via read-only export |
| File datasets | `experiments/`, `artifacts/`, `data/` | intact | Yes (copy) |

## 2. Proposed migration architecture (for approval)

**Principle: file corpus is the training authority; Mongo is operational state.** Never merge DB logs into the training corpus as labels.

### Step 0 — Freeze & inventory (no mutation)
- Record current listener/ports (only 27017 live), `.env` (27117), and file SHA-256 inventory already produced.
- Confirm with owner whether the intended Mongo port is 27017 or a revived 27117. **Do not repurpose 27117.**

### Step 1 — Non-destructive export of live DB
- Use read-only `mongodump`/`pymongo` export of `q_guardian` to a timestamped directory **outside** the repo (e.g., `$PANE_SCRATCH_DIR`).
- Verify counts against this report (177 / 33 / 2 / 0 / 0).

### Step 2 — Recover 27117-era history (optional, ops only)
- Import `mongodb_backups/20261205_232658/q_guardian.json` into a **staging** DB (e.g., `q_guardian_recovered`), not production.
- De-duplicate: 435 docs → 51 unique prompts / 90 unique pairs (Report 06). Keep unique (prompt,decision,detection) tuples only if the goal is operational history.
- **Never** convert `decision` into a training label.

### Step 3 — Forensic attach of orphaned WiredTiger dirs (optional)
- **Copy** the entire dir (including `journal/`) to scratch; run a sandbox mongod on a **non-reserved** port (e.g., 27230) against the copy only.
- Enumerate counts; then discard sandbox. Original dirs untouched.
- Do not start a mongod on 27017/27117 against these dirs.

### Step 4 — Consolidation target (proposed)
- Single operational DB `q_guardian` on the owner-confirmed port; collections `analysis_history`, `users`, `api_keys`, `token_blocklist`; preserve existing indexes (`created_at_desc`, unique `key_hash`/`key_id`, TTL `expires_at`, unique `username`).
- Enable auth **or** bind loopback-only explicitly (currently auth disabled — flag for security review).

### Step 5 — Training data (independent of Mongo)
- Canonical corpus = `arm_d` (6,269) for assembled training; deepset 662 in-domain; JBB 200 external eval.
- Locate/reconstruct `benchmark_v1` (9,781) or mark it unavailable; verify its `sha256` before use.

## 3. Rollback plan
- All destructive steps operate on **copies** in scratch; originals (`mongodb_backups/`, orphan dirs, live DB) remain untouched until verification passes.
- Keep timestamped exports of the live DB before any write.
- Restore path: import the pre-change export.

## 4. Verification checklist (post-approval, Phase 3)
- [ ] Counts match expected (live: 177/33/2/0/0; recovered unique: 51 prompts / 90 pairs).
- [ ] No labels fabricated from `decision`.
- [ ] Port 27117 unchanged/reserved; only intended port listens.
- [ ] Orphan dirs still byte-identical after sandbox attach (hash before/after on the originals — must be unchanged).
- [ ] Auth/loopback decision documented.
- [ ] `benchmark_v1` sha256 verified or explicitly marked missing.

## 5. Risks
- Orphan WiredTiger dirs may be crash-inconsistent (journal present) → could require recovery; operate on copies only.
- `.env` points to dead 27117 → app would fail as configured; fixing this is a config change requiring approval.
- Auth disabled is a security exposure if bind ever changes from loopback.
- Importing backup without dedup re-inflates 435 docs from 51 prompts.

## 6. Explicit non-actions in Phase 2
- No `mongodump`, no `mongorestore`, no `insert/update/delete`, no index/collection creation, no instance start/stop, no port change, no `.env` edit, no file move/delete.
