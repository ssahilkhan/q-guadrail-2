# Phase 7 Closure Verification

| | |
|---|---|
| Date | 2026-12-03 |
| Verified | `integration/phase7` @ `a2a1ea2fa1253ac86cb87c46d801bf7c4aaf9369` (code `b0cec3afdc7b9cd2c02dbf811625cd2b2f88a2a1`) |
| Verdict | **PASS WITH LIMITATIONS** |
| Pushed | No |
| Evidence | `D:\Projects\Quantum\Q_Gaudrail_backups\phase7_evidence_2026-12-03\closure_verification\` |

This record does not change the existing Phase 7 reports. It covers the closure verification of the
commit above:
- Mechanical checks (git state, clean-snapshot suites, worktree preservation) were run by the author
  of the fixes.
- The security attack and fix spot-checks were run by a separate agent. It was given the commit and
  the reproduction steps but not the author's conclusions, and it wrote its own scripts in its own
  `git archive` snapshot.
- Neither was run by a separate party. No source was modified, and nothing was pushed.

## Git state

- HEAD `a2a1ea2` on `integration/phase7`; parent `b0cec3a`. `b0cec3a..HEAD` changes only the four
  `docs/PHASE7_*.md` files. No tracked changes.
- `git merge-base --is-ancestor <head> HEAD` exits 0 for all five phase heads: `179e3a8` (main),
  `2c8b14f` (Phase 2), `1f62c37` (Phases 3/4), `0331f8e` (Phase 5), `208b224` (Phase 6).
- There is no `origin/integration/phase7`, so the branch was never pushed.

## Clean-snapshot suites (`git archive a2a1ea2`, no `python -I`)

`q_guardian` was imported from the snapshot. Environment: Windows 11, Python 3.14.6, MongoDB
`localhost:27017`, database `q_guardian_test`.

| Step | Exit | Result | Matches report |
|---|---|---|---|
| `python -m scripts.ops.provision_model_bundle --check` (no bundle) | 1 | `hybrid_evaluator.joblib: missing; params.json: missing` | yes |
| `python -m pytest tests -q -p no:cacheprovider -o addopts=--strict-markers -rfEsxX` (no bundle) | 0 | 5169 passed, 73 skipped (41 environmental + 32 `requires_model_bundle`), 5 xfailed, 0 failed. 389 s. No `artifacts/training` written | yes |
| `provision_model_bundle --source <phase7 bundle>`, then `--check` | 0, 0 | Provisioned and verified; `hybrid_evaluator.joblib` sha256 `5c1cc2df…` | yes |
| Same pytest with `QGUARDIAN_REQUIRE_MODEL_BUNDLE=1` | 0 | 5201 passed, 41 skipped (32 PennyLane, 6 SDK future work, 3 Windows), 5 xfailed, 0 failed. 354 s | yes |

## Production placeholder-secret attack (P7-D2): blocked

- **Startup is refused** (pydantic `ValidationError` / `SecurityError`; the secret is never echoed)
  for:
  - the example `SECRET_KEY`
  - a strong key with the example `QGUARDIAN_METRICS_TOKEN`
  - variants: uppercase, trailing whitespace, example plus a suffix, the settings default, 31
    characters
- **Forged tokens** against real uvicorn (127.0.0.1:8972) with strong secrets:
  - An HS256 admin JWT forged with the example key: `GET /api/v1/api-keys` 401 and `POST` 401
    (`token_invalid`). A token forged with the settings default key: 401.
  - Positive control, with a token from the app's own `JWTService`: GET 200, POST 201, revoke 200.
    Viewer POST 403.
- **`/metrics`:** no token 401, example token 401, real token 200.

## Other fixes spot-checked: confirmed fixed

| Fix | Evidence |
|---|---|
| Aer error redaction (`d309e20`) | `run()` reached (run 1, transpile 1). Raises `CircuitExecutionError: Circuit execution failed: RuntimeError`; the sentinel is absent from str, repr and structlog. A bare `object()` is refused before `run()`, which confirms the earlier test passed without reaching `run()` |
| P7-D1 stacking direction | RF 0.9 → threat 0.961; RF 0.1 → benign 0.038 (both were 0.500203) |
| Invalid quantum evidence (`459af78`) | An invalid QSVM claiming threat 1.0 leaves all 6 strategies and trained stacking unchanged. Only invalid inputs → `unknown`, risk 0, 0 providers |
| P7-D4 UTC | Scan `…430936Z`; `GET {id}` and list `…430000Z`; stored value unchanged (naive BSON) |
| P7-D5 legacy checkpoint | `quantum_status` incompatible with the reason; QSVM excluded; `quantum_active` False; health degraded |
| P7-D3 badges | The 9 fixed cells render as badges; hostile text stays escaped |

## Original worktrees preserved

| Worktree | HEAD | State |
|---|---|---|
| `Q_Gaudrail` | `1f62c37` | 0 modified (33 untracked, pre-existing) |
| `Q_Gaudrail_phase2` | `2c8b14f` | 120 modified + 48 untracked (the 168 preserved files) |
| `Q_Gaudrail_phase5` | `0331f8e` | clean |
| `Q_Gaudrail_phase6` | `208b224` | clean |

The repository's 3 stashes date from August 2026 and are unchanged. The throwaway databases
(`q_guardian_oc_*`) were dropped, the server stopped, and no credentials were written to disk.

## New findings (recorded, not repaired; all predate Phase 7)

| # | Finding | Severity | Smallest corrective action |
|---|---|---|---|
| F1 | Same bug class as P7-D3 in 3 cells the original report did not list: `views/documentation.js:48`, `views/observability.js:32`, `views/training.js:52`. Badge markup is shown as escaped text. Files last changed August–September 2026 | Low (display only, no XSS) | Make them `{ html: … }` cells; widen `test_phase7_ui_badges.py` to `U.badge(` and literal badge spans |
| F2 | `test_aer_errors_and_init_failure_never_log_message_or_traceback` never asserts that `run()` was reached, so it could pass without testing redaction again | Low (test gap) | Assert that the fake `run()` was called |
| F3 | `qiskit_backend.py:177` re-raises `CircuitExecutionError(msg) from e`, so the original message survives in `__cause__`. Any `exc_info=True` logger would print it. Reachability from an Aer error is not shown. Unchanged since `1f62c37` | Low–Medium (latent) | `from None`, or show that no caller logs it with `exc_info=True` |

## Still limited / NOT VERIFIED

- Prompt-injection recall is low on held-out data (deepset 0.25, benchmark 0.69), and one known live
  miss is open.
- Quantum results are local simulation only, with no advantage shown.
- **NOT VERIFIED:** Docker, PennyLane, Qiskit, hardware.
- Response delivery and multi-tenancy are not implemented (xfail).
- Not integrated:
  - `origin/main` `dd76b08` (a parallel console implementation; 10 conflicts)
  - Phase 2's 168 uncommitted files

## Decisions needed before publication

1. Fix F1–F3 before publishing? Each is a small, contained change.
2. Integrate, supersede or drop `dd76b08`.
3. Commit, integrate or archive Phase 2's uncommitted files.
4. Publish `integration/phase7`, and how (pull request vs direct). Nothing is pushed without explicit
   approval.
