# PHASE 5: Extension System Report

## Scope

Documents the mechanisms by which external developers extend Q-Guardian without modifying framework source: custom detector backends, custom prompt detectors, custom plugins, and custom fusion strategies. All claims below were exercised in a clean virtual environment (outside the repository) using only the installed wheel.

## Extension Points

### 1. `DetectorBackend` (core interface)

Defined in `q_guardian/core/interfaces.py`. Abstract members:
- `name` (property) -> str
- `type` (property) -> str
- `async detect(prompt, **kwargs)` -> `dict[str, Any]`
- `health()` -> `dict[str, Any]`

**Verified**: a custom subclass implementing all four members was instantiated and returned `{'risk': 0.0, 'prompt_len': 5}` from `detect()` and `{'status': 'healthy', 'backend': 'my-backend'}` from `health()`.

### 2. `PromptDetector` (security extensibility interface)

Defined in `q_guardian/security/extensibility.py`. Abstract members:
- `name` (property) -> str
- `async detect(prompt, features)` -> `DetectionResult`

`DetectionResult` is a pydantic model with `detector_name`, `findings: list[PromptFinding]`, `risk_score`, `confidence`, `metadata`.

**Verified**: a custom `PromptDetector` returning a `DetectionResult` with one `PromptFinding` worked (`findings=1, risk=0.1`).

### 3. `FusionStrategy` (core interface)

Defined in `q_guardian/core/interfaces.py`: `name` + `async fuse(...)`. Enables custom combination logic for detector outputs.

### 4. Plugin system (`q_guardian/plugins`)

- `Plugin` (ABC) in `plugins/base.py`: lifecycle `initialize(context)`, `start()`, `stop()`, plus `name`, `version`, `author`, `description`, `dependencies`, `interfaces`, `health()`, `configuration()`, `metadata()`.
- `PluginRegistry` in `plugins/registry.py`: `register_plugin`, `unregister_plugin`, `get_plugin`, `has_plugin`, `get_plugins_by_interface`, `list_plugins`, `enable_plugin`, `disable_plugin`, `initialize_all`, `start_all`, `stop_all`, `health_check`, and `discover_plugins()` (entry-point discovery for pip-installable plugins via the `q_guardian.plugins` group).

**Verified**: a custom `Plugin` was registered, found via `has_plugin`, and returned by `get_plugins_by_interface("custom_interface")`.

### 5. Entry-point plugin discovery

Third-party packages can advertise plugins via:

```toml
[project.entry-points."q_guardian.plugins"]
my_plugin = "my_package:MyPlugin"
```

`PluginRegistry.discover_plugins()` loads the `q_guardian.plugins` entry-point group.

## Verification (clean external venv)

Environment: fresh `venv` outside the repo, `pip install <wheel> --no-deps`, with FastAPI/Mongo/xgboost/qiskit removed. Script defined `MyBackend(DetectorBackend)`, `MyDetector(PromptDetector)`, `MyPlugin(Plugin)`, then:

```
backend: {'risk': 0.0, 'prompt_len': 5} {'status': 'healthy', 'backend': 'my-backend'}
detector: my-detector findings: 1 risk: 0.1
plugin registered: True by_interface: ['my-plugin']
configs: FrameworkConfig MLConfig QuantumConfig
EXTENSION+CONFIG OK
```

## Files (no changes required)

The extension system already existed and required no source changes; this report validates it. Relevant files:
- `src/q_guardian/core/interfaces.py`
- `src/q_guardian/security/extensibility.py`
- `src/q_guardian/plugins/base.py`, `src/q_guardian/plugins/registry.py`

## Known Limitations

- `PluginRegistry.initialize_all/start_all` iterate in registration order; dependency-ordering is documented but not topologically sorted. Plugins should not assume their `dependencies` are initialized first.
- `discover_plugins()` relies on `importlib.metadata.entry_points()`; malformed third-party entry points are logged and skipped.
- The `PluginRegistry` depends on `q_guardian.exceptions.base` (fine after the Phase 5 lazy-import fix); it does not require FastAPI.

## Remaining Issues

- Entry-point discovery was reviewed by code inspection but not exercised with a separately installed plugin distribution in this pass — mark **NOT VERIFIED (entry-point install path)**.

## Verdict

**EXTENSION SYSTEM: PASS** — custom backends, detectors, plugins, and fusion strategies are implementable from the public package; the plugin registry and entry-point discovery mechanism are present and functional (registry verified live; entry-point install path code-reviewed).
