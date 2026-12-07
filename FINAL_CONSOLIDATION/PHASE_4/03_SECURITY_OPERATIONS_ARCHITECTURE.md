# 03 — Security Operations Architecture (Area A)

Status: Phase 4 evidence report. Read-only. Distinguishes live behavior from capability that exists but is not wired.

Area A = Security Operations: the detection → decision → (response) chain that an analyst or automated policy uses to protect agent/LLM interactions.

---

## 3.1 The core architectural gap (VERIFIED)

Security operations has three conceptual stages:
1. **Detection** — identify findings.
2. **Decision** — classify into ALLOW / WARN / REVIEW / BLOCK.
3. **Enforcement / Response** — actually act (block, quarantine, rollback, notify).

Stages 1–2 are **live**. Stage 3 exists in code (`response/` package) but is **NOT invoked by the running app** — `api/app.py` has no `response` import and no route triggers the response engine.

**Therefore, today, a BLOCK verdict does not block anything.** It is a returned label. This is not a defect claim about intent; it is the verified as-built state. The response capability must not be described as operational until Phase 6 wires it.

```mermaid
sequenceDiagram
  participant U as Caller
  participant API as HTTP API
  participant DET as Detection
  participant DEC as Decision
  participant ENF as Response/Enforcement (UNWIRED)
  U->>API: payload
  API->>DET: analyze
  DET->>DEC: findings + status
  DEC-->>API: verdict (BLOCK/REVIEW/...)
  API-->>U: verdict returned
  Note over ENF: engine exists but is never called<br/>no block/quarantine/rollback/notify occurs
  DEC -. would invoke .-> ENF
```

---

## 3.2 Live security-operations components (VERIFIED)

| Component | Path | Behavior |
|---|---|---|
| Authentication | `security/auth.py` (51,977 B) | JWT HS256 (30 min access / 7 d refresh); bcrypt cost 12; API keys sha256, `qg_` prefix |
| Authorization | `security/auth.py` + `security/http_auth.py` | RBAC: admin `["*"]`; operator 20 perms; analyst 12; service 3; 21 unique perms (adds `apikey:manage`, always enforced) |
| Route guard | `security/http_auth.py:validate_route_permissions` | startup-fails on undeclared route perms |
| Token revocation | `security/token_blocklist.py` | fail-closed blocklist |
| Detection | `ml/plugin.py` | normalize→validate→feature→rule→ML |
| Rule engine | `security/pipeline.py` (50,112 B) | static + behavioral rules |
| Decision | `security/decision.py` | rule-based severity aggregation |
| Detection status | `security/detection_status.py` | degraded floors (unavailable→REVIEW, degraded→WARN) |
| Audit | `audit/` | audit trail |
| Security dashboard | `api/services/security_dashboard_service.py` + `security` route | posture summary |
| Analytics | `api/services/analytics_service.py` | metrics |

Public-but-safe endpoints: root, `/metrics` (token), health set, login, refresh, register. `logout` is auth-only.

---

## 3.3 Capability that exists but is not operational (VERIFIED)

The `response/` package is substantial and complete-looking:
- `response/engine/{response,approval,orchestration,recovery,rollback}_engine.py`
- `response/playbooks/`, `response/quarantine/`, `response/integrations/` (SIEM/webhook), `response/notifications/`, `response/transports/` (HTTP with SSRF guard), `response/evidence/`, `response/storage/`, `response/plugin.py` (`ResponseEngine`, `ResponsePlugin`, `PluginRegistry`).
- Phase 2 worktree adds (UNCOMMITTED, not in main): `response/engine/coordinator.py`, `response/sdk_plugin.py`, `response/notifications/_http.py`.

None of these are imported by `app.py`. The only importers of `q_guardian.response` are `__init__.py` (re-export) and `adapters/langgraph.py`.

Risk/policy is the exception: **partially live** via `api/services/analysis.py` (risk plugin + policy engine influence the analysis path). Still, it does not enforce on the HTTP request boundary.

---

## 3.4 Security-operations data flow and boundaries (VERIFIED)

- Findings are persisted as part of analysis history in Mongo.
- Audit events recorded via `audit/`.
- No external enforcement target is mutated.
- No SIEM/webhook delivery occurs at runtime (integrations exist but unwired).
- Monitoring is pull-based via `/metrics` (token-gated) + dashboard page.

```mermaid
flowchart LR
  IN[request] --> N[normalize]
  N --> V[validate]
  V --> F[feature extract]
  F --> R[rule engine]
  R --> ML[ML hybrid evaluator]
  ML --> DS[detection_status]
  DS --> D[decision engine]
  D --> REP[canonical report]
  REP --> HIST[(analysis_history)]
  REP --> API[HTTP response]
  D -. unwired .-> RESP[Response engine]
  REP --> AUD[(audit)]
```

---

## 3.5 Security-operations gaps (VERIFIED; remediation in 08)

| Gap | Severity | Evidence |
|---|---|---|
| Global analysis-history exposure (no user/owner scoping) | High | `api/v1/endpoints/analysis.py:130` `list_analysis` uses `limit` only |
| Enforcement never runs (BLOCK does not block) | High (design) | no `response` import in `app.py` |
| IBM experiment history in memory only | High | in-memory store |
| Token persisted to `.env`/`os.environ` | Medium | IBM endpoints |
| SecretManager bypass in places | Medium | direct env reads |
| Mongo auth disabled (observed) | Medium | listener config |
| Legacy loader docstring claims sha256, no hash compare | Medium | `models/loading.py` (see 08) |
| AUTHZ docstring stale | Low | `http_auth.py` |

---

## 3.6 Recommendation boundary

Making enforcement operational, scoping history, and moving response onto the request path are **recommendations for Phases 5–6**, not current facts. Sequence and acceptance criteria are in reports 08, 10, 11. No code was changed in Phase 4.
