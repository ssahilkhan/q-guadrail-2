# Phase 5 Final Independent Verification Report

- Date: 2026-12-03
- Worktree: `D:\Projects\Quantum\Q_Gaudrail_phase5`, branch `feature/phase5-frontend-ops`
- Base: `2c8b14f`; all Phase 5 work was uncommitted at the start of verification
- Verdict: **PASS WITH LIMITATIONS**

This review did not rely on `PHASE5_REMEDIATION_REPORT.md`. Every finding was
re-checked against source, reproduced with new tests over the real HTTP stack
and a real MongoDB 9.0.8 server, and exercised in a real browser.

## Method

1. Backed up the uncommitted work (diff plus untracked files) before any change.
2. Reproduced the reported baseline: full suite, 3975 passed, 0 skipped.
3. Wrote `tests/integration/test_phase5_independent_verification.py` and a
   black-box SDK probe (mock transport, counted server hits, recorded sleeps).
4. Rebuilt the pre-fix source tree from the backup and ran the new tests
   against it, so every fix has red-before / green-after evidence.
5. Ran the console in Chrome (`agent-browser`) against a live server and a
   throwaway database, with admin and analyst accounts and real scans.

Test-environment note: without `PYTHONPATH=<worktree>\src`, `q_guardian`
imports from the main worktree's editable install, so tests silently run the
wrong code. Every run in this report set `PYTHONPATH` to this worktree.

## Original findings

| ID | Severity | Disposition | Independent evidence |
|----|----------|-------------|----------------------|
| F1 SDK replays mutations after 401 | High | **Fixed, verified** | Probe: POST/PUT/PATCH/DELETE each hit the server once and refresh once; GET replayed exactly once. |
| F2 Retry / Retry-After | High | **Fixed, verified**, hardened | Probe: delta-seconds, HTTP-date (future and past), negative, huge (clamped to 30s), invalid (backoff); POST 429/502/503/504 never retried; GET budget exhausts then raises. Hardening: `inf`/`1e400` previously retried immediately (0s); now clamp to the maximum, `NaN` falls back to backoff. |
| F3 API keys not durable | Critical | **Fixed, verified** | Production selects `SyncMongoAPIKeyRepository`; unique `key_hash`/`key_id` and TTL indexes created idempotently; unreachable store raises `DatabaseError` and HTTP returns 503, never access. |
| F4 Scopes / raw-key contract | High | **Persistence fixed; enforcement was missing (D1), now fixed** | Scopes round-trip through create/list/get/rotate; raw key returned only on create/rotate. |
| F5 Doubled `/api-keys` prefix | High | **Fixed, verified** | OpenAPI exposes exactly `/api/v1/api-keys`, `/{key_id}`, `/{key_id}/revoke`, `/{key_id}/rotate`. |
| F6 `last_used_at` / `revoked_at` | Medium | **Fixed, verified**; race found (D3) and fixed | HTTP use sets `last_used_at`; revoke sets `revoked_at`; both persisted and returned. |
| F7 Report mode exposes key management | Critical | **Fixed, verified** | Analyst JWT and service API key get 403 on all five routes under `AUTHZ_MODE=report`; a service key cannot create an admin key. |
| F8 Threats search/sort/filter/retry | Medium | **Fixed, verified in browser** | Typed `warn` keystroke by keystroke: focus, caret and value kept; query kept across sort and chip changes; Highest-risk order correct; severity and decision chips combine with the query; API blocked shows error, Retry restores 7 rows. |
| F9 Dashboard retry / divide-by-zero | Medium | **Fixed, verified in browser**; data defect found (D5) and fixed | API blocked shows error, Retry recovers; all-zero data renders every bar at `0%` with no `NaN`/`Infinity` in markup. |
| A1 Env bootstrap idempotency / races | High | **Fixed, verified** | 8 threads bootstrapping 2 keys concurrently against real Mongo: no error, exactly 2 records, both valid. |
| A2 In-memory env rotation | High | **Fixed, verified** | Old key invalid, new key valid, one record; also durable across instances on Mongo. |

## Defects found and fixed during this verification

| ID | Severity | Defect | Fix | Regression evidence |
|----|----------|--------|-----|---------------------|
| D1 | High | API-key scopes were stored but never enforced: an `admin` key scoped to `analysis:read` could list and manage API keys, in both modes. | `Principal.scopes` populated from the key; `require_permission` passes scopes to `is_allowed`; out-of-scope permissions denied in every mode and logged as `outside_key_scope`. | 5 tests fail before, pass after; live server: in scope 200, out of scope 403. |
| D2 | Medium | Unknown scopes (`everything:all`) accepted at creation. | Validator restricts scopes to known permissions (422). | Fails before, passes after; live 422. |
| D3 | High | Lost update: authentication wrote the whole record back to record `last_used_at`, so a revoke or rotation landing in between was undone (revoked key resurrected, old rotated key restored). | Field-level `record_usage` guarded by `key_id`, current `key_hash` and `revoked=false`; atomic `mark_revoked`. | 2 real-Mongo race tests fail before, pass after. |
| D4 | High | Every expiring key (`ttl_days`) crashed authentication with `TypeError` (HTTP 500) on MongoDB: BSON dates return naive, compared with aware `now`. | Repository mapper attaches UTC to naive datetimes (the shared client was left unchanged to avoid cross-module effects). | 2 real-Mongo tests fail before, pass after. |
| D5 | High (security dashboard) | Dashboard read findings from `record.payload.findings`, but persisted records store `findings` at top level, so Critical/High and Findings Total always showed 0 despite real high-severity findings. The existing test asserted only `isinstance(int)`. | Accept both record shapes. | Strengthened scan test (now asserts counts) and new shape test fail before, pass after; browser shows 3 critical/high, 8 total, matching stored data. |
| D6 | Medium | Rotation ignored the revoke result, so a key revoked concurrently still got a fresh valid replacement. | Rotate returns 409 when the atomic revoke fails. | Fails before, passes after. |

## Regression and static checks (final code)

- Targeted Phase 5 suite: 218 passed, 0 skipped.
- Full suite: 4003 passed, 0 failed, 0 skipped, 0 xfailed (baseline 3975 + 28 new tests).
- Ruff lint: all Phase 5 files pass. New Phase 5 files and `tests/unit/test_auth.py` are ruff-formatted.
- Mypy: no issues in changed source files.
- `node --check`: `threats.js`, `security.js`, `api.js`, `console.js` pass.
- `git diff --check`: clean.

## Remaining limitations

1. **CI static gates fail repository-wide, not because of Phase 5.** At pristine
   HEAD `ruff check` reports 107 errors and `ruff format --check` 37 files. Four
   tracked files Phase 5 touches (`api/app.py`, `endpoints/api_keys.py`,
   `tests/integration/test_api_keys.py`, `tests/unit/test_authorization_enforcement.py`)
   were already unformatted at HEAD and were left as is to avoid unrelated churn.
2. API-key authentication uses the synchronous PyMongo repository inside the
   async request path, so each API-key request blocks the event loop for one
   indexed lookup and one update. Acceptable at current scale; move to Motor or
   a thread offload before high API-key traffic.
3. No server-side `Idempotency-Key` deduplication: a caller who manually retries
   a mutation after an ambiguous network failure can still duplicate it.
4. Environment-key slot rotation (`_load_keys`) still replaces the whole record
   at startup; a revoke issued during that startup window could be overwritten.
5. `last_used_at` is best-effort: a write failure logs a warning and the valid
   request proceeds.
6. Filter chips mark the active chip with a CSS class only (no `aria-pressed`).
   This is the existing console convention (`detection.js` matches), so it is a
   console-wide accessibility follow-up rather than a Phase 5 regression.
7. Report-mode semantics remain report-only for role checks outside API-key
   management and key scopes, by design.
8. Browser verification covered Chrome on desktop viewport only.
9. Tests require `PYTHONPATH` to point at this worktree (see Method).
