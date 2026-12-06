# Main branch review and migration plan

Date: 2026-12-04. Status: **plan for approval. Nothing in this document has been executed.**
Repository: <https://github.com/ssahilkhan/q-guardian> (private; viewer permission ADMIN).

| Ref | Commit | Meaning |
|---|---|---|
| `origin/main` | `dd76b08` (2026-09-23) | current default branch, one collaborator commit on top of `179e3a8` |
| `origin/integration/unified-inference` | `7bd6ee7` (2026-12-04) | release candidate |
| merge base | `179e3a8` (2026-08-30) | last common commit |

How this was produced: read-only. `git merge-tree --write-tree` (writes only loose objects, moves no ref), `git archive origin/main` into
a scratch directory (so main's own test suite could be run without touching any branch), `git diff`/`git grep` on commits, `gh` read
calls. No merge, rebase, reset, push or file change to either branch was made. Two things in the unified worktree are *not* part of
this analysis and are uncommitted: the Security Dashboard fix (`security.js` plus `tests/integration/test_security_dashboard_ui.py`)
and this document.

## 1. Decision

**B, executed as a merge that keeps the collaborator commit, and gated.** `integration/unified-inference` should become the canonical
`main`, but not as it stands today: three gates (section 8) must be closed on a staging branch first. If they cannot be closed, the
fallback is A (take selected improvements into main), not replacing main. Evidence for the decision is in sections 2 to 7.

Short version: the unified branch is far ahead on security, correctness, tests and documentation, and contains everything in `main`
*except* the collaborator's UI commit (11 conflicting files, 21 conflict hunks, 8 files that merge cleanly). That UI work is valuable, and
it is not in the unified branch. Replacing `main` outright would delete it. A merge keeps it, and also keeps the collaborator's authorship.

## 2. Branch comparison

| | `origin/main` | `integration/unified-inference` |
|---|---|---|
| Commits since merge base | 1 | 58 (56 of earlier work, then the release commit and the report commit) |
| Files in tree | 739 | 1164 |
| `src/` files | 378 | 461 |
| `tests/` files | 173 | 297 |
| `docs/` files | 53 | 110 |
| Diff vs merge base | 19 files, +1988/-72 | 646 files, +125118/-2394 |
| Full test suite (Python 3.14.6, same method) | **3201 passed**, 0 failed | **5477 passed**, 50 skipped, 5 xfailed, 0 failed |
| Unified suite on 3.13 / 3.12 | n/a | 5520 passed / 5486 passed, 0 failed |
| `ruff check src tests` | clean | **307 findings** (concentrated in 14 files, none changed by the release) |
| `ruff format --check src tests` | 1 file (collaborator test), per CI | **41 files** |
| `mypy src/q_guardian` | clean (353 files) | **208 errors in 14 files** |
| Last GitHub CI result | `dd76b08`: Lint failed (1 unformatted test file); tests 3.12/3.13, type check, security suite, secret scan, dependency scan **passed** | never ran (workflow triggers only on pushes to `main` and PRs into `main`) |

Caveat: ruff and mypy numbers for the unified branch were measured locally on Python 3.14 without the optional quantum packages; CI
uses 3.12/3.13, so the exact counts may differ (the F821 undefined-name findings below are independent of that).

## 3. Commit history comparison

`main` after the merge base: one commit, `dd76b08`, "feat(ui): complete web console - analytics view, observability wiring,
service-health dashboard, and auth refinements", authored 2026-09-23 by a collaborator (PR #12, merged). It is built on top of
`179e3a8`; it has no knowledge of anything below.

Unified branch after the merge base (58 commits, grouped by theme):

* Phase 2 to 4: quantum contracts and backends (PennyLane, composite kernel), fail-closed policy engine and audit events, artifact
  integrity (sha256 + HMAC sidecar), secure response transport with SSRF defences, API/auth wiring with `AUTHZ_MODE=enforce`.
* Phase 5/6: security dashboard, threat monitoring, SDK, production config enforcement, log redaction, ops hardening, backups.
* Phase 7: refusal of example/placeholder/weak production secrets, fusion and quantum correctness fixes, UI correctness fixes.
* This work: unified ML/QML/HYD inference contract, per-scan quantum backend selection, README and release audit documents.

Every other remote branch was also compared with the unified branch. Branches whose tips are already ancestors of it: `backup-before-opencode`,
`feat/web-console-ui`, `feature/auth-middleware-wiring`, `feature/bayesian-fusion`, `feature/phase5-frontend-ops`,
`feature/phase6-deployment-hardening`, `fix/ci-main`, `fix/release-pypi-publish`, `phase2/architecture`. Branches carrying commits that
are **in neither `main` nor the unified branch** (do not delete or archive them without reviewing; see section 6):

| Branch | Commits not in unified | Content |
|---|---:|---|
| `feat/live-scan-dashboard` (open PR #10) | 1 | live-scan WebSocket dashboard, responsive mobile UI |
| `feature/ui-integration` (open PR #9) | 2 | historical analytics view, dashboard (collaborator's earlier version of what `dd76b08` finished) |
| `feature/person4-qa-security-api-testing` | 14 | output monitoring, indirect-injection detection, multi-turn detection, LangGraph and CrewAI adapters, CI enhancements. `src/q_guardian/output/*`, `security/indirect.py`, `security/multiturn.py` exist on no other branch |
| `person1/training-tasks` | 2 | calibrated threshold sweep, production threshold lowered to 0.2 (a model-behaviour change that needs its own review) |
| `person1/task1-auth` | 1 | earlier JWT/API-key auth |
| `pr-review-4` | 27 | Vercel deployment fixes and tests |

## 4. The conflicting files

`git merge-tree` reports **11** conflicted files (the brief said ten): 7 UI files and 4 others (`.env.example`, `README.md`,
`docs/guides/21_Web_Console_UI.md`, `src/q_guardian/config/settings.py`), 21 conflict hunks in total. Besides those, the collaborator commit
adds 5 files that merge cleanly (`js/analytics.js`, `tests/frontend/__init__.py`, `tests/frontend/analytics.test.js`,
`tests/frontend/test_ui_auth_wiring.py`, `tests/frontend/test_ui_views_wiring.py`) and modifies 3 more that auto-merge cleanly
(`js/auth.js`, `js/ui.js`, `js/views/observability.js`).

| # | File | Hunks | Collaborator side (`dd76b08`) | Unified side | Recommended resolution |
|---|---|---:|---|---|---|
| 1 | `.env.example` | 1 | documents `AUTH_USERS` and `API_KEYS` (comma-separated raw keys or `sha256:<hex>`) | adds secret-provider, API base URL and trusted-host notes; documents `API_KEYS` as a "JSON map" | **Take both blocks, but use the collaborator's `API_KEYS` text.** The code (`security/auth.py`) parses comma-separated keys, so the unified comment "JSON map" is wrong; this is a documentation defect in the unified branch |
| 2 | `README.md` | 1 | adds a "Console authentication" paragraph and the `hash_password` recipe | complete rewrite (25 sections) | **Keep the unified README; fold the collaborator paragraph into section 20 (configuration and security guidance).** Keep the collaborator's content, drop only the file's old layout |
| 3 | `docs/guides/21_Web_Console_UI.md` | 2 | +97/-10: documents login gate, analytics, observability polling | +15/-8 | **Take the collaborator's document as the base, apply the unified edits** (inference panels, security dashboard) |
| 4 | `src/q_guardian/config/settings.py` | 1 | adds module-level `load_dotenv()` | adds model validators (production secret checks) and secret management | **Keep the unified side; do not add `load_dotenv()`.** Unified reads `.env` through `secret_management` (`dotenv_values`, no mutation of `os.environ`) and resolves `AUTH_USERS` and `API_KEYS` that way. A global `load_dotenv()` would leak every `.env` entry into the process environment and has already been replaced by a safer mechanism. Verify login still works from `.env` (gate 2) |
| 5 | `ui/static/css/console.css` | 3 | +302 lines (analytics charts, service-health cards) | +359/-23 (inference panels, badges) | **Union.** Both sides are additive rules; keep both, check selector name clashes |
| 6 | `ui/static/index.html` | 2 | script list for `auth.js`, `analytics.js`, `views/login.js`, `views/analytics.js`, `views/observability.js`, sign-out button, cache-bust `v=4` | script list for the unified views and `inference_panels.js`, `v=2` | **Union of both script lists, one cache-bust value (use `v=5`),** keep the sign-out button |
| 7 | `ui/static/js/api.js` | 3 | `PUBLIC_PATHS`, centralised 401 handling with one silent refresh and retry, login/refresh exempt | `QG.auth.handleUnauthorized` retry, plus the unified endpoints (`securityDashboard`, scans, etc.) | **Keep unified endpoints, adopt the collaborator's `PUBLIC_PATHS`** so a failed login can never trigger a refresh loop. Exactly one 401 path must remain |
| 8 | `ui/static/js/console.js` | 2 | login gate (`requireLogin`), sign-out, `_viewCleanup` hook so polling intervals do not leak, Analytics and Observability nav | unified nav (Security Scans, Quantum, Security etc.) | **Union.** Keep nav entries from both, keep `_viewCleanup` and the gate |
| 9 | `ui/static/js/views/analytics.js` | 3 (add/add) | **Historical Analytics**: derives verdict/severity distributions and trends from `GET /api/v1/analysis` | **Cross-dataset Analytics**: `/api/v1/analytics/cross` over saved reports | **Two different features under one file and one route id.** Keep both: leave the unified file as `analytics.js` (route `analytics`), move the collaborator's view to a new file and route (for example `views/history_analytics.js`, id `history-analytics`, label "Scan History") and add it to the nav. Neither should be dropped |
| 10 | `ui/static/js/views/dashboard.js` | 2 | "Service Health" section (database-independent probes, honest "Unavailable" states) | requested-vs-executed inference summary, quantum participation | **Keep both sections.** Re-run both test suites (gate 2) |
| 11 | `ui/static/js/views/login.js` | 1 | redirect target taken as-is; public bootstrap probe | `safeDestination(params.next)` | **Keep `safeDestination`** (it constrains the redirect target, the collaborator side does not). Adopt the collaborator's `public: true` request options |

None of the 11 needs a design decision beyond row 9 (two analytics features). The collaborator's work in all 11 files is preserved
in the recommended resolutions except `load_dotenv()` (row 4), which is superseded, and the `.env.example` wording of row 1 where the
collaborator's version is the correct one.

## 5. Defects found in the previous `main`

Verified against the extracted `origin/main` tree, not assumed:

1. **Production accepts a placeholder `SECRET_KEY`.** With `ENVIRONMENT=production`, a placeholder key such as
   `change-me-in-production-...` and debug off, `main` constructs its settings without error (probe output: `ACCEPTED placeholder key;
   environment = production`). The unified branch raises "SECRET_KEY must be changed in production". Anyone running `main` in production
   with a copied `.env.example` signs JWTs with a publicly known key.
2. **No authorization enforcement mode.** `AUTHZ_MODE` and a default-deny policy do not exist in `main` (0 source files mention
   them; unified: 5 and 3). Authentication exists; role-based authorization at the endpoint level does not.
3. **No `secret_management` layer** (0 files vs 15), so secrets are read directly from the environment, which is what forced the
   collaborator to add a global `load_dotenv()`.
4. **Token revocation and client-IP handling:** the fail-closed revocation check, trusted-proxy IP resolution
   (`RATE_LIMIT_TRUSTED_PROXIES`) and artifact integrity (sha256 + HMAC sidecar) are absent from `main`.
5. **No SSRF-safe response transport**, no resource limits on quantum circuit execution, no quantum checkpoint compatibility check.
6. **No unified inference reporting.** `main` has no `inference_contract`, so the console cannot say which mode actually ran.
7. **Test and documentation gap:** 3201 vs 5477 tests; 9 vs 16 security test files; 53 vs 110 docs.
8. `dd76b08` itself is red on the Lint job (one test file not formatted), so the current default branch fails its own CI.

## 6. Improvements in the unified branch

Everything in section 5 is fixed, plus: per-scan quantum backend selection (local simulator, Qiskit Aer, PennyLane) with honest
unavailability instead of silent substitution; ML/QML/HYD reporting that states requested vs executed mode; classical production
model artifact included with an integrity sidecar; the Security Dashboard defect fix (uncommitted, see below); the production quantum
model audit; the file inventory and the third-party data notice; a rewritten README with a verified support matrix; a pinned quantum
requirements file.

Collaborator contributions that must survive the migration (all are preserved by the plan):

* Historical Analytics view and its client-side aggregation module (`js/analytics.js`), with plain-SVG charts (`U.chart` in `ui.js`).
* Observability view polling with LIVE/STALE/UNAVAILABLE labels and the `_viewCleanup` leak guard.
* Dashboard Service Health section with honest "Unavailable" rendering when MongoDB is down.
* Login gate, `next` redirect, sign-out, `PUBLIC_PATHS` and silent token refresh.
* `tests/frontend/*` (a Python wiring test suite and a node test, 9 checks).
* Open PR #9 (historical analytics, earlier version) and PR #10 (live-scan WebSocket dashboard, responsive mobile UI): not yet
  integrated anywhere, and should be rebased onto the new main or explicitly retired by their authors.
* On other branches: output monitoring, indirect-injection and multi-turn detection and the LangGraph/CrewAI adapters
  (`feature/person4-qa-security-api-testing`).

## 7. Remaining release blockers

| # | Blocker | Evidence | Severity |
|---|---|---|---|
| B1 | Collaborator UI not integrated | 11 conflicting files, 5 files missing entirely; unified lacks `js/analytics.js`, `tests/frontend/`, `PUBLIC_PATHS`, `_viewCleanup`, service-health section | **Critical** (data loss if main is replaced) |
| B2 | CI would fail on the unified branch | 307 ruff findings (32 are real `F821` undefined names in `src/q_guardian/datasets/experiments.py` and `datasets/base.py`, i.e. latent runtime errors; these modules are absent from `main`), 41 files fail `ruff format`, 208 mypy errors, mostly in `datasets/*` and `quantum/benchmarking.py`. CI runs `ruff check`, `ruff format --check` and `mypy` | **Critical** for a green default branch |
| B3 | Unexplained intermittent test failure | one focused 3.13 run failed once (test not captured); 12 reruns and the full suites passed | Medium (find the test before relying on CI) |
| B4 | Uncommitted Security Dashboard fix | `security.js`, `test_security_dashboard_ui.py`; 15 new tests pass; browser-verified on ports 8010 and 8011 | Medium, trivial to commit (needs your authorization) |
| B5 | Third-party data and model licences | see below | Medium while the repo is private, **High before making it public** |
| B6 | No production quantum model | audit in `PRODUCTION_QUANTUM_MODEL_AUDIT.md`; production artifact is `quantum: false`, QML unavailable, HYD degrades to ML | Not a code blocker; must stay visible in the README (it is) |
| B7 | Documentation error | `.env.example` calls `API_KEYS` a "JSON map"; code parses comma-separated raw or `sha256:` entries | Low, resolved by row 1 |
| B8 | Branch protection unavailable | GitHub returns "Upgrade to GitHub Pro or make this repository public" for protection on a private repo, so nothing technical stops a bad push to `main` | Process risk |

Licence and provenance detail (B5):

* `experiments/training_diversity/data_raw/` holds `jailbreakv.jsonl` (JailbreakV-28K, partial download of 5,900 rows),
  `trustair_jailbreaks.jsonl` and `trustair_regular.jsonl` (TrustAIRLab in-the-wild-jailbreak-prompts) and `harmful_behaviors_*.jsonl`.
  They have been in `main` since commit `705f034` (2026-08-18). The scripts record the Hugging Face source; **no licence is recorded in the
  repository, and I did not verify the dataset cards**, so their redistribution terms are unconfirmed. They also contain harmful-prompt text.
  The derived `train_sets/*.jsonl` (including `arm_d.jsonl`, 7.9 MB) are published too.
* `artifacts/models/arm_d_v1/` and `artifacts/training_arm_d/` (the model, not the data) are **not** published: the model card says
  "Proprietary - internal use only", which contradicts the MIT licence, and calls it hybrid quantum-classical although its QSVM is disabled.
* The classical production artifact's splits use deepset (Apache-2.0), Dolly (CC BY-SA 3.0, attribution and share-alike) and JBB.
  See `THIRD_PARTY_DATA_NOTICE.md`.
* Because the repository is private, none of this is a public redistribution today. It becomes one if the visibility changes.

## 8. Recommended migration strategy and gates

Do not push the unified branch over `main`. Do the work on a staging branch that has `origin/main` as a parent. Then `main` moves by an
ordinary fast-forward, the collaborator commit stays in history, and no force-push is ever needed.

Gates (all three must pass on the staging branch before `main` moves):

* **Gate 1, integration:** `origin/main` merged in; the 11 files resolved as in section 4; the six clean files present.
* **Gate 2, tests:** full suite green on Python 3.12, 3.13 and 3.14 (same commands as the release report); the collaborator's
  `tests/frontend/*` and `node tests/frontend/analytics.test.js` pass; the Security Dashboard tests pass; log in from `.env` `AUTH_USERS`
  works without `load_dotenv()`; a browser check of Login, Dashboard (both sections), Analytics, Scan History, Observability and Security.
* **Gate 3, CI parity:** `ruff check src tests`, `ruff format --check src tests` and `mypy src/q_guardian` clean (or each remaining
  finding explicitly allow-listed with a reason), starting with the `F821` errors in `datasets/*`. Do this as a separate, reviewed commit
  on the staging branch, not with a repository-wide `ruff --fix`.

## 9. Exact safe Git commands (not executed)

Run from any clone; use a fresh worktree so the existing worktrees stay untouched.

```bash
# 0. Backups (non-destructive; nothing moves)
git fetch origin
git bundle create D:/Projects/Quantum/_backups/main_dd76b08.bundle origin/main
git bundle create D:/Projects/Quantum/_backups/unified_7bd6ee7.bundle origin/integration/unified-inference
git tag backup/main-dd76b08 origin/main                 # local tag
git push origin backup/main-dd76b08                      # remote tag: a fixed pointer to the old main

# 1. Staging branch from the release candidate, in its own worktree
git worktree add D:/Projects/Quantum/Q_Gaudrail_main_candidate -b release/main-candidate origin/integration/unified-inference
cd D:/Projects/Quantum/Q_Gaudrail_main_candidate

# 2. Merge main in (keeps the collaborator commit and authorship). Expect 11 conflicts.
git merge --no-ff origin/main
git status --short | grep -E "^(UU|AA)"                  # the 11 files of section 4
#   resolve each as in section 4, then:
git add <each resolved file>
git commit                                               # merge commit

# 3. Port the Security Dashboard fix (needs your authorization to commit); then lint/type clean-up as its own commit(s)
# 4. Gate checks (use a test-only SECRET_KEY, PYTHONPATH=src)
python -m pytest tests -o addopts="" -q -p no:cacheprovider
node tests/frontend/analytics.test.js
ruff check src tests && ruff format --check src tests && mypy src/q_guardian

# 5. Publish the staging branch and let CI run on a pull request into main
git push -u origin release/main-candidate
gh pr create --base main --head release/main-candidate --title "Unified inference release (includes collaborator console UI)"

# 6. After CI is green and you approve: move main by fast-forward. Because release/main-candidate contains
#    origin/main, this is a normal push with no force.
git fetch origin
git merge-base --is-ancestor origin/main release/main-candidate && echo "fast-forward is safe"
git push origin release/main-candidate:main

# 7. Verify
git ls-remote origin main                                # equals the staging branch tip
```

If step 6's `--is-ancestor` check fails (someone pushed to `main` in the meantime), stop, merge the new `origin/main` into the staging
branch and repeat the gates. Do not force-push.

## 10. Backup and rollback

Before step 6: the backups of step 0 (two bundles, one remote tag `backup/main-dd76b08`). The old `main` commit remains reachable
from the new `main` as a parent, so nothing is lost even without them.

Rollback after step 6, in order of preference:

1. **Revert (no history rewrite):** `git revert -m 1 <merge commit>` on a new branch, open a PR, merge. Result: `main` content equals the
   old tree, with the whole episode in history.
2. **Restore the pointer (needs a force-push, so only with your explicit approval and only if revert is not enough):**
   `git push --force-with-lease=main:<new main sha> origin backup/main-dd76b08^{commit}:main`.

Also keep, untouched: the local worktrees (`Q_Gaudrail`, `Q_Gaudrail_phase7`, ...), the other remote branches and PRs #9 and #10. After the
migration, ask the authors of PR #9/#10 and `feature/person4-qa-security-api-testing` to rebase or retire them; do not delete them
as part of this migration.

## 11. What I did not verify

* The collaborator's tests were run only against `origin/main` (3201 passed), not against a merged tree: the merge is not performed here.
* The mypy and ruff counts for the unified branch are from Python 3.14 without quantum packages.
* The licences of `jailbreakv`, `trustair` and `harmful_behaviors` upstream datasets.
* GitHub CI behaviour on a pull request from the unified branch (it has never run).
