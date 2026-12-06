# Q-Guardian Phase 3 Remediation Plan

**Document Date**: 2026-12-02  
**Repository**: D:\Projects\Quantum\Q_Gaudrail  
**Branch**: feature/auth-middleware-wiring  
**HEAD**: 2c8b14fa8560b34bbc68dd729bdf8b3487a82028  
**Status**: DRAFT — Requires Project Owner Approval

---

## 1. Findings Register (All 30 Findings)

| ID | Severity | Category | Title | Responsible Phase | Affected Files | Root Cause | Required Remediation | Implementation Permitted | Regression Tests |
|----|----------|----------|-------|-------------------|----------------|------------|---------------------|------------------------|------------------|
| F-01 | CRITICAL | Architecture | Policy Engine Not Connected to Scan Path | Phase 3 | `src/q_guardian/api/services/analysis.py` | AdvancedPolicyEngine not imported/used in AnalysisService | Wire PolicyEngine into AnalysisService behind feature flag | ✅ YES (Phase 3 owned) | `test_policy_engine_integration.py`, `test_phase3_e2e_workflows.py` |
| F-02 | CRITICAL | Architecture | Response Integrations Are Stubs | Phase 3/5 | `src/q_guardian/response/integrations/*.py` | All SIEM integrations return `not_delivered` | Implement at least one real transport (webhook) | ✅ YES (Phase 3 owned) | `test_response_integration.py`, `test_phase3_e2e_workflows.py` |
| F-03 | CRITICAL | Architecture | Quantum Backend Not in Scan Pipeline | Phase 4 | `src/q_guardian/ml/plugin.py` | ThreatAnalysisPlugin has no quantum inference step | Add quantum inference as optional step in ThreatAnalysisPlugin | ❌ NO (Phase 4 owned) | `test_quantum_backend_integration.py`, `test_phase3_e2e_workflows.py` |
| F-04 | CRITICAL | Security | AUTHZ_MODE=report Default Allows Denied Requests | Phase 2 | `src/q_guardian/security/http_auth.py:219-223` | Default authz_mode="report" logs but allows | Set AUTHZ_MODE=enforce in production config | ❌ NO (Phase 2 owned - config only) | `test_authz_mode_report_logs_denial` |
| F-05 | CRITICAL | Architecture | SDK Is Not an API Client | Phase 5 | `src/q_guardian/sdk/guardian.py` | Guardian is framework facade, no HTTP client | Create QGuardianAPIClient module | ❌ NO (Phase 5 - new module) | `test_sdk_api_integration.py` |
| F-06 | HIGH | Security | No JWT Key Rotation | Phase 2 | `src/q_guardian/security/auth.py:143` | Single SECRET_KEY, no key ring | Implement JWT key ring with rotation | ❌ NO (Phase 2 owned) | New tests needed |
| F-07 | HIGH | Security | Default-Allow Policy Semantics | Phase 3/4 | `src/q_guardian/policy/data.py:187` | default_action="allow" is fail-open | Document; set default_action="deny" for security policies | ✅ YES (Phase 3 owned) | `test_default_deny_behavior` |
| F-08 | HIGH | Security | No Unified Audit Trail | Phase 3 | Multiple: `http_auth.py`, `token_blocklist.py`, `manager.py`, `analysis.py` | Audit events not correlated across modules | Implement correlation ID propagation + unified audit events | ✅ YES (Phase 3 owned) | New tests needed |
| F-09 | HIGH | Security | Response Engine Timeouts Not Configured | Phase 3 | `src/q_guardian/response/engine/response_engine.py` | No timeout config for external calls | Add timeout config to ResponseEngineConfig | ✅ YES (Phase 3 owned) | New tests needed |
| F-10 | HIGH | Security | Idempotency Cache Unused | Phase 3 | `src/q_guardian/response/engine/response_engine.py:52` | Cache exists but not integrated with API | Integrate idempotency with API request IDs | ✅ YES (Phase 3 owned) | New tests needed |
| F-11 | HIGH | Security | No Classical Fallback for Quantum Failure | Phase 4 | `src/q_guardian/quantum/backends/manager.py:126` | get_active_or_fallback() never substitutes simulator for hardware | Implement graceful degradation to classical ML | ❌ NO (Phase 4 owned) | New tests needed |
| F-12 | MEDIUM | Security | Secrets in Exception Logs | Phase 2 | `src/q_guardian/database/repositories/`, `token_blocklist.py`, `job_runner.py` | str(exc) may log secret values | Sanitize exception logging | ❌ NO (Phase 2 owned) | `test_secret_not_in_str_exception` |
| F-13 | MEDIUM | Security | API Key Digest is Unsalted SHA-256 | Phase 2 | `src/q_guardian/security/auth.py:906` | Raw SHA-256 for API key hashing | Use salted hash or PBKDF2 | ❌ NO (Phase 2 owned) | New tests needed |
| F-14 | MEDIUM | Security | No Separate /ready Health Endpoint | Phase 3 | `src/q_guardian/api/v1/endpoints/health.py` | Single /health covers both | Add /ready endpoint | ✅ YES (Phase 3 owned) | New tests needed |
| F-15 | MEDIUM | Security | Public /metrics Endpoint | Phase 3 | `src/q_guardian/api/app.py:220` | /metrics open in dev | Require token in all environments | ✅ YES (Phase 3 owned) | `test_metrics_endpoint.py` |
| F-16 | MEDIUM | Architecture | Rego Adapter is Regex Parser | Phase 3/4 | `src/q_guardian/policy/adapters/` | Rego adapter uses regex, not OPA | Document limitation; evaluate OPA integration | ✅ YES (Phase 3 owned - doc) | `test_policy_engine_integration.py` |
| F-17 | MEDIUM | Architecture | Framework Adapters NotImplementedError | Phase 3 | `src/q_guardian/adapters/` | All adapters raise NotImplementedError | Implement or remove adapters | ✅ YES (Phase 3 owned - new) | New tests needed |
| F-18 | MEDIUM | Architecture | Embedding Cloud Provider Placeholder | Phase 3 | `src/q_guardian/embeddings/providers/cloud.py` | Raises NotImplementedError | Implement or remove | ✅ YES (Phase 3 owned - new) | New tests needed |
| F-19 | MEDIUM | Operations | Model Artifacts Gitignored | Phase 3 | `.gitignore` | Model artifacts excluded from repo | Add artifact management | ✅ YES (Phase 3 owned) | New tests needed |
| F-20 | MEDIUM | Operations | No Plugin Entry Points | Phase 3 | `pyproject.toml` | No [project.entry-points."q_guardian.plugins"] | Add entry points | ✅ YES (Phase 3 owned) | New tests needed |
| F-21 | MEDIUM | Security | joblib.load Pickle-Based | Phase 3 | `api/services/artifacts.py`, `scan_service.py`, `reporting_service.py` | Pickle deserialization risk | Add safe deserialization or document trusted-only | ✅ YES (Phase 3 owned) | New tests needed |
| F-22 | MEDIUM | Security | Register Rate Limit Per Username | Phase 3 | `src/q_guardian/api/v1/endpoints/auth.py` | Rate limit by username only | Add IP-based rate limiting | ✅ YES (Phase 3 owned) | `test_rate_limiting.py` |
| F-23 | LOW | Operations | No Separate /ready Health Endpoint | Phase 3 | `src/q_guardian/api/v1/endpoints/health.py` | Duplicate of F-14 | Same as F-14 | ✅ YES | Same as F-14 |
| F-24 | LOW | Operations | No CSP/HSTS in Development | Phase 3 | `src/q_guardian/security/headers.py` | CSP not on /docs, /redoc; HSTS only HTTPS | Enable CSP/HSTS in dev | ✅ YES (Phase 3 owned) | New tests needed |
| F-25 | LOW | Operations | Public /metrics Endpoint | Phase 3 | `src/q_guardian/api/app.py:220` | Duplicate of F-15 | Same as F-15 | ✅ YES | Same as F-15 |
| F-26 | LOW | Operations | Docker Compose DEBUG=true | Phase 3 | `docker-compose.yml` | DEBUG=true in base config | Set DEBUG=false in production compose | ✅ YES (Phase 3 owned) | New tests needed |
| F-27 | LOW | Operations | MongoDB Port Published in Compose | Phase 3 | `docker-compose.yml` | MongoDB port published to host | Bind to localhost only | ✅ YES (Phase 3 owned) | New tests needed |
| F-28 | LOW | Operations | CI Sets MONGODB_URI Not MONGODB_URL | Phase 3 | `.github/workflows/ci.yml` | Uses MONGODB_URI but settings expect MONGODB_URL | Align env var names | ✅ YES (Phase 3 owned) | New tests needed |
| F-29 | LOW | Operations | Dependency Vulnerabilities | Phase 3 | `requirements.txt` | 26 advisories / 8 packages | Apply pyjwt 2.15.0, pymongo 4.18.3 | ✅ YES (Phase 3 owned) | `pip-audit` |
| F-30 | LOW | Operations | Classical External Study Numbers Not Regenerated | Phase 3/4 | `reports/ml_external_study/final_report.md` | Baselines from earlier environment | Regenerate or document | ✅ YES (Phase 3/4 doc) | Paper/doc updates |

---

## 2. Phase Ownership Matrix

| Phase | Findings Owned | Findings Requiring Approval | Findings Blocked |
|-------|----------------|----------------------------|------------------|
| **Phase 2** (Security/Architecture) | F-04, F-06, F-12, F-13 | F-04 (config), F-06, F-12, F-13 | F-04 (authz_mode), F-06 (JWT rotation), F-12 (secret logs), F-13 (API key hash) |
| **Phase 3** (Integration - THIS WORKSTREAM) | F-01, F-02, F-07, F-08, F-09, F-10, F-14, F-15, F-16, F-17, F-18, F-19, F-20, F-21, F-22, F-23, F-24, F-25, F-26, F-27, F-28, F-29, F-30 | F-01, F-02, F-07, F-08, F-09, F-10, F-14, F-15, F-16, F-17, F-18, F-19, F-20, F-21, F-22, F-23, F-24, F-25, F-26, F-27, F-28, F-29, F-30 | None (all Phase 3 owned) |
| **Phase 4** (Quantum Research) | F-03, F-11 | F-03, F-11 | F-03 (quantum in pipeline), F-11 (classical fallback) |
| **Phase 5** (Frontend/Ops) | F-05 | F-05 | F-05 (SDK API client) |
| **Cross-Phase** | F-08 (audit), F-16 (rego), F-19 (artifacts) | F-08 (audit - needs Phase 2/3/4), F-16 (rego - Phase 3/4), F-19 (artifacts - Phase 3/4) | |

---

## 3. Implementation Priority Order (Phase 3 Owned)

### Priority 1 — Core Integration (Week 1-2)
| Finding | Description | Files to Modify | Dependencies |
|---------|-------------|-----------------|--------------|
| F-01 | Policy Engine → Scan Path | `src/q_guardian/api/services/analysis.py`, `src/q_guardian/policy/engine.py` | None |
| F-02 | Response Integration Wiring | `src/q_guardian/response/integrations/webhook.py` (new), `src/q_guardian/api/services/analysis.py` | F-01 |
| F-07 | Default-Deny Policy | `src/q_guardian/policy/data.py` | F-01 |
| F-08 | Unified Audit Trail | `src/q_guardian/security/http_auth.py`, `src/q_guardian/policy/engine.py`, `src/q_guardian/response/engine/response_engine.py` | F-01, F-02 |

### Priority 2 — Operational Hardening (Week 2-3)
| Finding | Description | Files to Modify | Dependencies |
|---------|-------------|-----------------|--------------|
| F-09 | Response Engine Timeouts | `src/q_guardian/response/config.py`, `src/q_guardian/response/engine/response_engine.py` | F-02 |
| F-10 | Idempotency Integration | `src/q_guardian/response/engine/response_engine.py`, `src/q_guardian/api/services/analysis.py` | F-02 |
| F-14 | /ready Health Endpoint | `src/q_guardian/api/v1/endpoints/health.py`, `src/q_guardian/api/v1/router.py` | None |
| F-15 | /metrics Token Requirement | `src/q_guardian/api/app.py` | None |
| F-22 | IP Rate Limiting | `src/q_guardian/middleware/rate_limit.py`, `src/q_guardian/api/v1/endpoints/auth.py` | None |

### Priority 3 — Platform Improvements (Week 3-4)
| Finding | Description | Files to Modify | Dependencies |
|---------|-------------|-----------------|--------------|
| F-16 | Rego Adapter Documentation | `src/q_guardian/policy/adapters/rego_adapter.py` | None |
| F-17 | Framework Adapters | `src/q_guardian/adapters/` (implement or remove) | None |
| F-18 | Embedding Cloud Provider | `src/q_guardian/embeddings/providers/cloud.py` | None |
| F-19 | Model Artifacts | `.gitignore`, Dockerfile, artifact management scripts | None |
| F-20 | Plugin Entry Points | `pyproject.toml` | None |
| F-21 | Safe Deserialization | `src/q_guardian/api/services/artifacts.py` | None |
| F-23 | /ready Health (duplicate) | Same as F-14 | Same as F-14 |
| F-24 | CSP/HSTS in Dev | `src/q_guardian/security/headers.py` | None |
| F-25 | /metrics Token (duplicate) | Same as F-15 | Same as F-15 |
| F-26 | Docker Compose DEBUG | `docker-compose.yml` | None |
| F-27 | MongoDB Port Binding | `docker-compose.yml` | None |
| F-28 | CI Env Var Alignment | `.github/workflows/ci.yml` | None |
| F-29 | Dependency Updates | `requirements.txt`, `pyproject.toml` | None |
| F-30 | Classical Baselines | Documentation only | None |

---

## 4. Cross-Phase Dependencies Requiring Approval

| Dependency | Phase 3 Needs | Phase Owner | Action Required |
|------------|---------------|-------------|-----------------|
| F-03: Quantum in Pipeline | Phase 4 to provide stable QuantumInferenceEngine interface | Phase 4 | Phase 4 to confirm interface stability; Phase 3 to integrate behind flag |
| F-04: AUTHZ_MODE=enforce | Phase 2 to document production config requirement | Phase 2 | Phase 2 to confirm default is intentional; Phase 3 to document |
| F-06: JWT Key Rotation | Phase 2 to design key ring interface | Phase 2 | Phase 2 to implement; Phase 3 to integrate |
| F-08: Unified Audit | Phase 2/3/4 to agree on correlation ID format | All | Cross-phase design review |
| F-11: Classical Fallback | Phase 4 to provide fallback interface | Phase 4 | Phase 4 to implement; Phase 3 to integrate |
| F-16: Rego Adapter | Phase 4 may have OPA integration plans | Phase 4 | Coordinate with Phase 4 |

---

## 5. Test Requirements

| Finding | New Tests Required | Existing Tests to Extend |
|---------|-------------------|-------------------------|
| F-01 | Policy engine integration in scan path | `test_policy_engine_integration.py`, `test_phase3_e2e_workflows.py` |
| F-02 | Real SIEM transport delivery | `test_response_integration.py`, `test_phase3_e2e_workflows.py` |
| F-07 | Default-deny policy behavior | `test_policy_engine_integration.py` |
| F-08 | Correlation ID propagation | New: `test_phase3_audit_correlation.py` |
| F-09 | Response timeout behavior | New: `test_phase3_response_timeouts.py` |
| F-10 | Idempotency with duplicate requests | New: `test_phase3_idempotency.py` |
| F-14 | /ready endpoint | `test_phase3_health_endpoints.py` |
| F-15 | /metrics token in dev | `test_metrics_endpoint.py` |
| F-22 | IP-based rate limiting | `test_rate_limiting.py` |

---

## 6. Rollback Considerations

| Change | Rollback Strategy | Risk |
|--------|-------------------|------|
| Policy Engine integration | Feature flag `POLICY_ENGINE_ENABLED=false` | LOW |
| Response Engine wiring | Feature flag `RESPONSE_ENGINE_ENABLED=false` | LOW |
| Default-deny policy | Revert `default_action` to "allow" in policy definitions | MEDIUM |
| Unified audit | Disable correlation ID middleware | LOW |
| Response timeouts | Revert config to no timeout | LOW |
| Idempotency | Disable cache in ResponseEngineConfig | LOW |
| /ready endpoint | Remove route registration | LOW |
| /metrics token | Revert to dev-open behavior | LOW |
| IP rate limiting | Revert to username-only | LOW |

---

## 6. Approval Gate

**STOP — DO NOT IMPLEMENT** until Project Owner approves:

1. ✅ Findings register complete (this document)
2. ✅ Implementation priority order defined
3. ✅ Cross-phase dependencies identified
4. ✅ Test requirements specified
5. ⏳ **AWAITING**: Project Owner approval for Phase 3 owned changes (F-01, F-02, F-07, F-08, F-09, F-10, F-14, F-15, F-16, F-17, F-18, F-19, F-20, F-21, F-22, F-23, F-24, F-25, F-26, F-27, F-28, F-29, F-30)
6. ⏳ **AWAITING**: Phase 2 owner acknowledgment for F-04, F-06, F-12, F-13
7. ⏳ **AWAITING**: Phase 4 owner coordination for F-03, F-11, F-16
8. ⏳ **AWAITING**: Phase 5 owner coordination for F-05

**Next Step**: Present this plan to Project Owner for approval before any source modifications.

---

*End of Remediation Plan — DRAFT*