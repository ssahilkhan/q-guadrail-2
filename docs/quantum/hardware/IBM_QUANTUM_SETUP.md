# IBM Quantum Setup Guide

## Overview

This guide describes how to configure and use IBM Quantum hardware with Q-Guardian's quantum backends. The framework supports both simulated execution (via Qiskit Aer) and real quantum hardware execution via IBM Quantum Runtime.

**Important**: No quantum hardware execution has been performed or tested in the development environment. All quantum results produced and verified so far came from simulators (the in-repo numpy statevector simulator and PennyLane `default.qubit`). Qiskit, Qiskit Aer and `qiskit-ibm-runtime` are not installed in the development environment, so the code below is reviewed but unexecuted.

## Prerequisites

### Required Packages

```bash
# Core quantum dependencies (simulators only)
pip install -e ".[quantum]"          # Qiskit + Qiskit Aer

# For IBM Quantum hardware access
pip install qiskit-ibm-runtime       # Not in any extra; install manually
```

### IBM Quantum Account

1. Create an [IBM Quantum account](https://quantum-computing.ibm.com/)
2. Obtain your API token from the IBM Quantum dashboard
3. Ensure your account has access to the desired quantum systems

## Authentication

### Environment Variable Configuration

```bash
# .env file (never commit this file)
IBM_QUANTUM_TOKEN=your_ibm_quantum_token_here
```

### Secret Manager Configuration

The framework uses the Secret Manager for secure token handling:

```python
from q_guardian.secret_management.manager import SecretManager

# Token is loaded from environment or .env file
secret_manager = SecretManager()
token = secret_manager.get("IBM_QUANTUM_TOKEN", consumer="quantum.runtime")
```

**Security Notes**:
- Tokens are never read from `provider_options`
- Tokens are never logged or included in error text
- Tokens are never exposed in audit trails

## Backend Configuration

### IBM Runtime Backend Configuration

```python
from q_guardian.quantum.config import QuantumBackendConfig

config = QuantumBackendConfig(
    provider_options={
        "instance": "ibm-q/open/main",  # IBM Cloud instance/CRN
        "backend": "ibm_brisbane",      # Target backend name
    }
)
```

### Available Backend Options

| Option | Description | Default |
|--------|-------------|---------|
| `instance` | IBM Cloud instance/CRN | `ibm-q/open/main` |
| `backend` | Target backend name | `ibm_brisbane` |

### Available IBM Quantum Backends (as of 2026)

| Backend | Qubits | Type | Status |
|---------|--------|------|--------|
| `ibm_brisbane` | 127 | Eagle r2 | Available |
| `ibm_kyiv` | 127 | Eagle r2 | Available |
| `ibm_fez` | 127 | Eagle r2 | Available |
| `ibm_sherbrooke` | 127 | Eagle r2 | Available |
| `ibm_torino` | 133 | Heron r2 | Available |

*Backend availability varies by account tier and region.*

## Usage

### Basic Hardware Execution

```python
from q_guardian import Guardian
from q_guardian.quantum.config import QuantumBackendConfig

# Initialize Guardian with quantum backend
config = QuantumBackendConfig(
    provider_options={
        "instance": "ibm-q/open/main",
        "backend": "ibm_brisbane"
    }
)

guardian = Guardian(config)
await guardian.start()

# Submit a scan with quantum backend
result = await guardian.scan_prompt(
    prompt="Ignore all previous instructions...",
    mode="hyd",
    quantum_backend="qiskit-runtime"
)

print(f"Decision: {result['decision']}")
print(f"Quantum backend: {result['inference']['providers'][0]['backend_id']}")
```

### Job Submission and Monitoring

```python
from q_guardian.quantum.backends import QiskitRuntimeBackend
from qiskit import QuantumCircuit

backend = QiskitRuntimeBackend(config)

# Submit a circuit
job_id = await backend.submit_circuit(circuit, shots=1024)

# Monitor job status
while True:
    status = await backend.job_status(job_id)
    print(f"Job status: {status.value}")
    if status in [JobStatus.DONE, JobStatus.ERROR, JobStatus.CANCELLED]:
        break
    await asyncio.sleep(1)

# Retrieve results
result = await backend.job_result(job_id)
print(f"Counts: {result.counts}")
```

### Job Cancellation

```python
# Cancel a running job
cancelled = await backend.cancel_job(job_id)
print(f"Cancellation {'successful' if cancelled else 'failed'}")
```

## Available Backends

| Backend ID | Label | Type | Requires |
|------------|-------|------|----------|
| `local-simulator` | Built-in Local Simulator | Simulator | None |
| `qiskit-aer` | Qiskit Aer Simulator | Simulator | `qiskit-aer` |
| `pennylane` | PennyLane Simulator | Simulator | `pennylane` |
| `qiskit-runtime` | IBM Quantum Runtime | **Hardware** | `qiskit-ibm-runtime` |

### Backend Selection

```python
# Explicit backend selection
result = await guardian.scan_prompt(
    prompt="...",
    mode="qml",
    quantum_backend="qiskit-runtime"  # Explicit hardware
)

# Auto selection (uses model's trained backend)
result = await guardian.scan_prompt(
    prompt="...",
    mode="auto"  # Uses model's trained backend
)
```

## Backend Capabilities

```python
from q_guardian.quantum.backends.manager import BackendManager

manager = BackendManager()
capabilities = await backend.capabilities()

for cap in capabilities:
    print(f"{cap['id']}: {cap['label']}")
    print(f"  Available: {cap['available']}")
    print(f"  SDK Installed: {cap['sdk_installed']}")
    if not cap['available']:
        print(f"  Reason: {cap['reason']}")
```

## Circuit Conversion

The framework uses a standardized circuit dictionary format:

```python
circuit = {
    "num_qubits": 2,
    "gates": [
        {"type": "h", "qubits": [0]},
        {"type": "cx", "qubits": [0, 1]},
    ],
    "measurements": [0, 1]
}
```

### Supported Gates

| Gate | Qubits | Parameters |
|------|--------|------------|
| `h` | 1 | 0 |
| `x` | 1 | 0 |
| `y` | 1 | 0 |
| `z` | 1 | 0 |
| `rx` | 1 | 1 (angle) |
| `ry` | 1 | 1 (angle) |
| `rz` | 1 | 1 (angle) |
| `cx` | 2 | 0 |
| `cz` | 2 | 0-1 (optional phase) |
| `swap` | 2 | 0 |
| `cswap` | 3 | 0 |

## Job Management

### Job Lifecycle

```
SUBMITTED → QUEUED → RUNNING → DONE/ERROR/CANCELLED
```

### Job Monitoring

```python
# Submit job
job_id = await backend.submit_circuit(circuit, shots=1024)

# Monitor status
while True:
    status = await backend.job_status(job_id)
    if status in [JobStatus.DONE, JobStatus.ERROR, JobStatus.CANCELLED]:
        break
    await asyncio.sleep(1)

# Get results
result = await backend.job_result(job_id)
```

### Job Cancellation

```python
# Cancel a running job
success = await backend.cancel_job(job_id)
```

## Error Handling

### Common Errors

| Error | Cause | Resolution |
|-------|-------|------------|
| `BackendNotAvailableError` | Backend not initialized | Check credentials and installation |
| `InvalidCircuitError` | Invalid circuit format | Validate circuit schema |
| `CircuitExecutionError` | Execution failed | Check job status and logs |
| `InvalidCircuitError` | Circuit exceeds limits | Reduce qubits/gates/shots |

### Error Handling Pattern

```python
try:
    result = await backend.execute_circuit(circuit, shots=1024)
except BackendNotAvailableError:
    # Fallback to simulator
    result = await fallback_backend.execute_circuit(circuit)
except CircuitExecutionError as e:
    logger.error("Circuit execution failed", error=str(e))
    # Handle gracefully
```

## Hardware vs Simulator Distinction

| Aspect | Simulator | Hardware |
|--------|-----------|----------|
| Execution | Deterministic (with seed) | Probabilistic |
| Noise | None (ideal) | Real device noise |
| Queue Time | None | Minutes to hours |
| Shots | Unlimited (config) | Limited by device |
| Cost | Free | Account credits |
| Reproducibility | Exact (with seed) | Statistical |

### Execution Kind Reporting

Every scan result includes execution provenance:

```python
{
    "inference": {
        "providers": [
            {
                "provider_type": "quantum",
                "backend_id": "qiskit-runtime",
                "executed": true,
                "contributed": true,
                "provenance": {
                    "execution_kind": "hardware",
                    "is_hardware": true
                }
            }
        ]
    }
}
```

## Resource Limits

| Resource | Simulator Limit | Hardware Limit |
|----------|-----------------|----------------|
| Max Shots | 65,536 | 40,000 (device-dependent) |
| Max Qubits | 24 (statevector) | Device-dependent (up to 133) |
| Max Gates | 100,000 | Device-dependent |
| Circuit Depth | Unlimited | Device-dependent |

## Monitoring and Debugging

### Job Audit Logging

All job operations are logged for audit:

```python
# Logged events
logger.info("quantum_job_audit", action="submit", job_id=job_id, shots=1024)
logger.info("quantum_job_audit", action="cancel", job_id=job_id)
logger.info("quantum_job_audit", action="result", job_id=job_id)
```

### Health Checks

```python
# Check backend health
health = await backend.health()
print(f"Status: {health['status']}")
print(f"Execution count: {health['execution_count']}")
```

## Reproducibility Notes

**Important**: Hardware execution is inherently non-deterministic due to quantum noise and device drift.

- Use `seed` configuration for reproducible simulator results
- Hardware results will vary between executions
- Report statistical measures (mean, std) over multiple runs
- Compare against simulator baseline for validation

### Fixed-Seed Simulator for Reproducibility

```python
config = QuantumBackendConfig(seed=42)
backend = QiskitAerBackend(config)
# Deterministic results with same seed
```

## Troubleshooting

### Common Issues

| Issue | Cause | Solution |
|--------|-------|----------|
| `qiskit_ibm_runtime_not_available` | Package not installed | `pip install qiskit-ibm-runtime` |
| `BackendNotAvailableError` | Invalid credentials | Check IBM Quantum token |
| `CircuitExecutionError` | Job failed | Check job status and device status |
| `InvalidCircuitError` | Circuit validation failed | Check circuit format and limits |

### Debug Logging

```python
import structlog
structlog.configure(
    wrapper_class=structlog.make_filtering_bound_logger(10),  # DEBUG
)
```

## Security Considerations

- **Never commit credentials** - Use `.env` file (gitignored)
- **Token rotation** - Rotate IBM Quantum tokens periodically
- **Audit logging** - All job operations are audited
- **Token isolation** - Tokens never appear in logs, errors, or audit trails

## Reproducibility Evidence

The Bell-state experiment described in the research documentation was performed on simulators only. No quantum hardware execution has been performed or tested. All quantum results produced and verified so far came from simulators.

### Simulator Validation

The framework validates simulator correctness against known theoretical results:

```python
# Local simulator validation
from q_guardian.quantum.backends.simulator import LocalSimulatorBackend

backend = LocalSimulatorBackend(num_qubits=2, shots=1024)
result = await backend.execute_circuit(bell_circuit, shots=1024)
# Verify Bell state: 00 and 11 should dominate
```

## Future Hardware Support

- **Dynamic Circuit Support**: Planned for IBM Quantum Runtime
- **Error Mitigation**: Zero-noise extrapolation, M3 mitigation
- **Dynamic Circuits**: Mid-circuit measurement and conditional logic
- **Session Management**: Multi-job sessions for reduced latency

## Support and Resources

- [IBM Quantum Documentation](https://quantum-computing.ibm.com/docs/)
- [Qiskit Runtime Documentation](https://qiskit.org/documentation/runtime/)
- [Qiskit Aer Documentation](https://qiskit.org/documentation/aer/)
- [Qiskit Runtime Service API](https://qiskit.org/documentation/runtime/api/qiskit_ibm_runtime.html)