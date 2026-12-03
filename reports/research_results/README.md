# Research results (QSVM validation), 2026-11-30

Copies of the raw experiment outputs behind Section V-D of `docs/paper/Q-Guardian_Paper.md`. The originals live in the git-ignored
`artifacts/experiments/`; these copies are byte-identical (checksums in `SHA256SUMS.txt`). No secrets, tokens or personal paths.

- `qsvm/single_split/qsvm_evaluation_2026-11-30_fixed.json` - original single-split run, seed 42. Not modified.
- `qsvm/multiseed/seed_{1..9,42}.json` - 10 independent seeds; `summary.json` - mean, SD, 95% t-CI (t=2.262, 9 d.f.) and paired differences.
- `pip_audit_2026-11-30.json` - dependency scan (dev venv).

Reproduce: `venv/Scripts/python.exe scripts/ml/qsvm_multiseed.py SEED` (about 100 s each), then `scripts/ml/qsvm_multiseed_aggregate.py`.
Needs the cached features under `artifacts/experiments/training_diversity/cache` and `artifacts/training_xgboost_fix/splits` (git-ignored, not copied here).
Environment: Python 3.14.6, scikit-learn 1.9.0, NumPy 2.5.2, XGBoost 3.4.1, Windows 11. Config: 5 qubits, 128 shots, 200 training samples, simulator only.
Seeds vary the training subsample, simulator shot noise and RF/XGB random_state; test and JBB pools are fixed.
## Seed-42 note (runtime-only difference)
An independent rerun of `scripts/ml/qsvm_multiseed.py 42` rewrote the live `artifacts/experiments/qsvm_multiseed/seed_42.json`.
It differs from the copy here only in `"seconds"` (98.0 here, 99.4 live); every metric is identical. The copy in this directory
is the original evidence and must not be overwritten. Verify with `sha256sum -c SHA256SUMS.txt` from this directory.
`pip_audit_2026-11-30_after_bump.json` (in `reports/security/`) is the re-scan after the pyjwt/pymongo upgrade.
