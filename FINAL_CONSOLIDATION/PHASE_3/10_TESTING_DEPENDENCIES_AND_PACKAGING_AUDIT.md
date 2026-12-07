# Phase 3 — 10 Testing, Dependencies and Packaging Audit

Status: COMPLETE (read-only). No suite was executed (not required to discover functionality).

## 1. Packaging metadata

- `pyproject.toml`: name `q-guardian`, version **2.0.0**, requires-python **>=3.12**, src-layout, console script `q-guardian = q_guardian.cli:main`; package data includes `q_guardian/ui/static/**`.
- **No** `setup.py`, `setup.cfg`, `MANIFEST.in`, or poetry/uv lock committed.
- `.env.example` omits `IBM_QUANTUM_TOKEN` (documentation gap).

## 2. Version drift

- `pyproject.toml` / `__init__.__version__` = **2.0.0**.
- `CHANGELOG.md` newest entry = **1.1.0 (2026-08-06)**. 2.0.0 is unreleased in the changelog.

## 3. Dependencies

Declared (runtime/dev): fastapi, uvicorn, motor, pymongo, pydantic, bcrypt, pyjwt, scikit-learn, numpy, qiskit, qiskit-aer, pytest, etc. Optional extras: pennylane, xgboost.

**Undeclared but imported**: `qiskit_ibm_runtime` (hardware path), `sentence_transformers` (semantic features), `scipy` (VQC optimizer). `xgboost` is optional-but-effectively-required. Consequence: a clean install cannot run the IBM hardware path (import fails) nor VQC training.

## 4. Tests

- `tests/**` = **328 `.py` files**:
  - unit 187, integration 55, observability 25, security 16, frontend 14, response 13, e2e 5, manual 4, deployment 1, db_guard 2, fixtures 2, root 4.
- Markers (unit/integration/etc.) defined but **largely unused** — separation is by directory.
- Several suites require live MongoDB, Node, or the model bundle; pure `pytest tests` without services will partially fail/skip.
- `tests/unit/test_ibm_quantum_integration.py` is **untracked** (new).
- No test asserts a real IBM hardware job; IBM tests are mock/contract level.

## 5. CI / deployment config

- `.github/workflows/*`: unit/integration/security/frontend jobs; coverage gate ~80%.
- **CI Mongo port mismatch**: workflow targets `27018` while compose/app use `27017`.
- **Port conflict**: deployment uses `8000` (Docker/Makefile/render/settings) but `run.py` uses `8080`.
- `docker-compose.yml` publishes `8000:8000` and `127.0.0.1:27017:27017`; override composes republish `8792:8000` and `127.0.0.1:27118:27017`; prod publishes only Caddy 80/443.

## 6. Assessment

Packaging is modern (`pyproject` src-layout, console script, UI package data) but has three material correctness gaps for a clean environment: (1) undeclared deps (`qiskit_ibm_runtime`, `sentence_transformers`, `scipy`), (2) version/CHANGELOG drift, (3) CI/DB/port inconsistencies. None were modified in Phase 3.

Evidence: `test_inventory.csv`, `dependency_inventory.csv`.
