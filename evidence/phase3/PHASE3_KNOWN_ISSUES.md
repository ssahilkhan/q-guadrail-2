# Q-Guardian Phase 3 Known Issues

**Report Date**: 2026-12-02  
**Repository**: D:\Projects\Quantum\Q_Gaudrail  
**Branch**: feature/auth-middleware-wiring  
**HEAD**: 2c8b14fa8560b34bbc68dd729bdf8b3487a82028

---

## 1. Critical Issues (Block Phase 3 Completion)

### 1.1 Policy Engine Not Connected to Scan Path
- **Location**: `src/q_guardian/api/services/analysis.py` — no `AdvancedPolicyEngine` import
- **Impact**: Advanced policies (temporal, compound, versioned, DSL) never evaluated on live traffic
- **Workaround**: None — requires code change
- **Owner**: Phase 3/4 boundary — needs design decision

### 1.2 Response Integrations Are Stubs
- **Location**: `src/q_guardian/response/integrations/*.py` — all return `status="not_delivered"`
- **Impact**: SIEM alerts, notifications, playbooks never execute; security decisions have no operational effect
- **Workaround**: None — requires implementation
- **Owner**: Phase 3/5 boundary

### 1.3 Quantum Backend Not in Scan Pipeline
- **Location**: `src/q_guardian/ml/plugin.py` — `ThreatAnalysisPlugin.scan_prompt()` has no quantum step
- **Impact**: Quantum inference (QSVM, HybridFusion) never used for threat detection
- **Workaround**: None — requires Phase 4 integration
- **Owner**: Phase 4

### 1.4 AUTHZ_MODE=report Default Allows Denied Requests
- **Location**: `src/q_guardian/security/http_auth.py:219-223` — default `authz_mode="report"`
- **Impact**: Requests that fail authorization proceed in default configuration
- **Workaround**: Set `AUTHZ_MODE=enforce` in production
- **Documented**: Yes — in security audit and CONTINUE_HANDOFF.md

### 1.5 SDK Is Not an API Client
- **Location**: `src/q_guardian/sdk/guardian.py` — framework facade only
- **Impact**: No programmatic API access from external applications
- **Workaround**: Direct HTTP calls to REST API
- **Owner**: Phase 5 (new module needed)

---

## 2. High Issues (Require Remediation)

### 2.1 No JWT Key Rotation
- **Location**: `src/q_guardian/security/auth.py:143` — single `SECRET_KEY`
- **Impact**: Compromised signing key requires full redeployment; no key versioning
- **Remediation**: Implement key ring with rotation schedule

### 2.2 Default-Allow Policy Semantics
- **Location**: `src/q_guardian/policy/data.py:187` — `default_action: str = "allow"`
- **Impact**: Policies with no matching rules return `allow` (fail-open)
- **Remediation**: Document; set `default_action="deny"` for security policies

### 2.3 No Unified Audit Trail
- **Location**: Multiple — `http_auth.py`, `token_blocklist.py`, `manager.py`, `analysis.py`
- **Impact**: Cannot correlate auth → authz → policy → response decisions for forensics
- **Remediation**: Implement correlation ID propagation and unified audit events

### 2.4 Secrets in Exception Logs
- **Location**: `src/q_guardian/database/repositories/`, `token_blocklist.py`, `job_runner.py`
- **Impact**: `str(exc)` may log secret values
- **Remediation**: Sanitize exception logging; use structured logging with redaction

### 2.6 API Key Digest is Unsalted SHA-256
- **Location**: `src/q_guardian/security/auth.py:906` — `_hash_key()` uses raw SHA-256
- **Impact**: Weak against rainbow tables for low-entropy keys
- **Remediation**: Use salted hash or PBKDF2 for stored keys

### 2.7 No Classical Fallback for Quantum Failure
- **Location**: `src/q_guardian/quantum/backends/manager.py:126` — `get_active_or_fallback()` never substitutes simulator for hardware
- **Impact**: Quantum backend failure = complete quantum unavailability
- **Remediation**: Implement graceful degradation to classical ML

---

## 3. Medium Issues (Technical Debt)

### 3.1 Response Engine Timeouts Not Configured
- **Location**: `src/q_guardian/response/engine/response_engine.py` — no timeout config
- **Impact**: External SIEM calls could block indefinitely

### 3.2 Idempotency Cache Unused
- **Location**: `src/q_guardian/response/engine/response_engine.py:52` — `_idempotency_cache` exists but not integrated with API

### 3.3 Quantum Simulator Global Seed
- **Location**: `src/q_guardian/quantum/backends/simulator.py:160` — `np.random.default_rng(self._seed)` per call
- **Impact**: Same seed = correlated noise across all circuits (not independent)

### 3.4 Rego Adapter is Regex Parser, Not OPA
- **Location**: `src/q_guardian/policy/adapters/` — Rego adapter uses regex
- **Impact**: Limited Rego policy support; not true OPA integration

### 3.5 Framework Adapters NotImplementedError
- **Location**: `src/q_guardian/adapters/` — generic, autogen, crewai, google_adk, openai_agents, semantic_kernel all raise `NotImplementedError`
- **Impact**: Adapter interfaces exist but no implementations

### 3.6 Embedding Cloud Provider Placeholder
- **Location**: `src/q_guardian/embeddings/providers/cloud.py` — raises `NotImplementedError`
- **Impact**: Cloud embedding provider not available

### 3.7 Model Artifacts Gitignored
- **Location**: `.gitignore` excludes model artifacts
- **Impact**: Docker image lacks models; requires separate artifact management

### 3.8 No Plugin Entry Points in pyproject.toml
- **Location**: `pyproject.toml` — no `[project.entry-points."q_guardian.plugins"]`
- **Impact**: SDK `Guardian` auto-discovery won't find plugins

### 3.9 `joblib.load` Pickle-Based
- **Location**: `api/services/artifacts.py`, `scan_service.py`, `reporting_service.py`
- **Impact**: Only safe with trusted artifact root; potential RCE if compromised

### 3.10 Register Rate Limit Per Username
- **Location**: `src/q_guardian/api/v1/endpoints/auth.py` — rate limit by username
- **Impact**: Distributed account creation possible

---

## 4. Low Issues (Cosmetic/Documentation)

### 4.1 No Separate `/ready` Health Endpoint
- **Location**: `src/q_guardian/api/v1/endpoints/health.py` — single `/health` covers both
- **Impact**: Orchestrators can't distinguish liveness vs readiness

### 4.2 No CSP/HSTS in Development
- **Location**: `src/q_guardian/security/headers.py` — CSP not on `/docs`, `/redoc`; HSTS only on HTTPS

### 4.3 Public `/metrics` Endpoint
- **Location**: `src/q_guardian/api/app.py:220` — `/metrics` gated by token but open in dev

### 4.4 Docker Compose DEBUG=true
- **Location**: `docker-compose.yml` — DEBUG=true in base config

### 4.5 MongoDB Port Published in Compose
- **Location**: `docker-compose.yml` — MongoDB port published to host

### 4.6 CI Sets MONGODB_URI Not MONGODB_URL
- **Location**: `.github/workflows/ci.yml` — uses `MONGODB_URI` but settings expect `MONGODB_URL`

### 4.7 Dependency Vulnerabilities
- **Location**: `requirements.txt` — 26 advisories / 8 packages (after pyjwt/pymongo bump)
- **Impact**: pyjwt 2.15.0, pymongo 4.18.3 recommended but not applied

### 4.8 Classical External Study Numbers Not Regenerated
- **Location**: `reports/ml_external_study/final_report.md` and paper
- **Impact**: Classical baselines from earlier environment

---

## 5. Phase 2/4 Boundary Issues

### 5.1 Overlapping Modified Files (68 files)
Both Phase 2 (`Q_Gaudrail_phase2`) and main worktree have uncommitted changes to the same 68 files. Phase 3 must not modify these without approval.

**Key Overlapping Files**:
- `src/q_guardian/api/app.py`
- `src/q_guardian/api/services/analysis.py`
- `src/q_guardian/policy/core/evaluator.py`
- `src/q_guardian/policy/data.py`
- `src/q_guardian/quantum/backends/manager.py`
- `src/q_guardian/quantum/backends/simulator.py`
- `src/q_guardian/quantum/kernels/quantum_kernel.py`
- `src/q_guardian/quantum/models/qsvm.py`
- `src/q_guardian/response/integrations/*.py`
- `src/q_guardian/security/headers.py`

### 5.2 Phase 4 Quantum Files (Untracked in Main)
- `src/q_guardian/quantum/backends/pennylane_backend.py`
- `src/q_guardian/quantum/feature_maps/amplitude_encoding.py`
- `src/q_guardian/quantum/fusion/strategies/max_confidence.py`
- `src/q_guardian/quantum/kernels/composite_kernel.py`
- `src/q_guardian/quantum/models/vqc.py`
- `reports/quantum_verification/`

---

## 6. Test Infrastructure Issues

### 6.1 Some Phase 3 Tests Have Import Errors
- `test_response_integration.py` — model alignment issues (ResponseRequest types)
- `test_quantum_backend_integration.py` — not executed
- `test_phase3_e2e_workflows.py` — requires full environment setup
- `test_phase3_failure_recovery.py` — requires full environment setup
- `test_phase3_security_adversarial.py` — requires full environment setup

### 6.2 Test Execution Requires Specific Environment
- MongoDB on port 27018 via `mongoguard` shim
- Specific PYTHONPATH for shim
- Virtual environment activated
- Environment variables set

---

## 7. Issue Tracking Summary

| Category | Critical | High | Medium | Low | Total |
|----------|----------|------|--------|-----|-------|
| Security | 1 | 4 | 2 | 0 | 7 |
| Architecture | 4 | 1 | 0 | 0 | 5 |
| Integration | 3 | 2 | 3 | 0 | 8 |
| Operations | 0 | 1 | 3 | 4 | 8 |
| Testing | 0 | 0 | 2 | 0 | 2 |
| **Total** | **8** | **8** | **10** | **4** | **30** |

---

*End of Known Issues Report*