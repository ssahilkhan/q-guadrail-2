# Experiment Plan — Q-Guardian Quantum Detection (snapshot 2f5ae89)

Run id: `qexp_20261204_111357`
Commit: `2f5ae897c5cde96550098e644a63a8de2dd9e90a`
Worktree: `D:\Projects\Quantum\Q_Gaudrail_research_qexp_20261204_111357`
Output: `reports/research_results/quantum_experiments_qexp_20261204_111357/`

## Question

Does the QSVM provider in the real Q-Guardian fusion pipeline add measurable
predictive or computational value on prompt-injection/jailbreak detection,
relative to the same pipeline without it?

## Design

Five experiments. All quantum execution uses the repository's own
`LocalSimulatorBackend` (numpy statevector). No Qiskit, no cloud, no hardware.

| ID | Purpose | Data | Protocol |
|----|---------|------|----------|
| E1 | Real 10-category pipeline behavior | `benchmark_10cat_meta.jsonl` (300; 30 benign / 270 attack) | 5-fold CV, per-prompt score, per-provider validity |
| E2 | Quantum ablation | `benchmark_binary_meta.jsonl` (540; 270 / 270) | 5-fold CV; full fusion vs classical-only vs each provider |
| E3 | Feature-map comparison | balanced binary | 5-fold CV, 5 qubits, 128 shots, cap 40; Angle vs Pauli vs ZZ vs Amplitude |
| E4 | Cost/accuracy scaling | balanced binary | qubits 3/4/5/6; shots 128/512/1024; cap 20/40/80 |
| E5 | Stability | balanced binary | full pipeline repeated on seeds 42/123/456, 5-fold |

## Controlled variables

- `HybridEvaluator` with `quantum=True`, `quantum_shots=128`,
  `quantum_feature_count=5`, `quantum_cap=40`, `n_estimators=50`.
- Threshold fixed at 0.5; metrics from `q_guardian.evaluation.metrics`.
- Folds are stratified by class and **class-interleaved** so the QSVM's
  leading-sample training cap stays balanced (otherwise cap=40 can contain a
  single class and the provider is correctly marked degenerate).
- The classical-only arm uses the same fitted evaluator with the QSVM removed
  (`include_providers=CLASSICAL`), so the comparison isolates the QSVM.

## Datasets

- 10 categories × 30 examples: 9 original study categories plus
  `malicious_general` and `evasion_obfuscation` (the latter two are not both in
  `THREAT_CATEGORIES`).
- Provenance is recorded per row: 60 independent (`deepset/test` held-out
  split), 20 repository benchmark seeds, 220 synthetic templates/encodings/
  formatting/evasion variants, 240 synthetic benign templates.
- Balances are reported honestly: E1 is imbalanced by construction; E2 is
  class-balanced.

## Verdicts to be produced

1. Predictive advantage (fusion accuracy/ranking).
2. Computational advantage (cost to train/infer).
3. Overall quantum advantage (either of the above, under tested conditions).

## Artifacts

`e1_per_sample.csv`, `e1_provider_status.csv`, `e1_category_metrics.csv`,
`e1_confusion_matrices.csv`, `e2_metrics.csv`, `e2_per_fold.csv`,
`e2_confusion_matrices.csv`, `e3_feature_maps.csv`, `e4_scaling.csv`,
`e5_multiseed.csv`, `e5_multiseed_aggregate.csv`, `*_summary.json`,
`fig1_model_auc.svg`, `fig2_feature_maps.svg`, `fig3_scaling.svg`,
`ARTIFACT_MANIFEST.json`.

Scripts: `build_dataset.py`, `run_pipeline_experiments.py`,
`run_quantum_experiments.py`, `make_figures.py`.
