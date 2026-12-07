"""IBM Quantum integration: permission registration, authz and backend wiring.

These tests guard the least-privilege contract for the hardware execution
surface without contacting a provider or a physical QPU.
"""

from __future__ import annotations

from typing import Any

import pytest
from httpx import ASGITransport, AsyncClient

from q_guardian.api.v1.endpoints import ibm_quantum
from q_guardian.database.repositories.user_repository import ALLOWED_ROLES
from q_guardian.quantum.backends import (
    QiskitRuntimeBackend,
    get_backend_manager,
    reset_backend_manager,
)
from q_guardian.quantum.enums import QuantumBackendType
from q_guardian.security import auth, http_auth

pytestmark = pytest.mark.usefixtures("in_memory_token_blocklist")

IBM_PERMISSIONS = {
    "quantum:hardware:read",
    "quantum:hardware:execute",
    "quantum:hardware:monitor",
    "quantum:hardware:results",
    "quantum:hardware:history",
    "quantum:hardware:manage",
}

IBM_ROUTE_PATHS = {
    "/api/v1/ibm-quantum/credentials/save",
    "/api/v1/ibm-quantum/credentials/test-connection",
    "/api/v1/ibm-quantum/discover-backends",
    "/api/v1/ibm-quantum/submit-circuit",
    "/api/v1/ibm-quantum/job-status",
    "/api/v1/ibm-quantum/job-result",
    "/api/v1/ibm-quantum/job-cancel",
    "/api/v1/ibm-quantum/experiment-history",
}


async def _headers(*roles: str) -> dict[str, str]:
    token = await auth.get_jwt_service().create_access_token(
        {"sub": "ibm-tester", "roles": list(roles)}
    )
    return {"Authorization": f"Bearer {token}"}


async def _post(
    app: Any, path: str, headers: dict[str, str], payload: dict[str, Any]
) -> Any:
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        return await client.post(path, headers=headers, json=payload)


class _FakeBackend:
    """Minimal stand-in that never authenticates or contacts a provider."""

    def __init__(self) -> None:
        self.init_calls = 0

    def _try_init(self) -> None:
        self.init_calls += 1

    def is_available(self) -> bool:
        return True


class TestPermissionRegistration:
    def test_all_ibm_permissions_are_known(self) -> None:
        for permission in IBM_PERMISSIONS:
            assert permission in http_auth.PERMISSIONS, permission

    def test_manage_permission_is_declarable(self) -> None:
        # Registering the permission is what makes `import q_guardian.api` work.
        dependency = http_auth.require_permission("quantum:hardware:manage")
        assert getattr(dependency, "permission", None) == "quantum:hardware:manage"

    def test_role_grants_are_least_privilege(self) -> None:
        service = auth.AuthorizationService()
        operator = {p for p in IBM_PERMISSIONS if service.is_allowed(["operator"], p)}
        analyst = {p for p in IBM_PERMISSIONS if service.is_allowed(["analyst"], p)}
        viewer = {p for p in IBM_PERMISSIONS if service.is_allowed(["service"], p)}
        admin = {p for p in IBM_PERMISSIONS if service.is_allowed(["admin"], p)}

        assert operator == IBM_PERMISSIONS
        assert analyst == {"quantum:hardware:read", "quantum:hardware:results"}
        assert viewer == {"quantum:hardware:read"}
        assert admin == IBM_PERMISSIONS

    def test_roles_used_by_grants_are_known(self) -> None:
        for role in {"operator", "analyst", "service", "admin"}:
            assert role in ALLOWED_ROLES


class TestRouteSurface:
    def test_ibm_quantum_routes_are_mounted(self, app: Any) -> None:
        from fastapi.routing import iter_route_contexts

        paths = {context.path for context in iter_route_contexts(app.routes)}
        assert paths >= IBM_ROUTE_PATHS

    def test_api_imports_and_builds(self) -> None:
        from q_guardian.api import app as app_module

        assert app_module.create_app() is not None


class TestCredentialsAuthorization:
    async def test_operator_is_allowed_and_token_is_not_echoed(
        self, app: Any, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        fake = _FakeBackend()
        stored: list[str] = []
        monkeypatch.setattr(ibm_quantum, "_get_ibm_quantum_backend", lambda: fake)
        monkeypatch.setattr(ibm_quantum, "_store_ibm_token", stored.append)

        response = await _post(
            app,
            "/api/v1/ibm-quantum/credentials/save",
            await _headers("operator"),
            {"token": "super-secret-token"},
        )

        assert response.status_code == 200
        assert stored == ["super-secret-token"]
        assert fake.init_calls >= 1
        assert "super-secret-token" not in response.text

    async def test_admin_is_allowed(
        self, app: Any, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setattr(
            ibm_quantum, "_get_ibm_quantum_backend", lambda: _FakeBackend()
        )
        monkeypatch.setattr(ibm_quantum, "_store_ibm_token", lambda _token: None)

        response = await _post(
            app,
            "/api/v1/ibm-quantum/credentials/save",
            await _headers("admin"),
            {"token": "token"},
        )
        assert response.status_code == 200

    async def test_analyst_is_denied(
        self, app: Any, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        stored: list[str] = []
        monkeypatch.setattr(ibm_quantum, "_store_ibm_token", stored.append)

        response = await _post(
            app,
            "/api/v1/ibm-quantum/credentials/save",
            await _headers("analyst"),
            {"token": "token"},
        )

        assert response.status_code == 403
        assert stored == []

    async def test_unauthenticated_is_rejected(
        self, app: Any, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        stored: list[str] = []
        monkeypatch.setattr(ibm_quantum, "_store_ibm_token", stored.append)

        response = await _post(
            app,
            "/api/v1/ibm-quantum/credentials/save",
            {},
            {"token": "token"},
        )

        assert response.status_code == 401
        assert stored == []

    async def test_empty_token_is_rejected(
        self, app: Any, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        stored: list[str] = []
        monkeypatch.setattr(
            ibm_quantum, "_get_ibm_quantum_backend", lambda: _FakeBackend()
        )
        monkeypatch.setattr(ibm_quantum, "_store_ibm_token", stored.append)

        response = await _post(
            app,
            "/api/v1/ibm-quantum/credentials/save",
            await _headers("operator"),
            {"token": "   "},
        )

        assert response.status_code == 400
        assert stored == []


class TestBackendWiring:
    def test_manager_is_process_wide_singleton(self) -> None:
        reset_backend_manager()
        try:
            assert get_backend_manager() is get_backend_manager()
        finally:
            reset_backend_manager()

    def test_manager_build_is_lazy(self, monkeypatch: pytest.MonkeyPatch) -> None:
        def explode(self: QiskitRuntimeBackend) -> None:
            raise AssertionError("provider must not be initialized on manager build")

        monkeypatch.setattr(QiskitRuntimeBackend, "_try_init", explode)
        reset_backend_manager()
        try:
            manager = get_backend_manager()
            assert manager.get_backend("qiskit-runtime") is None
        finally:
            reset_backend_manager()

    def test_endpoint_resolves_runtime_backend_without_authenticating(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.delenv("IBM_QUANTUM_TOKEN", raising=False)
        reset_backend_manager()
        try:
            backend = ibm_quantum._get_ibm_quantum_backend()
            assert isinstance(backend, QiskitRuntimeBackend)
            assert backend._config.backend_type == QuantumBackendType.QISKIT_RUNTIME
            assert get_backend_manager().get_backend("qiskit-runtime") is backend
        finally:
            reset_backend_manager()
