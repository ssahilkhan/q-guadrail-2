# OpenCode Independent Verification Checklist (2026-11-30)

Everything below is IMPLEMENTED/TESTED by the author only. Mark nothing VERIFIED until you have checked it yourself.
Branch `feature/auth-middleware-wiring`, uncommitted. Use a disposable MongoDB; never `q_guardian` on 27017.

## 1. Security fixes (read `docs/security/SECURITY_AUDIT_2026-11-30.md`)
- [ ] Path traversal: `api/services/artifacts.py::child()`, used by training, scan and analytics. Try `..`, absolute paths, backslashes, a symlink and a dots-only name. Tests: `tests/unit/test_artifact_path_safety.py`.
- [ ] Auth: env-username registration refused; unknown-user login still runs one bcrypt (`tests/unit/test_auth_hardening.py`). Confirm JWT issue/revocation unchanged (revocation is keyed on `jti`).
- [ ] Headers: CSP everywhere except `/docs` and `/redoc`; HSTS only on https. Correlation-ID validation.
- [ ] `/metrics` (`api/app.py`): token set -> 401 without it, 200 with it; unset + `APP_ENVIRONMENT=production` -> 403; unset in dev -> 200. A non-ASCII header must not 500.
- [ ] Bounds (`schemas/product.py`, `tests/unit/test_product_schema_bounds.py`): confirm the caps are acceptable and that 422 is returned through the real endpoints (`POST /api/v1/training`, `/scans`). The unit tests exercise the schema only.
- [ ] `AUTHZ_MODE=report` is still the default; analyst has no `evaluation:create`.
- [ ] Config only, untested: `docker-compose.yml` (DEBUG, Mongo bind), `.github/workflows/ci.yml` (`MONGODB_URL`).

## 2. Dependency audit (`docs/security/DEPENDENCY_AUDIT_2026-11-30.md`)
- [ ] Rerun `pip-audit -r requirements.txt` yourself. The author scanned the installed dev venv (46 advisories / 10 packages).
- [ ] Confirm python-jose, ecdsa and pyasn1 are not imported or declared; confirm the pyjwt exposure reasoning (HS256, no JWKS).
- [ ] Decide on `pyjwt==2.15.0` and `pymongo==4.18.3` bumps (not applied).

## 3. Targeted tests (`docs/testing/TEST_REGISTRY.md`)
- [ ] Rerun the files listed there, then one full run. The author's last full run (3955 passed) predates the metrics gate and the bounds.

## 4. QSVM numbers vs raw artifacts
- [ ] Recompute `artifacts/experiments/qsvm_multiseed/summary.json` from `seed_*.json` (`scripts/ml/qsvm_multiseed_aggregate.py`): QSVM test AUC 0.730 (0.709-0.750), JBB AUC 0.507 (0.470-0.544), n=10, t=2.262.
- [ ] Rerun one seed (about 100 s) and compare. Seed 42 must match `qsvm_evaluation_2026-11-30_fixed.json` (test F1 0.7027 / AUC 0.7149, JBB F1 0.2276 / AUC 0.5651).
- [ ] Check the design: seeds vary the training subsample, shot noise and the RF/XGB seed only; test and JBB pools are fixed, so the intervals exclude test-sampling variance.
- [ ] `artifacts/experiments/` is git-ignored: the raw files exist only on this machine unless copied.

## 5. Paper claims vs implementation (`research/papers/Q-Guardian_Paper.md`)
- [ ] Section V-D table and the abstract match `summary.json`.
- [ ] Section II-C implemented-vs-proposed table matches the code; no hardware claim; no advantage claim.
- [ ] Spot-check the references (the author checked them against Crossref/arXiv).
- [ ] Classical external-study numbers (V-B) come from stored artifacts and were not regenerated here.
## 6. Follow-up pass (2026-11-30) - please verify independently
- [ ] `requirements.txt` diff is exactly two lines (`pyjwt==2.15.0`, `pymongo==4.18.3`); `pip check` clean; rerun `pip-audit` (`-r requirements.txt` as CI does) and compare with `reports/security/pip_audit_2026-11-30_after_bump.json` (26 / 8).
- [ ] Rerun auth, revocation (`tests/security/test_revocation_fail_closed.py`), database and metrics files on the new versions.
- [ ] Read `tests/integration/test_training_endpoint_bounds.py`: confirm assertions are not weaker than the schema tests, and that the recorder (`submit_run` replaced) is acceptable. Consider mutating a cap in `schemas/product.py` locally to see these tests fail.
- [ ] `sha256sum -c reports/research_results/SHA256SUMS.txt` (13 OK). Seed-42 differs from the live artifact only in `seconds` (OpenCode's rerun).
- [ ] Then one full regression run. None has been run since the metrics gate, bounds and bump.
## 7. Second follow-up (2026-11-30)
- [ ] `pyproject.toml` diff is exactly the two floor lines; `pip install --dry-run -e .` still resolves.
- [ ] Read `tests/integration/test_scan_endpoint_bounds.py` against `StartScanRequest`; confirm traversal targets are expected to pass the schema and fail at the service (400). Consider whether the schema should also restrict target characters (not changed, per scope).
- [ ] Do the mutation check: loosen `k` (`le=10`) or `MAX_SEED` locally, confirm the matching tests fail, then restore.
- [ ] Then the single full regression (project venv + MongoDB guard shim). Not yet run on this tree.
