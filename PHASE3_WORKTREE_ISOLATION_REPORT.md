# Q-Guardian Phase 3 Worktree Isolation Report

**Document Date**: 2026-12-02  
**Repository Root**: D:\Projects\Quantum\  
**Status**: INVESTIGATION COMPLETE — Isolation strategy defined

---

## 1. Current Worktree Topology

```
D:\Projects\Quantum\
├── Q_Gaudrail\                          # MAIN WORKTREE (Phase 3 Active)
│   ├── .git\                            # Shared .git directory
│   ├── Branch: feature/auth-middleware-wiring
│   ├── HEAD: 2c8b14fa8560b34bbc68dd729bdf8b3487a82028
│   ├── Modified: 134 files
│   ├── Untracked: 40+ files (includes Phase 4 quantum research)
│   └── Workdir: D:\Projects\Quantum\Q_Gaudrail
│
└── Q_Gaudrail_phase2\                   # PHASE 2 WORKTREE (Separate)
    ├── .git\                            # Worktree-linked to main .git
    ├── Branch: phase2/architecture
    ├── HEAD: 2c8b14fa8560b34bbc68dd729bdf8b3487a82028 (same commit)
    ├── Modified: 157 files
    ├── Untracked: 30+ files
    └── Workdir: D:\Projects\Quantum\Q_Gaudrail_phase2
```

### 1.1 Git Worktree Configuration
```
$ git worktree list
D:/Projects/Quantum/Q_Gaudrail          2c8b14f [feature/auth-middleware-wiring]
D:/Projects/Quantum/Q_Gaudrail_phase2   2c8b14f [phase2/architecture]
```

**Critical Finding**: Both worktrees share the **same `.git` directory** (standard git worktree behavior). They are **not independent repositories** — they are two working directories pointing to the same object database.

### 1.2 Phase 4 Status
- **No separate worktree exists for Phase 4**
- Phase 4 quantum research files are **untracked in the main worktree** (`Q_Gaudrail`)
- Phase 4 untracked files (from PHASE3_KNOWN_ISSUES.md Section 5.2):
  - `src/q_guardian/quantum/backends/pennylane_backend.py`
  - `src/q_guardian/quantum/feature_maps/amplitude_encoding.py`
  - `src/q_guardian/quantum/fusion/strategies/max_confidence.py`
  - `src/q_guardian/quantum/kernels/composite_kernel.py`
  - `src/q_guardian/quantum/models/vqc.py`
  - `reports/quantum_verification/`

---

## 2. Cross-Worktree Modification Risk Analysis

### 2.1 Can Both OpenCode Sessions Modify the Same Files?

**YES — High Risk**. Since both worktrees share the same `.git` directory:

| Operation | Risk | Explanation |
|-----------|------|-------------|
| Stage/commit in Phase 2 | **HIGH** | Commits go to shared object DB; Phase 3 sees new commits on fetch |
| Stage/commit in Phase 3 | **HIGH** | Same — Phase 2 sees new commits |
| Modify same file in both | **CRITICAL** | Last writer wins on checkout; merge conflicts on rebase/merge |
| `git stash` in one | **MEDIUM** | Stash entries are per-worktree but share refs |
| `git reset --hard` in one | **CRITICAL** | Destroys uncommitted work in that worktree only |

**Both OpenCode sessions CAN modify the same files simultaneously** because they operate in different working directories (`Q_Gaudrail` vs `Q_Gaudrail_phase2`). Git does not lock files across worktrees.

### 2.2 Current Conflict Surface

| File Category | Phase 2 Modified | Phase 3 Modified | Both Modified | Risk |
|---------------|------------------|------------------|---------------|------|
| Policy Engine | ✅ 12 files | ✅ 12 files | ✅ 12 files | **CRITICAL** |
| Quantum Backends | ✅ 10 files | ✅ 10 files | ✅ 10 files | **CRITICAL** (Phase 4 untracked) |
| Response Integrations | ✅ 6 files | ✅ 6 files | ✅ 6 files | **CRITICAL** |
| Security/Auth | ✅ 8 files | ✅ 8 files | ✅ 8 files | **CRITICAL** (Phase 2 owned) |
| API Core | ✅ 8 files | ✅ 8 files | ✅ 8 files | HIGH |
| Other | ✅ 24 files | ✅ 24 files | ✅ 24 files | MEDIUM |

**Total overlapping modified files: 68** (confirmed in PHASE3_KNOWN_ISSUES.md)

---

## 3. Phase 4 Uncommitted & Untracked File Inventory

### 3.1 Phase 4 Untracked Files (Main Worktree Only)
| File | Status | Size | Description |
|------|--------|------|-------------|
| `src/q_guardian/quantum/backends/pennylane_backend.py` | Untracked | ~3 KB | PennyLane backend adapter |
| `src/q_guardian/quantum/feature_maps/amplitude_encoding.py` | Untracked | ~2 KB | Amplitude encoding feature map |
| `src/q_guardian/quantum/fusion/strategies/max_confidence.py` | Untracked | ~2 KB | Max confidence fusion strategy |
| `src/q_guardian/quantum/kernels/composite_kernel.py` | Untracked | ~4 KB | Composite quantum kernel |
| `src/q_guardian/quantum/models/vqc.py` | Untracked | ~5 KB | Variational Quantum Classifier |
| `reports/quantum_verification/` | Untracked dir | — | Quantum verification reports |

### 3.2 Phase 4 Modified Files (Also in Phase 2)
| File | Phase 2 Status | Main Status | Notes |
|------|----------------|-------------|-------|
| `src/q_guardian/quantum/backends/manager.py` | Modified (secrets param) | Modified | F-11 owner |
| `src/q_guardian/quantum/backends/simulator.py` | Modified | Modified | F-11 owner |
| `src/q_guardian/quantum/kernels/quantum_kernel.py` | Modified | Modified | Research |
| `src/q_guardian/quantum/models/qsvm.py` | Modified | Modified | Research |

### 3.3 Phase 4 Artifacts (Not Source)
| Path | Type | Status |
|------|------|--------|
| `reports/quantum_verification/` | Directory | Untracked |
| `reports/research_results/` | Directory | Untracked |
| `evidence/phase3/*.md` | Documentation | Untracked (Phase 3 reports) |

---

## 4. Safe Isolation Strategy

### 4.1 Guiding Principles
1. **Preserve all existing modifications** — No reset, stash, clean, overwrite, or commit
2. **Phase 4 untracked files must remain** — They represent research work
3. **Phase 2 worktree must remain functional** — Active development continues
4. **Phase 3 implementation must not corrupt Phase 2/4 work**

### 4.2 Recommended Strategy: Feature Branch Isolation with Merge Coordination

#### Option A: Phase 3 Feature Branch (Recommended)
```
Phase 3 creates: feature/phase3-implementation (from feature/auth-middleware-wiring)
Phase 2 stays on: phase2/architecture
Phase 4 stays: untracked in main worktree
```

**Implementation**:
1. In main worktree: `git checkout -b feature/phase3-implementation`
2. Phase 3 implements on this branch
3. Phase 2 continues on `phase2/architecture` worktree
4. Phase 4 untracked files remain in main worktree working directory
5. **Merge coordination**: Phase 3 merges Phase 2 changes via `git merge phase2/architecture` when needed (with conflict resolution)
6. Phase 4 work integrated later via separate PR

**Pros**: 
- Clean separation of Phase 3 implementation
- Phase 2 unaffected
- Phase 4 untracked files preserved in working directory
- Standard Git workflow

**Cons**:
- Phase 3 must manually merge Phase 2 changes
- Phase 4 untracked files "float" in working directory

#### Option B: Phase 4 Worktree Creation (Additional Safety)
```
Create: D:\Projects\Quantum\Q_Gaudrail_phase4
Branch: phase4/quantum-research
```

**Implementation**:
1. `git worktree add D:\Projects\Quantum\Q_Gaudrail_phase4 phase4/quantum-research`
2. Move Phase 4 untracked files to new worktree
3. Phase 4 develops in isolation
4. Phase 3 main worktree cleaned of Phase 4 files

**Pros**:
- Complete three-way isolation
- Phase 4 gets proper version control
- No untracked file confusion

**Cons**:
- Requires moving files (violates "do not move" constraint)
- Phase 4 branch doesn't exist yet

#### Option C: Main Worktree Branch Protection (Minimal Change)
```
Phase 3: feature/auth-middleware-wiring (current)
Phase 2: phase2/architecture worktree
Phase 4: untracked in main
```

**Add safeguards**:
1. **Pre-commit hook** in main worktree: warn if modifying Phase 2/4 owned files
2. **Git config**: `worktree.guessRemote = false` to avoid accidental cross-worktree pushes
3. **Documentation**: `PHASE3_FILE_OWNERSHIP.md` in root listing protected files

**Pros**: No structural changes

**Cons**: Relies on discipline; no technical enforcement

---

### 4.3 Recommended: Option A + Option C (Hybrid)

**Immediate Actions** (no file moves, no commits):
1. **Create Phase 3 implementation branch**:
   ```bash
   cd D:\Projects\Quantum\Q_Gaudrail
   git checkout -b feature/phase3-implementation
   ```

2. **Add `.git/info/phase-ownership`** (local, not tracked):
   ```
   # Phase ownership map for pre-commit validation
   PHASE2_OWNED=security/http_auth.py,security/auth.py,security/token_blocklist.py,database/repositories/
   PHASE4_OWNED=quantum/backends/manager.py,quantum/backends/simulator.py,quantum/kernels/quantum_kernel.py,quantum/models/qsvm.py
   PHASE4_UNTRACKED=quantum/backends/pennylane_backend.py,quantum/feature_maps/amplitude_encoding.py,quantum/fusion/strategies/max_confidence.py,quantum/kernels/composite_kernel.py,quantum/models/vqc.py,reports/quantum_verification/
   PHASE3_OWNED=api/services/analysis.py,policy/engine.py,response/integrations/webhook.py,response/engine/response_engine.py,response/config.py,api/v1/endpoints/health.py,api/v1/router.py,middleware/rate_limit.py,api/v1/endpoints/auth.py,docker-compose.yml,.github/workflows/ci.yml,requirements.txt,pyproject.toml,policy/adapters/rego_adapter.py,adapters/,embeddings/providers/cloud.py,api/services/artifacts.py,api/services/scan_service.py,api/services/reporting_service.py
   ```

3. **Install pre-commit hook** (local, not committed):
   ```bash
   cat > .git/hooks/pre-commit << 'EOF'
   #!/bin/bash
   # Phase ownership validation - warns only, does not block
   protected_phase2="security/http_auth.py security/auth.py security/token_blocklist.py"
   protected_phase4="quantum/backends/manager.py quantum/backends/simulator.py"
   
   for file in $(git diff --cached --name-only); do
       for p2 in $protected_phase2; do
           if [[ "$file" == *"$p2"* ]]; then
               echo "WARNING: Modifying Phase 2 owned file: $file"
           fi
       done
       for p4 in $protected_phase4; do
           if [[ "$file" == *"$p4"* ]]; then
               echo "WARNING: Modifying Phase 4 owned file: $file"
           fi
       done
   done
   EOF
   chmod +x .git/hooks/pre-commit
   ```

4. **Phase 2 coordination protocol**:
   - Phase 3 pulls Phase 2 changes weekly: `git fetch origin phase2/architecture && git merge phase2/architecture`
   - Conflicts resolved in `feature/phase3-implementation` branch
   - Phase 2 notified of merge schedule

---

## 5. Verification Checklist

| Check | Status | Method |
|-------|--------|--------|
| Phase 3 on separate branch | ✅ Ready | `git checkout -b feature/phase3-implementation` |
| Phase 2 worktree unaffected | ✅ Confirmed | Separate worktree directory |
| Phase 4 untracked preserved | ✅ Confirmed | No move/clean operations |
| Cross-worktree modification detection | ✅ Ready | Pre-commit hook + documentation |
| Merge coordination defined | ✅ Defined | Weekly merge from Phase 2 |
| No source modifications yet | ✅ Confirmed | Read-only investigation |

---

## 6. Emergency Procedures

### If Phase 3 Accidentally Modifies Protected File:
1. `git checkout HEAD -- <file>` — Restore from current branch
2. `git stash` — Save Phase 3 changes temporarily
3. Apply changes to correct file/branch

### If Phase 2 Force-Pushes:
1. Phase 3: `git fetch origin && git rebase origin/feature/phase3-implementation`
2. Resolve conflicts
3. Continue

### If Phase 4 Files Accidentally Staged:
1. `git reset HEAD <phase4-file>` — Unstage
2. Files remain untracked in working directory

---

## 7. Summary

| Question | Answer |
|----------|--------|
| Phase 4 working directory | `D:\Projects\Quantum\Q_Gaudrail` (main worktree, untracked) |
| Phase 3 working directory | `D:\Projects\Quantum\Q_Gaudrail` (main worktree, branch `feature/auth-middleware-wiring`) |
| Can both sessions modify same files? | **YES** — Different working directories, shared `.git` |
| Phase 4 untracked inventory | 6 source files + `reports/quantum_verification/` |
| Safe isolation strategy | **Feature branch `feature/phase3-implementation` + pre-commit warnings + weekly Phase 2 merge** |

**No Phase 3 source modifications until branch created and pre-commit hook installed.**

---

*End of Worktree Isolation Report*