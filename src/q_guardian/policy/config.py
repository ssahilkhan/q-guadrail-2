"""Configuration for the Advanced Policy Engine."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field, field_validator

from q_guardian.policy.enums import ConflictResolution, DSLFormat


class PolicyEngineConfig(BaseModel):
    """Configuration for the Advanced Policy Engine."""

    # Evaluation
    evaluation_timeout_seconds: float = 5.0
    # Action returned when a rule cannot be evaluated. Anything but "deny" is a deliberate choice.
    on_error_action: str = "deny"
    max_rules_per_policy: int = 1000
    max_nested_depth: int = 10
    enable_async: bool = Field(
        default=False,
        description="Reserved: the engine is synchronous; this flag changes nothing.",
    )

    # Conflict detection
    auto_detect_conflicts: bool = True
    default_conflict_resolution: ConflictResolution = ConflictResolution.PRIORITY
    allow_overlapping_rules: bool = True

    # Versioning
    enable_versioning: bool = True
    max_versions_per_policy: int = 50
    auto_snapshot_on_update: bool = True

    # Simulation
    enable_simulation: bool = True
    simulation_max_context_size: int = 10000

    # Persistence
    persist_to_file: bool = False
    storage_path: str = "policy_store.json"
    auto_save: bool = True

    # RBAC
    enable_rbac: bool = False
    default_role: str = "viewer"
    # Trusted bootstrap: user -> role, fixed at construction by the application owner. The only
    # way to seed roles; init_rbac() takes no arguments and the engine keeps a private copy.
    initial_roles: dict[str, str] = Field(default_factory=dict)

    # DSL adapters
    enabled_adapters: list[DSLFormat] = Field(
        default_factory=lambda: [DSLFormat.YAML, DSLFormat.JSON]
    )
    custom_adapter_modules: list[str] = Field(default_factory=list)

    @field_validator("custom_adapter_modules")
    @classmethod
    def _no_dynamic_modules(cls, value: list[str]) -> list[str]:
        # Importing modules named in configuration is arbitrary code execution; not supported.
        if value:
            msg = "custom_adapter_modules is not supported"
            raise ValueError(msg)
        return value

    # Composition
    enable_composition: bool = True
    max_inheritance_depth: int = 5

    # Logging
    log_evaluations: bool = True
    log_level: str = "INFO"

    # Custom settings
    custom: dict[str, Any] = Field(default_factory=dict)
