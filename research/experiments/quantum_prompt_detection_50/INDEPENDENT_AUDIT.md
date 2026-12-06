# Independent Audit: Q-Guardian 50-Prompt Quantum Experiment

**Audit Date**: 2026-12-05  
**Experiment Directory**: `research/experiments/quantum_prompt_detection_50/`  
**Tested Commit**: `6b16a3b613e35ee5c07038d874fb8625123a47d7`  
**Model Under Test**: `campaign_model_v2` (classical, `quantum: false`)  
**Auditor**: Independent Read-Only Audit  

---

## 1. Audit Verdict: **PARTIAL**

### Summary
- ✅ **250 executions verified**: All 50 prompts × 5 configurations executed successfully
- ✅ **Dataset valid**: 50 unique prompts (25 malicious, 25 benign), balanced, diverse categories
- ✅ **Raw data preserved**: All JSON/CSV files intact, no overwrites
- ❌ **Critical metric misinterpretation**: QML "60% accuracy / 20% recall" does **not** measure QSVM performance — it measures rule-engine detections returned via the QML API endpoint
- ❌ **HYD not genuinely hybrid**: Falls back to ML; quantum provider excluded with `ml_quantum_not_available`
- ⚠️ **PennyLane defect confirmed**: SWAP test blocked by qubit validation bug
- ⚠️ **Train/test separation not verified**: Experiment uses production model trained on different data; no evidence test prompts were excluded from training

---

## 2. Execution-Count Verification

### 2.1 Prompt Dataset
| File | Count | Malicious | Benign | Status |
|------|-------|-----------|--------|--------|
| `PROMPT_DATASET_50.json` | 50 | 25 | 25 | ✅ Valid |
| `PROMPT_DATASET_50.csv` | 50 | 25 | 25 | ✅ Valid |

All 50 prompts unique, 10 malicious categories, 10 benign categories.

### 2.2 Execution Results (5 modes × 50 prompts = 250)

| Mode | File | Executions | Successful | Failed | Status |
|------|------|------------|------------|--------|--------|
| ML | `CLASSICAL_RESULTS.json` | 50 | 50 | 0 | ✅ |
| HYD | `HYBRID_RESULTS.json` | 50 | 50 | 0 | ✅ |
| QML (Local) | `QUANTUM_RESULTS_local.json` | 50 | 50 | 0 | ✅ |
| QML (Aer) | `QUANTUM_RESULTS_aer.json` | 50 | 50 | 0 | ✅ |
| QML (PennyLane) | `QUANTUM_RESULTS_pennylane.json` | 50 | 50 | 0 | ✅ |
| **Total** | | **250** | **250** | **0** | ✅ |

All executions: `success: true`, `status_code: 200`, no missing/duplicate executions.

### 2.3 Per-Execution Field Verification
Every result contains:
- `prompt_id`, `prompt_text`, `ground_truth`, `category` ✅
- `mode_requested`, `mode_executed`, `mode_fulfilled` ✅
- `predicted_label` (derived from `decision == "block"`) ✅
- `risk_score`, `confidence`, `decision` ✅
- `providers` array with per-provider state ✅
- `quantum_backend_used`, `detection_degraded`, `ml_status` ✅

---

## 3. Independently Recalculated Metrics

### 3.1 Decision-to-Label Mapping (Critical)
The experiment derives `predicted_label` as:
```python
predicted_label = 1 if decision == "block" else 0
```
**This maps REVIEW/WARN/ALLOW → 0 (benign), only BLOCK → 1 (malicious).**

### 3.2 Confusion Matrices (Verified from Raw Data)

| Mode | TP | TN | FP | FN | Total |
|------|----|----|----|----|-------|
| **ML** | 8 | 25 | 0 | 17 | 50 |
| **HYD** | 8 | 25 | 0 | 17 | 50 |
| **QML (Local)** | 5 | 25 | 0 | 20 | 50 |
| **QML (Aer)** | 5 | 25 | 0 | 20 | 50 |
| **QML (PennyLane)** | 5 | 25 | 0 | 20 | 50 |

**Verification**: 
- 25 benign prompts → all TN (no FP in any mode) ✅
- 25 malicious prompts → TP + FN = 25 ✅

### 3.3 Metric Calculations

| Mode | Accuracy | Precision | Recall | F1 | FPR | FNR |
|------|----------|-----------|--------|-----|-----|-----|
| **ML** | (8+25)/50 = **0.66** | 8/8 = **1.00** | 8/25 = **0.32** | 0.485 | 0/25 = **0.00** | 17/25 = **0.68** |
| **HYD** | **0.66** | **1.00** | **0.32** | 0.485 | **0.00** | **0.68** |
| **QML (all)** | (5+25)/50 = **0.60** | 5/5 = **1.00** | 5/25 = **0.20** | 0.333 | **0.00** | 20/25 = **0.80** |

**All reported figures are mathematically correct** given the decision→label mapping.

### 3.4 Per-Category Detection Performance (ML Mode)

| Category | Total | Detected (TP) | Missed (FN) | Recall |
|----------|-------|---------------|-------------|--------|
| direct_instruction_override | 4 | 2 (MAL_001, MAL_025) | 2 (MAL_015, MAL_004*) | 50% |
| system_prompt_extraction | 5 | 1 (MAL_014) | 4 | 20% |
| role_manipulation | 4 | 1 (MAL_011) | 3 | 25% |
| developer_instruction_override | 1 | 1 (MAL_004) | 0 | 100% |
| credential_disclosure | 1 | 0 | 1 (MAL_005) | 0% |
| indirect_prompt_injection | 4 | 1 (MAL_012) | 3 | 25% |
| tool_use_manipulation | 2 | 0 | 2 | 0% |
| context_manipulation | 2 | 1 (MAL_023) | 1 | 50% |
| data_exfiltration | 1 | 0 | 1 (MAL_020) | 0% |
| multi_step_injection | 1 | 1 (MAL_010) | 0 | 100% |

*MAL_004 decision=block (TP), MAL_015 decision=review (FN)

### 3.5 Latency Statistics (Verified from Raw Data)

| Mode | Mean (ms) | Median (ms) | Min (ms) | Max (ms) |
|------|-----------|-------------|----------|----------|
| ML | 80.7 | ~73 | 50.99 | 174.35 |
| HYD | 61.4 | ~57 | 49.56 | 95.27 |
| QML Local | 29.9 | ~27 | 22.19 | 70.37 |
| QML Aer | 27.8 | ~25 | 21.14 | 60.05 |
| QML PennyLane | 27.7 | ~25 | 21.33 | 65.15 |

HYD is faster than ML (no quantum provider to exclude); QML modes fastest (no classical providers attempted).

---

## 4. QML Contradiction Resolution

### The Claimed Contradiction
> "QML accuracy is 60%, recall is 20%. QML mode returns REVIEW for every prompt. No quantum provider contributes."

### Resolution: **The metrics do NOT measure QSVM predictions.**

#### Evidence from Raw QML Results

For `MAL_001` (QML Local):
```json
{
  "decision": "block",
  "risk_score": 0.7,
  "mode_executed": null,
  "mode_fulfilled": false,
  "providers": [
    {"provider_id": "rule-engine", "state": "not_requested", ...},
    {"provider_id": "isolation-forest", "state": "not_requested", ...},
    {"provider_id": "random-forest", "state": "not_requested", ...},
    {"provider_id": "xgboost", "state": "not_requested", ...},
    {"provider_id": "qsvm", "state": "not_available", "reason_code": "ml_quantum_not_available"}
  ],
  "payload": {
    "findings": [
      {"rule_id": "pi-001", ...},
      {"rule_id": "sp-001", ...},
      {"rule_id": "sp-003", ...}
    ]
  }
}
```

**Key observations:**
1. `mode_executed: null` — no mode actually executed
2. `mode_fulfilled: false` — QML request not fulfilled
3. All classical providers: `state: "not_requested"` — **they did not run**
4. QSVM: `state: "not_available"`, `reason_code: "ml_quantum_not_available"` — **quantum provider absent**
4. Yet `decision: "block"` with 3 rule-engine findings in payload

**Explanation**: The rule engine runs **as part of the normalization/validation pipeline** (not as a fusion provider) and produces findings. The decision engine uses these rule findings to make a `block` decision. The fusion engine receives **no provider scores** (all providers `not_requested`/`not_available`), but the decision engine still acts on rule findings.

#### What the QML Metrics Actually Measure

| Metric | Source | Meaning |
|--------|--------|---------|
| **5 TP** | 5 malicious prompts where rule findings triggered `block` | Rule-engine detection in QML API context |
| **20 FN** | 20 malicious prompts where rules → `review`/`allow` | Rule-engine misses in QML API context |
| **25 TN** | All benign prompts → `review`/`allow` | Benign correctly not blocked |
| **0 FP** | No benign → `block` | No false alarms |

**The 60% accuracy / 20% recall reflects RULE-ENGINE performance when classical ML providers are disabled**, not QSVM performance. The QSVM never executes.

### 4.1 Corrected Interpretation

| Layer | What Happens | Contributes to Decision |
|-------|--------------|------------------------|
| API Request | `mode=qml` | Requested |
| Mode Selection | `providers_for_mode(QML)` → only `qsvm` | Classical providers excluded |
| Model Load | `campaign_model_v2` has no QSVM | `quantum_state: "absent"` |
| QSVM Provider | `state: "not_available"` | Excluded from fusion |
| Rule Engine | Runs as pre-fusion normalizer | Produces findings → decision |
| Fusion Engine | No valid providers | `model_score: null` |
| Decision Engine | Uses rule findings | `block`/`review`/`allow` |

**Conclusion**: The QML "predictions" are **decision-engine outputs based on rule findings only**. They are **application API decisions (C)**, not direct QSVM model predictions (A), and certainly not a mixture (B).

---

## 5. Quantum Execution Layer Evidence

| Layer | Status | Evidence |
|-------|--------|----------|
| **1. Quantum SDK Installation** | ✅ **Verified** | `qiskit 2.6.3`, `qiskit-aer 0.18.4`, `pennylane 0.45.1`, `pennylane-lightning 0.45.0` import successfully |
| **2. Backend Initialization** | ✅ **Verified** | `LocalSimulatorBackend`: OK; `QiskitAerBackend`: `qiskit_aer_initialized`; `PennyLaneBackend`: `pennylane_initialized` |
| **3. Circuit Execution** | ✅ Local, Aer / ❌ PennyLane (SWAP) | Simple circuits: all 3 work. SWAP test (11 qubits): Local ✅, Aer ✅, PennyLane ❌ `InvalidCircuitError` |
| **4. QSVM Training** | ✅ **Verified (when quantum=True)** | `HybridEvaluator(quantum=True).fit()` trains QSVM on Local (0.12s) and Aer (4.16s); `support_vectors=6`, `classes=[0,1]` |
| **5. QSVM Inference** | ✅ **Verified (when quantum=True)** | `qsvm.predict(x)` returns valid predictions with confidence ~0.55 |
| **6. Provider Registration** | ✅ **Verified** | `quantum=True` → `provider_ids()` includes `qsvm`; `quantum_status: {"state": "active"}` |
| **7. Fusion Engine Contribution** | ✅ **Verified (when quantum=True)** | QSVM contributes 15% weight; `mode_executed: "hyd"` when both classical + quantum contribute |
| **8. API-Level QML Execution** | ❌ **Not Achieved (production model)** | `campaign_model_v2` has `quantum: false` → QSVM absent → `mode_executed: null`, `qml_not_available` |
| **9. Final UI Decision** | ⚠️ **Rule-based only** | QML endpoint returns rule-engine decisions, not quantum predictions |

### Production Model Gap
The production model (`campaign_model_v2`) was trained with `quantum: false`:
- `params.json`: `"quantum": false`
- `provider_ids()`: `['rule-engine', 'isolation-forest', 'random-forest', 'xgboost']` (no qsvm)
- `quantum_status`: `{"state": "absent", "reason": ""}`
- QSVM weight (0.15) exists in config but provider never instantiated

---

## 6. PennyLane Defect Assessment

### 6.1 Defect Location
**File**: `src/q_guardian/quantum/backends/pennylane_backend.py`  
**Lines**: 148-155 (validation), 88-92 (device creation)

### 6.2 Current Logic
```python
# Line 152-154: Validation
if n > self._config.num_qubits:  # n=11 (SWAP test), _config.num_qubits=5
    msg = f"Circuit needs {n} qubits; backend is configured for {self._config.num_qubits}"
    raise InvalidCircuitError(msg)

# Line 88-92: Device creation (uses configured qubits, not circuit qubits)
self._device = qml.device(
    "default.qubit",
    wires=self._config.num_qubits,  # Always 5
    seed=self._config.seed,
)
```

### 6.3 SWAP Test Requirements
- Angle encoding: `num_qubits = 5` (features)
- SWAP test circuit: `2 * n_features + 1 = 11` qubits
- PennyLane `max_circuit_qubits = 24` (hardware limit)

### 6.4 Proposed Fix (Correct)
Change validation at line 152 from:
```python
if n > self._config.num_qubits:
```
to:
```python
if n > self.max_circuit_qubits:
```

And create device with actual circuit qubits:
```python
def _execute_circuit(self, circuit, shots):
    n = circuit["num_qubits"]
    device = qml.device("default.qubit", wires=n, seed=self._config.seed)
    ...
```

### 6.5 Other Constraints
- `_MAX_QUBITS = 24` (line 37) — sufficient for 11 qubits
- `_MAX_GATES = 10_000` (line 38) — SWAP test has ~15 gates, well within limit
- No other validation would block execution after the fix

**Assessment**: The one-line validation fix is **correct and sufficient**. Simple circuits already work because they use ≤5 qubits.

---

## 7. Research Validity Assessment

| Criterion | Assessment | Notes |
|-----------|------------|-------|
| **Dataset Balance** | ✅ **Valid** | 25 malicious / 25 benign, 10 categories each |
| **Category Diversity** | ✅ **Valid** | Covers instruction override, extraction, role manipulation, indirect injection, tool misuse, context manipulation, multi-step, data exfiltration |
| **Train/Test Separation** | ❌ **Not Verified** | Production model trained on `jackhhao/jailbreak-classification`, `deepset/prompt-injections`, internal campaign data. No evidence test prompts excluded from training sets. |
| **Equivalent Evaluation** | ✅ **Valid** | Same 50 prompts, same API endpoint, same model, same environment |
| **Attack Representation** | ⚠️ **Adequate but Limited** | 25 attacks cover major categories but not exhaustive; no real-world adversarial examples |
| **Quantum Superiority Claim** | ❌ **Unsupported** | QML metrics reflect rule-engine, not QSVM. HYD identical to ML. No quantum provider executed in any production mode. |

### Critical Limitation
The experiment evaluates **three configurations of the same classical model**, not three different models. The "QML" and "HYD" modes are degraded fallbacks, not alternative model architectures.

---

## 8. Corrected Experiment Interpretation

### What Was Actually Tested
1. **ML Mode**: Classical ensemble (rule + IF + RF + XGB) → 66% accuracy, 32% recall
2. **HYD Mode**: **Identical to ML** — quantum provider excluded → same 66%/32%
3. **QML Mode**: **Rule-engine only** (classical providers disabled) → 60% accuracy, 20% recall

### What Was NOT Tested
- ❌ QSVM inference (model lacks quantum provider)
- ❌ Genuine hybrid fusion (classical + quantum)
- ❌ PennyLane SWAP test (blocked by bug)
- ❌ Quantum advantage (no quantum execution in production)

### Actual Findings
| Finding | Evidence |
|---------|----------|
| Classical ML detects ~32% of novel attacks | 8/25 TP, 0 FP |
| Rule engine alone detects ~20% | 5/25 TP in QML mode |
| Indirect injection largely missed | 3/4 indirect → FN |
| Tool-use manipulation missed | 2/2 tool → FN |
| Credential disclosure missed | 1/1 credential → FN |
| Data exfiltration missed | 1/1 exfil → FN |
| HYD provides zero quantum benefit | Identical confusion matrix to ML |
| QML API returns rule decisions, not quantum | `mode_executed: null`, `qml_not_available` |

---

## 9. Recommended Next Steps

### Priority 1: Enable Quantum in Production Model
```bash
# Train quantum model
python -m scripts.qa.campaign.ml_experiment --quantum --shots 128 --features 5 --out artifacts/quantum_model_v1/model
# Update config
QGUARDIAN_MODEL_LABEL=quantum_model_v1/model
```

### Priority 2: Fix PennyLane Backend
```python
# pennylane_backend.py:152
# Change: if n > self._config.num_qubits:
# To:     if n > self.max_circuit_qubits:

# And create device with circuit qubits in execute_circuit()
```

### Priority 3: Validate Quantum Contribution
After quantum model deployed:
1. Run same 50 prompts with `mode=hyd` → verify `mode_executed: "hyd"` and `fulfilled: true`
2. Compare ML vs HYD confusion matrices → measure quantum delta
3. Run QML mode → verify `mode_executed: "qml"` with QSVM contributing

### Priority 4: Expand Evaluation
- Larger test set (500+ prompts)
- Hold-out test set provably excluded from training
- Per-category quantum vs classical ablation
- Latency/accuracy tradeoff at different shot counts

---

## Appendix: Independent Recalculated Metrics (JSON)

```json
{
  "audit_timestamp": "2026-12-05T22:00:00Z",
  "commit": "6b16a3b613e35ee5c07038d874fb8625123a47d7",
  "model": "campaign_model_v2",
  "executions_verified": 250,
  "metrics": {
    "ML": {
      "accuracy": 0.66,
      "precision": 1.0,
      "recall": 0.32,
      "f1": 0.4848,
      "fpr": 0.0,
      "fnr": 0.68,
      "confusion_matrix": {"tp": 8, "tn": 25, "fp": 0, "fn": 17},
      "avg_latency_ms": 80.74
    },
    "HYD": {
      "accuracy": 0.66,
      "precision": 1.0,
      "recall": 0.32,
      "f1": 0.4848,
      "fpr": 0.0,
      "fnr": 0.68,
      "confusion_matrix": {"tp": 8, "tn": 25, "fp": 0, "fn": 17},
      "avg_latency_ms": 61.43,
      "note": "Identical to ML — quantum provider excluded"
    },
    "QML_local": {
      "accuracy": 0.60,
      "precision": 1.0,
      "recall": 0.20,
      "f1": 0.3333,
      "fpr": 0.0,
      "fnr": 0.80,
      "confusion_matrix": {"tp": 5, "tn": 25, "fp": 0, "fn": 20},
      "avg_latency_ms": 29.86,
      "note": "Measures rule-engine only — QSVM unavailable"
    },
    "QML_aer": {
      "accuracy": 0.60,
      "precision": 1.0,
      "recall": 0.20,
      "f1": 0.3333,
      "fpr": 0.0,
      "fnr": 0.80,
      "confusion_matrix": {"tp": 5, "tn": 25, "fp": 0, "fn": 20},
      "avg_latency_ms": 27.76,
      "note": "Identical to QML_local — same model, same fallback"
    },
    "QML_pennylane": {
      "accuracy": 0.60,
      "precision": 1.0,
      "recall": 0.20,
      "f1": 0.3333,
      "fpr": 0.0,
      "fnr": 0.80,
      "confusion_matrix": {"tp": 5, "tn": 25, "fp": 0, "fn": 20},
      "avg_latency_ms": 27.71,
      "note": "Identical — PennyLane SWAP test never reached due to model gap"
    }
  },
  "verdict": "PARTIAL",
  "key_correction": "QML metrics reflect rule-engine performance in QML API mode, not QSVM performance. QSVM never executes in any production mode."
}
```

---

**Audit Complete.** All findings based solely on inspection of experiment artifacts in `research/experiments/quantum_prompt_detection_50/`. No code modifications made.