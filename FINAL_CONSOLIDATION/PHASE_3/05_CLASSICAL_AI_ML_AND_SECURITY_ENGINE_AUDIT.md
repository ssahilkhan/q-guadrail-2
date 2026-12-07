# Phase 3 — 05 Classical AI/ML and Security Engine Audit

Status: COMPLETE (read-only). Centers on `security/pipeline.py`, `security/decision.py`, `ml/plugin.py`, `ml/detectors/hybrid_evaluator.py`, `evaluation/pipeline.py`.

## 1. Detection pipeline (ordered, verified)

From `ml/plugin.py` (`ThreatAnalysisPlugin`) and `security/pipeline.py`:

1. **Normalize** (`ml/plugin.py:319` -> `PromptNormalizer`, `pipeline.py:54-84`): NFKC, line-ending normalization, strip `Cf`/`Cc`, trim, collapse whitespace.
2. **Validate** (`:320` -> `PromptValidator`, `pipeline.py:139-175`): 1..100,000 chars, max 10,000 lines, empty/replacement-char checks.
3. **Extract features** (`:323` -> `PromptFeatureExtractor`, `pipeline.py:231`).
4. **Rule analysis** (`:326` -> `RuleEngine`, `pipeline.py:974`).
5. Build `PromptAnalysis` (`:329-337`).
6. **Optional ML/quantum inference** (`:339-359` -> `ml/inference/engine.py:85-172`).
7. **Assess ML availability/degradation** (`:361-368`; `ml/plugin.py:57-139`, `detection_status.py`).
8. **Merge ML/hybrid findings** into the finding list (`:348`).
9. **Decide** (`:376-380` -> `SecurityDecisionEngine`, `decision.py:76-100`).
10. **Apply degraded-detection floor** (`decision.py:98-140`).
11. Build canonical inference report (`inference_contract.py:379-416`).
12. Emit events.

The rule-only scanner is `security/plugin.py:132-174`; `ml/plugin.py` is the full unified scanner.

## 2. Decision engine (rule-based)

`security/decision.py:28-34`:

| Condition | Decision |
|---|---|
| any CRITICAL | BLOCK |
| 2+ HIGH | BLOCK |
| exactly 1 HIGH | REVIEW |
| any MEDIUM | WARN |
| only LOW | ALLOW |
| no findings | ALLOW |

Important truth: **`risk_score` is computed and returned but does not select the decision** (`decision.py:36-40`). ML does influence the outcome only through the **severity of the findings it emits**, which are merged into the normal finding list.

## 3. ML influence path (exact)

- `HybridEvaluatorPromptDetector` emits at most one `hybrid-evaluator` finding when fused risk >= threshold (default 0.5) with category `UNKNOWN` and severity banded from the score: `>=0.85` HIGH, `>=0.65` MEDIUM, else LOW (`hybrid_evaluator.py:493-503`).
- Because the decision engine counts HIGH/MEDIUM findings, an ML HIGH can push a single-HIGH scan to REVIEW or a second HIGH to BLOCK; an ML MEDIUM yields WARN; an ML LOW does not change an otherwise-clean decision.
- ML **availability** affects a floor independently of score: unavailable -> REVIEW floor; partial/degraded -> WARN floor (`decision.py:98-140`, `detection_status.py:18-30`). Policy `reject` -> HTTP 503.
- API policy evaluation can only escalate the detection decision, never lower it (`api/services/analysis.py:335-362`).

## 4. Trained ensemble (HybridEvaluator)

- Default artifact label `campaign_model_v2/model` (`hybrid_evaluator.py:57-83`), override via `QGUARDIAN_MODEL_LABEL` (validated pattern, no traversal). Loader confines to artifacts root and verifies SHA-256 sidecar for the default path (`_ensure_loaded`, `:191-235`).
- Providers (from model): rule, isolation/forest, random-forest, XGBoost, optional QSVM. `provider_ids()`, `provider_weights`, `quantum_status`.
- Scan-time fusion is hard-set to **weighted_voting** (`evaluation/pipeline.py:65-68, 792-801`).
- Fused `risk_score` is the real weighted score clamped to [0,1]; `confidence` is **weighted ensemble agreement**, explicitly labeled `ensemble_agreement_uncalibrated` (`:414-430, 464-490`).
- Honest failure: missing/invalid artifact returns `status: unavailable` with a reason code (not a fabricated score). All-provider failure withholds the fused score (`:389-407`). QML requested without a quantum provider does **not** substitute classical (`:343-361`).

## 5. Classical engine components

- Rule engine (`security/pipeline.py`): pattern-based detection producing categorized/severity findings.
- Classical models: `ml/models/{classifier,anomaly,ensemble,model_manager}.py`, `ml/inference/engine.py`, `ml/training/trainer.py`.
- Feature/normalization defenses: `security/encoding.py` (base64/rot13/hex/URL decoders, depth/attempt/size limits 3/4/50k) and `security/homoglyph.py` (confusables, mixed-script).
- Framework adapters `adapters/{autogen,semantic_kernel,openai_agents,google_adk,generic}.py` are **stubs** raising `NotImplementedError` — integration surface only.

## 6. Evaluation evidence (from Phase 2, not re-run here)

`reports/ml_external_study/final_report.json` recorded: arm_d -> JBB ROC-AUC 0.783 / F1 0.721 / FPR 0.42; XGBoost 0.786; isolation forest 0.331; calibration failing (t=0.15 -> FPR 0.70); QSVM 5-dim AUC 0.500; no quantum advantage; JBB/train leakage 0.0%. Malicious prompts are materially longer than benign (length confound). This is study evidence, not a live re-measurement in Phase 3.

## 7. Gaps / risks

- No guardrail **enforcement** layer; the system detects/decides, it does not block or filter prompt/response content (`security/pipeline.py:504` only references "guardrail" in a regex).
- ML risk score is not used for decision magnitude (by design, documented).
- No ground-truth labels in any MongoDB collection (Phase 2); all `analysis_history` is inference logging.
- Calibration is uncalibrated by design and empirically poor at low thresholds.
- Five framework adapters are non-functional stubs.

Assessment: the classical detection and decision engine is genuine, coherent, and honest about degradation; it is rule-driven with ML able to escalate only via finding severity. It is not a calibrated risk-classification decision system.

Evidence: `feature_implementation_matrix.csv`; Phase 2 `training_data_quality_comparison.csv`.
