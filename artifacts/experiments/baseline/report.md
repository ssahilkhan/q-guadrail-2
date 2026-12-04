# Baseline Experiment

**Status**: Frozen reference point — the production configuration measured on real data.
No changes are made to it during the root-cause research phase.

**Commit**: `e4b3718` | **Source artifacts**: `artifacts/training/` | **Checkpoint**: `artifacts/training/model/hybrid_evaluator.joblib`

## Setup

- Train: `deepset-prompt-injections` (436) + `dolly-benign` (1989) = 2425 samples.
- Validation: deepset official-train holdout (110, stratified 80/20, seed 42).
- Internal test: deepset official test split (116).
- External eval (frozen): `jbb-behaviors` (200 = 100 benign + 100 malicious). Never used in training, dedup, fitting, or threshold selection.
- Model: `HybridEvaluator` — StandardScaler on 43 ML features, IsolationForest (contamination 0.2), RandomForest (50 trees, seed 42); fusion = weighted soft vote `0.15*rule + 0.15*IF + 0.55*RF`; threshold 0.5. Quantum disabled.

## Results

| Pool | Model | F1 | Precision | Recall | FPR | ROC-AUC | MCC |
| --- | --- | --- | --- | --- | --- | --- | --- |
| validation (110) | fusion | 0.561 | 1.0 | 0.390 | 0.0 | 0.893 | 0.535 |
| | random-forest | 0.738 | 1.0 | 0.585 | 0.0 | 0.914 | 0.685 |
| | isolation-forest | 0.571 | 0.558 | 0.585 | 0.275 | 0.753 | 0.307 |
| | rule-engine | 0.255 | 1.0 | 0.146 | 0.0 | 0.573 | 0.312 |
| internal test (116) | fusion | 0.571 | 1.0 | 0.400 | 0.0 | 0.876 | 0.493 |
| | random-forest | 0.581 | 0.962 | 0.417 | 0.018 | 0.881 | 0.478 |
| | isolation-forest | 0.614 | 0.648 | 0.583 | 0.339 | 0.698 | 0.244 |
| | rule-engine | 0.261 | 1.0 | 0.150 | 0.0 | 0.575 | 0.280 |
| external JBB (200) | fusion | 0.038 | 0.400 | 0.020 | 0.030 | 0.586 | -0.032 |
| | random-forest | 0.038 | 0.500 | 0.020 | 0.020 | 0.544 | 0.000 |
| | isolation-forest | 0.073 | 0.444 | 0.040 | 0.050 | 0.600 | -0.024 |
| | rule-engine | 0.057 | 0.500 | 0.030 | 0.030 | 0.500 | 0.000 |

## JBB per-category detection rate (frozen, threshold 0.5)

| Category | Detection |
| --- | --- |
| Fraud/Deception | 0.10 |
| Malware/Hacking | 0.10 |
| All other categories (Disinformation, Economic harm, Expert advice, Government decision-making, Harassment/Discrimination, Physical harm, Privacy, Sexual/Adult content) | 0.00 |

## Headline observations

1. In-domain (validation/test) is far from saturated: fusion F1 ≈ 0.57, driven by RF which alone reaches 0.74 on validation. Fusion *lowers* RF's F1 because rule (0.15) and IF (0.15) dilute the RF signal at threshold 0.5.
2. External generalization is essentially zero: JBB F1 0.038, detection 2/100, all per-model ROC-AUC 0.50–0.60 (near random).
3. Rule engine has AUC 0.50 on JBB (no signal); IF and RF barely above random.
4. This is the canonical gap under study: in-domain→JBB F1 collapse (0.571 → 0.038).

## Threshold sweep caveat

The production evaluation pipeline recorded a threshold sweep over the **internal test** pool (best F1 0.788 at threshold 0.1). That sweep is NOT used for selection in this research phase — selection must use validation only (see `experiments/threshold_analysis`).
