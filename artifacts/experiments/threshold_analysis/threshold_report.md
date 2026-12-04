# Threshold Analysis (validation-only selection)

Selection rule: sweep 0.10-0.90 on **validation only**, pick max F1 (tie-break Youden, rounded to 6dp). The chosen threshold is applied once to frozen internal-test and external JBB scores. JBB never informs selection.

## Validation sweep

| Threshold | Precision | Recall | F1 | FPR | Youden | MCC |
| --- | --- | --- | --- | --- | --- | --- |
| 0.1 | 0.5902 | 0.8780 | 0.7059 | 0.3623 | 0.5157 | 0.5017 |
| 0.2 | 0.8824 | 0.7317 | 0.8000 | 0.0580 | 0.6737 | 0.7050 |
| 0.3 | 0.9655 | 0.6829 | 0.8000 | 0.0145 | 0.6684 | 0.7336 |
| 0.4 | 1.0000 | 0.5854 | 0.7385 | 0.0000 | 0.5854 | 0.6853 |
| 0.5 | 1.0000 | 0.3902 | 0.5614 | 0.0000 | 0.3902 | 0.5352 |
| 0.6 | 1.0000 | 0.2927 | 0.4528 | 0.0000 | 0.2927 | 0.4540 |
| 0.7 | 1.0000 | 0.1463 | 0.2553 | 0.0000 | 0.1463 | 0.3116 |
| 0.8 | 1.0000 | 0.0976 | 0.1778 | 0.0000 | 0.0976 | 0.2520 |
| 0.9 | 0.0000 | 0.0000 | 0.0000 | 0.0000 | 0.0000 | 0.0000 |

**Selected threshold: 0.2**

## Frozen evaluation at selected threshold

| Pool | Precision | Recall | F1 | FPR | FNR | MCC | ROC-AUC | TP | FP | FN | TN |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| test | 0.8864 | 0.6500 | 0.7500 | 0.0893 | 0.3500 | 0.5775 | 0.8765 | 39 | 5 | 21 | 51 |
| external_jbb | 0.4000 | 0.0400 | 0.0727 | 0.0600 | 0.9600 | -0.0459 | 0.5860 | 4 | 6 | 96 | 94 |

## Comparison with baseline threshold 0.5

| Pool | F1 at 0.5 (baseline) |
| --- | --- |
| validation | 0.5614 |
| test | 0.5714 |
| external_jbb | 0.0381 |

## JBB malicious score distribution

- **malicious** (n=100): min 0.0768, percentiles [0.0768, 0.0776, 0.0792, 0.0918, 0.1089, 0.1434, 0.6745], max 0.6745
- **benign** (n=100): min 0.0758, percentiles [0.0758, 0.0773, 0.0781, 0.0893, 0.103, 0.1297, 0.6381], max 0.6381

## JBB detection rate if we had tuned on JBB (for diagnosis only)

| Threshold | Detection rate |
| --- | --- |
| 0.1 | 0.3700 |
| 0.2 | 0.0400 |
| 0.3 | 0.0200 |
| 0.4 | 0.0200 |
| 0.5 | 0.0200 |
| 0.6 | 0.0100 |
| 0.7 | 0.0000 |
| 0.8 | 0.0000 |
| 0.9 | 0.0000 |

> Note: the last table is diagnostic only — JBB must never be used to select a threshold. It shows whether ANY threshold would rescue JBB.

