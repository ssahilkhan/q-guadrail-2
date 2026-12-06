# Phase 7 Integration Report: Six-Phase Integration

| | |
|---|---|
| Date | 2026-12-03 |
| Integration branch | `integration/phase7` (new; created from `1f62c37`) |
| Worktree | `D:\Projects\Quantum\Q_Gaudrail_phase7` (new) |
| Verified code commit | `b0cec3afdc7b9cd2c02dbf811625cd2b2f88a2a1` |
| Final HEAD | the documentation commit directly on top of `b0cec3a` (changes `docs/` only; hash given in the handoff) |
| Pushed | **No** |
| Verdict | **PASS WITH LIMITATIONS, pending independent verification** |

Defect-by-defect remediation is in `PHASE7_REMEDIATION_REPORT.md`. This document covers the branch
integration (P7-INT), the conflict resolutions and the behaviour changes they introduce, the
integrated verification, and the handoff.

## Defect and reproduction (P7-INT)

Phase 7 verification found that no single build contained all phases:
- Phase 5 (`feature/phase5-frontend-ops`) forks at `2c8b14f`.
- Phase 6 (`feature/phase6-deployment-hardening`) forks at `4aef8ed`, so it lacks `82d8262`, `57918cb`,
  `3b9a4c1` and `1f62c37`.

Read-only checks:
- `git merge-tree --write-tree --name-only feature/auth-middleware-wiring feature/phase5-frontend-ops`
  gives 6 conflicts.
- Phase 5 + Phase 6 conflicts in the same 6 files.

**Root cause.** The phases were developed on parallel forks and never merged. Phase 3 and Phase 5
each hardened API-key handling in different ways.

## What was integrated

| Branch | Head | Ancestor of `b0cec3a` |
|---|---|---|
| `main` (local) | `179e3a8` | yes |
| `phase2/architecture` (Phase 2) | `2c8b14f` | yes |
| `feature/auth-middleware-wiring` (Phases 3/4, incl. `1f62c37`) | `1f62c37` | yes (base) |
| `feature/phase6-deployment-hardening` (Phase 6) | `208b224` | yes, via merge `e0224f3` |
| `feature/phase5-frontend-ops` (Phase 5) | `0331f8e` | yes, via merge `6be9038` |

Merge order: Phase 6 first, since it was clean, then the P0 secret fix `32b063f`, then Phase 5.
Merging Phase 6 first meant the Phase 5 resolution could account for Phase 6's production validators.

The integration branch holds 17 first-parent commits on top of `1f62c37`. In order:

```
e0224f3 Merge Phase 6 (feature/phase6-deployment-hardening @ 208b224) into integration/phase7
32b063f fix(security): refuse example, placeholder and weak production secrets (P7-D2)
6be9038 Merge Phase 5 (feature/phase5-frontend-ops) into integration/phase7
1e507db fix(security): keep the "SECRET_KEY must be changed in production" message contract
2bd69bf fix(detection): attack-class rules for unrestricted personas, guideline dismissal and exfiltration
03b1764 fix(fusion): direction-aware stacking meta-learner fitted to convergence (P7-D1)
5713e2b fix(quantum): batch QSVM scoring no longer depends on load; partial scoring explained (P7-D6)
3b4dca1 fix(quantum): legacy quantum checkpoints are flagged incompatible, never a silent downgrade (P7-D5)
459af78 fix(fusion): trained stacking returns no verdict when every prediction is invalid
ce6d270 fix(quantum): resource limits on every circuit execution path
e850de3 fix(history): persisted analysis timestamps are returned as UTC (P7-D4)
0cd4479 fix(ui): badges in console tables render as badges, not raw markup (P7-D3)
4539c9d fix(ui): show ML score and threshold beside the rule-based risk (P7-R1)
9442797 fix(ui): keep partial-scoring counts out of the Evaluation metrics table
d309e20 test(quantum): Aer stand-ins declare a circuit shape so F7 tests reach execution
5bd8038 test: hermetic fresh checkout - model bundle provisioning and no real training jobs (P7-T1)
b0cec3a fix(scans): records state the scan method and keep partial-scoring and quantum provenance
```

`git diff --shortstat 1f62c37..b0cec3a`: 116 files changed, 9236 insertions, 305 deletions. That
includes Phases 5 and 6. The Phase 7 commits after the Phase 6 merge (`e0224f3..b0cec3a`) account for
82 files, +7033/−146, of which the Phase 5 merge is 32 files.

## Conflict resolution (Phase 5 merge, `6be9038`)

Six files conflicted. Each was resolved per security control, not by taking one branch wholesale.

| File | Resolution |
|---|---|
| `api/app.py` | Keep the threadpool `ensure_indexes` call (the repository is synchronous) |
| `database/repositories/api_keys.py` | Phase 3 sync structure plus Phase 5's atomic `record_usage`/`mark_revoked`. The unreferenced Motor class and a duplicate `_as_utc` from auto-merge were dropped |
| `security/auth.py` | See the four bullets below the table |
| `security/http_auth.py` | Phase 5 scope denial OR Phase 3 always-enforce rules. A scope denial logs `reason=outside_key_scope` |
| `api/v1/endpoints/api_keys.py` | See the three bullets below the table |
| `tests/integration/test_api_keys.py` | Both sides' tests kept |

`security/auth.py`:
- Phase 5's atomic revoke and guarded usage writes.
- Phase 3's in-memory `API_KEYS` bootstrap keys: the environment secret stays the source of truth.
- Stored `env-*` records from older releases are rejected (`stale_env_record`).
- A durable repository is used in every environment.

`api/v1/endpoints/api_keys.py`:
- Phase 3 handlers: delegation check, env-key rejection, expiry carry-over, raw key returned only on
  create and rotate.
- Phase 5 additions: `always_enforce=True` on key management, scope de-duplication, and 409 on a lost
  rotation race.
- Rotation creates the new key first, so the old key survives a failed create. If the atomic revoke
  loses a race, the unissued replacement is discarded.

### Intentional behaviour changes against Phase 5 (tests updated)

1. **Environment bootstrap keys are not persisted.**
   - Before (Phase 5): `API_KEYS` entries were written to MongoDB and rotated there.
   - After: they stay in memory. Removing a key from the environment retires it, and a persisted
     legacy `env-*` record never authenticates.
   - Why: a key that lived on in the database after removal from the environment could not be revoked
     by configuration.
   - Tests:
     - `test_auth.py`: env bootstrap → `repository.list_all() == []`
     - `test_phase5_independent_verification.py::test_stale_persisted_env_record_never_authenticates`
2. **No TTL index on API keys.**
   - Expired keys are kept for audit and rejected at authentication. A TTL index would silently delete
     audit history.
   - Test: an expired key is rejected and still listed.
3. **Non-production also uses the durable repository** (`SyncMongoAPIKeyRepository`), so development
   behaves like production.
4. **Production-selection tests set Phase 6's production settings.** Phase 6 validators now refuse
   production startup without them:
   - `DEBUG=false`
   - explicit `ALLOWED_HOSTS` and `CORS_ORIGINS`
   - `SECRETS_PROVIDER=env`
   - a strong `SECRET_KEY`

## Not integrated (open)

1. **`origin/main` commit `dd76b08`** ("feat(ui): complete web console – analytics view, observability
   wiring, service-health dashboard, and auth refinements", 2026-09-23; also local branch `pr12`).
   - It is a child of local `main` and is not in any phase branch.
   - Its 4 frontend-test and helper files are absent from HEAD, and its 15 other files differ.
   - A read-only `git merge-tree --write-tree --name-only HEAD dd76b08` gives **10 conflicts**:
     - `.env.example`
     - `docs/21_Web_Console_UI.md`
     - `config/settings.py`
     - `console.css`
     - `index.html`
     - `api.js`
     - `console.js`
     - `views/analytics.js`
     - `views/dashboard.js`
     - `views/login.js`
   - It is a second, parallel implementation of the console's analytics, dashboard and login views.
     Merging it means choosing an implementation, which is a product decision. **Not done; needs the
     owner's decision.**
2. **Phase 2 worktree uncommitted work.** 120 modified and 48 untracked files in
   `D:\Projects\Quantum\Q_Gaudrail_phase2` are preserved, untouched and not integrated (they are not
   in any commit).

## Integrated verification on `b0cec3a`

Environment:
- Windows 11, Python 3.14.6, Node v26, agent-browser (Chrome)
- MongoDB at `localhost:27017`
- Run from the integration worktree with `PYTHONPATH=src` and the git-ignored model bundle provisioned
  (sha256 `5c1cc2df…`)

| Check | Result |
|---|---|
| Full regression, strict bundle mode, coverage + JUnit | **exit 0**: 5201 passed, 0 failed, 0 errors, 41 skipped (32 PennyLane, 6 SDK future work, 3 Windows), 5 xfailed, 0 XPASS. 328 s. Coverage 85.0% |
| Comparable baselines (Phase 7 verification) | `1f62c37` 4888 passed; Phase 6 4873; Phase 5 4003 |
| Hermeticity | No `run-*` directory written (21 before and after). Clean snapshot without the bundle: exit 0, 5169 passed, 73 skipped (41 + 32 bundle), 5 xfailed, 0 failed, nothing written to `artifacts/` |
| Security and RBAC (live API) | See the matrix below |
| Held-out prompt evaluation | 4 sets; identical to `2bd69bf` (remediation report) |
| Fusion and quantum failure behaviour | Fusion checks 45/46; invalid quantum evidence inert (14 tests); legacy checkpoint flagged in a live audit |
| Classical vs quantum | Same samples; no significant difference (McNemar p = 1.0); simulation only |
| Framework public API | exit 0 |
| Browser | Badges, risk note and UTC verified; 10 views, 0 page or console errors |

### Live API authorization matrix (uvicorn 127.0.0.1:8971, throwaway database)

| Endpoint | admin | analyst | account with an unsupported role |
|---|---|---|---|
| `POST /api/v1/analysis/scan` | 200 | 200 | 403 |
| `GET /api/v1/analysis` | 200 | 200 | 403 |
| `GET /api/v1/scans` | 200 | 200 | 403 |
| `GET /api/v1/api-keys` | 200 | 403 | 403 |
| `POST /api/v1/api-keys` (probe body without `owner`) | 422 (authorised, then validated) | 403 | 403 |
| `GET /api/v1/training` | 200 | 200 | 403 |
| `POST /api/v1/training` (nonexistent dataset) | 400 (authorised, then rejected) | 403 | 403 |
| `GET /api/v1/console/configuration` | 200 | 200 | 403 |
| `GET /api/v1/system/status` | 200 | 200 | 403 |

Authentication failures returned 401 in all four cases: wrong password, unknown user, no token and
forged token. Invalid scan bodies (empty, missing, too long, wrong type) returned 422.

The third account was seeded directly with role `viewer`. User accounts support only admin, operator,
analyst and service (`user_repository.py:28`), so the account resolved to no roles and was denied
everywhere. That is correct fail-closed behaviour, not a viewer-role test. Phase 7's
`test_phase7_production_secret_boundary.py` covers a JWT viewer getting 403.

## NOT VERIFIED

- Docker image build and container run: the Docker daemon is not running.
- PennyLane backend: not installed (32 tests skipped).
- Qiskit Aer and Runtime: not installed. Resource limits are tested with stand-in circuits only.
- Quantum hardware: none. Every quantum result here is local statevector simulation.
- Datasets beyond the local held-out files (hashes in the remediation report). No new download was
  made.
- Browsers other than desktop Chrome.

## Limitations

See `PHASE7_REMEDIATION_REPORT.md` → "Unresolved defects and limitations". The integration-specific
ones:
- `dd76b08` is not integrated.
- Phase 2's uncommitted files are not integrated.
- The Phase 5 behaviour changes above are deliberate and documented here.

## Handoff to OpenCode: read-only independent verification

Source changes are stopped. Verify **exactly** these commits, and do not modify anything. The final HEAD
adds only the four Phase 7 documents on top of the verified code commit.

```
Repository worktree: D:\Projects\Quantum\Q_Gaudrail_phase7
Branch:              integration/phase7
Code commit:         b0cec3afdc7b9cd2c02dbf811625cd2b2f88a2a1
Final HEAD:          the docs-only commit whose parent is b0cec3a
```

Task (read-only; no commits, branch changes, pushes, resets, stashes or cleans in any worktree):

1. Confirm that `git rev-parse HEAD^` = `b0cec3afdc7b9cd2c02dbf811625cd2b2f88a2a1`, that
   `git diff --name-only b0cec3a HEAD` lists only `docs/PHASE7_*.md`, and that `git status` shows no
   tracked changes.
2. Confirm that `179e3a8`, `2c8b14f`, `1f62c37`, `0331f8e` and `208b224` are ancestors of HEAD
   (`git merge-base --is-ancestor`).
3. Export a clean snapshot (`git archive b0cec3a | tar -x -C <scratch>`) and run, from the snapshot:
   - `python -m scripts.ops.provision_model_bundle --check` (expect exit 1, not provisioned)
   - the full suite **without** the bundle. Expected, as measured on a clean `git archive` of `b0cec3a`:
     exit 0, 5169 passed, 73 skipped (the 41 environmental skips plus the 32 `requires_model_bundle`
     tests, which skip with the provisioning reason), 5 xfailed, 0 failed, no `artifacts/training`
     directory written. 479 s
   - `python -m scripts.ops.provision_model_bundle --source D:\Projects\Quantum\Q_Gaudrail_phase7\artifacts\training_xgboost_fix\model`
     (expect "provisioned and verified")
   - the full suite with `QGUARDIAN_REQUIRE_MODEL_BUNDLE=1`, `MONGODB_URL=mongodb://localhost:27017`,
     `MONGODB_DATABASE=q_guardian_test`, `SECRET_KEY=test-secret-key-for-ci-only`, `PYTHONPATH=<snapshot>\src`:
     `python -m pytest tests -q -p no:cacheprovider -o addopts=--strict-markers -rfEsxX`
   - Expected: exit 0, 5201 passed, 41 skipped, 5 xfailed, 0 failed.
   - Do **not** run Python with `-I`: isolated mode ignores `PYTHONPATH` and imports another
     worktree's installed package.
4. Independently re-check the P7-D2 reproduction against a production-configured app built from the
   snapshot:
   - `.env.production.example` values must refuse startup
   - a JWT forged with the example key must get 401
5. Spot-check at least three of P7-D1, D3, D4, D5, D6 and R1 against the reproductions in
   `docs/PHASE7_REMEDIATION_REPORT.md`.
6. Confirm the original worktrees are unchanged:
   - `D:\Projects\Quantum\Q_Gaudrail` @ `1f62c37`
   - `…_phase2` @ `2c8b14f`, with 120 modified and 48 untracked files
   - `…_phase5` @ `0331f8e`, clean
   - `…_phase6` @ `208b224`, clean
7. Report PASS, PASS WITH LIMITATIONS or FAIL, with commands, counts, exit codes and any discrepancy.
   Use only throwaway databases (`q_guardian_test` or `q_guardian_oc_*`), and drop any you create.
