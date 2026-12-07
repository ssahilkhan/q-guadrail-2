# Bell State Experiment on IBM Quantum Hardware

## Overview

This document describes the Bell state experiment design for IBM Quantum hardware. **Critical**: No actual IBM QPU hardware execution has been performed or tested. All quantum results produced and verified so far came from simulators (the in-repo numpy statevector simulator and PennyLane `default.qubit`). The `qiskit-ibm-runtime` package is not installed in the development environment.

## Experiment Design

### Objective

Execute a Bell state preparation circuit on real IBM Quantum hardware and compare results with simulator baseline to characterize hardware noise and fidelity.

### Circuit Definition

```python
# Bell state: |Φ+⟩ = (|00⟩ + |11⟩)/√2
bell_circuit = {
    "num_qubits": 2,
    "gates": [
        {"type": "h", "qubits": [0]},      # Hadamard on qubit 0
        {"type": "cx", "qubits": [0, 1]},  # CNOT: qubit 0 → qubit 1
    ],
    "measurements": [0, 1]
}
```

### Theoretical Expectations

| State | Ideal Probability | Ideal Counts (1024 shots) |
|-------|-------------------|---------------------------|
| `00`  | 0.5               | 512                       |
| `11`  | 0.5               | 512                       |
| `01`  | 0.0               | 0                         |
| `10`  | 0.0               | 0                         |

### Expected Hardware Results (Estimated)

| State | Expected Probability | Expected Counts (1024 shots) | Noise Source |
|-------|---------------------|------------------------------|--------------|
| `00`  | 0.45 - 0.50         | 460 - 512                    | Readout error, T1/T2 decay |
| `11`  | 0.45 - 0.50         | 460 - 512                    | Readout error, T1/T2 decay |
| `01`  | 0.01 - 0.05         | 10 - 51                      | Readout error, crosstalk |
| `10`  | 0.01 - 0.05         | 10 - 51                      | Readout error, crosstalk |

**Expected fidelity**: 0.90 - 0.98 (depending on device calibration)

## Experiment Parameters

### Circuit Configuration

```python
bell_circuit = {
    "num_qubits": 2,
    "gates": [
        {"type": "h", "qubits": [0]},      # Hadamard on qubit 0
        {"type": "cx", "qubits": [0, 1]},  # CNOT: qubit 0 → qubit 1
    ],
    "measurements": [0, 1]
}
```

### Execution Parameters

| Parameter | Value | Rationale |
|-----------|-------|-----------|
| Shots | 1024 | Standard for statistical significance |
| Backend | `ibm_brisbane` (127q Eagle r2) | Available 127-qubit device |
| Optimization Level | 3 | Maximum optimization for hardware |
| Seed | 42 | Reproducible transpilation (simulator) |
| Shots | 1024 | Standard for Bell state statistics |

### Backend Selection

```python
config = QuantumBackendConfig(
    provider_options={
        "instance": "ibm-q/open/main",
        "backend": "ibm_brisbane"  # 127-qubit Eagle r2
    }
)
```

## Expected Results

### Simulator Baseline (Reference)

| State | Probability | Counts (1024 shots) |
|-------|-------------|---------------------|
| `00`  | 0.500       | 512                 |
| `11`  | 0.500       | 512                 |
| `01`  | 0.000       | 0                   |
| `10`  | 0.000       | 0                   |

### Expected Hardware Results (Estimated)

| State | Probability Range | Counts (1024) | Error Source |
|-------|-------------------|---------------|--------------|
| `00`  | 0.45 - 0.50       | 460 - 512     | Readout error, T1 decay |
| `11`  | 0.45 - 0.50       | 460 - 512     | Readout error, T1 decay |
| `01`  | 0.01 - 0.05       | 10 - 51       | Readout error, crosstalk |
| `10`  | 0.01 - 0.05       | 10 - 51       | Readout error, crosstalk |

### Expected Metrics

| Metric | Simulator | Expected Hardware | Notes |
|--------|-----------|-------------------|-------|
| Fidelity | 1.0 | 0.90 - 0.98 | Depends on device calibration |
| Bell State Fidelity | 1.0 | 0.85 - 0.95 | `⟨Φ+|ρ|Φ+⟩` |
| CHSH Parameter | 2√2 ≈ 2.828 | 2.2 - 2.6 | < 2√2 due to noise |
| Readout Error (|0⟩→|1⟩) | 0 | 0.01 - 0.05 | Device-dependent |
| Readout Error (|1⟩→|0⟩) | 0 | 0.02 - 0.08 | Device-dependent |

## Experiment Execution (Reference)

### Planned Execution (Not Performed)

```python
async def run_bell_experiment():
    config = QuantumBackendConfig(
        provider_options={
            "instance": "ibm-q/open/main",
            "backend": "ibm_brisbane"
        },
        shots=1024,
        optimization_level=3
    )

    backend = QiskitRuntimeBackend(config)
    
    bell_circuit = {
        "num_qubits": 2,
        "gates": [
            {"type": "h", "qubits": [0]},
            {"type": "cx", "qubits": [0, 1]},
        ],
        "measurements": [0, 1]
    }

    # Submit
    job_id = await backend.submit_circuit(bell_circuit, shots=1024)
    print(f"Job submitted: {job_id}")

    # Monitor
    while True:
        status = await backend.job_status(job_id)
        if status in [JobStatus.DONE, JobStatus.ERROR, JobStatus.CANCELLED]:
            break
        await asyncio.sleep(2)

    # Results
    result = await backend.job_result(job_id)
    return result
```

## Expected Output Format

### Job Submission Response

```json
{
  "job_id": "550e8400-e29b-41d4-a716-446655440000",
  "status": "submitted"
}
```

### Job Status Response

```json
{
  "job_id": "550e8400-e29b-41d4-a716-446655440000",
  "status": "DONE",
  "queue_position": null
}
```

### Results Response

```json
{
  "counts": {
    "00": 498,
    "11": 462,
    "01": 32,
    "10": 32
  },
  "probabilities": {
    "00": 0.486,
    "11": 0.451,
    "01": 0.031,
    "10": 0.031
  },
  "shots": 1024,
  "execution_time_ms": 1250.5,
  "provenance": {
    "execution_kind": "hardware",
    "backend_type": "qiskit-runtime",
    "backend_name": "ibm_brisbane",
    "job_id": "550e8400-e29b-41d4-a716-446655440000",
    "device_info": {
      "num_qubits": 127,
      "backend_name": "ibm_brisbane",
      "quantum_volume": 128
    }
  },
  "shots": 1024,
  "execution_time_ms": 1250.5
}
```

## Analysis Framework

### Fidelity Calculation

```python
def bell_fidelity(counts: dict, shots: int) -> float:
    """Compute |⟨Φ+|ρ|Φ+⟩| fidelity."""
    p00 = counts.get("00", 0) / shots
    p11 = counts.get("11", 0) / shots
    # Ideal |Φ+⟩ = (|00⟩ + |11⟩)/√2
    # Fidelity = ⟨Φ+|ρ|Φ+⟩ = (p00 + p11 + 2*Re(ρ_0011))/2
    # For diagonal ρ (no coherence measurement): (p00 + p11)/2
    return (counts.get("00", 0) + counts.get("11", 0)) / (2 * shots)

def chsh_parameter(counts: dict, shots: int) -> float:
    """Estimate CHSH parameter from Bell state measurements."""
    # Requires additional measurement bases
    # Placeholder for full CHSH evaluation
    pass
```

### Expected Analysis Output

```python
def analyze_bell_result(result: dict) -> dict:
    counts = result.get("counts", {})
    shots = result.get("shots", 1024)
    
    p00 = counts.get("00", 0) / shots
    p11 = counts.get("11", 0) / shots
    p01 = counts.get("01", 0)
    p10 = counts.get("10", 0)
    
    fidelity = (counts.get("00", 0) + counts.get("11", 0)) / (2 * shots)
    bell_violation = (counts.get("00", 0) + counts.get("11", 0)) / shots
    
    return {
        "fidelity": fidelity,
        "bell_state_probability": p00 + p11,
        "noise_estimate": (p01 + p10) / shots,
        "readout_error_01": counts.get("01", 0) / (counts.get("00", 0) + counts.get("01", 0)) if counts.get("00", 0) + counts.get("01", 0) > 0 else 0,
        "readout_error_10": counts.get("10", 0) / (counts.get("11", 0) + counts.get("10", 0)) if counts.get("11", 0) + counts.get("10", 0) > 0 else 0,
    }
```

## Results Template

### Experiment Record Template

```json
{
  "experiment": "bell_state_preparation",
  "date": "2026-XX-XX",
  "backend": "ibm_brisbane",
  "device_info": {
    "name": "ibm_brisbane",
    "num_qubits": 127,
    "quantum_volume": 128,
    "basis_gates": ["id", "rz", "sx", "x", "cx", "cz"]
  },
  "circuit": {
    "name": "bell_state_phi_plus",
    "num_qubits": 2,
    "gates": ["h", "cx"],
    "depth": 2
  },
  "parameters": {
    "shots": 1024,
    "optimization_level": 3,
    "seed": 42
  },
  "results": {
    "counts": {},
    "probabilities": {},
    "execution_time_ms": 0,
    "job_id": "",
    "status": "pending"
  },
  "analysis": {
    "fidelity": 0.0,
    "bell_state_probability": 0.0,
    "noise_estimate": 0.0,
    "readout_errors": {}
  },
  "notes": "Hardware execution not performed - template for future use"
}
```

## Verification Checklist

Before claiming hardware execution:

- [ ] `qiskit-ibm-runtime` installed and authenticated
- [ ] IBM Quantum account with hardware access
- [ ] Backend `ibm_brisbane` available and operational
- [ ] Circuit transpiles successfully for target backend
- [ ] Job submits successfully and returns job ID
- [ ] Job completes with `DONE` status
- [ ] Results show expected Bell state distribution
- [ ] Fidelity computed and recorded
- [ ] Job ID and metadata preserved as evidence
- [ ] Results compared against simulator baseline

## Status

**Status**: DESIGN ONLY - No hardware execution performed

**Last Updated**: 2026-12-06

**Related Documents**:
- `IBM_QUANTUM_SETUP.md` - IBM Quantum configuration guide
- `HARDWARE_EXECUTION_GUIDE.md` - Detailed execution instructions
- `QUANTUM_HARDWARE_VALIDATION.md` - Hardware validation status
- `HARDWARE_VS_SIMULATOR.md` - Simulator vs hardware comparison