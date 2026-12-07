# 08 — Security Architecture and Remediation Plan

Status: Phase 4 evidence + remediation plan. Read-only; **no fix implemented** in this phase. Priority data: `security_remediation_priority.csv`.

---

## 8.1 Re-verified findings (VERIFIED)

### S-01 — Global analysis-history exposure — **High**
`api/v1/endpoints/analysis.py:130` `list_analysis` accepts only `limit` (default 20, le 200) and returns `history[:limit]` with **no user/owner filter**. Any authenticated caller can read the global history. Persists at HEAD (committed, not just working tree).

### S-02 — Legacy model loader misleading integrity — **Medium** (corrected)
`models/loading.py` (exported via `src/q_guardian/__init__.py:68,155-156`). Phase 3 overstated this as "no containment / no checks." Re-verified (commit e9d3d2c, 2026-12-06):
- **Present:** trusted-root containment, size cap, `params.json`/`SHA256` sidecar **existence** checks.
- **Missing:** no actual `sha256` computation/comparison despite the docstring claim; no explicit symlink rejection; still calls `joblib.load()` at `:178` (unsafe unpickle).
Remediation = add real hash compare + symlink rejection; correct docstring.

### S-03 — IBM token persisted to environment/`.env` — **Medium**
IBM endpoints persist the token to `os.environ` and write it to `.env` (plaintext at rest). Should be SecretManager-only (P1 in report 05).

### S-04 — SecretManager bypass — **Medium**
Several code paths read env/settings directly instead of routing through SecretManager, weakening the single-source secret model.

### S-05/S-06 — JWT hardening — **Low**
No `iss`/`aud` validation; refresh tokens not rotated.

### S-07 — MongoDB auth disabled — **Medium (env-dependent)**
Observed listener has auth disabled. Deployment hardening + owner decision required; do not change in Phase 4.

### S-08 — Stale AUTHZ docstring — **Low**
Docstring implies non-enforce; behavior default is `enforce` (`settings.py:170-173`) and production validator rejects non-enforce (`:186-187`).

### Positive controls (VERIFIED)
- Route-permission startup validator fails closed on undeclared perms (S-09).
- Permission catalog consistent: 4 roles / 21 perms; `apikey:manage` always enforced (S-10).
- Token blocklist fail-closed.

---

## 8.2 Security architecture as built (VERIFIED)

```mermaid
flowchart TB
  REQ[request] --> TH[TrustedHost]
  TH --> CORS[CORS]
  CORS --> RL[RateLimit]
  RL --> SH[SecurityHeaders]
  SH --> EX[ExceptionLogging]
  EX --> CID[CorrelationID]
  CID --> TIM[ResponseTiming]
  TIM --> AUTHN[JWT/API key auth]
  AUTHN --> AUTHZ[RBAC permission]
  AUTHZ --> ROUTE[route handler]
  ROUTE --> AUD[(audit)]
  AUTHZ -. startup .-> VAL[validate_route_permissions]
  style VAL stroke-dasharray:5 5
```

Enforcement of BLOCK does not occur on the request boundary (see report 03 §3.1); the response trigger is unwired.

---

## 8.3 Remediation sequence (RECOMMENDATION — no implementation here)

Ordered by risk × dependency; all belong to later phases.

| Order | Fix | Severity | Phase | Notes |
|---|---|---|---|---|
| 1 | Scope analysis history by principal | High | 5 | query filter + index + endpoint principal |
| 2 | Move IBM token to SecretManager only | Medium | 5 | remove env/.env persistence |
| 3 | Durable IBM experiment store | High | 5 | report 05 §5.2 |
| 4 | Legacy loader real hash compare + symlink reject | Medium | 5 | correct docstring |
| 5 | Centralise secret access (close bypasses) | Medium | 5 | S-04 |
| 6 | Declare qiskit_ibm_runtime / sentence_transformers / scipy | Medium | 5 | packaging |
| 7 | Wire response enforcement (explicit, tested) | High (design) | 6 | BLOCK must actually act |
| 8 | JWT iss/aud + refresh rotation | Low | 6 | S-05/06 |
| 9 | Mongo auth + least-privilege + TLS | Medium | 8 | owner decision |
| 10 | Fix AUTHZ docstring | Low | 5 | S-08 |

Acceptance gates (detail in 11): each fix ships with a test and a provenance/audit note; no secret appears in code, logs, or reports.

---

## 8.4 Non-negotiables carried from the roadmap

- Do not read/print `GitHub pat.txt`.
- Do not rotate, print, or move credentials in Phase 4/5 without explicit approval.
- Do not weaken `AUTHZ_MODE=enforce`.
- Do not remove legacy code as part of a security fix; fix in place first, retire only after parity proof.

These are recommendations scoped to Phases 5–8; Phase 4 introduced no change.
