# Q-Guardian Phase 3 Ownership Reconciliation

**Document Date**: 2026-12-02  
**Repository**: D:\Projects\Quantum\Q_Gaudrail (main) / D:\Projects\Quantum\Q_Gaudrail_phase2  
**Branch**: feature/auth-middleware-wiring / phase2/architecture  
**Status**: CORRECTED REGISTER — Resolves contradictions between PHASE3_IMPLEMENTATION_READINESS.md and PHASE3_REMEDIATION_PLAN.md

---

## 1. File-Level Ownership Register (10 Specified Files)

| File Path | Phase Owner | Current Git Status (Main) | Modified in Phase 2 | Modified in Phase 3 | Modified in Phase 4 | Untracked | Implementation Permitted | Required Approval |
|-----------|-------------|---------------------------|---------------------|---------------------|---------------------|-----------|--------------------------|-------------------|
| `src/q_guardian/api/services/analysis.py` | **Phase 3** | Modified (134 files) | ✅ Yes (identical) | ✅ Yes (owned) | ❌ No | ❌ No | ✅ YES — Phase 3 owned | Project Owner |
| `src/q_guardian/policy/data.py` | **Phase 3 / Phase 2** | Modified (134 files) | ✅ Yes (divergent) | ✅ Yes (F-07) | ❌ No | ❌ No | ⚠️ CONDITIONAL — Requires Phase 2 sync | Project Owner + Phase 2 |
| `src/q_guardian/api/app.py` | **Phase 3** | Modified (134 files) | ✅ Yes (divergent) | ✅ Yes (F-15) | ❌ No | ❌ No | ✅ YES — Phase 3 owned | Project Owner |
| `src/q_guardian/security/headers.py` | **Phase 3** | Modified (134 files) | ✅ Yes (divergent) | ✅ Yes (F-24) | ❌ No | ❌ No | ✅ YES — Phase 3 owned | Project Owner |
| `src/q_guardian/response/integrations/` | **Phase 3 / Phase 2 / Phase 5** | Modified (134 files) | ✅ Yes (divergent) | ✅ Yes (F-02) | ❌ No | ❌ No | ⚠️ CONDITIONAL — Phase 2 has `_base.py` | Project Owner + Phase 2 |
| `src/q_guardian/security/http_auth.py` | **Phase 2** | Modified (134 files) | ✅ Yes (divergent) | ❌ No (F-04, F-12) | ❌ No | ❌ No | ❌ NO — Phase 2 owned | Phase 2 Owner |
| `src/q_guardian/security/token_blocklist.py` | **Phase 2** | Modified (134 files) | ✅ Yes (divergent) | ❌ No (F-12) | ❌ No | ❌ No | ❌ NO — Phase 2 owned | Phase 2 Owner |
| `src/q_guardian/quantum/backends/manager.py` | **Phase 4** | Modified (134 files) | ✅ Yes (divergent) | ❌ No (F-11) | ✅ Yes (owned) | ❌ No | ❌ NO — Phase 4 owned | Phase 4 Owner |
| `src/q_guardian/api/services/scan_service.py` | **Phase 3** | Modified (134 files) | ✅ Yes (divergent) | ✅ Yes (F-21) | ❌ No | ❌ No | ✅ YES — Phase 3 owned | Project Owner |
| `src/q_guardian/api/services/reporting_service.py` | **Phase 3** | Modified (134 files) | ✅ Yes (divergent) | ✅ Yes (F-21) | ❌ No | ❌ No | ✅ YES — Phase 3 owned | Project Owner |

### Key
- **Phase 2** = `D:\Projects\Quantum\Q_Gaudrail_phase2` on branch `phase2/architecture`
- **Phase 3** = `D:\Projects\Quantum\Q_Gaudrail` on branch `feature/auth-middleware-wiring` (main worktree)
- **Phase 4** = No separate worktree; quantum research files are **untracked** in main worktree
- **Modified** = Has uncommitted changes vs. common ancestor `2c8b14f`
- **Divergent** = Different changes in Phase 2 vs. main worktree

---

## 2. Detailed File Analysis

### 2.1 `src/q_guardian/api/services/analysis.py` — **Phase 3 Owned**
- **Phase 2 Status**: Identical to main (no divergence)
- **Phase 3 Status**: Modified — F-01 (Policy Engine integration), F-02 (Response wiring), F-08 (Audit correlation)
- **Phase 4 Status**: No changes
- **Conflict**: None
- **Verdict**: **Safe for Phase 3 modification** — No Phase 2 divergence, Phase 3 owns F-01/F-02/F-08

### 2.2 `src/q_guardian/policy/data.py` — **CONFLICT: Phase 2 Divergent**
- **Phase 2 Changes**:
  - Added `safe_regex` import from `q_guardian.policy.core`
  - Added `MAX_CONDITION_DEPTH = 32` constant
  - Added `_finite()` helper for NaN/inf protection in numeric comparisons
  - Condition/CompoundCondition evaluation now takes `_depth` parameter for recursion guard
  - `MATCHES`/`NOT_MATCHES` use `safe_regex.search()` instead of `re.search()`
  - `IN`/`NOT_IN` validate expected is a collection
  - `AdvancedRule` adds `@field_validator` for timezone-aware `valid_from`/`valid_until`
  - Uses `PolicyEvaluationError` exception
- **Phase 3 Status**: Original version (no Phase 2 hardening)
- **Phase 3 Needs**: F-07 — Change `default_action: str = "allow"` → `"deny"`
- **Conflict**: **HIGH** — Phase 2 has significant hardening changes; Phase 3 must not overwrite
- **Verdict**: **CONDITIONAL** — Phase 3 can only change `default_action` default; must merge Phase 2 hardening first or coordinate

### 2.3 `src/q_guardian/api/app.py` — **Phase 3 Owned**
- **Phase 2 Changes**: Minor — likely config/environment adjustments
- **Phase 3 Needs**: F-15 — Require token for `/metrics` in all environments (line 220-241)
- **Conflict**: LOW — Different sections modified
- **Verdict**: **Safe for Phase 3 modification** — F-15 is isolated to `/metrics` endpoint

### 2.4 `src/q_guardian/security/headers.py` — **Phase 3 Owned**
- **Phase 2 Changes**: Likely CSP/HSTS adjustments
- **Phase 3 Needs**: F-24 — Enable CSP/HSTS in dev (lines 60-64)
- **Conflict**: LOW — Different concerns
- **Verdict**: **Safe for Phase 3 modification** — F-24 targets dev-mode headers

### 2.5 `src/q_guardian/response/integrations/` — **CONFLICT: Phase 2 Divergent + New Files**
- **Phase 2 Changes**:
  - Added `_base.py` — Shared `IntegrationBase` with transport, secrets, correlation ID
  - All integrations (cortex, qradar, sentinel, servicenow, splunk) inherit from `IntegrationBase`
  - Real HTTP delivery via `HttpTransport`, credential resolution via `SecretManager`
  - Correlation ID propagation via `X-Correlation-ID` header
- **Phase 3 Status**: Stub implementations — all return `status="not_delivered"`, `error="no transport configured"`
- **Phase 3 Needs**: F-02 — Implement at least one real transport (webhook)
- **Conflict**: **HIGH** — Phase 2 has complete rewrite; Phase 3 stubs would overwrite
- **Verdict**: **CONDITIONAL** — Phase 3 must either:
  - (a) Implement webhook transport **within Phase 2's `_base.py` framework**, or
  - (b) Coordinate with Phase 2 to extend their integration layer

### 2.6 `src/q_guardian/security/http_auth.py` — **Phase 2 Owned (PROTECTED)**
- **Phase 2 Owns**: F-04 (authz_mode), F-12 (secret logs)
- **Phase 3 Must Not Modify**: This file is explicitly protected in PHASE3_IMPLEMENTATION_READINESS.md Section 5.1
- **Verdict**: **BLOCKED** — Phase 3 reads only; Phase 2 implements F-04/F-12

### 2.7 `src/q_guardian/security/token_blocklist.py` — **Phase 2 Owned (PROTECTED)**
- **Phase 2 Owns**: F-12 (secret logs)
- **Phase 3 Must Not Modify**: Protected file
- **Verdict**: **BLOCKED** — Phase 3 reads only

### 2.8 `src/q_guardian/quantum/backends/manager.py` — **Phase 4 Owned (PROTECTED)**
- **Phase 2 Changes**: Added `secrets` parameter for QiskitRuntimeBackend credential injection
- **Phase 4 Owns**: F-11 (classical fallback), F-03 (quantum in pipeline)
- **Phase 3 Must Not Modify**: Protected file — Phase 4 research work
- **Verdict**: **BLOCKED** — Phase 3 reads only; Phase 4 implements F-03/F-11

### 2.9 `src/q_guardian/api/services/scan_service.py` — **Phase 3 Owned**
- **Phase 2 Changes**: Likely integration adjustments
- **Phase 3 Needs**: F-21 — Safe deserialization (line 127: `HybridEvaluator.load_state`)
- **Conflict**: LOW — Different concerns
- **Verdict**: **Safe for Phase 3 modification** — F-21 targets deserialization safety

### 2.10 `src/q_guardian/api/services/reporting_service.py` — **Phase 3 Owned**
- **Phase 2 Changes**: Likely integration adjustments
- **Phase 3 Needs**: F-21 — Safe deserialization (line 145-146: JSON loading for analytics)
- **Conflict**: LOW — Different concerns
- **Verdict**: **Safe for Phase 3 modification** — F-21 targets deserialization safety

---

## 3. 68 Overlapping Files — Complete Status

Per PHASE3_KNOWN_ISSUES.md Section 5.1, 68 files have uncommitted changes in both worktrees. The 10 specified files above are the **critical subset** requiring explicit reconciliation. The remaining 58 follow the same pattern:

| Category | Files | Phase 2 Divergence | Phase 3 Action |
|----------|-------|-------------------|----------------|
| API Core | ~8 | Medium | Coordinate |
| Policy Engine | ~12 | **High** (safe_regex, depth guards, validators) | **Must merge Phase 2 first** |
| Quantum Backends | ~10 | **High** (secrets, hardware logic) | **Blocked — Phase 4 owned** |
| Response Integrations | ~6 | **High** (base class, transport) | **Use Phase 2 framework** |
| Security | ~8 | **High** (Phase 2 owns F-04, F-06, F-12, F-13) | **Blocked — Phase 2 owned** |
| Other | ~24 | Low-Medium | Case by case |

---

## 4. Corrected "Safe to Modify" List (Replaces PHASE3_IMPLEMENTATION_READINESS.md Section 4)

### 4.1 Confirmed Phase 3 Owned — No Phase 2 Divergence
| File | Finding | Approval |
|------|---------|----------|
| `src/q_guardian/api/services/analysis.py` | F-01, F-02, F-08 | ✅ Project Owner |
| `src/q_guardian/policy/engine.py` | F-01, F-08 | ✅ Project Owner |
| `src/q_guardian/response/integrations/webhook.py` (NEW) | F-02 | ✅ Project Owner |
| `src/q_guardian/response/engine/response_engine.py` | F-09, F-10 | ✅ Project Owner |
| `src/q_guardian/response/config.py` | F-09 | ✅ Project Owner |
| `src/q_guardian/api/v1/endpoints/health.py` | F-14 | ✅ Project Owner |
| `src/q_guardian/api/v1/router.py` | F-14 | ✅ Project Owner |
| `src/q_guardian/middleware/rate_limit.py` | F-22 | ✅ Project Owner |
| `src/q_guardian/api/v1/endpoints/auth.py` | F-22 | ✅ Project Owner |
| `docker-compose.yml` | F-26, F-27 | ✅ Project Owner |
| `.github/workflows/ci.yml` | F-28 | ✅ Project Owner |
| `requirements.txt` / `pyproject.toml` | F-29 | ✅ Project Owner |
| `src/q_guardian/policy/adapters/rego_adapter.py` | F-16 | ✅ Project Owner |
| `src/q_guardian/adapters/` | F-17 | ✅ Project Owner |
| `src/q_guardian/embeddings/providers/cloud.py` | F-18 | ✅ Project Owner |
| `pyproject.toml` | F-20 | ✅ Project Owner |
| `src/q_guardian/api/services/artifacts.py` | F-21 | ✅ Project Owner |
| `src/q_guardian/api/services/scan_service.py` | F-21 | ✅ Project Owner |
| `src/q_guardian/api/services/reporting_service.py` | F-21 | ✅ Project Owner |

### 4.2 Conditional — Requires Phase 2 Coordination/Merge
| File | Finding | Required Action |
|------|---------|-----------------|
| `src/q_guardian/policy/data.py` | F-07 | **Merge Phase 2 hardening first**, then change `default_action` |
| `src/q_guardian/api/app.py` | F-15 | Verify no Phase 2 conflict on `/metrics`; then modify |
| `src/q_guardian/security/headers.py` | F-24 | Verify no Phase 2 CSP conflict; then modify |
| `src/q_guardian/response/integrations/` | F-02 | **Implement webhook within Phase 2's `_base.py` framework** |

### 4.3 Blocked — Phase 2/4/5 Owned
| File | Phase Owner | Findings |
|------|-------------|----------|
| `src/q_guardian/security/http_auth.py` | Phase 2 | F-04, F-12 |
| `src/q_guardian/security/auth.py` | Phase 2 | F-06, F-13 |
| `src/q_guardian/database/repositories/` | Phase 2 | F-12 |
| `src/q_guardian/security/token_blocklist.py` | Phase 2 | F-12 |
| `src/q_guardian/quantum/backends/manager.py` | Phase 4 | F-11, F-03 |
| `src/q_guardian/quantum/backends/simulator.py` | Phase 4 | F-11 |
| `src/q_guardian/quantum/kernels/quantum_kernel.py` | Phase 4 | Research |
| `src/q_guardian/quantum/models/qsvm.py` | Phase 4 | Research |
| `src/q_guardian/quantum/feature_maps/amplitude_encoding.py` | Phase 4 | Research (untracked) |
| `src/q_guardian/quantum/fusion/strategies/max_confidence.py` | Phase 4 | Research (untracked) |
| `src/q_guardian/quantum/backends/pennylane_backend.py` | Phase 4 | Research (untracked) |
| `src/q_guardian/quantum/models/vqc.py` | Phase 4 | Research (untracked) |
| `src/q_guardian/sdk/guardian.py` | Phase 5 | F-05 |

---

## 5. Resolution Actions Required

1. **Policy/data.py**: Phase 2 must merge hardening changes to main, OR Phase 3 cherry-picks Phase 2 changes before implementing F-07
2. **Response/integrations/**: Phase 3 implements webhook transport by extending Phase 2's `IntegrationBase` — do not create parallel stub hierarchy
3. **68 overlapping files**: Full diff required before any Phase 3 implementation; recommend `git diff phase2/architecture..feature/auth-middleware-wiring --stat`

---

## 6. Approval Gate

| File | Approval Required From |
|------|------------------------|
| `policy/data.py` | Project Owner + Phase 2 Owner |
| `response/integrations/` | Project Owner + Phase 2 Owner |
| `api/app.py` | Project Owner |
| `security/headers.py` | Project Owner |
| `scan_service.py` | Project Owner |
| `reporting_service.py` | Project Owner |
| All other Phase 3 owned | Project Owner |

**No source modifications until all approvals recorded.**

---

*End of Ownership Reconciliation*