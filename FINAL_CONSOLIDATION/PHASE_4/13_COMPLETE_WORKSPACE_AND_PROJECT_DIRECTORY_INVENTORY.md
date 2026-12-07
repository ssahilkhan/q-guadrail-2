# 13 — Complete Workspace and Project Directory Inventory

Status: Phase 4 evidence report. Read-only. Data: `workspace_project_inventory.csv`.

Root inventoried: `D:\Projects\Quantum`. Everything below was enumerated directly. Secrets files were identified but **not opened**.

---

## 13.1 Top-level contents (VERIFIED)

Directories:
`logs`, `QuantumDevTOOL`, `Q_Gaudrail*` (22 directories), `src` (empty), `_backups`.

Files:
`GitHub pat.txt` (104 B — **DO NOT READ**), `Q_Gaudrail_check_coe.py`, `Q_Gaudrail_check_paper.py`, `Q_Gaudrail_final_check.py`, `Q_Gaudrail_search_tex.py`, `Q_Gaudrail_verification.py`, `Q_Gaudrail_main_candidate.zip` (355,163,160 B).

---

## 13.2 Git reality (VERIFIED)

Only **3 real `.git` directories**:
1. `QuantumDevTOOL\.git` — present but `git` reports "not a git repository" → **uninspectable-by-git**.
2. `QuantumDevTOOL\quantumdev-studio\.git` — independent repo, `main`, HEAD `0548e7b4a5ee318c4dc89224b4c994ab618ef3a7`, 2026-07-10, `v0.3.0 Workspace` (IDE shell). **Separate product, unrelated to Q-Guardian runtime.**
3. `Q_Gaudrail\.git` — the primary Q-Guardian repo (worktrees hang off it).

All other `Q_Gaudrail_*` dirs are either **worktrees** (`.git` file) or **plain copies/backups** (no git). Classification per entry is in `workspace_project_inventory.csv`.

---

## 13.3 Directory classification

| Directory | Kind | Class |
|---|---|---|
| Q_Gaudrail | main repo working dir (`feature/auth-middleware-wiring` @96dca74) | git-main |
| Q_Gaudrail_main_candidate | worktree (HEAD `e1c4c8c`) | consolidation target |
| Q_Gaudrail_integration_wt | worktree (a8f00dd) | integration staging |
| Q_Gaudrail_phase2 | worktree (2c8b14f) + 168 dirty | phase2 + unique extras |
| Q_Gaudrail_phase2_verification | worktree (6b16a3b) | verification |
| Q_Gaudrail_phase3 | worktree (6b16a3b) | phase3 |
| Q_Gaudrail_phase3_qv2 | worktree (bd00869) + 23 dirty | qv2 model work |
| Q_Gaudrail_phase5 | worktree (0331f8e) | frontend/sdk/security |
| Q_Gaudrail_phase6 | worktree (208b224) | deployment hardening |
| Q_Gaudrail_phase7 | worktree (264647f) | detection reliability |
| Q_Gaudrail_phase7_backup_20261204 | backup worktree (264647f) | cold backup |
| Q_Gaudrail_recovery_wt | worktree (a813d13) | recovery replay |
| Q_Gaudrail_research_qexp_… | worktree (2f5ae89) + 1 dirty | quantum experiment report |
| Q_Gaudrail_unified | worktree (2a0b326) | unified inference |
| Q_Gaudrail_backups | non-git | patches/evidence/migration snapshots |
| Q_Gaudrail_backup_20261204 | non-git | 2 migration/report md |
| Q_Gaudrail_recovery | non-git | 35-file patch + manifest + sha256 |
| Q_Gaudrail_recovery_raw | non-git | raw 35 files |
| Q_Gaudrail_research | non-git | research paper workspace (classical_validation, ml_contribution_audit, quantum_advantage, paper, framework, pinned_914dec0, data, runs, tools) |
| Q_Gaudrail_research_backup_20261205 | non-git | research zip + sha256 |
| _backups | non-git | `main_migration_20261204/origin_main_dd76b08.bundle`, `unified_2a0b326.bundle`, `research_workspace_manifest_20261206.jsonl` |
| QuantumDevTOOL | broken git | dev tooling |
| QuantumDevTOOL/quantumdev-studio | repo (0548e7b) | IDE product |
| src | empty | scratch |
| logs | logs | `q_guardian.log` |

External worktrees (outside root, same repo): `C:/Users/hp/AppData/Local/Temp/opencode/qg_clean` (e1c4c8c), `D:/QGuardianData/fix_work/{ci(57c9b5c), docs_wt(216372b), pr13(53d1a6d)}`.

---

## 13.4 Source-package size by directory (VERIFIED counts, `src/q_guardian` recursive)

| Directory | Files |
|---|---|
| Q_Gaudrail | 1627 |
| main_candidate | 1336 |
| unified | 1529 |
| phase7 / phase7_backup | 1264 each |
| phase5 | 1193 |
| phase6 | 848 |
| phase2 | 835 |
| integration_wt / recovery_wt | 462 each |
| phase3_qv2 | 464 |

(Counts include non-source files such as artifacts/build output where present; they indicate scale, not code quality.)

---

## 13.5 Uninspectable / restricted items

- `QuantumDevTOOL\.git`: **declared uninspectable-by-git** (broken/empty). Documented, not repaired.
- `GitHub pat.txt`: identified (104 B), **never opened**.
- Docker daemon not running → no container inspection (not started).
- No mongosh → Mongo inspected read-only via `pymongo`.
