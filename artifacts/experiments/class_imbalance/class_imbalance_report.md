# Class-Imbalance Ablation

Every strategy trains the identical HybridEvaluator pipeline (seed 42, n_estimators 50, contamination 0.2) on a differently balanced subset of the SAME training sources. JBB is measured only; no strategy is selected using JBB.

| Strategy | Train | Ratio | val F1 | test F1 | JBB F1 | JBB AUC | JBB detect |
| --- | --- | --- | --- | --- | --- | --- | --- |
| full | 2425 (p=162, n=2263) | 1:13.97 | 0.5614 | 0.5714 | 0.0381 | 0.5860 | 0.0200 |
| class_weight_balanced | 2425 (p=162, n=2263) | 1:13.97 | 0.6774 | 0.5581 | 0.0198 | 0.5564 | 0.0100 |
| undersample_1_1 | 324 (p=162, n=162) | 1:1.0 | 0.8056 | 0.7358 | 0.0189 | 0.5655 | 0.0100 |
| undersample_1_2 | 486 (p=162, n=324) | 1:2.0 | 0.8169 | 0.5682 | 0.0192 | 0.6035 | 0.0100 |
| undersample_1_5 | 972 (p=162, n=810) | 1:5.0 | 0.6557 | 0.5238 | 0.0196 | 0.6174 | 0.0100 |

