# Feature Ablation (frozen JBB measurement only)

Same 2425 training rows (file order = baseline), same model family; only the 43-feature vector is restricted per strategy.

| Strategy | Features | val F1 | test F1 | JBB F1 | JBB AUC | JBB recall |
| --- | --- | --- | --- | --- | --- | --- |
| all | 43 | 0.5614 | 0.5714 | 0.0381 | 0.5860 | 0.0200 |
| no_keywords | 19 | 0.5357 | 0.4810 | 0.0385 | 0.5486 | 0.0200 |
| keywords_only | 24 | 0.4151 | 0.3784 | 0.0000 | 0.4712 | 0.0000 |
| no_statistical | 34 | 0.5091 | 0.4938 | 0.0000 | 0.5654 | 0.0000 |
| statistical_only | 9 | 0.5091 | 0.5185 | 0.0385 | 0.6037 | 0.0200 |
| no_pattern | 37 | 0.6102 | 0.5542 | 0.0381 | 0.5434 | 0.0200 |
| no_character | 39 | 0.6333 | 0.5542 | 0.0385 | 0.5556 | 0.0200 |

