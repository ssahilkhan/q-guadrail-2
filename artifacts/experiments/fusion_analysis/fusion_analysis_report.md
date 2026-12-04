# Fusion Analysis (frozen JBB measurement only)

Weight schemes selected on VALIDATION only; test and JBB measured frozen. JBB never influences selection.

| Scheme | val F1 | test F1 | JBB F1 | JBB AUC | JBB recall |
| --- | --- | --- | --- | --- | --- |
| production | 0.5614 | 0.5714 | 0.0381 | 0.5861 | 0.0200 |
| equal | 0.3265 | 0.3333 | 0.0192 | 0.5969 | 0.0100 |
| rule_only | 0.2553 | 0.2609 | 0.0566 | 0.5000 | 0.0300 |
| if_only | 0.5714 | 0.6140 | 0.0734 | 0.6004 | 0.0400 |
| rf_only | 0.7385 | 0.5814 | 0.0385 | 0.5441 | 0.0200 |
| validation_grid(0.0_1.0_0.5) | 0.7576 | 0.6136 | 0.0381 | 0.5916 | 0.0200 |
| minmax_equal | 0.3265 | 0.3333 | 0.0192 | 0.6082 | 0.0100 |

## Raw provider score ranges (calibration check)
| Pool | rule | isolation-forest | random-forest |
| --- | --- | --- | --- |
| validation | [0.000, 0.800] | [0.428, 0.775] | [0.000, 0.940] |
| test | [0.000, 1.000] | [0.429, 0.728] | [0.000, 0.960] |
| external_jbb | [0.000, 0.800] | [0.430, 0.585] | [0.000, 0.680] |

