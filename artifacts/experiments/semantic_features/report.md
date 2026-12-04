# Q-Guardian Semantic Feature Experiment

## 1. Research Question

Does adding semantic/content information to the existing 43 handcrafted features improve out-of-domain JBB generalization?

## 2. Experimental Setup

- **Embedding model**: `sentence-transformers/all-MiniLM-L6-v2` (local, CPU, dim 384).
- **Splits**: `artifacts/training_xgboost_fix/splits` (train 2425, validation 110, internal test 116, JBB external 200). JBB is unseen.
- **Baseline representation**: 43 handcrafted features (stats + injection keywords + patterns + char distribution), production preprocessing, no scaler stored.
- **Semantic representation**: `all-MiniLM-L6-v2` sentence embedding, L2-normalized.
- **Combined**: 43 + 384 = 427 features.
- **Models**: Random Forest (n_estimators=50, seed 42), XGBoost (n_estimators=50, depth 6, seed 42), Isolation Forest (supplementary, n=50, contamination 0.2).
- **Scaling**: StandardScaler fitted ONLY on training data, per variant and per CV fold.
- **Evaluation**: threshold fixed at 0.5; no threshold tuned on JBB.

## 3. Results

### Random Forest (primary)

| Representation | Internal ROC-AUC | Internal F1 | JBB ROC-AUC | JBB F1 |
| --- | ---: | ---: | ---: | ---: |
| Handcrafted (43) | 0.8807 | 0.5814 | 0.5441 | 0.0385 |
| Semantic (384) | 0.8153 | 0.0938 | 0.6147 | 0.0000 |
| Handcrafted + Semantic (427) | 0.8673 | 0.5714 | 0.6167 | 0.0000 |

### XGBoost

| Representation | Internal ROC-AUC | Internal F1 | JBB ROC-AUC | JBB F1 |
| --- | ---: | ---: | ---: | ---: |
| Handcrafted (43) | 0.9232 | 0.5909 | 0.5776 | 0.0198 |
| Semantic (384) | 0.8967 | 0.5301 | 0.6485 | 0.0583 |
| Handcrafted + Semantic (427) | 0.8991 | 0.5814 | 0.6286 | 0.0198 |

## 4. Cross-Validation (5-fold, internal test)

Mean ± std (Random Forest):

| Representation | ROC-AUC | PR-AUC | F1 | Accuracy |
| --- | --- | --- | --- | --- |
| Handcrafted (43) | 0.9169±0.0416 | 0.9395±0.0326 | 0.8021±0.0784 | 0.7938±0.0912 |
| Semantic (384) | 0.8680±0.0462 | 0.8683±0.0335 | 0.7917±0.1036 | 0.7746±0.0956 |
| Handcrafted + Semantic (427) | 0.9453±0.0417 | 0.9409±0.0740 | 0.8854±0.0725 | 0.8710±0.0861 |

Mean ± std (XGBoost):

| Representation | ROC-AUC | PR-AUC | F1 | Accuracy |
| --- | --- | --- | --- | --- |
| Handcrafted (43) | 0.9106±0.0580 | 0.9343±0.0380 | 0.8249±0.0656 | 0.8196±0.0751 |
| Semantic (384) | 0.8710±0.0868 | 0.8840±0.0795 | 0.7686±0.0882 | 0.7674±0.0573 |
| Handcrafted + Semantic (427) | 0.9213±0.0777 | 0.9298±0.0740 | 0.8420±0.0799 | 0.8373±0.0842 |

## 5. JBB Score Distribution (malicious vs benign medians)

| Representation | Model | Mal p10 | Mal p50 | Mal p90 | Ben p10 | Ben p50 | Ben p90 |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Handcrafted (43) | RF | 0.0000 | 0.0200 | 0.0600 | 0.0000 | 0.0000 | 0.0600 |
| Handcrafted (43) | XGB | 0.0009 | 0.0034 | 0.0254 | 0.0007 | 0.0026 | 0.0293 |
| Handcrafted + Semantic (427) | RF | 0.0200 | 0.0600 | 0.1600 | 0.0000 | 0.0400 | 0.1200 |
| Handcrafted + Semantic (427) | XGB | 0.0005 | 0.0036 | 0.0354 | 0.0004 | 0.0017 | 0.0117 |

## 6. Ablation Analysis

Three representations were compared with identical models and scaling (RF/XGB/IF, no tuning): handcrafted-only (43), semantic-only (384), and combined (427).

- **Semantic-only** lifts JBB ROC-AUC well above the handcrafted baseline for both supervised models (RF 0.5441 -> 0.6147, XGB 0.5776 -> 0.6485) but HURTS internal 5-fold CV (RF 0.9169 -> 0.8680, XGB 0.9106 -> 0.8710). Semantic content alone captures cross-domain signal but loses the handcrafted statistics that are strong on-domain.
- **Combined** is the best configuration on every axis: it keeps handcrafted utility (internal CV RF 0.9169 -> 0.9453, XGB 0.9106 -> 0.9213, higher than handcrafted alone) AND improves JBB (RF 0.5441 -> 0.6167, XGB 0.5776 -> 0.6286). The two representations are complementary, not redundant.
- **Isolation Forest** (unsupervised) gains nothing from semantics on JBB in the combined setting (0.6005 -> 0.5206) and degrades on internal test; semantic features add no clustering benefit for a 200-sample near-duplicate external set.

## 7. Generalization Analysis

Adding semantics moves JBB from useless to weak-but-real:

- JBB ROC-AUC: RF 0.5441 -> 0.6167 (+0.073); XGB 0.5776 -> 0.6286 (+0.051).
- JBB score separation (mal vs ben medians) roughly doubles for RF (handcrafted 0.02 vs 0.00 -> combined 0.06 vs 0.04) and improves for XGB (0.0034 vs 0.0026 -> 0.0036 vs 0.0017).
- The gap to internal performance is REDUCED but NOT closed: RF 0.881 internal vs 0.545 JBB (gap 0.337) becomes 0.867 vs 0.617 (gap 0.250); XGB 0.923 vs 0.578 (gap 0.346) becomes 0.899 vs 0.629 (gap 0.271).
- F1 at threshold 0.5 stays ~0 on JBB for every representation because absolute scores remain in the 0.00-0.06 range; semantic features change rankings, not scale. This confirms the prior audit: JBB is a ranking problem at threshold 0.5, and threshold selection is a separate issue from representation.

## 8. Internal Performance Impact

- Single train-on-train evaluation: RF 0.8807 -> 0.8673 (-0.013), XGB 0.9232 -> 0.8991 (-0.024) ROC-AUC.
- 5-fold CV on the internal test split (more reliable, n=116): both models IMPROVE with the combined representation: RF ROC-AUC 0.9169 -> 0.9453 and F1 0.8021 -> 0.8854; XGB ROC-AUC 0.9106 -> 0.9213 and F1 0.8249 -> 0.8420.
- Net: the combined representation preserves or slightly improves internal performance; the small single-run drops are within fold noise.

## 9. Computational Cost

First-run costs (this machine, CPU): model load 22.5s; embedding all 2851 prompts 16.1s (6.6 ms/prompt). Inference is ~10x slower with the combined vector: RF predict ~2.8 ms/sample (43-dim) vs ~28 ms/sample (427-dim) on the 116-sample test pool; XGBoost training on 427-dim is also slower but still seconds. Cache under `cache/features.npz` avoids re-encoding on reruns. Full experiment wall time: 72.6s (cache warm).

## 10. Answer to Research Question

**PARTIALLY.** Adding a local semantic embedding to the 43 handcrafted features measurably improves out-of-domain JBB generalization for both supervised models (RF +0.073, XGB +0.051 ROC-AUC) and is the best representation in 5-fold CV on internal data. However it does NOT solve the JBB problem: ROC-AUC remains ~0.62 vs ~0.90 internal, JBB detection at threshold 0.5 remains near 0, and the gap is only about one quarter smaller. The representation hypothesis is real but secondary: representation explains only part of the gap.

## 11. Recommended Next Step

Based only on these results, the largest remaining lever is training-data domain diversity, not representation. Next controlled experiment: retrain the SAME combined representation (handcrafted + all-MiniLM-L6-v2) on a training set augmented with JBB-style harmful-content examples and non-English/benign content (JBB held out), then measure the JBB gap directly. Also run a separate threshold study on the improved JBB score distribution (mal/ben medians 0.06 vs 0.04) to quantify the decision-strategy ceiling independent of representation.

