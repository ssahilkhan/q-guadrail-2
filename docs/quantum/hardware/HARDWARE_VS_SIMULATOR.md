# Hardware vs Simulator: Quantum Backend Comparison

## Overview

Q-Guardian supports multiple quantum backends ranging from pure simulators to real quantum hardware. Understanding the differences is critical for interpreting results and making appropriate backend selections.

**Critical Disclaimer**: No quantum hardware execution has been performed or tested in the development environment. All quantum results produced and verified so far came from simulators (the in-repo numpy statevector simulator and PennyLane `default.qubit`). Qiskit, Qiskit Aer and `qiskit-ibm-runtime` are not installed in the development environment.

## Backend Comparison Matrix

| Aspect | Local Simulator | Qiskit Aer | PennyLane | IBM Quantum Runtime |
|--------|-----------------|------------|-----------|---------------------|
| **Type** | Simulator | Simulator | Simulator | **Real Hardware** |
| **Execution** | Local CPU | Local CPU/GPU | Local CPU/GPU | IBM Quantum Cloud |
| **Noise Model** | None (ideal) | Configurable noise | Configurable noise | Real device noise |
| **Qubit Limit** | 24 (statevector) | 24+ (configurable) | 20+ (configurable) | Device-dependent (up to 133) |
| **Max Shots** | Unlimited | 65,536 | Configurable | Device-dependent (≤40,000) |
| **Latency** | ~1-50ms | ~10-500ms | ~10-200ms | 30s - 5min (queue + exec) |
| **Cost** | Free | Free | Free | IBM Quantum credits |
| **Reproducibility** | Exact (with seed) | Exact (with seed) | Exact (with seed) | Statistical only |
| **Queue Time** | None | None | None | Seconds to hours |
| **Cost** | Free | Free | Free | IBM Quantum credits |
| **Installation** | Built-in | `pip install -e ".[quantum]"` | `pip install -e ".[quantum-pennylane]"` | `pip install qiskit-ibm-runtime` |
| **Hardware Access** | No | No | No | **Yes** |

## Backend Selection Guide

### When to Use Each Backend

| Scenario | Recommended Backend |
|----------|---------------------|
| Development/Testing | `local-simulator` or `qiskit-aer` |
| CI/CD Pipeline | `local-simulator` (fastest) |
| Quantum Algorithm Development | `qiskit-aer` (with noise models) |
| PennyLane Integration | `pennylane` |
| **Production Scanning** | `local-simulator` (default) |
| **Research/Hardware Validation** | `qiskit-runtime` (opt-in) |
| **Quantum Advantage Research** | `qiskit-runtime` (with caveats) |

### Mode Selection

```python
# Classical only
result = await guardian.scan_prompt(prompt, mode="ml")

# Quantum only (requires quantum-capable model)
result = await guardian.scan_prompt(prompt, mode="qml", quantum_backend="local-simulator")

# Hybrid (recommended for production)
result = await guardian.scan_prompt(prompt, mode="hyd", quantum_backend="auto")

# Explicit hardware (requires quantum model)
result = await guardian.scan_prompt(
    prompt="...",
    mode="qml",
    quantum_backend="qiskit-runtime"  # Explicit hardware
)
```

## Execution Kind Reporting

Every scan result includes execution provenance to distinguish simulator from hardware:

```python
{
    "inference": {
        "providers": [
            {
                "provider_type": "quantum",
                "provider_id": "qsvm",
                "backend_id": "qiskit-runtime",
                "executed": true,
                "contributed": true,
                "provenance": {
                    "execution_kind": "hardware",  # or "simulated"
                    "is_hardware": true,
                    "backend_name": "ibm_brisbane",
                    "job_id": "550e8400-e29b-41d4-a716-446655440000"
                }
            }
        ],
        "mode": {
            "requested": "qml",
            "executed": "qml",
            "fulfilled": true
        }
    }
}
```

### Execution Kind Values

| Value | Meaning |
|-------|---------|
| `hardware` | Executed on real quantum hardware |
| `simulated` | Executed on classical simulator |
| `emulated` | Emulated via classical approximation |

## Simulator Validation

### Why Simulator Acceptance ≠ Hardware Readiness

| Simulator Property | Hardware Reality |
|-------------------|------------------|
| Noiseless execution | Real device noise (T1, T2, readout, crosstalk) |
| Infinite coherence | Finite T1/T2 (μs-ms) |
| Perfect gates | Gate errors (10⁻³ - 10⁻⁴) |
| Perfect measurement | Readout errors (1-10%) |
| Unlimited connectivity | Sparse coupling maps |
| Deterministic (with seed) | Probabilistic |
| Instant execution | Queue + execution time |

### Simulator Validation Checklist

Before claiming hardware readiness:

- [ ] Algorithm works on noiseless simulator
- [ ] Algorithm works with realistic noise model (Aer noise model)
- [ ] Circuit depth ≤ device coherence time / gate time
- [ ] Circuit width ≤ device qubit count
- [ ] Circuit respects device coupling map
- [ ] Gates decompose to device basis gates
- [ ] Error mitigation strategy defined
- [ ] Classical baseline established for comparison

## Hardware Execution Reality Check

### What "Hardware Execution" Actually Means

| Expectation | Reality |
|-------------|---------|
| "Runs on quantum computer" | Submits job to IBM cloud queue |
| "Runs on quantum processor" | Job queued, executed on dilution refrigerator |
| "Quantum advantage" | **Not demonstrated** - classical ML outperforms on tested benchmarks |
| "Quantum speedup" | Not demonstrated for any Q-Guardian task |
| "Real quantum results" | Noisy probabilistic samples |

### What "Simulator" Actually Means

| Expectation | Reality |
|-------------|---------|
| "Just a simulation" | Exact mathematical simulation of quantum mechanics |
| "Not real quantum" | Correctly implements quantum mechanics (within floating point) |
| "Not useful" | Essential for development, debugging, validation |
| "Fake results" | Correct quantum mechanical predictions (within numerical precision) |

## Decision Framework

### When to Use Simulators

```python
# Default for all production scans
mode = "ml"           # Classical only - fastest, most reliable
mode = "hyd"          # Hybrid - quantum if available, graceful degradation
quantum_backend = "local-simulator"  # Fast, deterministic
quantum_backend = "qiskit-aer"       # More realistic noise models
```

### When to Use Hardware (Opt-in Only)

```python
# Only when explicitly requested
quantum_backend = "qiskit-runtime"  # Requires explicit opt-in
mode = "qml"  # or "hyd"

# Requirements:
# - IBM Quantum account with hardware access
# - qiskit-ibm-runtime installed
# - Valid IBM Quantum credentials
# - Acceptance of queue times and costs
```

## Provenance Tracking

Every scan result includes complete execution provenance:

```json
{
  "inference": {
    "providers": [
      {
        "provider_type": "quantum",
        "provider_id": "qsvm",
        "backend_id": "qiskit-runtime",
        "executed": true,
        "contributed": true,
        "provenance": {
          "execution_kind": "hardware",
          "is_hardware": true,
          "backend_name": "ibm_brisbane",
          "job_id": "550e8400-e29b-41d4-a716-446655440000",
          "device_info": {
            "num_qubits": 127,
            "backend_name": "ibm_brisbane",
            "quantum_volume": 128
          }
        }
      }
    ],
    "mode": {
      "requested": "qml",
      "executed": "qml",
      "fulfilled": true
    }
  }
}
```

### Provenance Fields

| Field | Description |
|-------|-------------|
| `execution_kind` | `hardware` or `simulated` |
| `is_hardware` | Boolean: true only for real hardware |
| `backend_name` | IBM backend name (e.g., `ibm_brisbane`) |
| `job_id` | IBM Runtime job ID for traceability |
| `device_info` | Device specifications at execution time |

## Quantum Advantage: Not Demonstrated

### Current Status

| Benchmark | Classical ML | Quantum (QML) | Hybrid (HYD) | Winner |
|-----------|-------------|---------------|--------------|--------|
| AUROC (520 prompts) | 0.923 | 0.725 | 0.921 | **Classical** |
| Accuracy @ 0.5 | 0.827 | 0.690 | 0.819 | **Classical** |
| Recall @ 0.5 | 0.772 | 0.547 | 0.751 | **Classical** |
| FPR @ 0.5 | 0.104 | 0.130 | 0.095 | **Hybrid** |

### Key Findings

1. **Classical ML outperforms quantum** on all tested prompt injection benchmarks
2. **Hybrid matches but doesn't exceed** classical performance
3. **Quantum alone underperforms** classical by significant margin
3. **No quantum advantage demonstrated** for prompt injection detection

### What This Means

- **Production default**: Classical ML (`mode="ml"`, `campaign_model_v2`)
- **Quantum opt-in only**: For research, not production
- **No quantum advantage claimed**: All marketing materials must reflect this
- **Hardware execution**: Research tool, not production feature

## Summary: Simulator vs Hardware Decision Tree

```
Is this for production scanning?
    │
    ├─ Yes → Use mode="ml" (classical) or mode="hyd" with quantum_backend="auto"
    │         Default: local-simulator (fastest, most reliable)
    │
    └─ No (research/experimentation)
         │
         ├─ Need deterministic, fast iteration
         │    → local-simulator (fastest, exact with seed)
         │
         ├─ Need noise modeling
         │    → qiskit-aer with noise models
         │
         ├─ Need PennyLane features
         │    → pennylane simulator
         │
         └─ Hardware validation research
              │
              ├─ Explicit opt-in required
              │   quantum_backend="qiskit-runtime"
              │   mode="qml" or "hyd"
              │
              └─ Requirements:
                   - IBM Quantum account with hardware access
                   - qiskit-ibm-runtime installed
                   - Valid credentials in SecretManager
                   - Acceptance of queue times and costs
                   - No quantum advantage expected
```

## Summary

| Use Case | Backend | Mode | Quantum Backend |
|----------|---------|------|-----------------|
| **Production (default)** | `local-simulator` | `ml` or `hyd` | `auto` |
| **Development** | `local-simulator` | `ml` | N/A |
| **CI/CD** | `local-simulator` | `ml` | N/A |
| **Quantum Research** | `qiskit-aer` | `qml`/`hyd` | `qiskit-aer` |
| **Noise Research** | `qiskit-aer` (noise) | `qml` | `qiskit-aer` |
| **PennyLane Research** | `pennylane` | `qml` | `pennylane` |
| **Hardware Validation** | `qiskit-runtime` | `qml`/`hyd` | `qiskit-runtime` (opt-in) |

**Bottom Line**: Simulators are the production default. Hardware is an opt-in research feature with no demonstrated advantage for Q-Guardian's threat detection task.