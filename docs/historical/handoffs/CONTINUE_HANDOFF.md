# Q-Guardian: continue the final completion mandate (handoff, 2026-11-30)

## Goal
Finish Q-Guardian: audit, close module gaps, quantum integration, system integration, tests,
security, performance, docs, research paper, honest readiness report. Do the work, not just a plan.
Final report classes: COMPLETED / VERIFIED / PARTIALLY COMPLETED / BLOCKED / NOT IMPLEMENTED,
plus test results, benchmarks, limitations, deployment readiness and verified completion %.

Paper title: "Q-Guardian: A Quantum-Enhanced Security and Authentication Framework Integrating
Classical and Quantum-Inspired Techniques". Editable Markdown, IEEE style, with abstract through
references. Only real, checked references and real results. Say that experiments ran on a simulator.
Separate implemented from proposed work.

## Rules
- No commit, no push, no history rewrite. Preserve uncommitted work. Check `git status` first.
- Do not mark anything VERIFIED; use IMPLEMENTED / TESTED. OpenCode does independent verification.
- Never weaken or delete tests. No fake integrations, stubs shown as done, or invented results.
- No quantum advantage or hardware claims without evidence.
- Preserve JWT and revocation behavior. AUTHZ_MODE=report stays the default and is not enforcement.
  Analyst does not get evaluation:create.
- No custom crypto, no plaintext or logged secrets, no new packages without asking.
- Never touch MongoDB on 27017 or the `q_guardian` database. Never kill opencode.exe.
- Leave untracked files you did not create (`query`, `archify_to_mermaid.py`,
  `test_logout_debug.py`, `q_guardian_*`, `test_product_analytics.*`). Do not run `playit.exe`/`bore.zip`.

## Git state (checked 2026-11-30)
- Branch `feature/auth-middleware-wiring`, HEAD `2c8b14f`, 73 lines in `git status --porcelain`
  before this file was added.
- `origin/feature/auth-middleware-wiring` is also `2c8b14f`. Its reflog shows "update by push" at
  10:56:22 +0530 on 2026-11-30. So commits meant to stay local (13ec804, 041063a, 6bd22c6,
  dc3b30c, 2c8b14f) were pushed from this clone. Claude did not commit or push 2c8b14f.

## Progress
1. Audit and module map: done.
2. Module gaps: done in code. API keys, SDK to risk/policy dispatch (policy no longer fails open),
   SIEM/notification handlers report `not_delivered`, console shows Response as inactive.
   Module 9 and embeddings are library-only (partially complete; document this).
3. Quantum: done. Fixed simulator CZ bug (saved reports unaffected), kernel cache keyed by `id()`,
   fake SVM (now sklearn SVC, precomputed kernel), inverted risk score.
4. Security audit: IN PROGRESS.
5. Full test suite. 6. Benchmarks. 7. Docs. 8. Paper. 9. Readiness report. (pending)

## Quantum results (local simulator only)
200 train samples, 5 qubits, 128 shots, one split, seed 42.
- QSVM test F1 .703, AUC .715; JBB F1 .228, AUC .565.
- Classical RBF-SVM test AUC .768, XGBoost .757. No quantum advantage; the angle-encoding kernel
  has a classical closed form.
- File: `artifacts/experiments/qsvm_evaluation/qsvm_evaluation_2026-11-30_fixed.json` (gitignored).
- INVALID: the original QSVM artifact and the QSVM numbers and ablation rows in
  `reports/ml_external_study/final_report.md`. Flag them in docs and paper.

## Next steps
A. Fix with TDD. Found by reading code, not yet reproduced by a test:
   1. `api/services/training_service.py` `_resolve_run_dir`: path traversal through run name
      (also reached from reports and training evaluate).
   2. `api/services/scan_service.py` `_resolve_target_dir` / `_resolve_run_dir`: `target` is
      unvalidated JSON input and can reach `joblib.load` from any directory.
   3. `api/services/reporting_service.py` `_safe_name`: a dots-only name escapes one level.
   Use one shared single-path-component helper in `api/services/artifacts.py`.
   First check that dataset ids contain no "/".
B. Still to review: `api/services/job_runner.py`, `research.py`, console/system/analysis endpoints,
   `api/metrics.py`, API-key endpoint and `security/api_keys.py`, `secret_management/`, joblib
   loads, `sdk/guardian.py` (`str(exc)` in errors), UI JavaScript XSS, docker-compose and CI.
C. Candidates to confirm: registration accepts env-configured usernames; passwords over 72 bytes
   with bcrypt; login timing reveals unknown users; register rate limit is per username; unique
   index is best-effort; unbounded correlation ID and training parameters; no CSP/HSTS; public
   `/metrics`; compose has DEBUG=true and a published Mongo port; CI sets MONGODB_URI, not
   MONGODB_URL; dependency vulnerability scan.

## Tests
- Last full run: 3884 passed (after the API-key fix). NOT rerun after the delivery, console, risk,
  policy and quantum changes. Targeted tests for those passed.
- Use `venv/Scripts/python.exe` from the repo root. Plain `python` is not available.
- Every pytest run needs the guard shim that redirects Mongo 27017 to disposable port 27018:
  `PYTHONPATH="$SP/mongoguard" venv/Scripts/python.exe -m pytest -p no:cacheprovider`
  where SP is
  `C:/Users/hp/AppData/Local/Temp/claude/3f0c443ac7302a35/f18c85e4-37bd-43f2-bd0a-02fe268b0433/scratchpad`.
  Check the shim exists. If nothing listens on 27018, start a disposable mongod there with
  `C:/Program Files/MongoDB/Server/9.0/bin/mongod.exe --bind_ip 127.0.0.1` and dbpath `$SP/db-stage0`.
  Never run tests without the shim.
- Many files use CRLF; keep it.

## More detail
Search (do not load whole) the earlier transcript:
`C:\Users\hp\.claude\projects\D--Projects-Quantum-Q-Gaudrail\f18c85e4-37bd-43f2-bd0a-02fe268b0433.jsonl`
Also see `IMPLEMENTATION_TODO.md`, `IMPLEMENTATION_STATUS.md` and `git diff`.
