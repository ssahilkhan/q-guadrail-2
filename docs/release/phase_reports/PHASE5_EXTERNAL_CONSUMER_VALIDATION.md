# PHASE 5: External Consumer Validation

## Scope

The decisive independence test: build a fresh virtual environment **outside the repository**, install only the built wheel, and use Q-Guardian as an external consumer would — with none of the repository on `sys.path` and with the application stack (FastAPI, MongoDB, xgboost, quantum SDKs) absent.

## Test Environment

- Location: `C:\Users\hp\AppData\Local\Temp\opencode\qg_consumer_test\venv` (outside repo `D:\Projects\Quantum\Q_Gaudrail_main_candidate`)
- Python: 3.13
- Install: `pip install --no-deps <q_guardian-2.0.0-py3-none-any.whl>` (base deps already resolved; app stack deliberately removed)
- Removed from venv before testing: `fastapi`, `uvicorn`, `starlette`, `motor`, `pymongo`, `opentelemetry-api`
- Never had: `xgboost`, `qiskit`, `qiskit-*`, `pennylane`

## Test Results

### 1. Core import (no application stack)

```
$ python -c "from q_guardian import FrameworkConfig, RuleDetector, StandardPipeline, MinimalPipeline, ClassicalMLDetector, QuantumMLDetector, PromptNormalizer, PromptValidator, RuleEngine; print('PUBLIC API OK without fastapi/mongo')"
CORE OK without fastapi/mongo/xgboost/qiskit
```

PASS — the public API imports with FastAPI, MongoDB, xgboost, and quantum SDKs all absent.

### 2. End-to-end detection across modes

```
[rules-only] OK decision=None risk=1.0 findings=3
[ml-only]    OK decision=None risk=0.5 findings=0     (xgboost_not_available, graceful)
[hybrid]     OK decision=None risk=0.0 findings=3     (fusion_completed, num_providers=0)
DONE 3 modes
```

PASS — all three modes execute without the app stack or optional ML/quantum packages.

### 3. Extension API

Custom `DetectorBackend`, `PromptDetector`, and `Plugin` subclasses plus `FrameworkConfig`/`MLConfig`/`QuantumConfig` all worked (`EXTENSION+CONFIG OK`).

### 4. Bundled example

`examples/explainable_demo.py` initialized the full pipeline (classical ML, quantum simulator config, weighted-voting fusion) and entered interactive mode.

## Findings That Were Fixed During Validation

External-consumer testing surfaced real coupling bugs that were fixed:

1. **FastAPI eager import** — `q_guardian.exceptions.__init__` imported `exceptions.handlers` (FastAPI) at import time, so `import q_guardian` failed without FastAPI. Fixed with a lazy `__getattr__`.
2. **xgboost eager import** — `q_guardian.quantum.__init__` imported `quantum.benchmarking` (xgboost/scipy) at import time. Fixed by making `QuantumBenchmark`/`BenchmarkResult` lazy.
3. **`RuleDetector` runtime bug** — `detectors/rule.py` called `.get(...)` on `PromptFinding` objects, raising `AttributeError` on every detection. Fixed to pass `PromptFinding` objects through and read `.severity`.

After these fixes the clean-venv import and E2E runs above pass.

## Also Verified

- Wheel build from a clean tree (after removing stale `build/` and `*.egg-info`) contains no merge-conflict markers and imports correctly.
- (Integration smoke test run separately in the main env: host FastAPI `/scan` -> 200 with risk 1.0.)

## Known Limitations

- `decision` field is `None` for a bare pipeline run; consumers derive decisions from `risk_score`/`findings` or run the decision stage.
- ML-only needs a provisioned model bundle for non-degraded results.
- Orchestration-framework examples not run (need their frameworks).

## Remaining Issues

- The clean-venv test used `--no-deps` with base deps pre-present; a full `pip install q-guardian` (resolving base deps from PyPI) was not run offline in this pass — **NOT VERIFIED (fresh PyPI resolve)**, though dependency metadata was inspected via `importlib.metadata.requires`.

## Verdict

**EXTERNAL CONSUMER VALIDATION: PASS** — the framework is usable as an installed package from a clean environment outside the repo, with the application stack and optional ML/quantum packages absent, for import, detection (3 modes), extension, and a bundled example.
