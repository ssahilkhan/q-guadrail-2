# Q-Guardian Phase 3 F-08 Unified Audit Event Contract

**Document Date**: 2026-12-02  
**Finding**: F-08 — No Unified Audit Trail (HIGH, Security)  
**Status**: CONTRACT SPECIFICATION — Cross-phase design review required  
**Protected Files**: `security/http_auth.py` (Phase 2), `security/token_blocklist.py` (Phase 2), `quantum/backends/manager.py` (Phase 4) — **DO NOT MODIFY**

---

## 1. Contract Overview

### 1.1 Purpose
Define a **shared audit event schema** and **integration points** enabling correlation of authentication → authorization → policy → response decisions across all phases for forensic analysis.

### 1.2 Scope
| Phase | Components | Integration Points |
|-------|------------|-------------------|
| Phase 2 | `http_auth.py`, `token_blocklist.py`, `auth.py` | AuthN, AuthZ, Token revocation |
| Phase 3 | `analysis.py`, `policy/engine.py`, `response/engine/response_engine.py` | Scan, Policy eval, Response dispatch |
| Phase 4 | `quantum/backends/manager.py` | Quantum backend selection, fallback |

### 1.3 Non-Goals
- Log storage/retention (handled by observability)
- SIEM transport (F-02/F-09)
- Real-time alerting

---

## 2. Audit Event Schema

### 2.1 Core Event Structure (JSON)
```json
{
  "event_id": "uuid-v4",
  "correlation_id": "uuid-v4",
  "timestamp": "2026-12-02T12:34:56.789Z",
  "source_module": "security.http_auth",
  "event_type": "authz_decision",
  "actor": {
    "type": "jwt|api_key|system",
    "subject": "user@example.com",
    "roles": ["analyst"],
    "scopes": ["scan:read"],
    "jti": "token-jti"
  },
  "resource": {
    "type": "api_endpoint|scan|policy|quantum_backend",
    "identifier": "/api/v1/scan",
    "action": "POST"
  },
  "decision": {
    "outcome": "allowed|denied|would_deny|error",
    "reason": "missing_permission|token_revoked|policy_deny|backend_unavailable",
    "policy_id": "pol-123",
    "matched_rules": ["rule-1", "rule-2"],
    "default_action": "deny"
  },
  "context": {
    "request_id": "req-uuid",
    "client_ip": "192.0.2.1",
    "user_agent": "Q-Guardian/1.0",
    "authz_mode": "enforce|report"
  },
  "failure_details": null,
  "integrity": {
    "schema_version": "1.0",
    "hash": "sha256:abc123..."
  }
}
```

### 2.2 Field Definitions

| Field | Type | Required | Description |
|-------|------|----------|-------------|
| `event_id` | UUIDv4 | ✅ | Unique event identifier |
| `correlation_id` | UUIDv4 | ✅ | **Cross-phase correlation key** — same for entire request flow |
| `timestamp` | ISO8601 UTC | ✅ | Event generation time |
| `source_module` | string | ✅ | Origin module (see Section 3) |
| `event_type` | enum | ✅ | Event category (see Section 4) |
| `actor` | object | ✅ | Authenticated identity |
| `actor.type` | enum | ✅ | `jwt`, `api_key`, `system`, `anonymous` |
| `actor.subject` | string | ✅ | Principal identifier |
| `actor.roles` | string[] | ✅ | RBAC roles |
| `actor.scopes` | string[] | ⚠️ | API key scopes (null for JWT) |
| `actor.jti` | string | ⚠️ | JWT ID for revocation correlation |
| `resource` | object | ✅ | Target resource |
| `resource.type` | enum | ✅ | `api_endpoint`, `scan`, `policy`, `quantum_backend`, `token` |
| `resource.identifier` | string | ✅ | Path, policy ID, backend name, token JTI |
| `resource.action` | string | ✅ | HTTP method, operation, backend operation |
| `decision` | object | ✅ | Decision outcome |
| `decision.outcome` | enum | ✅ | `allowed`, `denied`, `would_deny`, `error` |
| `decision.reason` | string | ✅ | Machine-readable reason code |
| `decision.policy_id` | string | ⚠️ | Policy evaluated (if applicable) |
| `decision.matched_rules` | string[] | ⚠️ | Rule IDs that matched |
| `decision.default_action` | string | ⚠️ | Policy default action |
| `context` | object | ✅ | Request context |
| `context.request_id` | string | ✅ | FastAPI request ID |
| `context.client_ip` | string | ✅ | Source IP |
| `context.user_agent` | string | ⚠️ | Client UA |
| `context.authz_mode` | enum | ⚠️ | `enforce`, `report` |
| `failure_details` | object | ⚠️ | Error info when outcome=error |
| `failure_details.error_type` | string | ⚠️ | Exception class name |
| `failure_details.message` | string | ⚠️ | Sanitized error message |
| `failure_details.retryable` | boolean | ⚠️ | Whether operation can retry |
| `integrity` | object | ✅ | Audit integrity |
| `integrity.schema_version` | string | ✅ | Contract version |
| `integrity.hash` | string | ✅ | SHA256 of event (tamper detection) |

---

## 3. Source Module Taxonomy

| Module | Phase | Event Types Emitted |
|--------|-------|---------------------|
| `security.http_auth` | 2 | `auth_attempt`, `authz_decision`, `authz_report` |
| `security.token_blocklist` | 2 | `token_revoked`, `token_blocked_check` |
| `security.auth` | 2 | `token_issued`, `token_refreshed`, `login`, `logout` |
| `api.services.analysis` | 3 | `scan_initiated`, `scan_completed`, `scan_failed` |
| `policy.engine` | 3 | `policy_evaluated`, `policy_simulation` |
| `response.engine.response_engine` | 3 | `response_dispatched`, `response_delivered`, `response_failed` |
| `quantum.backends.manager` | 4 | `backend_selected`, `backend_fallback`, `backend_unavailable` |

---

## 4. Event Type Catalog

### 4.1 Authentication Events (Phase 2)
| Event Type | Trigger | Outcome Values |
|------------|---------|----------------|
| `auth_attempt` | Credentials presented | `success`, `invalid_credentials`, `token_expired`, `token_revoked` |
| `token_issued` | JWT/API key created | `success` |
| `token_refreshed` | Access token renewed | `success`, `refresh_expired` |
| `token_revoked` | Logout/revocation | `success`, `failed` |

### 4.2 Authorization Events (Phase 2)
| Event Type | Trigger | Outcome Values |
|------------|---------|----------------|
| `authz_decision` | `require_permission()` check | `allowed`, `denied` |
| `authz_report` | `require_permission()` in report mode | `would_deny` |

### 4.3 Policy Events (Phase 3)
| Event Type | Trigger | Outcome Values |
|------------|---------|----------------|
| `policy_evaluated` | `PolicyEngine.evaluate()` | `allow`, `deny`, `review`, `warn`, `block` |
| `policy_simulation` | Dry-run API | `would_allow`, `would_deny` |

### 4.4 Scan/Analysis Events (Phase 3)
| Event Type | Trigger | Outcome Values |
|------------|---------|----------------|
| `scan_initiated` | `AnalysisService.scan()` | `started` |
| `scan_completed` | Pipeline finishes | `allow`, `warn`, `review`, `block` |
| `scan_failed` | Pipeline error | `error` |

### 4.5 Response Events (Phase 3)
| Event Type | Trigger | Outcome Values |
|------------|---------|----------------|
| `response_dispatched` | ResponseEngine.execute() | `pending` |
| `response_delivered` | SIEM confirms 2xx | `delivered` |
| `response_failed` | Timeout/transport error | `failed`, `timeout`, `credential_unavailable` |

### 4.6 Quantum Events (Phase 4)
| Event Type | Trigger | Outcome Values |
|------------|---------|----------------|
| `backend_selected` | `get_active_or_fallback()` | `success` |
| `backend_fallback` | Fallback activated | `simulator`, `alternate_hardware` |
| `backend_unavailable` | No backend available | `error` |

---

## 5. Correlation ID Propagation

### 5.1 Generation
- **Origin**: `middleware/correlation.py` — `CorrelationIDMiddleware`
- **Header**: `X-Correlation-ID` (incoming) → generated if absent
- **Scope**: Entire request lifecycle across all phases

### 5.2 Propagation Rules
```python
# All phases MUST:
# 1. Read correlation_id from request.state.correlation_id
# 2. Include in ALL audit events for this request
# 3. Pass to downstream calls (SIEM, quantum, DB)
# 4. Include in outbound HTTP headers (X-Correlation-ID)
```

### 5.3 Context Variables
```python
# In correlation.py middleware
request.state.correlation_id = correlation_id
request.state.request_id = request_id  # FastAPI request ID

# In audit emitter
correlation_id = getattr(request.state, "correlation_id", None)
```

---

## 6. Integration Points by Phase

### 6.1 Phase 2 — Authentication & Authorization (PROTECTED FILES)

#### `security/http_auth.py` — **DO NOT MODIFY**
| Integration Point | Current | Required Audit Emission |
|-------------------|---------|------------------------|
| `authenticate_bearer()` | Returns Principal | Emit `auth_attempt` with outcome |
| `authenticate_api_key()` | Returns Principal | Emit `auth_attempt` with outcome |
| `check_route_permission()` | Logs `authz_decision` | **Replace log with audit event** |
| `_ALWAYS_ENFORCED` check | Inline logic | Include in event context |

**Phase 2 Owner Action**: Replace structured log at line 227-235 with audit event emission.

#### `security/token_blocklist.py` — **DO NOT MODIFY**
| Integration Point | Current | Required Audit Emission |
|-------------------|---------|------------------------|
| `block_token()` | Returns bool | Emit `token_revoked` |
| `is_token_blocked()` | Returns bool/raises | Emit `token_blocked_check` |

**Phase 2 Owner Action**: Add audit emission in `TokenBlocklistService`.

#### `security/auth.py` — **DO NOT MODIFY**
| Integration Point | Current | Required Audit Emission |
|-------------------|---------|------------------------|
| `JWTService.create_access_token()` | Returns token | Emit `token_issued` |
| `JWTService.refresh_access_token()` | Returns token | Emit `token_refreshed` |
| `APIKeyService.create_api_key()` | Returns key | Emit `token_issued` (type=api_key) |

---

### 6.2 Phase 3 — Policy, Scan, Response (Phase 3 Owned)

#### `policy/engine.py` — **Phase 3 Modifies (F-01, F-08)**
| Integration Point | Current | Required Audit Emission |
|-------------------|---------|------------------------|
| `PolicyEngine.evaluate()` | Returns `PolicyEvaluationResult` | Emit `policy_evaluated` with full decision |
| `PolicyEngine.simulate()` | Returns `SimulationResult` | Emit `policy_simulation` |

#### `api/services/analysis.py` — **Phase 3 Modifies (F-01, F-02, F-08)**
| Integration Point | Current | Required Audit Emission |
|-------------------|---------|------------------------|
| `scan()` | Returns result | Emit `scan_initiated` → `scan_completed/failed` |

#### `response/engine/response_engine.py` — **Phase 3 Modifies (F-02, F-09, F-10)**
| Integration Point | Current | Required Audit Emission |
|-------------------|---------|------------------------|
| `ResponseEngine.execute()` | Returns results | Emit `response_dispatched` per integration |
| Transport callbacks | None | Emit `response_delivered/failed` |

---

### 6.3 Phase 4 — Quantum Backends (PROTECTED FILE)

#### `quantum/backends/manager.py` — **DO NOT MODIFY**
| Integration Point | Current | Required Audit Emission |
|-------------------|---------|------------------------|
| `get_active_or_fallback()` | Returns backend/raises | Emit `backend_selected` or `backend_fallback`/`backend_unavailable` |
| `create_default_backend()` | Registers backend | Emit `backend_selected` (initial) |

**Phase 4 Owner Action**: Add audit emission in `BackendManager`.

---

## 7. Audit Emitter Interface

### 7.1 Shared Module (New — Phase 3 Creates)
```python
# src/q_guardian/audit/emitter.py
from __future__ import annotations

from typing import Protocol
from q_guardian.audit.contract import AuditEvent

class AuditEmitter(Protocol):
    async def emit(self, event: AuditEvent) -> None: ...

async def get_audit_emitter() -> AuditEmitter: ...

def create_audit_event(
    correlation_id: str,
    source_module: str,
    event_type: str,
    actor: dict,
    resource: dict,
    decision: dict,
    context: dict,
    failure_details: dict | None = None,
) -> AuditEvent: ...
```

### 7.2 Contract Models (New — Phase 3 Creates)
```python
# src/q_guardian/audit/contract.py
from __future__ import annotations

from datetime import UTC, datetime
from typing import Any
from pydantic import BaseModel, Field
import uuid
import hashlib
import json

class Actor(BaseModel):
    type: str
    subject: str
    roles: list[str] = Field(default_factory=list)
    scopes: list[str] | None = None
    jti: str = ""

class Resource(BaseModel):
    type: str
    identifier: str
    action: str

class Decision(BaseModel):
    outcome: str
    reason: str
    policy_id: str = ""
    matched_rules: list[str] = Field(default_factory=list)
    default_action: str = ""

class Context(BaseModel):
    request_id: str
    client_ip: str
    user_agent: str = ""
    authz_mode: str = ""

class FailureDetails(BaseModel):
    error_type: str
    message: str
    retryable: bool = False

class Integrity(BaseModel):
    schema_version: str = "1.0"
    hash: str

class AuditEvent(BaseModel):
    event_id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    correlation_id: str
    timestamp: str = Field(default_factory=lambda: datetime.now(UTC).isoformat())
    source_module: str
    event_type: str
    actor: Actor
    resource: Resource
    decision: Decision
    context: Context
    failure_details: FailureDetails | None = None
    integrity: Integrity

    def compute_hash(self) -> str:
        # Hash all fields except integrity
        data = self.model_dump(exclude={"integrity"})
        return "sha256:" + hashlib.sha256(json.dumps(data, sort_keys=True).encode()).hexdigest()

    def with_integrity(self) -> AuditEvent:
        return self.model_copy(update={"integrity": Integrity(hash=self.compute_hash())})
```

---

## 8. Failure Behavior & Integrity

### 8.1 Emitter Failure Modes
| Failure | Behavior |
|---------|----------|
| Emitter unavailable | **Fail-open for audit** — log warning, continue request |
| Serialization error | Log error, emit minimal event (correlation_id only) |
| Transport timeout | Non-blocking — fire-and-forget with local buffer |

### 8.2 Tamper Detection
- Each event includes `integrity.hash` (SHA256 of all fields except integrity)
- Verification: Recompute hash, compare
- Storage: Append-only audit log with hash chaining (future)

### 8.3 Correlation Completeness
- **Complete flow**: All events for a request share `correlation_id`
- **Gap detection**: Audit consumer validates expected event sequence
- **Missing events**: Flagged as integrity violation

---

## 9. Implementation Ownership Matrix

| Integration Point | Phase | Owner | Status |
|-------------------|-------|-------|--------|
| `AuditEvent` contract models | 3 | Phase 3 | **New — Phase 3 creates** |
| `AuditEmitter` interface | 3 | Phase 3 | **New — Phase 3 creates** |
| Default emitter (stdout/structured log) | 3 | Phase 3 | **New — Phase 3 creates** |
| `http_auth.py` audit emission | 2 | Phase 2 | **Phase 2 implements** |
| `token_blocklist.py` audit emission | 2 | Phase 2 | **Phase 2 implements** |
| `auth.py` audit emission | 2 | Phase 2 | **Phase 2 implements** |
| `policy/engine.py` audit emission | 3 | Phase 3 | **Phase 3 implements (F-08)** |
| `analysis.py` audit emission | 3 | Phase 3 | **Phase 3 implements (F-08)** |
| `response_engine.py` audit emission | 3 | Phase 3 | **Phase 3 implements (F-08)** |
| `manager.py` audit emission | 4 | Phase 4 | **Phase 4 implements** |
| Correlation ID middleware | 3 | Phase 3 | **Exists — enhance** |

---

## 10. Cross-Phase Coordination Protocol

### 10.1 Contract Finalization
1. Phase 3 publishes `contract.py` and `emitter.py` to main branch
2. Phase 2 reviews and confirms integration points
3. Phase 4 reviews and confirms quantum integration points
4. All phases agree on `event_type` taxonomy

### 10.2 Implementation Order
1. **Phase 3**: Create contract + emitter + default implementation
2. **Phase 3**: Integrate into `policy/engine.py`, `analysis.py`, `response_engine.py`
3. **Phase 2**: Integrate into `http_auth.py`, `token_blocklist.py`, `auth.py`
4. **Phase 4**: Integrate into `manager.py`

### 10.3 Testing
- Phase 3: `test_phase3_audit_correlation.py` — Verify correlation ID propagation
- Phase 2: Add audit emission tests to existing auth tests
- Phase 4: Add audit emission tests to quantum backend tests
- Integration: E2E test verifying full flow correlation

---

## 11. Protected File Modification Prohibition

**The following files MUST NOT be modified by Phase 3:**

| File | Phase Owner | Reason |
|------|-------------|--------|
| `src/q_guardian/security/http_auth.py` | Phase 2 | F-04, F-12 ownership |
| `src/q_guardian/security/token_blocklist.py` | Phase 2 | F-12 ownership |
| `src/q_guardian/security/auth.py` | Phase 2 | F-06, F-13 ownership |
| `src/q_guardian/quantum/backends/manager.py` | Phase 4 | F-11, F-03 ownership |

**Phase 3 provides**: Contract, emitter, integration in Phase 3 owned files only.

**Phase 2/4 implement**: Audit emission in their owned files using Phase 3 contract.

---

## 12. Approval Requirements

| Deliverable | Approval From |
|-------------|---------------|
| AuditEvent contract schema | Project Owner + Phase 2 + Phase 4 |
| Event type taxonomy | Project Owner + Phase 2 + Phase 4 |
| Correlation ID propagation | Project Owner |
| Phase 3 integration points | Project Owner |
| Phase 2 integration points | Phase 2 Owner |
| Phase 4 integration points | Phase 4 Owner |

---

*End of F-08 Unified Audit Contract*