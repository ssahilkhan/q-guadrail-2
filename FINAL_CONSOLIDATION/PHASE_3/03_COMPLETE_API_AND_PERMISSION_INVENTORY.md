# Phase 3 — 03 Complete API and Permission Inventory

Status: COMPLETE (read-only). 52 endpoints parsed statically from `src/q_guardian/api/v1/endpoints/*.py` (AST) and cross-checked against the frontend call sites.

## 1. Authentication model

Every non-public route requires a principal via `Depends(get_current_principal)` (`security/http_auth.py`), accepting, in order:
1. `Authorization: Bearer <JWT>` (verified access token; revocation checked against Mongo TTL blocklist, fail-closed).
2. API key header `X-API-Key` (default; hashed lookup, scopes/expiry/revocation).

Authorization is per-route `require_permission("resource:action")`. Mode `AUTHZ_MODE` default = **enforce**. `apikey:manage` is always enforced. API-key scopes can only narrow role permissions (`None` = unnarrowed, `[]` = deny all).

## 2. Roles and permissions (verbatim matrix)

From `security/auth.py:697-737`:

| Role | Permissions |
|---|---|
| `admin` | `*` (wildcard) |
| `operator` | scan:create, analysis:read, evaluation:read, evaluation:create, dataset:read, dataset:prepare, training:read, training:run, training:evaluate, report:read, report:create, analytics:read, console:read, system:read, quantum:hardware:read, quantum:hardware:execute, quantum:hardware:monitor, quantum:hardware:results, quantum:hardware:history, quantum:hardware:manage |
| `analyst` | analysis:read, scan:create, evaluation:read, dataset:read, training:read, report:read, report:create, analytics:read, console:read, system:read, quantum:hardware:read, quantum:hardware:results |
| `service` | scan:create, analysis:read, quantum:hardware:read |

Unique `PERMISSIONS` = operator's 20 + `apikey:manage` = 21. All six IBM actions exist and are covered; `operator` has all six, `analyst` has read/results, `service` has read.

## 3. Endpoint inventory (52)

Full path = `/api/v1` + router prefix + route path.

| File | Method | Path | Permission |
|---|---|---|---|
| analysis.py | POST | /analysis/scan | scan:create |
| analysis.py | GET | /analysis/{analysis_id} | analysis:read |
| analysis.py | GET | /analysis | analysis:read |
| analytics.py | GET | /analytics/summary | analytics:read |
| analytics.py | POST | /analytics/cross | analytics:read |
| api_keys.py | POST | /api-keys | apikey:manage (always) |
| api_keys.py | GET | /api-keys | apikey:manage (always) |
| api_keys.py | GET | /api-keys/options | apikey:manage (always) |
| api_keys.py | GET | /api-keys/{key_id} | apikey:manage (always) |
| api_keys.py | POST | /api-keys/{key_id}/revoke | apikey:manage (always) |
| api_keys.py | POST | /api-keys/{key_id}/rotate | apikey:manage (always) |
| auth.py | POST | /auth/login | public |
| auth.py | POST | /auth/refresh | public |
| auth.py | POST | /auth/register | public |
| auth.py | POST | /auth/logout | authenticated only |
| console.py | GET | /console/rules | console:read |
| console.py | GET | /console/models | console:read |
| console.py | GET | /console/components | console:read |
| console.py | GET | /console/configuration | console:read |
| console.py | GET | /console/summary | console:read |
| console.py | GET | /console/observability | console:read |
| console.py | GET | /console/research | console:read |
| datasets.py | GET | /datasets | dataset:read |
| datasets.py | GET | /datasets/auth-status | dataset:read |
| datasets.py | GET | /datasets/prepared | dataset:read |
| datasets.py | GET | /datasets/{dataset_id} | dataset:read |
| datasets.py | GET | /datasets/{dataset_id}/access | dataset:read |
| datasets.py | POST | /datasets/{dataset_id}/prepare | dataset:prepare |
| health.py | GET | /health | public |
| health.py | GET | /health/ | public |
| health.py | GET | /health/ready | public |
| ibm_quantum.py | POST | /ibm-quantum/credentials/save | quantum:hardware:manage |
| ibm_quantum.py | POST | /ibm-quantum/credentials/test-connection | quantum:hardware:read |
| ibm_quantum.py | POST | /ibm-quantum/discover-backends | quantum:hardware:read |
| ibm_quantum.py | POST | /ibm-quantum/submit-circuit | quantum:hardware:execute |
| ibm_quantum.py | POST | /ibm-quantum/job-status | quantum:hardware:monitor |
| ibm_quantum.py | POST | /ibm-quantum/job-result | quantum:hardware:results |
| ibm_quantum.py | POST | /ibm-quantum/job-cancel | quantum:hardware:execute |
| ibm_quantum.py | POST | /ibm-quantum/experiment-history | quantum:hardware:history |
| reports.py | GET | /reports | report:read |
| reports.py | POST | /reports | report:create |
| reports.py | GET | /reports/{report_id}/download | report:read |
| scans.py | GET | /scans | evaluation:read |
| scans.py | GET | /scans/{scan_id} | evaluation:read |
| scans.py | POST | /scans | evaluation:create |
| security.py | GET | /security/dashboard | console:read |
| system.py | GET | /system/version | system:read |
| system.py | GET | /system/status | system:read |
| training.py | GET | /training | training:read |
| training.py | GET | /training/{name} | training:read |
| training.py | POST | /training | training:run |
| training.py | POST | /training/{name}/evaluate | training:evaluate |

Counts by file: ibm_quantum 8; console 7; api_keys 6; auth 4; datasets 6; health 3; analysis 3; reports 3; scans 3; training 4; analytics 2; system 2; security 1 = **52**.

## 4. Notes and observations

- All frontend `fetch`/API calls map to existing routes (see report 04). No frontend call targets a missing endpoint.
- `GET /analysis` (list) requires only `analysis:read` and is **not scoped per user** — any analyst/service can read global history (see report 09, High finding).
- The IBM surface is fully permissioned, but `ibm_quantum.py` is **untracked** in the release branch working tree (new, uncommitted).
- `validate_route_permissions` is a strong control: adding an unpermissioned route fails startup.
- Health readiness is public and used by container/Render healthchecks.

Evidence: `api_endpoint_inventory.csv` (52 rows with line numbers).
