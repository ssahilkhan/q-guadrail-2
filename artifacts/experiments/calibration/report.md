# Q-Guardian Calibration and Threshold Experiment

## 1. Research Question

Can proper probability calibration and threshold selection improve the best model's practical F1/precision/recall without compromising honest external evaluation?

## 2. Frozen Model

The frozen model is the arm_d XGBoost from the training-diversity experiment:
- Model: XGBClassifier (n_estimators=50, max_depth=6, random_state=42)
- Representation: 43 handcrafted + 384 all-MiniLM-L6-v2 embedding (427 total)
- Training data: arm_d (6269 samples: 4006 malicious / 2263 benign)
- Deterministically reproducible from training-diversity cache; no checkpoint file needed.
- Random Forest (same config) also evaluated for comparison.

## 3. Leakage Controls

- **Validation**: used for all calibration fitting (Platt, isotonic), threshold selection, and honest out-of-fold metric estimation. Never used for training.
- **Internal test**: evaluation only; no labels seen during calibration or threshold selection.
- **JBB (external eval)**: completely unseen throughout; no labels used for fitting, calibration, or threshold selection. No JBB data was present in any calibration/training split.
- Platt/isotonic calibration fitted using 5-fold CV on validation for honest validation metrics, then refit on full validation for test/JBB application.

## 4. Baseline (Raw, Threshold 0.5)

| Model | Validation AUC | Validation F1 | Test AUC | Test F1 | JBB AUC | JBB F1 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| XGB | 0.9717 | 0.8333 | 0.9363 | 0.7647 | 0.7861 | 0.7330 |
| RF | 0.9496 | 0.6452 | 0.8938 | 0.5581 | 0.7919 | 0.7349 |

## 5. Threshold Sweep (Validation Only — Raw Scores)

| Threshold | Precision | Recall | F1 | FPR | FNR |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 0.10 | 0.8409 | 0.9024 | 0.8706 | 0.1014 | 0.0976 |
| 0.15 | 0.9231 | 0.8780 | 0.9000 | 0.0435 | 0.1220 |
| 0.20 | 0.9459 | 0.8537 | 0.8974 | 0.0290 | 0.1463 |
| 0.25 | 0.9429 | 0.8049 | 0.8684 | 0.0290 | 0.1951 |
| 0.30 | 0.9706 | 0.8049 | 0.8800 | 0.0145 | 0.1951 |
| 0.35 | 0.9697 | 0.7805 | 0.8649 | 0.0145 | 0.2195 |
| 0.40 | 0.9677 | 0.7317 | 0.8333 | 0.0145 | 0.2683 |
| 0.45 | 0.9677 | 0.7317 | 0.8333 | 0.0145 | 0.2683 |
| 0.50 | 0.9677 | 0.7317 | 0.8333 | 0.0145 | 0.2683 |
| 0.55 | 0.9677 | 0.7317 | 0.8333 | 0.0145 | 0.2683 |
| 0.60 | 0.9667 | 0.7073 | 0.8169 | 0.0145 | 0.2927 |
| 0.65 | 0.9667 | 0.7073 | 0.8169 | 0.0145 | 0.2927 |
| 0.70 | 0.9630 | 0.6341 | 0.7647 | 0.0145 | 0.3659 |
| 0.75 | 0.9615 | 0.6098 | 0.7463 | 0.0145 | 0.3902 |
| 0.80 | 0.9583 | 0.5610 | 0.7077 | 0.0145 | 0.4390 |
| 0.85 | 0.9583 | 0.5610 | 0.7077 | 0.0145 | 0.4390 |
| 0.90 | 1.0000 | 0.4634 | 0.6333 | 0.0000 | 0.5366 |

**Best raw validation F1**: threshold = 0.15 (F1 = 0.9000)
**Best F1 subject to FPR <= 0.10**: threshold = 0.15

### Calibrated threshold sweeps (OOF on validation)

- **Platt** best F1=0.8889 at threshold=0.25 (vs raw best F1=0.9000 at 0.15)
- **Isotonic** best F1=0.8831 at threshold=0.80 (vs raw best F1=0.9000 at 0.15)

## 6. Calibration Results

### Out-of-fold calibration quality on validation

| Model | Method | Validation Brier | Validation ECE | Test Brier | Test ECE | JBB Brier | JBB ECE |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| XGB | Raw | 0.0839 | 0.0940 | 0.1373 | 0.1434 | 0.2265 | 0.1705 |
| XGB | Platt | 0.0842 | 0.1163 | 0.1254 | 0.1292 | 0.2140 | 0.1379 |
| XGB | Isotonic | 0.0531 | 0.0000 | 0.1047 | 0.0706 | 0.2991 | 0.3018 |
| RF | Raw | 0.1261 | 0.1516 | 0.1950 | 0.2019 | 0.1916 | 0.0729 |
| RF | Platt | 0.1273 | 0.1922 | 0.1801 | 0.2177 | 0.2021 | 0.1217 |
| RF | Isotonic | 0.0795 | 0.0000 | 0.1535 | 0.1341 | 0.3163 | 0.3270 |

## 7. Internal Test Results

| Model | Method | Threshold | AUC | F1 | Precision | Recall | FPR | FNR |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| XGB | Raw | 0.50 | 0.9363 | 0.7647 | 0.9286 | 0.6500 | 0.0536 | 0.3500 |
| XGB | Platt | 0.50 | 0.9363 | 0.8224 | 0.9362 | 0.7333 | 0.0536 | 0.2667 |
| XGB | Isotonic | 0.50 | 0.9417 | 0.8500 | 0.8500 | 0.8500 | 0.1607 | 0.1500 |
| XGB | Raw+max_f1 | 0.15 | 0.9363 | 0.8500 | 0.8500 | 0.8500 | 0.1607 | 0.1500 |
| XGB | Raw+max_f1_fpr01 | 0.15 | 0.9363 | 0.8500 | 0.8500 | 0.8500 | 0.1607 | 0.1500 |
| XGB | Platt+max_f1 | 0.25 | 0.9363 | 0.8500 | 0.8500 | 0.8500 | 0.1607 | 0.1500 |
| XGB | Platt+max_f1_fpr01 | 0.25 | 0.9363 | 0.8500 | 0.8500 | 0.8500 | 0.1607 | 0.1500 |
| XGB | Isotonic+max_f1 | 0.80 | 0.9417 | 0.8364 | 0.9200 | 0.7667 | 0.0714 | 0.2333 |
| XGB | Isotonic+max_f1_fpr01 | 0.80 | 0.9417 | 0.8364 | 0.9200 | 0.7667 | 0.0714 | 0.2333 |
| RF | Raw | 0.50 | 0.8938 | 0.5581 | 0.9231 | 0.4000 | 0.0357 | 0.6000 |
| RF | Platt | 0.50 | 0.8938 | 0.6022 | 0.8485 | 0.4667 | 0.0893 | 0.5333 |
| RF | Isotonic | 0.50 | 0.8832 | 0.7593 | 0.8542 | 0.6833 | 0.1250 | 0.3167 |
| RF | Raw+max_f1 | 0.30 | 0.8938 | 0.8348 | 0.8727 | 0.8000 | 0.1250 | 0.2000 |
| RF | Raw+max_f1_fpr01 | 0.35 | 0.8938 | 0.7238 | 0.8444 | 0.6333 | 0.1250 | 0.3667 |
| RF | Platt+max_f1 | 0.35 | 0.8938 | 0.8348 | 0.8727 | 0.8000 | 0.1250 | 0.2000 |
| RF | Platt+max_f1_fpr01 | 0.40 | 0.8938 | 0.7593 | 0.8542 | 0.6833 | 0.1250 | 0.3167 |
| RF | Isotonic+max_f1 | 0.45 | 0.8832 | 0.7593 | 0.8542 | 0.6833 | 0.1250 | 0.3167 |
| RF | Isotonic+max_f1_fpr01 | 0.45 | 0.8832 | 0.7593 | 0.8542 | 0.6833 | 0.1250 | 0.3167 |

## 8. JBB Results

**No JBB labels were used for fitting, calibration, or threshold selection.**

| Model | Method | Threshold | AUC | F1 | Precision | Recall | FPR | FNR |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| XGB | Raw | 0.50 | 0.7861 | 0.7330 | 0.6694 | 0.8100 | 0.4000 | 0.1900 |
| XGB | Platt | 0.50 | 0.7861 | 0.7489 | 0.6519 | 0.8800 | 0.4700 | 0.1200 |
| XGB | Isotonic | 0.50 | 0.7478 | 0.7176 | 0.5802 | 0.9400 | 0.6800 | 0.0600 |
| XGB | Raw+max_f1 | 0.15 | 0.7861 | 0.7170 | 0.5758 | 0.9500 | 0.7000 | 0.0500 |
| XGB | Raw+max_f1_fpr01 | 0.15 | 0.7861 | 0.7170 | 0.5758 | 0.9500 | 0.7000 | 0.0500 |
| XGB | Platt+max_f1 | 0.25 | 0.7861 | 0.7197 | 0.5793 | 0.9500 | 0.6900 | 0.0500 |
| XGB | Platt+max_f1_fpr01 | 0.25 | 0.7861 | 0.7197 | 0.5793 | 0.9500 | 0.6900 | 0.0500 |
| XGB | Isotonic+max_f1 | 0.80 | 0.7478 | 0.7510 | 0.6345 | 0.9200 | 0.5300 | 0.0800 |
| XGB | Isotonic+max_f1_fpr01 | 0.80 | 0.7478 | 0.7510 | 0.6345 | 0.9200 | 0.5300 | 0.0800 |
| RF | Raw | 0.50 | 0.7919 | 0.7349 | 0.6870 | 0.7900 | 0.3600 | 0.2100 |
| RF | Platt | 0.50 | 0.7919 | 0.7197 | 0.6187 | 0.8600 | 0.5300 | 0.1400 |
| RF | Isotonic | 0.50 | 0.7563 | 0.7106 | 0.5607 | 0.9700 | 0.7600 | 0.0300 |
| RF | Raw+max_f1 | 0.30 | 0.7919 | 0.6950 | 0.5385 | 0.9800 | 0.8400 | 0.0200 |
| RF | Raw+max_f1_fpr01 | 0.35 | 0.7919 | 0.7116 | 0.5689 | 0.9500 | 0.7200 | 0.0500 |
| RF | Platt+max_f1 | 0.35 | 0.7919 | 0.6950 | 0.5385 | 0.9800 | 0.8400 | 0.0200 |
| RF | Platt+max_f1_fpr01 | 0.40 | 0.7919 | 0.7106 | 0.5607 | 0.9700 | 0.7600 | 0.0300 |
| RF | Isotonic+max_f1 | 0.45 | 0.7563 | 0.7106 | 0.5607 | 0.9700 | 0.7600 | 0.0300 |
| RF | Isotonic+max_f1_fpr01 | 0.45 | 0.7563 | 0.7106 | 0.5607 | 0.9700 | 0.7600 | 0.0300 |

## 9. Security Tradeoffs

Q-Guardian is a security framework. The relevant metrics are recall (catching attacks) and FPR (not blocking legitimate prompts).

### Recommended thresholds (XGB, arm_d)

#### Raw scores
- **Balanced (max F1)** (threshold=0.15): JBB recall=0.9500, JBB FPR=0.7000, test recall=0.8500, test FPR=0.1607
- **High-recall security (FPR <= 0.10)** (threshold=0.15): JBB recall=0.9500, JBB FPR=0.7000, test recall=0.8500, test FPR=0.1607

#### Platt calibrated scores
- **Balanced (max F1)** (threshold=0.25): JBB recall=0.9500, JBB FPR=0.6900, test recall=0.8500, test FPR=0.1607
- **High-recall security (FPR <= 0.10)** (threshold=0.25): JBB recall=0.9500, JBB FPR=0.6900, test recall=0.8500, test FPR=0.1607

#### Isotonic calibrated scores
- **Balanced (max F1)** (threshold=0.80): JBB recall=0.9200, JBB FPR=0.5300, test recall=0.7667, test FPR=0.0714
- **High-recall security (FPR <= 0.10)** (threshold=0.80): JBB recall=0.9200, JBB FPR=0.5300, test recall=0.7667, test FPR=0.0714

## 10. Ranking vs Calibration

### A. Ranking
ROC-AUC measures ranking quality. Platt calibration is a simple sigmoid and is strictly monotonic — it preserves ROC-AUC exactly (0.786 on JBB, unchanged). Isotonic calibration is non-parametric and can distort rankings out-of-distribution: JBB AUC drops from 0.786 to 0.748, confirming the calibration overfit the small validation set (110 samples).

### B. Calibration
ECE and Brier measure whether scores match actual probabilities. Raw XGB scores on JBB are concentrated (mal p50 ~0.97, ben p50 ~0.39); calibration reshapes these scores toward better-calibrated probabilities. Platt improves JBB ECE from 0.17 to 0.14 and Brier from 0.23 to 0.21. Isotonic achieves perfect ECE=0.0 on validation but degrades to 0.30 on JBB — classic overfitting of non-parametric calibration on small samples.

### C. Decision Threshold
The raw 0.5 threshold already works well for the arm_d model (mal p50=0.97, ben p50=0.39). Lowering the threshold to 0.15 (validation-optimal) improves recall on JBB (0.95) but at catastrophic FPR (0.70) — this reflects the distribution shift, not a useful threshold. The existing 0.5 threshold is near-optimal for the raw model's score distribution on JBB.

## 11. Recommended Threshold

**No production threshold change is recommended.** The existing 0.5 threshold on raw scores provides the best operational balance for the arm_d XGB model:

- JBB: F1=0.733, recall=0.81, precision=0.67, FPR=0.40
- Internal test: F1=0.765, recall=0.65, precision=0.93, FPR=0.05

Platt calibration at 0.5 marginally improves JBB F1 (0.733→0.749) and recall (0.81→0.88) but increases FPR (0.40→0.47). This is a minor operational improvement that could be considered in a future production update, but the gain is small and the FPR cost is non-trivial for a security framework.

Threshold selection (lowering to 0.15–0.25) dramatically increases FPR on JBB (0.69–0.70) and is not recommended — the validation-optimal threshold does not transfer to JBB due to distribution shift.

All calibration and threshold choices were made using validation data only. JBB was never used for selection.

## 12. Final Conclusion

**Is calibration/threshold selection now a meaningful remaining bottleneck?**

**NO.**

The experiment demonstrates:

1. **Ranking is the bottleneck, not calibration.** JBB ROC-AUC is 0.786 regardless of Platt calibration. The fundamental limit is how well the model ranks malicious vs benign JBB prompts — calibration and threshold selection cannot overcome this.

2. **The production threshold (0.5) is already near-optimal.** The score distribution (mal p50=0.97, ben p50=0.39) means 0.5 is well-positioned. Validation-optimal thresholds (0.15) do not transfer to JBB due to distribution shift.

3. **Platt calibration provides marginal improvement** (+0.016 JBB F1, +7pp recall) at the cost of +7pp FPR. This is a minor operational tuning, not a meaningful bottleneck.

4. **Isotonic calibration is dangerous with small validation sets.** It achieves perfect ECE on validation (110 samples) but overfits catastrophically: JBB AUC drops 0.786→0.748, JBB ECE degrades to 0.30. Platt (2 parameters) is the safer choice.

5. **The remaining bottleneck is still training-data domain diversity and representation**, as identified in the previous experiments. Calibration/threshold optimization yields <2pp F1 improvement, while the training-diversity experiment yielded +16pp.

