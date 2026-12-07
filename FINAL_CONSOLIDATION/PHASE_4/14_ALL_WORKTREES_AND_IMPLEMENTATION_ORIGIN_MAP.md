# 14 — All Worktrees and Implementation Origin Map

Status: Phase 4 evidence report. Read-only. Data: `all_repository_and_worktree_inventory.csv`, `implementation_origin_and_history.csv`.

---

## 14.1 One repo, many worktrees (VERIFIED)

All `Q_Gaudrail_*` source worktrees descend from the single repository `D:\Projects\Quantum\Q_Gaudrail\.git`. `git rev-list --left-right --count HEAD...branch` was used, where **the first number = commits unique to HEAD `e1c4c8c`**.

| Worktree / ref | Tip | Branch | Ahead | Behind | Dirty | Origin role |
|---|---|---|---|---|---|---|
| main_candidate | e1c4c8c | release/v2.0.0-publication | 0 | 0 | 92 | current tip (target) |
| release/main-candidate | 216372b | release/main-candidate | 0 | 14 | — | github release tip |
| fix/pr13-release-blockers | 53d1a6d | fix/pr13 | 0 | 16 | — | PR13 blockers |
| ci/repair-pr-checks | 57c9b5c | ci/repair-pr-checks | **1** | 32 | — | only unmerged branch |
| phase3/quantum-model-v2 | bd00869 | phase3/qv2 | 0 | 32 | — | qv2 model work |
| feature/auth-middleware-wiring | 96dca74 | auth | 0 | 77 | 31 | old auth lineage |
| integration/recovery-replay | a8f00dd | integration | 0 | 41 | 0 | integration staging |
| recovery/main-candidate-functional-fixes | a813d13 | recovery | 0 | 41 | 0 | duplicate replay |
| integration/unified-inference | 2a0b326 | unified | 0 | 48 | 2 | unified inference |
| integration/phase7 | 264647f | phase7 | 0 | 51 | 0 | detection reliability |
| feature/phase6-deployment-hardening | 208b224 | phase6 | 0 | 78 | 0 | deployment |
| feature/phase5-frontend-ops | 0331f8e | phase5 | 0 | 93 | 0 | frontend/sdk/security |
| phase2/architecture | 2c8b14f | phase2 | 0 | 94 | 168 | early arch + hardening |
| pr12 | dd76b08 | pr12 | 0 | 106 | — | historical bundle |
| feature/bayesian-fusion | c72a001 | fusion | 0 | 106 | — | historical |
| main | 179e3a8 | main | 0 | 107 | — | historical |
| tag v1.1.0 | — | tag | — | — | — | release tag |
| ancestor | b5c3f53 | (merge-base) | — | — | — | Module 7 commit (NOT HEAD) |

External worktrees: `qg_clean` (e1c4c8c, detached, temp), `fix_work/ci` (57c9b5c), `fix_work/docs_wt` (216372b detached), `fix_work/pr13` (53d1a6d).

---

## 14.2 Implementation origin / lineage (VERIFIED inference)

```mermaid
flowchart LR
  M1[Module progression] --> V11[v1.1.0]
  V11 --> AUTH[feature/auth 96dca74]
  V11 --> P2[phase2/architecture 2c8b14f]
  P2 --> P3[phase3/qv2 bd00869]
  P2 --> P5[phase5 0331f8e]
  P5 --> P6[phase6 208b224]
  P6 --> P7[phase7 264647f]
  AUTH --> INT[integration/recovery a8f00dd]
  P7 --> INT
  INT --> REC[recovery a813d13]
  P7 --> UNI[unified 2a0b326]
  UNI --> REL[release/main 216372b]
  REC --> REL
  REL --> PR13[fix/pr13 53d1a6d]
  PR13 --> CI[ci/repair-pr-checks 57c9b5c]
  CI --> HEAD[main_candidate e1c4c8c]
```

Interpretation: all branches are **ancestors of HEAD** except `ci/repair-pr-checks` (1 commit that HEAD lacks). `fix/pr13` and `release/main` are recent ancestors (14–16 behind). This matches the low behind-counts and confirms main_candidate is the newest integration point.

---

## 14.3 Where each unique implementation lives (VERIFIED)

| Unique implementation | Location | In HEAD? |
|---|---|---|
| IBM endpoints + dashboard + test | main_candidate working tree | **No (untracked)** |
| phase2 sdk extras (`audit/auth/handles/permissions`) | phase2 worktree | No |
| phase2 response extras (`coordinator`, `sdk_plugin`, `notifications/_http`) | phase2 worktree | No |
| qv2 model bundle (pre-integration copy) | phase3_qv2 worktree | No (repacked copy is in artifacts/quantum_model_v2_phase3) |
| CI repair commit | ci/repair-pr-checks | **No (1 ahead)** |
| Larger PennyLane backend | phase7 / unified | Compare vs main 13,760 vs 13,900 |
| Research outputs | research/ + external Q_Gaudrail_research | partial / external |
| Archify diagrams/scripts | Q_Gaudrail primary untracked | No |

---

## 14.4 Preservation conclusion

Nothing in any worktree may be deleted or reset. The unique items above are the concrete "preserve-first" set for Phase 5 (report 10). Origin/lineage is recorded so adjudication uses evidence, not recency.
