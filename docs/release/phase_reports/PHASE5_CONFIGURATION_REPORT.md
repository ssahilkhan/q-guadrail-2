# PHASE 5: Configuration Report

## Scope

Documents the configuration surface exposed to external developers (`FrameworkConfig`, `MLConfig`, `QuantumConfig`, prompt-security configuration, quantum configuration), how it is sourced, and how it generalizes beyond the original application.

## Configuration Classes (public)

All three are importable from the top-level package and were instantiated successfully in a clean venv:

```python
from q_guardian import FrameworkConfig, MLConfig, QuantumConfig
FrameworkConfig()   # OK
MLConfig()          # OK
QuantumConfig()     # OK
```

### `FrameworkConfig` (`q_guardian/config/FrameworkConfig.py`)

Aggregated framework configuration with environment awareness and production validation. Public helpers:
- `is_production_environment()` — detects production mode.
- `validate_secret_key()` — rejects default/placeholder production secrets.

### `MLConfig` (`q_guardian/config/ml.py`)

Classical ML configuration (model selection, storage, feature pipeline parameters). Also re-exported via `q_guardian.ml.config.MLConfig`.

### `QuantumConfig` (`q_guardian/config/quantum.py`)

Quantum backend selection, model type, feature map/kernel/training settings. Also available as `q_guardian.quantum.config.QuantumConfig`, with additional granular configs:
`QuantumBackendConfig`, `QuantumFeatureMapConfig`, `QuantumTrainingConfig`, `QuantumFusionConfig`, `BayesianFusionConfig`.

### Prompt security configuration (`q_guardian/security/config.py`)

`PromptSecurityConfig` — limits, custom keywords, normalization/validation toggles.

## Sourcing and Generalization

- Configuration is environment-overridable (pydantic-settings / `python-dotenv` are base deps), so external deployments can configure without code changes.
- Quantum configuration is fully separable: the core framework does not require quantum deps to instantiate `QuantumConfig`.
- The original application's runtime pins live in `requirements-runtime.txt` (fastapi/uvicorn/pydantic/motor/mongo/ml stack) while the framework declares ranges in `pyproject.toml`; this separation lets external consumers pick their own versions.

## Verified

```
configs: FrameworkConfig MLConfig QuantumConfig
EXTENSION+CONFIG OK
```
(clean venv, wheel installed with `--no-deps`, no app stack present)

## Known Limitations

- `FrameworkConfig` defaults assume a service deployment (MongoDB-oriented fields via base deps). A pure-library user must provide their own settings for the parts they use.
- Production validation (`validate_secret_key`) is opinionated and intended for the service; external embedders bypass it by not invoking it.

## Remaining Issues

- No configuration-schema export (e.g., JSON schema) is documented for external tooling — **NOT VERIFIED** / recommendation.

## Verdict

**CONFIGURATION: PASS** — configuration classes are public, instantiable without optional deps, environment-overridable, and generalize beyond the original application.
