"""Route authorization: inventory, require_permission, AUTHZ_MODE and roles.

The expected matrix below is written out independently of the application so a
route that changes or loses its permission fails here.
"""

from __future__ import annotations

from typing import Any
from unittest.mock import MagicMock

import pytest
from fastapi import APIRouter, Depends, FastAPI
from fastapi.routing import APIRoute, iter_route_contexts
from httpx import ASGITransport, AsyncClient
from pydantic import ValidationError as PydanticValidationError

from q_guardian.config.settings import SecuritySettings, get_settings
from q_guardian.database.repositories.user_repository import (
    ALLOWED_ROLES,
    InMemoryUserRepository,
)
from q_guardian.exceptions.handlers import register_exception_handlers
from q_guardian.security import auth, http_auth

pytestmark = pytest.mark.usefixtures("in_memory_token_blocklist")

# (method, path) -> required permission
ROUTE_PERMISSIONS: dict[tuple[str, str], str] = {
    ("POST", "/api/v1/analysis/scan"): "scan:create",
    ("GET", "/api/v1/analysis"): "analysis:read",
    ("GET", "/api/v1/analysis/{analysis_id}"): "analysis:read",
    ("GET", "/api/v1/scans"): "evaluation:read",
    ("GET", "/api/v1/scans/{scan_id}"): "evaluation:read",
    ("POST", "/api/v1/scans"): "evaluation:create",
    ("GET", "/api/v1/datasets"): "dataset:read",
    ("GET", "/api/v1/datasets/auth-status"): "dataset:read",
    ("GET", "/api/v1/datasets/prepared"): "dataset:read",
    ("GET", "/api/v1/datasets/{dataset_id}"): "dataset:read",
    ("GET", "/api/v1/datasets/{dataset_id}/access"): "dataset:read",
    ("POST", "/api/v1/datasets/{dataset_id}/prepare"): "dataset:prepare",
    ("GET", "/api/v1/training"): "training:read",
    ("GET", "/api/v1/training/{name}"): "training:read",
    ("POST", "/api/v1/training"): "training:run",
    ("POST", "/api/v1/training/{name}/evaluate"): "training:evaluate",
    ("GET", "/api/v1/reports"): "report:read",
    ("GET", "/api/v1/reports/{report_id}/download"): "report:read",
    ("POST", "/api/v1/reports"): "report:create",
    ("GET", "/api/v1/analytics/summary"): "analytics:read",
    ("POST", "/api/v1/analytics/cross"): "analytics:read",
    ("GET", "/api/v1/console/rules"): "console:read",
    ("GET", "/api/v1/console/models"): "console:read",
    ("GET", "/api/v1/console/components"): "console:read",
    ("GET", "/api/v1/console/configuration"): "console:read",
    ("GET", "/api/v1/console/summary"): "console:read",
    ("GET", "/api/v1/console/observability"): "console:read",
    ("GET", "/api/v1/security/dashboard"): "console:read",
    ("GET", "/api/v1/console/research"): "console:read",
    ("GET", "/api/v1/system/version"): "system:read",
    ("GET", "/api/v1/system/status"): "system:read",
    ("POST", "/api/v1/api-keys"): "apikey:manage",
    ("GET", "/api/v1/api-keys"): "apikey:manage",
    ("GET", "/api/v1/api-keys/options"): "apikey:manage",
    ("GET", "/api/v1/api-keys/{key_id}"): "apikey:manage",
    ("POST", "/api/v1/api-keys/{key_id}/revoke"): "apikey:manage",
    ("POST", "/api/v1/api-keys/{key_id}/rotate"): "apikey:manage",
    # IBM Quantum hardware execution routes.
    ("POST", "/api/v1/ibm-quantum/credentials/save"): "quantum:hardware:manage",
    (
        "POST",
        "/api/v1/ibm-quantum/credentials/test-connection",
    ): "quantum:hardware:read",
    ("POST", "/api/v1/ibm-quantum/discover-backends"): "quantum:hardware:read",
    ("POST", "/api/v1/ibm-quantum/submit-circuit"): "quantum:hardware:execute",
    ("POST", "/api/v1/ibm-quantum/job-status"): "quantum:hardware:monitor",
    ("POST", "/api/v1/ibm-quantum/job-result"): "quantum:hardware:results",
    ("POST", "/api/v1/ibm-quantum/job-cancel"): "quantum:hardware:execute",
    ("POST", "/api/v1/ibm-quantum/experiment-history"): "quantum:hardware:history",
    # Quantum Lab (simulator-only) routes.
    ("GET", "/api/v1/quantum/overview"): "quantum:lab:read",
    ("POST", "/api/v1/quantum/circuits/build"): "quantum:lab:read",
    ("POST", "/api/v1/quantum/circuits/run"): "quantum:lab:run",
    ("POST", "/api/v1/quantum/compare"): "quantum:lab:run",
    ("GET", "/api/v1/quantum/experiments"): "quantum:lab:read",
    ("GET", "/api/v1/quantum/documents"): "quantum:lab:read",
}

# Routes that deliberately declare no permission.
UNGUARDED = {
    ("GET", "/"),
    ("GET", "/metrics"),
    ("GET", "/api/v1/health"),
    ("GET", "/api/v1/health/"),
    ("GET", "/api/v1/health/ready"),
    ("POST", "/api/v1/auth/login"),
    ("POST", "/api/v1/auth/refresh"),
    ("POST", "/api/v1/auth/register"),
    ("POST", "/api/v1/auth/logout"),  # authentication only
}

OPERATOR_ONLY = {
    "evaluation:create",
    "dataset:prepare",
    "training:run",
    "training:evaluate",
    # Hardware execution and administration are operator/admin capabilities;
    # analysts only observe (read/results) and service accounts only read.
    "quantum:hardware:execute",
    "quantum:hardware:monitor",
    "quantum:hardware:history",
    "quantum:hardware:manage",
}
SERVICE_PERMISSIONS = {"scan:create", "analysis:read", "quantum:hardware:read", "quantum:lab:read"}
ALL_PERMISSIONS = set(ROUTE_PERMISSIONS.values())


@pytest.fixture(autouse=True)
def _fresh_settings(monkeypatch: pytest.MonkeyPatch) -> Any:
    monkeypatch.delenv("AUTHZ_MODE", raising=False)
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


def _set_mode(monkeypatch: pytest.MonkeyPatch, mode: str) -> None:
    monkeypatch.setenv("AUTHZ_MODE", mode)
    get_settings.cache_clear()


def _declared(dependant: Any) -> list[str]:
    found = []
    for sub in dependant.dependencies:
        permission = getattr(sub.call, "permission", None)
        if permission:
            found.append(permission)
        found.extend(_declared(sub))
    return found


async def _headers(*roles: str) -> dict[str, str]:
    token = await auth.get_jwt_service().create_access_token(
        {"sub": "authz-tester", "roles": list(roles)}
    )
    return {"Authorization": f"Bearer {token}"}


async def _call(app: Any, method: str, path: str, headers: dict[str, str]) -> Any:
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        return await client.request(method, path, headers=headers)


class TestInventory:
    def test_every_route_declares_exactly_the_expected_permission(self, app: Any) -> None:
        actual: dict[tuple[str, str], list[str]] = {}
        for context in iter_route_contexts(app.routes):
            if not isinstance(context.original_route, APIRoute):
                continue
            for method in context.methods:
                actual[(method, context.path)] = _declared(context.dependant)
        expected = {key: [value] for key, value in ROUTE_PERMISSIONS.items()}
        expected.update({key: [] for key in UNGUARDED})
        assert actual == expected

    def test_validation_rejects_an_undeclared_route(self) -> None:
        app = FastAPI()
        router = APIRouter()
        router.add_api_route("/forgotten", lambda: None, methods=["GET"])
        app.include_router(router, prefix="/api/v1")
        with pytest.raises(RuntimeError, match="GET /api/v1/forgotten"):
            http_auth.validate_route_permissions(app)

    def test_validation_rejects_an_undeclared_websocket(self) -> None:
        app = FastAPI()

        async def stream() -> None:
            return None

        app.add_api_websocket_route("/api/v1/stream", stream)
        with pytest.raises(RuntimeError, match="/api/v1/stream"):
            http_auth.validate_route_permissions(app)

    def test_application_startup_runs_the_validation(self, monkeypatch: pytest.MonkeyPatch) -> None:
        from q_guardian.api import app as app_module

        original = app_module._register_routes

        def with_forgotten_route(app: FastAPI) -> None:
            original(app)
            app.add_api_route("/api/v1/forgotten", lambda: None, methods=["GET"])

        monkeypatch.setattr(app_module, "_register_routes", with_forgotten_route)
        with pytest.raises(RuntimeError, match="forgotten"):
            app_module.create_app()

    def test_unknown_permission_cannot_be_declared(self) -> None:
        with pytest.raises(ValueError, match="trainig:run"):
            http_auth.require_permission("trainig:run")


class TestMode:
    def test_default_mode_is_enforce(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.delenv("AUTHZ_MODE", raising=False)
        assert SecuritySettings(_env_file=None).authz_mode == "enforce"

    @pytest.mark.parametrize("value", ["", "off", "disabled", "Enforce ", "warn"])
    def test_invalid_mode_fails_startup(self, monkeypatch: pytest.MonkeyPatch, value: str) -> None:
        from q_guardian.api.app import create_app

        _set_mode(monkeypatch, value)
        with pytest.raises(PydanticValidationError, match="authz_mode"):
            create_app()

    async def test_report_mode_allows_and_logs_the_would_be_denial(
        self, app: Any, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        _set_mode(monkeypatch, "report")  # explicit diagnostic opt-in, no longer the default
        log = MagicMock()
        monkeypatch.setattr(http_auth, "logger", log)
        response = await _call(app, "GET", "/api/v1/system/version", await _headers("service"))
        assert response.status_code == 200
        log.warning.assert_called_once_with(
            "authz_decision",
            principal_id="jwt:authz-tester",
            permission="system:read",
            route="/api/v1/system/version",
            outcome="would_deny",
            reason="missing_permission",
            mode="report",
        )

    async def test_allowed_request_logs_no_denial(
        self, app: Any, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        log = MagicMock()
        monkeypatch.setattr(http_auth, "logger", log)
        response = await _call(app, "GET", "/api/v1/system/version", await _headers("analyst"))
        assert response.status_code == 200
        log.warning.assert_not_called()

    async def test_enforce_mode_returns_403(
        self, app: Any, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        _set_mode(monkeypatch, "enforce")
        log = MagicMock()
        monkeypatch.setattr(http_auth, "logger", log)
        response = await _call(app, "GET", "/api/v1/system/version", await _headers("service"))
        assert response.status_code == 403
        assert response.json()["error"]["code"] == "AUTHORIZATION_ERROR"
        assert log.warning.call_args.kwargs["outcome"] == "denied"
        assert log.warning.call_args.kwargs["mode"] == "enforce"

    async def test_enforce_mode_still_returns_401_without_credentials(
        self, app: Any, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        _set_mode(monkeypatch, "enforce")
        response = await _call(app, "GET", "/api/v1/system/version", {})
        assert response.status_code == 401

    @pytest.mark.parametrize(
        "path",
        [
            "/api/v1/scans",
            "/api/v1/training",
            "/api/v1/training/no-such-model/evaluate",
            "/api/v1/datasets/no-such-dataset/prepare",
        ],
    )
    async def test_enforce_mode_denies_analyst_execution_routes(
        self, app: Any, monkeypatch: pytest.MonkeyPatch, path: str
    ) -> None:
        _set_mode(monkeypatch, "enforce")
        response = await _call(app, "POST", path, await _headers("analyst"))
        assert response.status_code == 403

    @pytest.mark.parametrize("role", ["operator", "admin"])
    async def test_enforce_mode_lets_operator_and_admin_through(
        self, monkeypatch: pytest.MonkeyPatch, role: str
    ) -> None:
        # A stub handler proves the grant without executing real training.
        _set_mode(monkeypatch, "enforce")
        app = FastAPI()
        register_exception_handlers(app)
        for permission in sorted(OPERATOR_ONLY):
            app.add_api_route(
                f"/{permission}",
                lambda: "ran",
                methods=["POST"],
                dependencies=[Depends(http_auth.require_permission(permission))],
            )
        headers = await _headers(role)
        for permission in OPERATOR_ONLY:
            response = await _call(app, "POST", f"/{permission}", headers)
            assert response.status_code == 200, permission


class TestRoles:
    def _granted(self, role: str) -> set[str]:
        service = auth.AuthorizationService()
        return {p for p in ALL_PERMISSIONS if service.is_allowed([role], p)}

    def test_admin_holds_everything(self) -> None:
        assert self._granted("admin") == ALL_PERMISSIONS

    def test_operator_holds_every_route_permission(self) -> None:
        # Operator has all route permissions except apikey:manage (admin only)
        expected = set(ROUTE_PERMISSIONS.values()) - {"apikey:manage"}
        granted = self._granted("operator")
        assert granted == expected, f"Expected {expected}, got {granted}"
        assert not auth.AuthorizationService().is_allowed(["operator"], "apikey:manage")

    def test_analyst_cannot_execute_evaluation_training_or_preparation(self) -> None:
        # Analyst has all route permissions except OPERATOR_ONLY and apikey:manage
        expected = set(ROUTE_PERMISSIONS.values()) - OPERATOR_ONLY - {"apikey:manage"}
        granted = self._granted("analyst")
        assert granted == expected, f"Expected {expected}, got {granted}"

    def test_service_is_limited_to_scanning(self) -> None:
        assert self._granted("service") == SERVICE_PERMISSIONS

    def test_declarable_permissions_cover_the_matrix(self) -> None:
        assert ALL_PERMISSIONS | {"apikey:manage"} == http_auth.PERMISSIONS

    def test_operator_is_a_persistable_role(self) -> None:
        assert "operator" in ALLOWED_ROLES

    async def test_operator_role_survives_the_user_store(self) -> None:
        record = await InMemoryUserRepository().create_user("op", "hash", ["operator"])
        assert record["roles"] == ["operator"]


class TestNoSelfElevation:
    async def test_register_ignores_requested_roles(
        self, app: Any, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        repository = InMemoryUserRepository()
        monkeypatch.setattr(
            auth,
            "_authentication_service_instance",
            auth.AuthenticationService(jwt_service=auth.JWTService(), user_repository=repository),
        )
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            response = await client.post(
                "/api/v1/auth/register",
                json={
                    "username": "climber",
                    "password": "long-enough-password",
                    "roles": ["admin", "operator"],
                    "role": "admin",
                },
            )
        assert response.status_code == 201
        assert response.json()["data"]["roles"] == ["analyst"]
        record = await repository.get_by_username("climber")
        assert record is not None
        assert record["roles"] == ["analyst"]
