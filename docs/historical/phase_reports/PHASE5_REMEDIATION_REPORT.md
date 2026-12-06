# Phase 5 Remediation Report

> Superseded for closure purposes by `PHASE5_FINAL_VERIFICATION_REPORT.md`, which independently re-verified these findings and fixed six further defects (D1-D6).

Status: remediation complete, uncommitted, pending fresh independent verification.

## Baseline

- Worktree: `D:\Projects\Quantum\Q_Gaudrail_phase5`
- Branch: `feature/phase5-frontend-ops`
- HEAD: `2c8b14fa8560b34bbc68dd729bdf8b3487a82028`
- Worktree is intentionally dirty. No commit, push, reset, clean, or stash was performed.
- The protected Phase 2 worktree was not accessed or modified.
- Findings source: the previously recorded FAIL items in this remediation session. No separate independent-audit file was present in the worktree.

## Findings and remediation

### F1 - SDK replayed mutations after 401

- Severity: High.
- Original: after refreshing a token, the SDK retried every request, including POST/PATCH/PUT/DELETE. Without server-side idempotency this could duplicate side effects.
- Change: `src/q_guardian/sdk/client.py:327` retries only `GET`/`HEAD` after refresh. Mutations raise the original authentication error. Refresh is attempted once with `allow_refresh=False` on replay.
- Evidence: `tests/unit/test_sdk_client.py::TestMutationRefreshSafety`.
- Residual risk: the API has no `Idempotency-Key` deduplication contract. Manual caller retries after ambiguous network failures can still duplicate mutations.

### F2 - Retry handling ignored 429 and server delay

- Severity: High.
- Original: `429` was not retried, `Retry-After` was ignored, and backoff was not bounded by server guidance.
- Change: `src/q_guardian/sdk/client.py:52` retries `429/502/503/504` for safe methods. `src/q_guardian/sdk/client.py:450` applies `Retry-After` header, then `details.retry_after_seconds`, then exponential backoff, clamped by `DEFAULT_MAX_RETRY_DELAY = 30.0`. Negative configured delay is rejected.
- Evidence: `TestRetryAfter` and negative-`max_retry_delay` tests in `tests/unit/test_sdk_client.py`.
- Residual risk: HTTP-date parsing depends on local clock accuracy; extreme server delays are deliberately clamped.

### F3 - API keys were not durable in production

- Severity: Critical.
- Original: production could use the in-memory API-key repository, losing keys on restart and making multi-worker verification inconsistent.
- Change: `src/q_guardian/security/auth.py:1203` selects `SyncMongoAPIKeyRepository` in production and in-memory only outside production. Production startup calls `ensure_indexes()` in `src/q_guardian/api/app.py:113`. `SyncMongoAPIKeyRepository.collection` fails closed with `DatabaseError` when unavailable.
- Evidence: `tests/integration/test_api_key_repository.py`; repository-selection and fail-closed tests in `tests/unit/test_auth.py`.
- Residual risk: index creation is logged as best-effort. A database outage makes API-key authentication unavailable, which is intentional fail-closed behavior.

### F4 - Scopes and raw-key contract were broken

- Severity: High.
- Original: scopes were not persisted through create/list/get/rotate, and the raw key was not reliably returned where the caller needs it once.
- Change: the canonical `APIKeyRecord` carries scopes. Create and rotate persist them; list/get return them; raw `api_key` is returned exactly once on create and rotate. Duplicate record types were removed.
- Evidence: `tests/integration/test_api_keys.py` scope round-trip and raw-key assertions; `tests/integration/test_api_key_repository.py`.
- Residual risk: the raw key remains non-retrievable after creation, by design.

### F5 - Duplicated `/api-keys` route prefix

- Severity: High.
- Original: the endpoint router and parent router both applied `/api-keys`, exposing paths such as `/api/v1/api-keys/api-keys` and breaking API/UI agreement.
- Change: `src/q_guardian/api/v1/endpoints/api_keys.py` declares relative routes; `src/q_guardian/api/v1/router.py:98` owns the single `/api-keys` prefix. Tests use the corrected paths.
- Evidence: `tests/unit/test_authorization_enforcement.py` route table; `tests/integration/test_api_keys.py`.
- Residual risk: external clients hardcoded to the old doubled path would need updating.

### F6 - Usage and revocation timestamps were not persisted

- Severity: Medium.
- Original: `last_used_at` and `revoked_at` were not recorded, weakening accountability.
- Change: `src/q_guardian/security/auth.py:979` updates `last_used_at` on successful API-key authentication; revocation sets `revoked_at`. Repository serialization persists both.
- Evidence: `tests/integration/test_api_key_repository.py`; `tests/unit/test_auth.py`.
- Residual risk: `last_used_at` updates are best-effort; a database write failure logs a warning but does not reject a valid credential.

### F7 - API-key management was not enforced in report mode

- Severity: Critical.
- Original: under `AUTHZ_MODE=report`, non-admin users could reach admin-only API-key management routes.
- Change: `require_permission(..., always_enforce=True)` was added in `src/q_guardian/security/http_auth.py:178` and applied to all five API-key management routes in `src/q_guardian/api/v1/endpoints/api_keys.py`.
- Evidence: parametrized five-route denial test and admin-allowed test in `tests/integration/test_api_keys.py`; support in `tests/unit/test_authorization_enforcement.py`.
- Residual risk: only API-key management is force-enforced; other report-mode routes retain report-only semantics by design.

### F8 - Threat search/sort/filter state and retry

- Severity: Medium.
- Original: sorting and chip changes could lose the active query/focus, and initial/refresh failures did not provide a working retry.
- Change: `src/q_guardian/ui/static/js/views/threats.js` preserves query/focus across sort/chip updates and wires the error-state Retry button to refresh.
- Evidence: `tests/integration/test_phase5_ui_wiring.py`; `node --check`.
- Residual risk: UI coverage is source-contract based, not browser E2E.

### F9 - Security dashboard retry and divide-by-zero

- Severity: Medium.
- Original: the dashboard error-state Retry was inert and severity percentage calculation could divide by zero.
- Change: `src/q_guardian/ui/static/js/views/security.js:273` wires Retry to reload; severity percentages are guarded by a positive denominator.
- Evidence: `tests/integration/test_phase5_security_dashboard.py`; `tests/integration/test_phase5_ui_wiring.py`; `node --check`.
- Residual risk: source-contract coverage; chart rendering is not browser-tested.

## Additional defects found during regression

### A1 - Repeated environment bootstrap could fail startup

- Severity: High.
- Original: reloading `API_KEYS` against a durable repository could attempt duplicate insertion.
- Change: `src/q_guardian/security/auth.py:875` checks for an existing hash before insert, handles duplicate-key races, and skips already-present keys.
- Evidence: `tests/unit/test_auth.py::test_env_bootstrap_is_idempotent`.
- Residual risk: depends on the Mongo unique indexes being present; index creation is best-effort.

### A2 - Environment key rotation left the old key valid

- Severity: High.
- Original: `InMemoryAPIKeyRepository.update()` stored by new hash without removing the old hash entry. Rotating an environment slot left the previous key valid.
- Change: `src/q_guardian/database/repositories/api_keys.py:286` removes prior entries for the same record/key ID before storing the new hash. The production Mongo path already replaces by `key_id`.
- Evidence: `tests/unit/test_auth.py::test_env_bootstrap_rotates_the_same_slot` verifies the old key is invalid, the new key is valid, and exactly one record remains.
- Residual risk: this fix targets the in-memory repository; production behavior is covered by the Mongo round-trip test.

## Verification

Targeted suite:

```powershell
$env:PYTHONPATH="D:\Projects\Quantum\Q_Gaudrail_phase5\src"
python -m pytest tests/unit/test_sdk_client.py `
  tests/integration/test_phase5_sdk_client.py `
  tests/integration/test_phase5_security_dashboard.py `
  tests/integration/test_phase5_ui_wiring.py `
  tests/integration/test_api_keys.py `
  tests/integration/test_api_key_repository.py `
  tests/unit/test_auth.py `
  tests/unit/test_authorization_enforcement.py -q
# 190 passed in 13.91s
```

Full suite:

```powershell
python -m pytest -q
# 3975 passed, 12424 warnings in 211.33s (0:03:31)
```

Static checks:

- Ruff: all checks passed on changed Phase 5 files.
- Mypy: no new errors in changed Phase 5 source files. Nine pre-existing errors remain in six out-of-scope files.
- `node --check`: passed for `threats.js`, `security.js`, `api.js`, `console.js`.
- `git diff --check`: clean.
- No skipped or xfailed tests in the verification runs.

## Documentation updated

- `docs/PHASE5_IMPLEMENTATION_REPORT.md` - current targeted/full test counts and remediation evidence.
- `docs/api-reference.md` - SDK refresh/replay and Retry-After semantics.
- `docs/architecture/SDK_AUTHORIZATION_ARCHITECTURE.md` - no mutation replay, authorization status, API-key report-mode exception.

## Final verdict

PASS - all confirmed Phase 5 findings were remediated and locally verified, with residual risks documented above. This report is remediation evidence, not a substitute for fresh independent verification.
