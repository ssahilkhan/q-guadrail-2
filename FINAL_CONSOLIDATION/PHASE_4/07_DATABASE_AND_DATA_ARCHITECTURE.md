# 07 — Database and Data Architecture

Status: Phase 4 evidence + design report. Read-only. No DB config changed, no Mongo service started/stopped.

---

## 7.1 Observed state (VERIFIED)

- Only Mongo listener: `127.0.0.1:27017`, server 9.0.8, **authentication disabled** (observed). No mongosh available; inspection was via `pymongo` read-only.
- `.env` points to `27117`, which is **not listening**. Runtime config drift vs observed listener (G-15).
- CI uses Mongo port **27018**; runtime 27017 (G-16).
- Persistence is used for three domains via repositories: analysis history, users, api keys, plus a token blocklist.

**Preserve-as-is rule for Phase 4/5:** do not switch 27017↔27117, do not enable/disable Mongo auth, and do not change ports without an explicit owner decision. Document only.

---

## 7.2 Data domains (VERIFIED inventory + RECOMMENDED ownership)

| Domain | Store today | Owner | Retention (recommendation) | Provenance |
|---|---|---|---|---|
| Analysis history | Mongo `analysis_history` | analysis service | policy-driven; scoped by user | report + model hash |
| Users / roles | Mongo `users` | auth | persistent | audit trail |
| API keys | Mongo `api_keys` | auth | revoke on rotate | created/revoked audit |
| Token blocklist | Mongo (fail-closed) | auth | until token expiry | n/a |
| Audit events | `audit/` sink | security ops | compliance-defined | immutable |
| Security dashboard metrics | computed/analytics | security ops | rolling | derived |
| Datasets | disk (`datasets/`) | dataset service | per-policy | upload hash |
| Reports | disk (`reports/`) | reporting service | per-policy | generation params |
| Model artifacts | disk (`artifacts/`) | ml/quantum | versioned, never mutate | `*.sha256` sidecar |
| IBM experiments | **in-memory (defect)** | quantum lab | must be durable | job id + hashes |
| Research outputs | `research/` (418 files) | research | archival | run manifests |

---

## 7.3 Ten sub-questions the design must answer (RECOMMENDATION)

1. **Where does analysis history live?** Mongo; add owner scoping (S-01) and indexes on `(owner, created_at)`.
2. **Where do IBM experiments live?** Dedicated Mongo collection `quantum_experiments` + disk/GridFS artifacts (report 05 §5.2). Not memory.
3. **How are large artifacts stored?** Disk/GridFS with `sha256` reference; never inline in documents.
4. **What is the provenance record?** `execution_kind`, backend, job id, circuit/result hashes, user, timestamps.
5. **What is retention?** TTL/archival for experiments and reports; users/keys persist; audit per compliance.
6. **How are datasets versioned?** Upload hash + manifest; missing `benchmark_v1` data reconstructed later (G-22).
7. **How is cross-user isolation enforced?** Repository queries must filter by principal; endpoints must pass it (S-01).
8. **How is DB security hardened?** Enable auth + least-privilege user + TLS in deployment (Phase 8), owner decision required.
9. **How are ports reconciled?** One documented source of truth aligned across `.env`, `run.py`, Docker, CI (G-15/16/17).
10. **How is data migration handled?** Additive collections/indexes only; no destructive migrations in Phase 5.

---

## 7.4 Target data model (RECOMMENDATION, not implemented)

```mermaid
erDiagram
  USERS ||--o{ ANALYSIS_HISTORY : owns
  USERS ||--o{ API_KEYS : has
  USERS ||--o{ QUANTUM_EXPERIMENTS : submits
  ANALYSIS_HISTORY ||--o{ AUDIT_EVENTS : references
  QUANTUM_EXPERIMENTS ||--o{ ARTIFACT_REFS : produces
  USERS { string id string role }
  ANALYSIS_HISTORY { string id string owner string verdict json report }
  QUANTUM_EXPERIMENTS { string id string owner string execution_kind string backend string job_id string result_hash }
  ARTIFACT_REFS { string id string path string sha256 }
  AUDIT_EVENTS { string id string actor string action datetime ts }
```

---

## 7.5 Risks (VERIFIED)

| Risk | Evidence | Target phase |
|---|---|---|
| History not scoped | `analysis.py:130` | 5 |
| IBM history not durable | in-memory store | 5 |
| Mongo auth disabled | observed listener | 8 (owner decision) |
| Port drift 27017/27117/27018 | `.env`, CI | 5/config |
| Unbounded IBM job store | in-memory | 5 |
| Artifact provenance parity | qv2 joblib differs | 5 |

No data was read from `GitHub pat.txt`, no secret was opened, and no database was modified in Phase 4.
