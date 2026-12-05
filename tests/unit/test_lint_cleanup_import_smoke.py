"""Import and runtime smoke tests for the lint/typing cleanup.

The cleanup moved type-only imports under ``if TYPE_CHECKING:``, removed unused
imports and re-wrapped code across many modules. These tests prove that every
touched module still imports, and that the few runtime behaviours the cleanup sat
next to (frozen secret dataclasses, audit-event serialisation, config validation,
the public ``C`` argument of ``QSVMModel``) are unchanged.
"""

from __future__ import annotations

import importlib
from dataclasses import asdict, fields
from datetime import UTC, datetime

import pytest
from pydantic import SecretStr, ValidationError

from q_guardian.quantum.config import QuantumBackendConfig
from q_guardian.secret_management.types import Secret, SecretAuditEvent

TOUCHED_MODULES = [
    "q_guardian.database.client",
    "q_guardian.database.repositories",
    "q_guardian.database.repositories.analysis_history",
    "q_guardian.datasets.base",
    "q_guardian.datasets.cicids2017",
    "q_guardian.datasets.ton_iot",
    "q_guardian.datasets.unsw_nb15",
    "q_guardian.quantum.backends.manager",
    "q_guardian.quantum.backends.pennylane_backend",
    "q_guardian.quantum.backends.simulator",
    "q_guardian.quantum.config",
    "q_guardian.quantum.evaluation.metrics",
    "q_guardian.quantum.feature_maps.amplitude_encoding",
    "q_guardian.quantum.kernels.composite_kernel",
    "q_guardian.quantum.models.qsvm",
    "q_guardian.quantum.models.vqc",
    "q_guardian.quantum.training.trainer",
    "q_guardian.schemas.product",
    "q_guardian.sdk.guardian",
    "q_guardian.secret_management.env",
    "q_guardian.secret_management.factory",
    "q_guardian.secret_management.manager",
    "q_guardian.secret_management.provider",
    "q_guardian.secret_management.types",
    "q_guardian.secret_management.wiring",
    "q_guardian.security.token_blocklist",
]


@pytest.mark.parametrize("module_name", TOUCHED_MODULES)
def test_touched_module_imports(module_name: str) -> None:
    assert importlib.import_module(module_name).__name__ == module_name


def test_secret_dataclass_still_validates_and_redacts() -> None:
    expires = datetime(2030, 1, 1, tzinfo=UTC)
    secret = Secret(name="db", value=SecretStr("hunter2"), version="3", expires_at=expires)

    assert secret.value.get_secret_value() == "hunter2"
    assert "hunter2" not in repr(secret)
    assert secret.expires_at == expires
    with pytest.raises(ValueError, match="timezone-aware"):
        Secret(name="db", value=SecretStr("x"), expires_at=datetime(2030, 1, 1))


def test_audit_event_serialises_without_resolving_annotations() -> None:
    """``log_audit_event`` calls ``asdict`` on this; it must not need runtime annotations."""
    stamp = datetime(2030, 1, 1, tzinfo=UTC)
    event = SecretAuditEvent(
        secret_name="db",
        consumer="api",
        provider="env",
        outcome="granted",
        cached=False,
        rotated=False,
        version=None,
        timestamp=stamp,
    )

    payload = asdict(event)

    assert payload["timestamp"] == stamp
    assert {f.name for f in fields(SecretAuditEvent)} == set(payload)


def test_quantum_config_noise_constraints_are_preserved() -> None:
    config = QuantumBackendConfig(noise_model="depolarizing", noise_depolarizing_prob=0.25)
    assert config.noise_model == "depolarizing"
    assert config.noise_depolarizing_prob == 0.25

    for field_name in (
        "noise_depolarizing_prob",
        "noise_bit_flip_prob",
        "noise_phase_flip_prob",
        "noise_amplitude_damping_prob",
    ):
        with pytest.raises(ValidationError):
            QuantumBackendConfig(**{field_name: 1.5})
        with pytest.raises(ValidationError):
            QuantumBackendConfig(**{field_name: -0.1})


def test_qsvm_public_c_argument_and_property_are_unchanged() -> None:
    from q_guardian.quantum.backends.simulator import LocalSimulatorBackend
    from q_guardian.quantum.feature_maps.angle_encoding import AngleEncodingMap
    from q_guardian.quantum.kernels.quantum_kernel import QuantumKernelEstimator
    from q_guardian.quantum.models.qsvm import QSVMModel

    feature_map = AngleEncodingMap(num_qubits=2)
    backend = LocalSimulatorBackend(num_qubits=2, seed=1)
    kernel = QuantumKernelEstimator(feature_map=feature_map, backend=backend)

    model = QSVMModel(kernel=kernel, feature_map=feature_map, C=2.5)

    assert model.C == 2.5
