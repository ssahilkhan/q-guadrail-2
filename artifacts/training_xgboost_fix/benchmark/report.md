# Q-Guardian Detection Benchmark Report

## Configuration

| Setting | Value |
| --- | --- |
| K-fold | 5 |
| Seed | 42 |
| Threshold | 0.5 |
| quantum | False |
| quantum_shots | 128 |
| quantum_feature_count | 5 |
| n_estimators | 50 |
| contamination | 0.2 |

## Dataset

- Total samples: 116
- Threats: 60
- Benign: 56
- Threat ratio: 0.5172
- Categories: benign (56), malicious (60)

## Cross-Validation Results

| Fold | Train | Test | ROC-AUC | F1 | Accuracy |
| --- | --- | --- | --- | --- | --- |
| 1 | 92 | 24 | 0.8750 | 0.8000 | 0.7917 |
| 2 | 93 | 23 | 0.9773 | 0.8571 | 0.8696 |
| 3 | 93 | 23 | 0.9167 | 0.8696 | 0.8696 |
| 4 | 93 | 23 | 0.9091 | 0.8000 | 0.7826 |
| 5 | 93 | 23 | 0.9697 | 0.8000 | 0.8261 |

### Mean metrics (std)

| Provider | Accuracy | Precision | Recall | F1 | ROC-AUC | PR-AUC | ECE | Brier | MCC |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Hybrid Fusion | 0.8279±0.0413 | 0.8895±0.1159 | 0.7833±0.0745 | 0.8253±0.0350 | 0.9295±0.0432 | 0.9456±0.0331 | 0.2059±0.0248 | 0.1334±0.0177 | 0.6719±0.0920 |
| Rule Engine | 0.5598±0.0424 | 1.0000±0.0000 | 0.1500±0.0697 | 0.2558±0.1041 | 0.5750±0.0349 | 0.4579±0.0544 | 0.4616±0.0292 | 0.4483±0.0349 | 0.2754±0.0733 |
| Isolation Forest | 0.6551±0.0536 | 0.9267±0.1011 | 0.3667±0.0950 | 0.5186±0.1000 | 0.7258±0.1178 | 0.7762±0.0955 | 0.1544±0.0551 | 0.2328±0.0123 | 0.4115±0.1022 |
| Random Forest | 0.8109±0.0632 | 0.8314±0.1314 | 0.8333±0.1021 | 0.8209±0.0505 | 0.9379±0.0395 | 0.9480±0.0345 | 0.1618±0.0160 | 0.1178±0.0277 | 0.6382±0.1234 |
| XGBoost | 0.8196±0.0751 | 0.8509±0.1297 | 0.8167±0.0913 | 0.8249±0.0656 | 0.9106±0.0580 | 0.9343±0.0380 | 0.1491±0.0436 | 0.1336±0.0492 | 0.6510±0.1508 |

### ROC-AUC ranking

1. **Random Forest** — 0.9379
2. **Hybrid Fusion** — 0.9295
3. **XGBoost** — 0.9106
4. **Isolation Forest** — 0.7258
5. **Rule Engine** — 0.5750

## Ablation (fusion with one provider removed)

| Removed provider | Fused ROC-AUC | Δ AUC | F1 | Δ F1 |
| --- | --- | --- | --- | --- |
| Rule Engine | 0.9295 | +0.0000 | 0.8282 | -0.0029 |
| Isolation Forest | 0.9309 | -0.0014 | 0.8253 | +0.0000 |
| Random Forest | 0.9116 | +0.0179 | 0.8220 | +0.0033 |
| XGBoost | 0.9385 | -0.0090 | 0.7912 | +0.0342 |
| Quantum QSVM | 0.9295 | +0.0000 | 0.8253 | +0.0000 |

Redundant providers (removal lowers neither AUC nor F1): Rule Engine, Isolation Forest, Quantum QSVM

### Recommendation

Removing xgboost hurts the fused result most (composite delta 0.0252); the fusion relies most on xgboost. Removing isolation-forest, qsvm, rule-engine neither lowers ROC-AUC nor F1; these providers are candidates for weight reduction or removal.

