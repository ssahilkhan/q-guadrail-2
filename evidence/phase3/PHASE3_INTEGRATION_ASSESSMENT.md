# Q-Guardian Phase 3 Integration Architecture Assessment

**Assessment Date**: 2026-12-02  
**Repository**: D:\Projects\Quantum\Q_Gaudrail  
**Branch**: feature/auth-middleware-wiring  
**HEAD**: 2c8b14fa8560b34bbc68dd729bdf8b3487a82028  
**Worktree**: Main (Phase 3 workstream)

---

## 1. Executive Summary

This assessment documents the integration architecture of Q-Guardian's six foundational modules as found in the working tree at HEAD `2c8b14f`. The assessment is **read-only** and makes no modifications.

**Key Finding**: Q-Guardian currently operates as **six individually implemented modules with minimal cross-module integration**. The live API path (`api/services/analysis.py` → `ThreatAnalysisPlugin`) uses only:
- Rule-based analysis (PromptSecurity pipeline)
- Optional classical ML detectors (via `HybridEvaluatorPromptDetector`)

It **does NOT** integrate with:
- Policy Engine (`policy/`)
- Response Integrations (`response/`)
- Quantum Backend (except via optional ML detector registration, which is not the quantum inference path)
- SDK Authentication/Authorization (the SDK is a framework facade, not an API client)
- Secrets Management (used for JWT/API keys at startup, but not by the analysis pipeline)

---

## 2. Workstream Boundaries (Safety Context)

| Workstream | Location | Branch | Status | Protected From Phase 3 |
|------------|----------|--------|--------|------------------------|
| **Phase 2** (Security/Architecture) | `D:/Projects/Quantum/Q_Gaudrail_phase2` | `phase2/architecture` | 157 modified files | **YES** - Do not modify |
| **Phase 3** (Integration) | `D:/Projects/Quantum/Q_Gaudrail` | `feature/auth-middleware-wiring` | 134 modified files | Current workstream |
| **Phase 4** (Quantum Research) | Not a separate worktree | — | Uncommitted in main | **YES** - Do not modify quantum/* files |

**Overlap**: 68 files modified in both worktrees (see `PHASE3_ARCHITECTURE_REPORT.md` for list). Phase 3 must not modify overlapping files without owner approval.

**Phase 3 Ownership Boundary**: 
- NEW files only under `evidence/phase3/`
- NEW integration tests under `tests/integration/phase3/` or `tests/e2e/`
- NO modifications to `src/q_guardian/quantum/*` (Phase 4)
- NO modifications to security remediation in `src/q_guardian/security/*` without approval
- NO modifications to existing tests

---

## 3. Module-by-Module Interface Assessment

### Module A: SDK Authentication (`src/q_guardian/sdk/`, `src/q_guardian/security/auth.py`, `http_auth.py`, `token_blocklist.py`)

| Aspect | Details |
|--------|---------|
| **Public Interface** | `Guardian` class in `sdk/guardian.py` (770 lines) — framework facade for plugin/event/hook management |
| **Exports** | `from q_guardian.sdk import Guardian` only |
| **Auth Methods** | `JWTService` (access/refresh tokens, HS256), `AuthenticationService` (user login/register), `APIKeyService` (qg_ prefix keys) |
| **Token Revocation** | `TokenBlocklistService` — MongoDB-backed, TTL-indexed, **fail-closed** on DB error |
| **API Integration** | **NONE** — SDK does not communicate with the Q-Guardian API; it's a local plugin framework |
| **Key Gaps** | • SDK has no HTTP client, no API endpoint config, no auth header injection<br>• `guardian.py` imports no HTTP libraries<br>• `scan_prompt()` dispatches to local plugins only |

**Relevant Files**:
- `src/q_guardian/sdk/guardian.py:94` — `Guardian` class
- `src/q_guardian/security/auth.py:143` — `JWTService`
- `src/q_guardian/security/auth.py:352` — `AuthenticationService`
- `src/q_guardian/security/auth.py:826` — `APIKeyService`
- `src/q_guardian/security/http_auth.py:84` — `Principal` dataclass (auth identity)
- `src/q_guardian/security/http_auth.py:160` — `get_current_principal` (FastAPI dependency)
- `src/q_guardian/security/token_blocklist.py:169` — `TokenBlocklistService`

---

### Module B: SDK Authorization / RBAC (`src/q_guardian/security/auth.py`, `http_auth.py`)

| Aspect | Details |
|--------|---------|
| **AuthorizationService** | `AuthorizationService.is_allowed(roles, permission, scopes=None)` at `auth.py:740` |
| **Role Permissions** | `DEFAULT_ROLE_PERMISSIONS` at `auth.py:695` — admin/operator/analyst/service |
| **Permission Format** | `resource:action` (e.g., `scan:create`, `analysis:read`, `apikey:manage`) |
| **Enforcement Mode** | `AUTHZ_MODE=report` (default) — **logs would-be denials, allows request**<br>`AUTHZ_MODE=enforce` — returns 403 on denial |
| **Route Declaration** | `require_permission("resource:action")` dependency at `http_auth.py:193` |
| **Startup Validation** | `validate_route_permissions(app)` at `http_auth.py:250` — fails startup if route lacks permission |
| **Always Enforced** | `apikey:manage` and API key scopes even in report mode (`http_auth.py:67`, `221`) |
| **Key Gaps** | • No tenant concept, no resource ownership checks<br>• Default role for self-registration is `analyst` (no `evaluation:create`)<br>• SDK has no authorization concept |

**Relevant Files**:
- `src/q_guardian/security/auth.py:687` — `AuthorizationService`
- `src/q_guardian/security/http_auth.py:58` — `PERMISSIONS` frozenset
- `src/q_guardian/security/http_auth.py:193` — `require_permission()`
- `src/q_guardian/security/http_auth.py:250` — `validate_route_permissions()`

---

### Module C: Secrets Management and JWT Rotation (`src/q_guardian/secret_management/`)

| Aspect | Details |
|--------|---------|
| **SecretManager** | `SecretManager` at `manager.py:42` — grants model, TTL cache, audit sink |
| **Provider** | `SecretProvider` protocol at `provider.py` — only `EnvProvider` implemented |
| **Grants** | `GRANTS` at `wiring.py:22` — default-deny per consumer:<br>`auth.jwt` → `SECRET_KEY`<br>`auth.bootstrap` → `AUTH_USERS`, `API_KEYS`<br>`database.mongo` → `MONGODB_URL`<br>`ml.datasets` → `HF_TOKEN` |
| **JWT Rotation** | **NONE** — single `SECRET_KEY`, no key ring, no rotation mechanism |
| **Token Blocklist** | Persistent revocation via MongoDB (separate from secret manager) |
| **Startup Check** | `secret_manager.require([("SECRET_KEY", "auth.jwt"), ("MONGODB_URL", "database.mongo")])` at `app.py:96` |
| **Audit** | Structured log sink; **audit failure blocks the read** (`manager.py:180`) |
| **Key Gaps** | • No JWT key rotation / key ring<br>• Only env provider (Vault/AWS/Azure/GCP are PLANNED)<br>• `pydantic-settings` cache still holds secret values after close<br>• `str(exc)` still logs secrets in some repositories |

**Relevant Files**:
- `src/q_guardian/secret_management/manager.py:42` — `SecretManager`
- `src/q_guardian/secret_management/wiring.py:22` — `GRANTS`
- `src/q_guardian/secret_management/wiring.py:33` — `build_secret_manager()`
- `src/q_guardian/secret_management/provider.py` — `SecretProvider` protocol

---

### Module D: Policy Engine (`src/q_guardian/policy/`)

| Aspect | Details |
|--------|---------|
| **Main Class** | `AdvancedPolicyEngine` at `engine.py:50` |
| **Evaluation** | `evaluate(context, policy_id?)` → `PolicyEvaluationResult` at `engine.py:172` |
| **Default Action** | `default_action="allow"` on policy at `data.py:187` — **DEFAULT-ALLOW** |
| **Rule Precedence** | Priority ascending (lower = higher priority) at `evaluator.py:55` |
| **Fail-Open** | If no active policies: `PolicyNotFoundError` raised at `engine.py:186`<br>If evaluation timeout: returns default action (`evaluator.py:76-79`)<br>If rule error: logs, marks errored, continues (`evaluator.py:60-63`) |
| **SDK Plugin** | `AdvancedPolicyPlugin` at `plugin.py:27` — implements `policy_engine` interface for `Guardian.enforce_policy()` |
| **API Integration** | **NONE** — live API path (`analysis.py`) does NOT import or call policy engine |
| **RBAC** | Optional `RBACManager` at `engine.py:323` — lazily initialized |
| **DSL Adapters** | Rego, Cedar, YAML, JSON — Rego is regex parser, not OPA |
| **Key Gaps** | • Default-allow policy semantics (not default-deny)<br>• Not wired into live scan path<br>• No audit logging of policy decisions to response/audit trail<br>• Conflict detection only at registration, not at evaluation |

**Relevant Files**:
- `src/q_guardian/policy/engine.py:50` — `AdvancedPolicyEngine`
- `src/q_guardian/policy/core/evaluator.py:19` — `PolicyEvaluator`
- `src/q_guardian/policy/plugin.py:27` — `AdvancedPolicyPlugin`
- `src/q_guardian/policy/data.py:187` — `default_action="allow"`

---

### Module E: Response Integrations (`src/q_guardian/response/`)

| Aspect | Details |
|--------|---------|
| **ResponseEngine** | `ResponseEngine.process(request)` at `engine/response_engine.py:54` — maps policy action → `ResponseAction` enum |
| **Action Map** | `_ACTION_MAP` at `response_engine.py:20` — "allow"→ALLOW, "block"→BLOCK, "warn"→WARN, etc. |
| **Orchestration** | `OrchestrationEngine.execute_playbook()` at `engine/orchestration_engine.py:40` — sequential steps with retry/rollback |
| **SIEM Integrations** | `SplunkIntegration`, `QRadarIntegration`, `SentinelIntegration`, `ServiceNowIntegration`, `CortexIntegration` — **ALL return `status="not_delivered"`** |
| **Notifications** | `Notifier` routes to `email`, `slack`, `teams`, `webhook` handlers — all stubs |
| **Playbooks** | `PlaybookDefinition`/`PlaybookStep` — library only, not connected to scan path |
| **API Integration** | **NONE** — `analysis.py:103-110` explicitly documents: `"status": "inactive", "detail": "Library only: not connected to the scan path"` |
| **Key Gaps** | • **No real network I/O** in any integration — all are placeholders<br>• No connection from policy decision → response execution<br>• No timeout/retry config for external calls<br>• No dead-letter queue for failed deliveries<br>• Idempotency cache exists but unused |

**Relevant Files**:
- `src/q_guardian/response/engine/response_engine.py:41` — `ResponseEngine`
- `src/q_guardian/response/engine/orchestration_engine.py:26` — `OrchestrationEngine`
- `src/q_guardian/response/integrations/splunk.py:15` — `SplunkIntegration` (all similar)
- `src/q_guardian/response/notifications/notifier.py:16` — `Notifier`
- `src/q_guardian/api/services/analysis.py:103` — component status shows "inactive"

---

### Module F: Quantum Backend (`src/q_guardian/quantum/`)

| Aspect | Details |
|--------|---------|
| **BackendManager** | `BackendManager` at `backends/manager.py:21` — registers, selects, health-checks backends |
| **Backends** | `LocalSimulatorBackend` (pure Python), `QiskitAerBackend`, `PennyLaneBackend`, `QiskitRuntimeBackend` |
| **Interface** | `QuantumBackend` ABC at `backends/base.py:12` — `execute_circuit()`, `transpile()`, `health()` |
| **Models** | `QSVMModel` at `models/qsvm.py:107` — sklearn SVC with precomputed quantum kernel |
| **Feature Maps** | Angle, ZZ, Pauli, Amplitude encoding |
| **Kernels** | `QuantumKernelEstimator` + `CompositeKernel` |
| **Fusion** | `HybridFusionEngine` with 5 strategies (WeightedVoting, Confidence, Stacking, Bayesian, Adaptive) |
| **API Integration** | **Partial** — `AnalysisService.models_status()` at `analysis.py:219` reports quantum backends and fusion strategies as "available" but `active: false`; `ThreatAnalysisPlugin` does NOT use quantum inference |
| **Reproducibility** | Simulator uses numpy RNG with seed (`simulator.py:82`, `160`) — seed affects all circuits globally |
| **Classical Fallback** | `get_active_or_fallback()` at `manager.py:126` — **never substitutes simulator for hardware** if hardware requested |
| **Key Gaps** | • Quantum path not connected to live scan pipeline<br>• No quantum inference in `ThreatAnalysisPlugin.scan_prompt()`<br>• QSVM requires manual training, not auto-wired<br>• Uncommitted changes in working tree (Phase 4?) — many modified quantum files |

**Relevant Files**:
- `src/q_guardian/quantum/backends/manager.py:21` — `BackendManager`
- `src/q_guardian/quantum/backends/simulator.py:66` — `LocalSimulatorBackend`
- `src/q_guardian/quantum/backends/base.py:12` — `QuantumBackend` ABC
- `src/q_guardian/quantum/models/qsvm.py:107` — `QSVMModel`
- `src/q_guardian/quantum/fusion/` — `HybridFusionEngine`

---

## 4. Cross-Module Integration Matrix

| From → To | Auth | Authz | Secrets | Policy | Response | Quantum | API Live Path |
|-----------|------|-------|---------|--------|----------|---------|---------------|
| **SDK (Guardian)** | ❌ No | ❌ No | ❌ No | ✅ Via plugin | ❌ No | ❌ No | ❌ No HTTP client |
| **Auth (JWT/API Key)** | — | ✅ Roles in token | ✅ SECRET_KEY via manager | ❌ No | ❌ No | ❌ No | ✅ `get_current_principal` |
| **Authz (RBAC)** | ✅ Reads roles | — | ❌ No | ❌ No | ❌ No | ❌ No | ✅ `require_permission` on routes |
| **Secrets** | ✅ Provides keys | ✅ Grants `auth.*` | — | ❌ No | ❌ No | ❌ No | ✅ Startup only |
| **Policy Engine** | ❌ No | ❌ No | ❌ No | — | ❌ No | ❌ No | ❌ **NOT CALLED** |
| **Response** | ❌ No | ❌ No | ❌ No | ❌ Not called | — | ❌ No | ❌ **NOT CONNECTED** |
| **Quantum** | ❌ No | ❌ No | ❌ No | ❌ No | ❌ No | — | ⚠️ Status only |

**Legend**: ✅ = Wired, ❌ = Not connected, ⚠️ = Partial/status only

---

## 5. Missing Connections (Integration Gaps)

### Critical (Security/Functional)
1. **Policy Engine → Live Scan Path**: `AnalysisService.scan()` never calls `AdvancedPolicyEngine.evaluate()`
2. **Policy Decision → Response Execution**: No code path from `PolicyEvaluationResult.action` to `ResponseEngine.process()`
3. **AuthZ Denial → Downstream Block**: In `AUTHZ_MODE=report`, denied requests still execute scan; no guard
4. **Quantum → Scan Pipeline**: `ThreatAnalysisPlugin` has no quantum inference step
5. **SDK → API**: `Guardian` class has no HTTP client; cannot be used as API client

### High (Observability/Correctness)
6. **Audit Trail**: Policy decisions, authz decisions, response executions not correlated in single audit log
7. **Error Propagation**: Response integration failures (`not_delivered`) don't affect client response
8. **Secrets in Logs**: `str(exc)` in repositories, `token_blocklist`, `job_runner` may leak secrets
9. **JWT Rotation**: No key ring, no rotation, single SECRET_KEY

### Medium (Operational)
10. **Response Timeout/Retry**: No config for external SIEM call timeouts
11. **Idempotency**: Cache exists in `ResponseEngine` but unused
12. **Quantum Determinism**: Simulator seed affects all circuits globally (correlated noise)

---

## 6. Incompatible Interfaces / Data Contracts

| Interface | Module A | Module B | Conflict |
|-----------|----------|----------|----------|
| **Identity Context** | `http_auth.Principal` (auth_type, subject, roles, jti, scopes) | `policy.data` uses generic `context: dict` | Policy evaluator expects arbitrary dict; no standard identity schema |
| **Policy Action** | `http_auth` uses `resource:action` permissions | `policy.data.AdvancedRule.action` is free string (e.g., "allow", "block") | Action mapping in `ResponseEngine._ACTION_MAP` is hardcoded, not configurable |
| **Risk Score** | `security.decision` uses `PromptDecision` enum | `policy.data` uses `severity` string | No unified risk representation |
| **Quantum Result** | `quantum.data.QuantumInferenceResult` | `ml.plugin` uses `MLInferenceResult` | Different result types; no common interface for fusion |

---

## 7. Circular Dependencies

**None detected** in import graph. Module dependencies are acyclic:
```
config → settings → security/auth → http_auth → api/v1/endpoints
                ↓
           secret_management (independent)
                ↓
           policy (independent, not imported by api)
           response (independent, not imported by api)
           quantum (imported by api/services/analysis.py for status only)
```

---

## 8. Security Boundary Violations

| Violation | Location | Severity |
|-----------|----------|----------|
| `AUTHZ_MODE=report` allows denied requests to execute scan | `http_auth.py:219-223` | **CRITICAL** |
| Response integrations report `sent` without network I/O | `splunk.py:35`, `servicenow.py:36` | **HIGH** (fake success) |
| Secrets in `str(exc)` logs | `repositories/`, `token_blocklist.py`, `job_runner.py` | **HIGH** |
| No JWT key rotation | `auth.py` single SECRET_KEY | **MEDIUM** |
| Default-allow policy semantics | `policy/data.py:187` | **MEDIUM** |
| API key digest is unsalted SHA-256 | `auth.py:906` | **MEDIUM** |

---

## 9. Unhandled Failure Scenarios

| Scenario | Current Behavior | Required |
|----------|------------------|----------|
| MongoDB unavailable at auth | Production: `DatabaseError` raised (503); Dev: graceful fail to None | Consistent fail-closed |
| Token revocation DB error | `DatabaseError` raised (fail-closed) ✅ | — |
| Policy evaluation timeout | Returns default action (allow) | Configurable fail-open/closed |
| SIEM integration timeout | No timeout configured; blocks request thread | Config timeout + async |
| Quantum backend unavailable | `BackendNotAvailableError` raised | Fallback to classical (not implemented) |
| Secrets provider failure | `SecretProviderError` raised, audit failure blocks read ✅ | — |

---

## 10. Duplicate Implementations

| Functionality | Locations |
|---------------|-----------|
| **Rule Engine** | `security/pipeline.RuleEngine` AND `policy/core/evaluator.PolicyEvaluator` (different) |
| **Decision Engine** | `security.decision.SecurityDecisionEngine` AND `policy` action mapping |
| **ML Inference** | `ml.plugin.ThreatAnalysisPlugin` AND `quantum.fusion.HybridFusionEngine` (different paths) |
| **Authentication** | `security.auth.AuthenticationService` AND framework adapters (NotImplementedError) |

---

## 11. Assessment Conclusion

**Overall Integration Maturity**: **LOW** — Modules exist as independent libraries with well-defined interfaces but are **not wired together** into a cohesive platform.

**Readiness for Phase 3 Work Packages**:
- WP2 (SDK→API): **BLOCKED** — SDK is not an API client; would need new HTTP client module
- WP3 (Auth+RBAC): **READY** — Auth/Authz work together on API routes; need e2e tests
- WP4 (Policy): **REQUIRES WIRING** — Policy engine exists but not connected to scan path
- WP5 (Response): **REQUIRES IMPLEMENTATION** — All integrations are stubs; need real transports
- WP6 (Quantum): **PARTIAL** — Backends/models exist; not connected to inference path
- WP7 (E2E Workflows): **REQUIRES INFRASTRUCTURE** — Need test fixtures for full stack
- WP8 (Failure Recovery): **PARTIAL** — Some fail-closed; need comprehensive injection

**Recommendation**: Phase 3 should focus on:
1. Creating integration test infrastructure (fixtures, test database, auth helpers)
2. Wiring Policy Engine into scan path (behind feature flag)
3. Implementing at least one real SIEM transport (webhook) for Response
4. Adding quantum inference as optional step in `ThreatAnalysisPlugin`
5. Comprehensive adversarial security tests

---

*End of Assessment — Read-only, no modifications made*