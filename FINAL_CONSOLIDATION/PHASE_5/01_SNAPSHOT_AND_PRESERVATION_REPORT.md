# Phase 5 — Initial Snapshot & Preservation Report

Status: **Phase 5 Step 1 complete. STOP POINT — no integration started.**
Created: 2026-12-07. Read-only against source; all actions were additive (backups/copies). No source, git, DB, port, credential, test, or dependency was modified. `GitHub pat.txt` was never opened.

Owner approvals honored: snapshot-then-integrate; preserve everything; no destructive cleanup; no qv2/phase2/PennyLane/CI/Mongo decision made; no QPU run; distinguish simulator vs hardware; keep supplementary 00A/00B/00C.

---

## 1. Snapshot location (durable, outside all worktrees)

`D:\Projects\Quantum\_backups\phase5_snapshot_20261207_165527\`

- Total: **71,861 files, 2,807.98 MB**.
- Free space before: 509.2 GB.
- A prior partial snapshot (`phase5_snapshot_20261207_165429`) from an aborted first attempt was left in place (not deleted) and is not referenced by this report.

---

## 2. What was captured

### 2.1 Git state (complete)
- `Q_Gaudrail_all_refs.bundle` — **60 refs**, SHA256 `7BB926F65C8954481CFF9F6A7494A41ED41C0481E5F15B2494D37282F06EF6CA`, 25,463,890 bytes.
  - `git bundle verify` → "The bundle records a complete history." / "is okay".
  - Contains: 16 local branches, all `origin/*` refs, tags `v0.8.0 v0.9.0 v1.0.0 v1.1.0 module7 backup/main-dd76b08`, `refs/stash`, and **every worktree HEAD** (`worktrees/.../HEAD`), including detached verification worktrees `6b16a3b` and `2f5ae89`.
- Per-worktree `*.status.txt` (porcelain), `*.tracked.patch` (`git diff HEAD --binary`), `*.stashes.txt`, and `*.untracked.tgz` for all 17 worktrees.

### 2.2 Tracked-change patch applicability (verified)
Applied `--check` against a fresh clone of the bundle at each base commit — **all exit 0**:

| Worktree | Base commit | Result |
|---|---|---|
| Q_Gaudrail_main_candidate | e1c4c8c | apply_check_exit=0 |
| Q_Gaudrail_phase2 | 2c8b14f | apply_check_exit=0 |
| Q_Gaudrail_phase3_qv2 | bd00869 | apply_check_exit=0 |
| Q_Gaudrail_phase3 | 6b16a3b | apply_check_exit=0 |
| Q_Gaudrail_phase2_verification | 6b16a3b | apply_check_exit=0 |
| qg_clean | e1c4c8c | apply_check_exit=0 |

### 2.3 Untracked archives (integrity checked)
main_candidate 157 entries/1.41 MB; phase2 54/0.09 MB; phase3_qv2 46/8.59 MB; phase3 4/0.01 MB; phase2_verification 7/0.01 MB; primary 31/0.50 MB; research_qexp 33/0.13 MB; unified 2/0.02 MB; qg_clean 1. All `tar -tzf` parse OK.

### 2.4 IBM integration preservation (explicit, hash-matched)
Copied to `...\IBM_INTEGRATION\` and confirmed SHA256 MATCH against source:
- `src/q_guardian/api/v1/endpoints/ibm_quantum.py`
- `src/q_guardian/ui/static/js/views/ibm_quantum_dashboard.js`
- `tests/unit/test_ibm_quantum_integration.py`
- `fix_ibm_dashboard.py`, `fix_ibm_dashboard2.py`, `fix_ibm_dashboard3.py`, `fix_ibm_dashboard4.py`

These are UNCOMMITTED/untracked in main_candidate; now preserved both in the untracked archive and as explicit copies. No IBM job submitted; hardware remains unvalidated.

### 2.5 Ignored artifacts, datasets, logs (copied + hash-verified)
`...\IGNORED_ARTIFACTS\main_candidate\` — every tree `OK=True`, 0 mismatches:
- `artifacts/campaign_cache` (4 files), `artifacts/datasets` (8, incl. deepset prompt-injections splits), `artifacts/quantum_model_v1` (4), `artifacts/quantum_model_v2` (3), `artifacts/training` (17), `mongodb_backups` (3), `logs` (2).

### 2.6 Sensitive config (preserved, contents never printed)
`...\SENSITIVE\main_candidate\.env` and `.env.backup` copied; hashes recorded (`.env` MATCH, `.env.backup` MATCH). These are secrets: keep the snapshot private; never commit or share.

### 2.7 Live MongoDB data dirs (manifest-only, intentionally NOT copied)
- `mongodb_data_27017` — 52 files / 204.03 MB: manifest recorded only.
- `test_mongodb_data` — 37 files / 206.13 MB: manifest recorded only.
Rationale: copying a live WiredTiger directory is unsafe/inconsistent and could risk the running DB. **Recommended later step: `mongodump` under explicit approval** (no DB action taken).

### 2.8 Non-git workspace + research (copied + verified)
`...\NON_GIT\`:
- `Q_Gaudrail_backups` 231 files OK; `Q_Gaudrail_backup_20261204` 2 OK; `Q_Gaudrail_recovery` 3 OK; `Q_Gaudrail_recovery_raw` 36 OK; `Q_Gaudrail_research_backup_20261205` 2 OK.
- `Q_Gaudrail_research` — **71,460 files / 2,703.46 MB copied, count+size MATCH, 10/10 random sample hashes MATCH** (0 mismatches).
- `quantumdev-studio.bundle` (relocated IDE repo) SHA256 `075D9B68EC833A5C87CDDEBCD17C0EF5A1E252DF0D5FC93B4BEFE922D0F5A8F3`.

### 2.9 Referenced (not duplicated) large pre-existing backups (hashed)
- `Q_Gaudrail_main_candidate.zip` SHA256 `D4C153125FD30EE847AC3247117C3E2C9D72C655072BD27D11D51DDCB87CCE4F` (338.71 MB).
- `_backups\main_migration_20261204\origin_main_dd76b08.bundle` and `unified_2a0b326.bundle`.
- `_backups\unified_20261204\unified.bundle` + patch.

`build/` and `dist/` were intentionally skipped as reconstructible (recorded in the artifacts manifest).

---

## 3. Recoverability instructions (verified approach)

1. `git clone -b release/v2.0.0-publication <root>\Q_Gaudrail_all_refs.bundle <dst>` (verified: head = `e1c4c8c`, complete history).
2. In each restored worktree: `git checkout <base>` then `git apply <worktree>.tracked.patch`; extract `<worktree>.untracked.tgz` at the worktree root.
3. IBM files: restore from `IBM_INTEGRATION\` or the main untracked archive (hashes match).
4. Datasets/logs: restore from `IGNORED_ARTIFACTS\main_candidate\`.
5. Research: restore from `NON_GIT\Q_Gaudrail_research\` (verified full).
6. Mongo: restore from `mongodb_backups\` or a future approved `mongodump`.

---

## 4. Preservation alerts / discrepancies (IMPORTANT — owner attention)

1. **`QuantumDevTOOL` was relocated out of the workspace root** by a concurrent process (not this session): `D:\Projects\Quantum\QuantumDevTOOL` → **`D:\Projects\QuantumDevTOOL`**. Its `.git` remains broken/uninspectable (0 files). `quantumdev-studio` (independent IDE repo, `main` @0548e7b) was bundled to the snapshot. Phase 4 report 13's path is now stale; the assets are preserved.
2. **A concurrent writer is active in the workspace**: it created `00A_/00B_/00C_...coverage CSVs` in `PHASE_4`, and is actively editing the temp worktree `C:\...\Temp\opencode\qg_clean` (README.md, pyproject.toml, tests/unit/test_auth.py, tests/unit/test_f21_deserialization.py modified; QUICKSTART.md added). The snapshot captured `qg_clean` at snapshot time (5 dirty entries). This session did not author those changes.
3. **Live Mongo data not copied** (see 2.7) — by design, to avoid DB risk. Recommend approved `mongodump`.
4. **Secret material inside snapshot** (`.env`, `.env.backup`) — protect the backup directory; do not upload/commit.

No corrective action was taken on 1–3 (preservation-only). Awaiting owner direction.

---

## 5. Constraint confirmation

- No source, test, dataset, dependency, DB, port, or credential modified.
- No merge, rebase, reset, cherry-pick, commit, or push performed.
- No real IBM QPU execution; no simulator substitution; no fabricated evidence.
- Supplementary 00A/00B/00C kept; the 12 required Phase 4 CSVs untouched.
- Every copy is additive and hash-verified; originals left intact.

---

## 6. Stop point

Snapshot is **verified recoverable**. Per owner instruction, **broad subsystem integration is paused**. Next planned actions (pending approval): Step 2 capture IBM feature as a tracked commit; Step 3 commit the in-progress package refactor in isolation — and address the concurrent-writer / relocated-tool alerts above.
