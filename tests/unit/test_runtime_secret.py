"""F3: the IBM token comes only from SecretManager (grant quantum.runtime)."""

from __future__ import annotations

import sys
import types
from typing import Any

import pytest
from pydantic import SecretStr
from structlog.testing import capture_logs

from q_guardian.quantum.backends.manager import BackendManager
from q_guardian.quantum.backends.qiskit_backend import QiskitRuntimeBackend
from q_guardian.quantum.config import QuantumBackendConfig
from q_guardian.quantum.enums import QuantumBackendType
from q_guardian.secret_management.errors import SecretNotFoundError

TOKEN = "SENTINEL-ibm-token"


class FakeSecrets:
    def __init__(self, value: str | None = TOKEN) -> None:
        self.value = value
        self.requests: list[tuple[str, str]] = []

    def get(self, name: str, *, consumer: str) -> Any:
        self.requests.append((name, consumer))
        if self.value is None:
            raise SecretNotFoundError("missing")
        return types.SimpleNamespace(value=SecretStr(self.value))


@pytest.fixture
def service(monkeypatch: pytest.MonkeyPatch) -> list[dict[str, Any]]:
    seen: list[dict[str, Any]] = []

    class Service:
        def __init__(self, **kwargs: Any) -> None:
            seen.append(kwargs)

        def backend(self, name: str) -> Any:
            return types.SimpleNamespace(num_qubits=5)

    mod = types.ModuleType("qiskit_ibm_runtime")
    mod.QiskitRuntimeService = Service  # type: ignore[attr-defined]
    monkeypatch.setitem(sys.modules, "qiskit_ibm_runtime", mod)
    return seen


def test_token_resolved_via_secret_manager_with_runtime_grant(
    service: list[dict[str, Any]],
) -> None:
    secrets = FakeSecrets()
    backend = QiskitRuntimeBackend(secrets=secrets)  # type: ignore[arg-type]
    assert backend.is_available()
    assert secrets.requests == [("IBM_QUANTUM_TOKEN", "quantum.runtime")]
    assert service[0]["token"] == TOKEN


def test_provider_options_token_is_ignored(service: list[dict[str, Any]]) -> None:
    config = QuantumBackendConfig(provider_options={"token": "SENTINEL-from-options"})
    QiskitRuntimeBackend(config)
    assert "token" not in service[0]
    assert "SENTINEL" not in repr(service)


def test_missing_secret_means_unavailable_and_nothing_logged(
    service: list[dict[str, Any]],
) -> None:
    with capture_logs() as logs:
        backend = QiskitRuntimeBackend(secrets=FakeSecrets(None))  # type: ignore[arg-type]
    assert backend.is_available() is False and service == []
    assert any(e["event"] == "qiskit_runtime_init_error" for e in logs)


def test_token_never_in_dump_repr_or_health(service: list[dict[str, Any]]) -> None:
    backend = QiskitRuntimeBackend(secrets=FakeSecrets())  # type: ignore[arg-type]
    blob = repr(backend.backend_info.model_dump()) + repr(backend.health()) + repr(vars(backend))
    assert TOKEN not in blob


def test_manager_passes_secrets_to_runtime_backend(service: list[dict[str, Any]]) -> None:
    config = QuantumBackendConfig(backend_type=QuantumBackendType.QISKIT_RUNTIME)
    secrets = FakeSecrets()
    BackendManager(config, secrets).create_default_backend()  # type: ignore[arg-type]
    assert service[0]["token"] == TOKEN
