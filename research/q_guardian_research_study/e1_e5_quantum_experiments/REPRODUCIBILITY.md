# Reproducibility

## Environment

- Commit: `2f5ae897c5cde96550098e644a63a8de2dd9e90a` (detached worktree)
- Worktree: `D:\Projects\Quantum\Q_Gaudrail_research_qexp_20261204_111357`
- OS: Windows, PowerShell 5.1
- Python: `D:\Projects\Quantum\Q_Gaudrail\.venv\Scripts\python.exe` (3.12.7)
- numpy 2.5.2, scikit-learn 1.9.0, xgboost 3.4.1, scipy present
- No qiskit / qiskit-aer / qiskit-machine-learning in the venv; not required.
  `LocalSimulatorBackend` is a pure-numpy statevector simulator
  (`MAX_SIMULATOR_QUBITS = 24`).
- No network, no credentials, no hardware.

## Data

| File | Rows | Labels | Purpose |
|---|---:|---|---|
| `benchmark_10cat.jsonl` | 300 | 30 benign / 270 attack | E1 |
| `benchmark_10cat_meta.jsonl` | 300 | + `sample_id`, `origin` | E1 provenance |
| `benchmark_binary.jsonl` | 540 | 270 / 270 | E2–E5 |
| `benchmark_binary_meta.jsonl` | 540 | + `sample_id`, `origin` | E2–E5 provenance |
| `dataset_summary.json` | — | counts by category/origin | audit |

Provenance (10-cat): 60 `independent:deepset/test`, 20
`repo:benchmark_prompts`, 220 synthetic variants, 240 synthetic benign in the
binary set. The deepset rows are the last 132 rows of
`data/prompt_injections.jsonl` (56 benign / 76 positive), which the repository
manifest identifies as the held-out test split; the 530 training rows are not
used for evaluation.

## Commands

Run from the output directory:

```powershell
$PY = 'D:\Projects\Quantum\Q_Gaudrail\.venv\Scripts\python.exe'
Set-Location 'D:\Projects\Quantum\Q_Gaudrail_research_qexp_20261204_111357\reports\research_results\quantum_experiments_qexp_20261204_111357'

# 1. Build datasets (deterministic; seed 42)
& $PY build_dataset.py

# 2. E1/E2 real pipeline, 5-fold
& $PY run_pipeline_experiments.py --experiments both --k 5

# 3. E3/E4/E5 quantum experiments
& $PY run_quantum_experiments.py --experiments e3 --k 5
& $PY run_quantum_experiments.py --experiments e4
& $PY run_quantum_experiments.py --experiments e5 --k 5 --e5-seeds 42,123,456

# 4. Figures
& $PY make_figures.py
```

`run_quantum_experiments.py --quick` lowers E3/E5 to 2 folds for a smoke test;
E4 keeps its per-sweep fold counts.

## Determinism

- Folds: `stratified_folds(samples, k, seed)` in `run_pipeline_experiments.py`
  shuffles per class with `random.Random(seed)` and interleaves classes.
- QSVM: `seed` is passed to `LocalSimulatorBackend` and the model; features are
  standardized per fold.
- Classical models: `random_state=seed`, `n_estimators=50`.
- Threshold: 0.5 everywhere.

Re-running may differ slightly because the kernel uses finite-shot sampling;
the QSVM seed fixes the simulator RNG for a given run. This is expected and is
why E5 reports dispersion.

## Key configuration

```
HybridEvaluator(
  quantum=True, quantum_shots=128, quantum_feature_count=5,
  quantum_cap=40, n_estimators=50, random_state=42,
)
QSVM: C=1.0, quantum kernel = SWAP test, LocalSimulatorBackend
```

## Integrity

`ARTIFACT_MANIFEST.json` records SHA-256 for every artifact, plus the commit,
interpreter, package versions, and row counts. Regenerate it with:

```powershell
& $PY make_manifest.py
```
