# Reproduction Instructions

## Environment Setup

### 1. Clone Repository at Published Commit
```bash
git clone https://github.com/ssahilkhan/q-guardian.git
cd q-guardian
git checkout 6b16a3b613e35ee5c07038d874fb8625123a47d7
```

### 2. Create Virtual Environment (Python 3.13)
```bash
python -m venv .venv
.venv\Scripts\activate  # Windows
# source .venv/bin/activate  # Linux/macOS

python -m pip install --upgrade pip
```

### 3. Install Dependencies
```bash
# Core + dev dependencies
pip install -e ".[dev]"

# Quantum dependencies (Qiskit Aer, PennyLane)
pip install -e ".[quantum-all]"
# Or pinned versions:
# pip install -r requirements-quantum.txt && pip install -e .
```

### 4. Verify Installation
```bash
python -c "
import qiskit; print('Qiskit:', qiskit.__version__)
import qiskit_aer; print('Aer:', qiskit_aer.__version__)
import pennylane; print('PennyLane:', pennylane.__version__)
from q_guardian.quantum.backends.simulator import LocalSimulatorBackend
from q_guardian.quantum.backends.qiskit_backend import QiskitAerBackend
from q_guardian.quantum.backends.pennylane_backend import PennyLaneBackend
print('All backends import OK')
"
```

---

## Database Setup

### Option A: Local MongoDB (used in experiment)
```bash
# Create data directory
mkdir mongodb_data_27017

# Start MongoDB on port 27017
# Windows:
"C:\Program Files\MongoDB\Server\9.0\bin\mongod.exe" --port 27017 --dbpath "D:\path\to\q-guardian\mongodb_data_27017"

# Linux/macOS:
mongod --port 27017 --dbpath ./mongodb_data_27017
```

### Option B: Docker
```bash
docker compose up -d mongo
# Sets MONGODB_URL=mongodb://mongo:27017 in container
```

---

## Environment Configuration

### Create `.env` file
```bash
cp .env.example .env
```

### Required modifications to `.env`:
```bash
# Generate secret key
python -c "import secrets; print(secrets.token_urlsafe(48))"
# Paste as SECRET_KEY

# Generate admin password hash
python -c "from q_guardian.security.auth import hash_password; print(hash_password('dev-password'))"
# Paste into AUTH_USERS:
# AUTH_USERS={"admin": {"password_hash": "$2b$12$...", "roles": ["admin"]}}

# MongoDB (if using local)
MONGODB_URL=mongodb://localhost:27017
```

---

## Start Application

### Backend (Terminal 1)
```bash
.venv\Scripts\activate
uvicorn src.q_guardian.main:app --host 0.0.0.0 --port 8000 --no-proxy-headers
```

### Verify Health
```bash
curl http://127.0.0.1:8000/api/v1/health
# Should return: {"status":"healthy","database":{"status":"healthy",...}}
```

### Frontend
Open http://127.0.0.1:8000/ui/ in browser
Login: admin / dev-password

---

## Run Experiment

### 1. Create Dataset
```bash
python create_dataset.py
# Creates PROMPT_DATASET_50.json and .csv in research/experiments/quantum_prompt_detection_50/
```

### 2. Run All Modes
```bash
python run_experiment.py
# Runs 50 prompts x 5 configurations = 250 API calls
# Saves results to research/experiments/quantum_prompt_detection_50/
```

### 3. Analyze Results
```bash
python analyze_results.py
# Generates metrics, confusion matrices, FP/FN analysis, and EXPERIMENT_REPORT.md
```

---

## Quantum Backend Testing

### Test All Backends
```bash
python -c "
import asyncio
from q_guardian.quantum.backends.simulator import LocalSimulatorBackend
from q_guardian.quantum.backends.qiskit_backend import QiskitAerBackend
from q_guardian.quantum.backends.pennylane_backend import PennyLaneBackend

async def test(be, name):
    circuit = {'num_qubits': 3, 'gates': [{'type': 'h', 'qubits': [0], 'params': []}], 'measurements': [0]}
    try:
        r = await be.execute_circuit(circuit, shots=10)
        print(f'{name}: OK - {r.counts}')
    except Exception as e:
        print(f'{name}: FAIL - {e}')

asyncio.run(test(LocalSimulatorBackend(num_qubits=3), 'Local'))
asyncio.run(test(QiskitAerBackend(), 'Aer'))
asyncio.run(test(PennyLaneBackend(), 'PennyLane'))
"
```

### Test QSVM Pipeline
```bash
python test_qsvm.py          # Local simulator QSVM
python test_qsvm_backends.py # All backends QSVM
python test_hybrid_quantum.py # Full HybridEvaluator with quantum
```

### Test Production Model
```bash
python test_production_model.py
# Shows quantum=false, no QSVM provider
```

---

## Expected Outputs

### Directory Structure
```
research/experiments/quantum_prompt_detection_50/
├── PROMPT_DATASET_50.json
├── PROMPT_DATASET_50.csv
├── CLASSICAL_RESULTS.json
├── HYBRID_RESULTS.json
├── QUANTUM_RESULTS_local.json
├── QUANTUM_RESULTS_aer.json
├── QUANTUM_RESULTS_pennylane.json
├── EXPERIMENT_METRICS.json
├── CONFUSION_MATRICES.json
├── FP_FN_ANALYSIS.json
├── CROSS_MODE_DIFFERENCES.json
├── EXPERIMENT_REPORT.md
├── QUANTUM_AVAILABILITY_INVESTIGATION.md
├── BACKEND_EXECUTION_EVIDENCE.md
└── REPRODUCTION_INSTRUCTIONS.md
```

### Key Metrics (Expected)
| Mode | Accuracy | Recall | F1 | Notes |
|---|---|---|---|---|
| ML | 0.66 | 0.32 | 0.48 | Classical production model |
| HYD | 0.66 | 0.32 | 0.48 | Falls back to ML (no QSVM) |
| QML (any) | 0.60 | 0.20 | 0.33 | Unavailable → REVIEW for all |

---

## Troubleshooting

### MongoDB Connection Failed
- Verify mongod is running on port 27017
- Check `netstat -ano | findstr 27017`
- Ensure `MONGODB_URL` in `.env` matches

### Backend Import Errors
- Reinstall quantum deps: `pip install -e ".[quantum-all]"`
- Check Python version is 3.12 or 3.13

### PennyLane SWAP Test Fails
- Known bug: PennyLaneBackend validates against configured qubits (5) not max (24)
- Workaround: Use Local or Aer backend for kernel evaluation

### Model Load Warnings
- sklearn version mismatch warnings are non-fatal
- XGBoost pickle warning is non-fatal

### Port 8000 in Use
- Kill existing: `taskkill /F /IM python.exe` (Windows)
- Or change PORT in `.env`

---

## Verification Checklist

After running experiment, verify:
- [ ] All 250 scans completed (50 prompts × 5 modes)
- [ ] ML mode: executed=ml, 4 providers
- [ ] HYD mode: executed=ml, 4 providers + qsvm excluded
- [ ] QML modes: executed=None, decision=review, qml_not_available
- [ ] EXPERIMENT_REPORT.md generated with metrics
- [ ] No prompts classified differently across ML/HYD (they're identical)
- [ ] Quantum backends tested and documented

---

## Notes

- Do not modify the published commit (6b16a3b)
- All experiment outputs go to `research/experiments/quantum_prompt_detection_50/`
- Production model (`campaign_model_v2`) is read-only
- To test with quantum model, retrain: `python -m scripts.qa.campaign.ml_experiment --quantum`