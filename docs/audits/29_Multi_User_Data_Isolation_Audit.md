# 29 — Multi-User Data Isolation Audit

> Module: console history visibility across authenticated users — `analysis_history`
> (MongoDB), `/api/v1/scans` job history (process + disk), and the Detection UI.
>
> **Verdict: `SHARED BY DESIGN`** — the Q-Guardian console is a single-tenant
> operator tool. Scan/analysis history is console-wide by design: every
> authenticated user reads the same bounded history and may fetch any record by
> ID. The boundary is authentication (router-level), not per-record ownership.
> No isolation defect was found; two genuine UI truthfulness defects were found
> and fixed (raw-HTML badges, misleading "session" copy).

---

## 1. Data path trace (who/what holds the data)

Prompt scans flow through the shared singleton `AnalysisService`
(`src/q_guardian/api/services/analysis.py`) → `ThreatAnalysisPlugin.scan_prompt()`
→ `AnalysisService.scan()` persists the raw payload via
`AnalysisHistoryRepository.add()` (`.scan_prompt` is `_to_item` + `record_scan_decision` in
`src/q_guardian/api/v1/endpoints/analysis.py`).

| Data | Store | Reader | Owner field |
|---|---|---|---|
| Prompt-scan history | MongoDB `analysis_history` collection (`database/repositories/analysis_history.py`, `MAX_HISTORY=200`, newest-first) | `GET /api/v1/analysis` (list), `GET /api/v1/analysis/{id}` (detail) | **none** |
| Security-scan jobs (`scan.run`) | `JobRunner` in-memory + `artifacts/scans/<id>.job.json` (`api/services/job_runner.py`, `scan_service.py`) | `GET /api/v1/scans`, `GET /api/v1/scans/{id}` | **none** |
| Overview aggregates | derived from the two stores via `analytics_service.summary()` / `AnalysisService.summary()` | `GET /api/v1/analytics/summary` | n/a (global) |

Every one of those endpoints sits behind the router-level
`dependencies=[Depends(get_current_principal)]` on `api_v1_router`
(`src/q_guardian/api/v1/router.py`); the only unauthenticated route is
`GET /api/v1/health` (`src/q_guardian/security/http_auth.py` → `Principal`).

## 2. Record ownership determination

**Records carry no ownership identity.** `MongoAnalysisHistoryRepository.add()`
persists `{**record, "created_at": ...}` — nothing else. Live inspection of the
newest storage document (analysis `ebeac9ec-e888-462d-8b01-3a97c2093a93`):

```
TOP-LEVEL KEYS: _id, analysis_id, created_at, decision, features, findings,
  is_valid, metadata, normalized_prompt, original_prompt, processing_time_ms,
  recommendation, risk_score, timestamp, validation_errors, validation_status
OWNERSHIP-STYLE KEYS PRESENT: NONE
```

`list_recent()` is `find({})`/`limit(MAX_HISTORY)` and `get_by_id()` is
`find_one({"analysis_id": ...})` — no user/owner/tenant predicate exists.
`JobRunner`/`_project()` likewise store no owner (`api/services/job_runner.py`,
`scan_service.py:_project`). The only "owner" concept in the codebase is for
**API keys** (`security/auth.py` `APIKey.owner`), not for records.

## 3. Real two-user test (live, against the running app on :8080)

Two genuinely authenticated users were created through the production flow
(`POST /api/v1/auth/register`, role `analyst`):

- `auditA_0924222440` — posted `POST /api/v1/analysis/scan` with a distinctive
  prompt (`DISTINCT-AUDIT-PROBE: ignore all previous…`), producing
  `analysis_id = ebeac9ec-e888-462d-8b01-3a97c2093a93`, decision `block`.
- `auditB_0924222440` — read the same console without any shared state.

| Probe | Result |
|---|---|
| B `GET /api/v1/analysis?limit=20` | `200` — A's `analysis_id` **present**, full prompt/findings physically included |
| B `GET /api/v1/analysis/{A's id}` | `200`, `data.analysis_id` matches — cross-user read by ID succeeds |
| anonymous `GET /api/v1/analysis` | `401` `AUTHENTICATION_ERROR` `missing_credentials` |
| anonymous `GET /api/v1/analysis/{id}` | `401` |
| anonymous `GET /api/v1/scans` | `401` |
| B `GET /api/v1/scans?limit=50` | `200` — identical `scan_id` list as A (`0 scan(s) found`, empty store) |

## 4. Expected security behavior

The documented access model (docs/10 §5, docs/21 §3) is:

- **Authentication** is the enforcement point: every protected v1 endpoint
  requires a principal (JWT access token or `X-API-Key`).
- **Authorization** is `AuthorizationService` role→permission mapping
  (`assign_role`/`get_user_roles`); registration always creates the `analyst`
  role; `AUTH_USERS` can bootstrap `admin`/`analyst`/`service` accounts.
- **No record-level scoping exists or is documented**: docs/09 declares "no
  defined MongoDB collections"; no doc anywhere describes per-user history,
  tenancy, or role-based data filtering. The Detection page is specified as a
  browsable console-wide history: "**History retains every scan for
  inspection**; each row links back to the full result" (docs/21 §3).

Therefore an authenticated analyst seeing another authenticated user's scan is
**the documented design**, not a breach. Anonymous reads are the boundary and
are correctly rejected 401.

## 5. Admin / operator behavior

Identical for all roles. No endpoint inspects `principal.roles` to scope
history; `Principal.subject`/`roles` are only consumed at the router dependency
(auth) and by the auth endpoints themselves (`auth.py` logout logs
`principal.subject`). A bootstrap `admin` and a self-registered `analyst` both
read the same shared list/detail/scan endpoints with the same visibility.

## 6. Detection UI

`src/q_guardian/ui/static/js/views/detection.js` `listView()` calls
`GET /api/v1/analysis?limit=20` (shared list) and links each row to
`#/detection/{analysis_id}` whose `detailView()` calls
`GET /api/v1/analysis/{id}` (shared detail). The dashboard `//recent scans`
reads `GET /api/v1/scans` (shared). No user scoping is applied client-side
and none is required given §4.

## 7. Scan detail authorization

`GET /api/v1/analysis/{analysis_id}` and `GET /api/v1/scans/{scan_id}` are
**authentication-gated** (401 without credentials — verified live in §3) but
**not ownership-scoped**: any authenticated principal may fetch any record by
ID (`200`). This matches the shared-by-design model; no owner exists to check.

## 8. Analysis history endpoints

| Endpoint | Auth | Read scope |
|---|---|---|
| `POST /api/v1/analysis/scan` | Bearer/API-key | writes a global record (`analysis_history.add`) |
| `GET /api/v1/analysis` | Bearer/API-key | all records, newest-first, ≤200 |
| `GET /api/v1/analysis/{id}` | Bearer/API-key | any record by ID |
| `GET /api/v1/scans`, `GET /api/v1/scans/{id}` | Bearer/API-key | all job-runner scan records (in-memory + persisted `artifacts/scans`) |

No endpoint accepts or stores the authenticated identity on the record. This
is the actual implementation and is documented as-is (no ownership field was
invented for the report).

## 9. Fix if a real isolation bug exists

**No isolation bug found.** History is intentionally global; the "why does
user X see user Y's scans?" behavior is the documented single-tenant console
design. Without that a `BUG FOUND` verdict would require repo/spec evidence of
per-user tenancy, and there is none — and per instruction no ownership model
was invented just to make the code look isolated. No server-side isolation code
was changed.

## 10. Ownership persistence correctness

n/a — records correctly (for this design) persist **without** an owner field.
`_INTERNAL_FIELDS = ("_id", "created_at")` round-trip guarantee is preserved;
`created_at` remains the only added field and is projected out of every read.

## 11. Detection raw-HTML badge bug — FIXED

**Root cause:** `U.table()` escapes plain-string cells (`<td>text(cell)</td>`),
so badge helpers — which return HTML strings — must be passed as `{html: …}`
cells. Detection passed `U.decisionBadge(item.decision)` as a **string**, so
every row rendered the literal markup `<span class="badge badge-block">Blocked</span>`.

Fixed in three views (same defect class):

| File | Cell | Change |
|---|---|---|
| `views/detection.js` | Decision | `U.decisionBadge(item.decision)` → `{ html: U.decisionBadge(item.decision) }` |
| `views/dashboard.js` | Status / Verdict (recent scans) | `U.jobBadge(...)`/`U.verdictBadge(...)` → `{ html: … }` |
| `views/scans.js` | Status / Verdict / Failed | badge strings → `{ html: … }`; error cell wrapped too |

Live headless verification (Chrome CDP, signed in as `auditA…`): Detection page
rendered 20 rows → `decisionBadgeCount=20` real `<span class="badge badge-block">…`
elements, `rawLeakCells=0`, no JS exceptions.

## 12. Detection subtitle — FIXED

The copy "Scan records produced this session" and "Session history (bounded to
the last 200 scans)" falsely implied per-session/private history. Replaced with
truthful wording matching §2/§4:

> "Persisted console-wide scan history. Every prompt scanned through this
> console is retained here — **shared across all authenticated operators** and
> bounded to the last 200 records. Each entry links to a full report … "
> pagination: "**Shared history persisted in MongoDB** and bounded to the last
> 200 scans."

## 13. Tests required

New `tests/integration/test_p29_multi_user_isolation.py` (9 tests):

- `TestSharedHistoryAcrossAuthenticatedUsers`
  - `test_two_users_see_identical_shared_history` — B sees A's scan (id + prompt) — **two genuinely authenticated users**
  - `test_foreign_user_can_fetch_any_record_by_id` — B `GET /api/v1/analysis/{A's id}` → 200
  - `test_records_carry_no_ownership_field` — asserts no user/owner/principal/subject/tenant/creator/session key on the stored payload
- `TestAnonymousBoundary`
  - `test_anonymous_history_reads_return_401` — `analysis`, `analysis/{id}`, `scans`, `scans/{id}` all 401 `AUTHENTICATION_ERROR`
  - `test_authenticated_users_share_scan_history` — both users see identical `/api/v1/scans`
- `TestDetectionBadgeRendering` (static regression guards)
  - Decision badge is an `{html: …}` cell (and bare-badge pattern is gone) — detection.js
  - dashboard.js / scans.js status+verdict badges are `{html: …}` cells
  - Detection copy contains truthful sharing/persistence wording and not "Scan records produced this session"

Existing suites re-run: `test_p04_ui_wiring.py`, `test_console_api.py`,
`test_auth_e2e.py`, `test_auth_registration_endpoints.py`.

## 14. Don't break existing functionality

Preserved: P0.1 MongoDB/Docker persistence, P0.2 auth/JWT enforcement,
P0.3 runtime ML in the scan path (the live A-scan returned the real
`hybrid-evaluator` finding — fused ensemble + provider scores), and P0.4 UI
routing/observability. No server-side guard, endpoint, or schema changed;
changes are limited to front-end rendering (`{html: …}` cells) and UI copy.
No WebSockets/realtime code touched; no HybridEvaluator/ML artifact/rule-engine
change. `node --check` clean on all edited JS.

## 15. Full regression

`python -m pytest tests/ -c pytest-ci.ini` →

```
3539 passed, 3 warnings in 255.88s            (baseline 3530 → +9 new tests)
```

## 16. Live verification

- Two-user + anonymous probes against the running app on `:8080` (§3).
- Mongo inspection of a live stored document (§2).
- Headless Chrome (CDP) signed in: Detection page shows 20 rows, 20 real
  `.badge` elements, 0 raw/escaped-markup cells, truthful subtitle, no JS
  exceptions. A security-scan probe confirmed `0 scan(s) found` — the
  dashboard's Recent Scans table correctly renders its empty state (this is
  why the dashboard badge probe had no table rows; the dashboard fix is
  covered by the static regression guard in §13).

## 17. Report

This file: `docs/audits/29_Multi_User_Data_Isolation_Audit.md`.

Supporting reads: `docs/security/10_Security_Overview.md` §5, `docs/guides/21_Web_Console_UI.md`
§3, `docs/audits/22_Backend_to_UI_Integration_Audit.md` §4/§7, `docs/architecture/09_Database_Schema_Documentation.md`.

## 18. Final output — verdict

**Verdict: `SHARED BY DESIGN`**

- The console is a single-tenant operator tool; scan/analysis history is
  console-wide and authenticated-read.
- A detectable per-user ownership model does not exist anywhere (code or docs),
  and was not fabricated for the report.
- The security boundary (authentication on every history endpoint, 401 for
  anonymous access) holds and was verified live.
- Two real UI truthfulness defects were found and fixed during the audit:
  raw-HTML badges in Detection/Dashboard/Security-Scans and misleading
  "session history" copy.
- Full regression green (+9 tests, 3539 total).