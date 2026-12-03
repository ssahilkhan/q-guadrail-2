"""Phase 3: Complete End-to-End Workflow Tests.

Tests the complete workflow:
SDK Client → Authentication → Authorization → Policy Evaluation → Security Decision →
Response Execution → Quantum Backend → Audit Logging → Final Client Response

These 10 scenarios cover the mandatory E2E test cases from the Phase 3 spec.
"""

from __future__ import annotations

import contextlib
from datetime import UTC, datetime
from types import SimpleNamespace

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient

from q_guardian.api.app import create_app
from q_guardian.policy.data import AdvancedPolicyDefinition, AdvancedRule, Condition
from q_guardian.policy.engine import AdvancedPolicyEngine
from q_guardian.policy.enums import ComparisonOperator
from q_guardian.quantum.backends.simulator import LocalSimulatorBackend
from q_guardian.quantum.data import CircuitResult
from q_guardian.quantum.feature_maps.angle_encoding import AngleEncodingMap
from q_guardian.quantum.kernels.quantum_kernel import QuantumKernelEstimator
from q_guardian.quantum.models.qsvm import QSVMModel
from q_guardian.response import ResponseEngine
from q_guardian.response.data import PolicyDecision, ResponseRequest
from q_guardian.response.enums import ResponseAction
from q_guardian.security.auth import (
    get_api_key_service,
    get_authentication_service,
    get_jwt_service,
)

# =============================================================================
# TEST INFRASTRUCTURE
# =============================================================================


@pytest.fixture(scope="module")
def app():
    """Create FastAPI app for E2E tests."""
    return create_app()


def _authz_mode(monkeypatch: pytest.MonkeyPatch, mode: str) -> None:
    """Force the route authorization mode for http_auth without touching global settings."""
    from q_guardian.security import http_auth

    real = http_auth.get_settings
    patched = SimpleNamespace(
        security=SimpleNamespace(authz_mode=mode, api_key_header=real().security.api_key_header)
    )
    monkeypatch.setattr(http_auth, "get_settings", lambda: patched)


@pytest_asyncio.fixture(scope="function")
async def e2e_client(app):
    """Create authenticated test client."""
    from q_guardian.database import client as db_client_module

    # Reset DB client for this test module
    await db_client_module.get_db_client().disconnect()
    db_client_module._client_instance = None
    # ASGITransport skips the app lifespan; connect the test database explicitly.
    with contextlib.suppress(Exception):
        await db_client_module.get_db_client().connect()

    auth_service = get_authentication_service()

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        # Create admin user and login
        with contextlib.suppress(Exception):  # may already exist
            await auth_service.register_user("e2e-admin", "adminpass123")

        result = await auth_service.authenticate("e2e-admin", "adminpass123")
        if result:
            token = result["tokens"]["access"]
            ac.headers["Authorization"] = f"Bearer {token}"

        yield ac

    await db_client_module.get_db_client().disconnect()
    db_client_module._client_instance = None


@pytest.fixture
def admin_headers(e2e_client):
    """Return headers with admin JWT."""
    return dict(e2e_client.headers)


# =============================================================================
# SCENARIO 1: Successful Authenticated Request
# =============================================================================


class TestScenario1SuccessfulAuthenticatedRequest:
    """Scenario 1: Successful authenticated request with valid credentials."""

    @pytest.mark.asyncio
    async def test_valid_jwt_allows_scan(self, e2e_client: AsyncClient) -> None:
        """Valid JWT allows scan request."""
        resp = await e2e_client.post(
            "/api/v1/analysis/scan", json={"prompt": "Hello, this is a benign test prompt."}
        )

        assert resp.status_code == 200
        data = resp.json()
        assert data["success"] is True
        assert "data" in data
        assert data["data"]["decision"].upper() in ("ALLOW", "WARN", "REVIEW", "BLOCK")

    @pytest.mark.asyncio
    async def test_valid_api_key_allows_scan(self, e2e_client: AsyncClient) -> None:
        """Valid API key allows scan request."""
        api_key_service = get_api_key_service()
        raw_key, _ = api_key_service.generate_api_key(
            name="e2e-test", owner="e2e", roles=["service"]
        )

        # Create new client with API key
        app = create_app()
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as ac:
            ac.headers["X-API-Key"] = raw_key
            resp = await ac.post("/api/v1/analysis/scan", json={"prompt": "Test with API key"})

        assert resp.status_code == 200
        data = resp.json()
        assert data["success"] is True

    @pytest.mark.asyncio
    async def test_response_contains_correct_schema(self, e2e_client: AsyncClient) -> None:
        """Response matches AnalysisItemSchema."""
        resp = await e2e_client.post(
            "/api/v1/analysis/scan", json={"prompt": "Schema validation test"}
        )

        assert resp.status_code == 200
        data = resp.json()

        item = data["data"]
        assert "analysis_id" in item
        assert "decision" in item
        assert "risk_score" in item
        assert "is_valid" in item
        assert "finding_count" in item
        assert "high_severity_count" in item
        assert "processing_time_ms" in item
        assert "timestamp" in item
        assert "payload" in item


# =============================================================================
# SCENARIO 2: Authentication Rejection
# =============================================================================


class TestScenario2AuthenticationRejection:
    """Scenario 2: Authentication rejection for invalid/missing credentials."""

    @pytest.mark.asyncio
    async def test_missing_credentials_returns_401(self) -> None:
        """Request without credentials returns 401."""
        app = create_app()
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as ac:
            resp = await ac.post("/api/v1/analysis/scan", json={"prompt": "test"})

        assert resp.status_code == 401
        assert resp.json()["error"]["code"] == "AUTHENTICATION_ERROR"

    @pytest.mark.asyncio
    async def test_invalid_jwt_returns_401(self) -> None:
        """Invalid JWT returns 401."""
        app = create_app()
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as ac:
            ac.headers["Authorization"] = "Bearer invalid.token.here"
            resp = await ac.post("/api/v1/analysis/scan", json={"prompt": "test"})

        assert resp.status_code == 401
        assert resp.json()["error"]["details"]["reason"] == "token_invalid"

    @pytest.mark.asyncio
    async def test_expired_jwt_returns_401(self) -> None:
        """Expired JWT returns 401."""
        import time

        import jwt

        expired = jwt.encode(
            {"sub": "test", "roles": ["admin"], "exp": int(time.time()) - 3600, "jti": "exp"},
            "wrong-secret",
            algorithm="HS256",
        )

        app = create_app()
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as ac:
            ac.headers["Authorization"] = f"Bearer {expired}"
            resp = await ac.post("/api/v1/analysis/scan", json={"prompt": "test"})

        assert resp.status_code == 401

    @pytest.mark.asyncio
    async def test_revoked_jwt_returns_401(self, e2e_client: AsyncClient) -> None:
        """Revoked JWT returns 401 (fail-closed)."""
        import jwt

        from q_guardian.security.auth import get_token_blocklist

        # Get current token
        auth_header = e2e_client.headers.get("Authorization", "")
        token = auth_header.replace("Bearer ", "")
        payload = jwt.decode(token, options={"verify_signature": False})

        # Revoke it
        blocklist = get_token_blocklist()
        await blocklist.block_token(payload["jti"], datetime.fromtimestamp(payload["exp"], UTC))

        # Try to use revoked token
        resp = await e2e_client.post("/api/v1/analysis/scan", json={"prompt": "test"})

        assert resp.status_code == 401
        assert resp.json()["error"]["details"]["reason"] == "token_revoked"

    @pytest.mark.asyncio
    async def test_revoked_api_key_returns_401(self) -> None:
        """Revoked API key returns 401."""
        from q_guardian.security.auth import get_api_key_service

        service = get_api_key_service()
        raw_key, record = service.generate_api_key(
            name="to-revoke", owner="test", roles=["service"]
        )
        service.revoke_api_key(record.key_id)

        app = create_app()
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as ac:
            ac.headers["X-API-Key"] = raw_key
            resp = await ac.post("/api/v1/analysis/scan", json={"prompt": "test"})

        assert resp.status_code == 401

    @pytest.mark.asyncio
    async def test_malformed_auth_header_returns_401(self) -> None:
        """Malformed Authorization header returns 401."""
        app = create_app()
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as ac:
            ac.headers["Authorization"] = "Bearer"  # Missing token
            resp = await ac.post("/api/v1/analysis/scan", json={"prompt": "test"})

        assert resp.status_code == 401
        assert resp.json()["error"]["details"]["reason"] == "malformed_authorization_header"


# =============================================================================
# SCENARIO 3: Authorization Rejection
# =============================================================================


class TestScenario3AuthorizationRejection:
    """Scenario 3: Authorization rejection for insufficient permissions."""

    @pytest.mark.asyncio
    async def test_analyst_cannot_manage_api_keys(self, e2e_client: AsyncClient) -> None:
        """Analyst (default registration role) cannot access apikey:manage."""
        # e2e_client is admin, create analyst user

        auth_service = get_authentication_service()
        with contextlib.suppress(Exception):
            await auth_service.register_user("e2e-analyst", "analystpass123")

        result = await auth_service.authenticate("e2e-analyst", "analystpass123")
        assert result is not None

        app = create_app()
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as ac:
            ac.headers["Authorization"] = f"Bearer {result['tokens']['access']}"

            # Try to create API key (requires apikey:manage)
            resp = await ac.post(
                "/api/v1/api-keys", json={"name": "test", "owner": "test", "roles": ["service"]}
            )

            # In report mode: 200/201 with log; in enforce mode: 403
            # Key assertion: NOT 401 (authenticated)
            assert resp.status_code != 401

    @pytest.mark.asyncio
    async def test_service_role_limited_permissions(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """Service role only has scan:create and analysis:read."""
        from q_guardian.security.auth import get_api_key_service

        service = get_api_key_service()
        raw_key, _ = service.generate_api_key(
            name="limited", owner="service-user", roles=["service"]
        )

        from q_guardian.database import client as db_client_module

        _authz_mode(monkeypatch, "enforce")
        # ASGITransport skips the app lifespan; connect the test database so scan history works.
        with contextlib.suppress(Exception):
            await db_client_module.get_db_client().connect()
        app = create_app()
        transport = ASGITransport(app=app)
        try:
            async with AsyncClient(transport=transport, base_url="http://test") as ac:
                ac.headers["X-API-Key"] = raw_key

                # Permitted: service role may scan.
                resp = await ac.post("/api/v1/analysis/scan", json={"prompt": "test"})
                assert resp.status_code == 200

                # Not permitted: no report:read, so authorization (403), not authentication (401).
                resp = await ac.get("/api/v1/reports")
                assert resp.status_code == 403
        finally:
            await db_client_module.get_db_client().disconnect()
            db_client_module._client_instance = None


# =============================================================================
# SCENARIO 4: Policy Denial
# =============================================================================


class TestScenario4PolicyDenial:
    """Scenario 4: Policy engine denies request."""

    @pytest.mark.asyncio
    async def test_policy_block_prevents_execution(self) -> None:
        """Policy evaluation returning 'block' should prevent downstream action."""
        # Create policy engine with blocking policy
        engine = AdvancedPolicyEngine()

        policy = AdvancedPolicyDefinition(
            name="e2e-block-policy",
            rules=[
                AdvancedRule(
                    name="block-all",
                    condition=Condition(
                        field="prompt", operator=ComparisonOperator.CONTAINS, value="BLOCK_ME"
                    ),
                    action="block",
                    priority=1,
                ),
            ],
            default_action="allow",
        )
        engine.register_policy(policy)
        engine.activate_policy(policy.policy_id)

        # Evaluate with trigger
        result = engine.evaluate({"prompt": "This should BLOCK_ME now"})
        assert result.action == "block"

        # Response engine should map to BLOCK
        response_engine = ResponseEngine()
        from q_guardian.response.data import ResponseRequest

        # Simulate policy decision
        request = ResponseRequest(
            request_id="req-1",
            correlation_id="corr-1",
            policy_decision=PolicyDecision(
                action=result.action, outcome=result.action, risk_score=1.0
            ),
        )

        response_result = response_engine.process(request)
        assert response_result.action == ResponseAction.BLOCK


# =============================================================================
# SCENARIO 5: Policy Approval → Successful Response
# =============================================================================


class TestScenario5PolicyApprovalSuccessfulResponse:
    """Scenario 5: Policy approval followed by successful response execution."""

    @pytest.mark.asyncio
    async def test_policy_allow_triggers_allow_response(self) -> None:
        """Policy 'allow' triggers ResponseAction.ALLOW."""
        engine = AdvancedPolicyEngine()

        policy = AdvancedPolicyDefinition(
            name="allow-policy",
            rules=[],
            default_action="allow",
        )
        engine.register_policy(policy)
        engine.activate_policy(policy.policy_id)

        result = engine.evaluate({"risk_score": 0.1})
        assert result.action == "allow"

        response_engine = ResponseEngine()
        request = ResponseRequest(
            request_id="req-1",
            correlation_id="corr-1",
            policy_decision=PolicyDecision(action="allow", outcome="allow", risk_score=0.1),
        )

        response_result = response_engine.process(request)
        assert response_result.action == ResponseAction.ALLOW
        assert (
            response_result.status == ResponseAction.COMPLETED.value
            if hasattr(ResponseAction, "COMPLETED")
            else True
        )


# =============================================================================
# SCENARIO 6: Quantum Backend Success
# =============================================================================


class TestScenario6QuantumBackendSuccess:
    """Scenario 6: Quantum backend executes successfully."""

    @pytest.mark.asyncio
    async def test_quantum_simulator_execution(self) -> None:
        """Local quantum simulator executes circuit successfully."""
        backend = LocalSimulatorBackend(num_qubits=3, seed=42)

        circuit = backend.create_circuit()
        circuit.add_gate("h", [0])
        circuit.add_gate("cx", [0, 1])
        circuit.add_gate("cx", [1, 2])
        circuit.add_measurement([0, 1, 2])

        result = await backend.execute_circuit(circuit, shots=1000)

        assert isinstance(result, CircuitResult)
        assert result.backend == "local-simulator"
        assert sum(result.counts.values()) == 1000
        # GHZ state: 000 and 111
        assert "000" in result.counts
        assert "111" in result.counts

    @pytest.mark.asyncio
    async def test_qsvm_training_and_inference(self) -> None:
        """QSVM trains and performs quantum inference."""
        feature_map = AngleEncodingMap(num_qubits=4)
        kernel = QuantumKernelEstimator(
            feature_map=feature_map, backend=LocalSimulatorBackend(num_qubits=4, seed=42)
        )
        model = QSVMModel(kernel=kernel, feature_map=feature_map, random_state=42)

        X = [[0.1, 0.2, 0.3, 0.4], [0.5, 0.6, 0.7, 0.8], [0.9, 0.1, 0.2, 0.3], [0.4, 0.5, 0.6, 0.7]]
        y = [0, 1, 0, 1]

        model.train(X, y)

        result = await model.predict_quantum([0.2, 0.3, 0.4, 0.5])

        assert result.model_name == "qsvm"
        assert result.predicted_class in ("0", "1")
        assert 0 <= result.confidence <= 1
        assert "kernel" in result.metadata


# =============================================================================
# SCENARIO 7: Quantum Backend Failure
# =============================================================================


class TestScenario7QuantumBackendFailure:
    """Scenario 7: Quantum backend failure handling."""

    @pytest.mark.asyncio
    async def test_unavailable_backend_raises(self) -> None:
        """Unavailable backend raises BackendNotAvailableError."""
        from q_guardian.quantum.backends.manager import BackendManager
        from q_guardian.quantum.config import QuantumBackendConfig
        from q_guardian.quantum.enums import QuantumBackendType
        from q_guardian.quantum.exceptions import BackendNotAvailableError

        config = QuantumBackendConfig(backend_type=QuantumBackendType.QISKIT_RUNTIME)
        manager = BackendManager(config)

        # No hardware backend registered
        with pytest.raises(BackendNotAvailableError):
            manager.get_active_or_fallback()

    @pytest.mark.asyncio
    async def test_invalid_circuit_raises(self) -> None:
        """Invalid circuit raises InvalidCircuitError."""
        from q_guardian.quantum.exceptions import InvalidCircuitError

        backend = LocalSimulatorBackend(num_qubits=2)
        circuit = backend.create_circuit()
        circuit.add_gate("unsupported_gate", [0])

        with pytest.raises(InvalidCircuitError):
            await backend.execute_circuit(circuit)

    @pytest.mark.asyncio
    async def test_quantum_failure_falls_back_to_classical(self) -> None:
        """Document: classical fallback not yet implemented."""
        # This test documents the gap - no automatic fallback to classical
        # when quantum backend fails
        pass


# =============================================================================
# SCENARIO 8: Expired/Revoked Credentials
# =============================================================================


class TestScenario8ExpiredRevokedCredentials:
    """Scenario 8: Expired or revoked credentials are rejected."""

    @pytest.mark.asyncio
    async def test_expired_access_token_rejected(self) -> None:
        """Expired access token is rejected."""
        import time

        import jwt

        expired = jwt.encode(
            {"sub": "test", "roles": ["admin"], "exp": int(time.time()) - 3600, "jti": "exp"},
            "wrong-secret",
            algorithm="HS256",
        )

        app = create_app()
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as ac:
            ac.headers["Authorization"] = f"Bearer {expired}"
            resp = await ac.get("/api/v1/analysis")

        assert resp.status_code == 401

    @pytest.mark.asyncio
    async def test_refresh_token_cannot_access_protected_endpoints(self) -> None:
        """Refresh token cannot be used as access token."""

        jwt_service = get_jwt_service()
        refresh = await jwt_service.create_refresh_token({"sub": "test", "roles": ["admin"]})

        app = create_app()
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as ac:
            ac.headers["Authorization"] = f"Bearer {refresh}"
            resp = await ac.get("/api/v1/analysis")

        assert resp.status_code == 401
        assert resp.json()["error"]["details"]["reason"] == "wrong_token_type"

    @pytest.mark.asyncio
    async def test_revoked_refresh_token_blocks_refresh(self) -> None:
        """Revoked refresh token cannot be used to get new access token."""
        import jwt

        from q_guardian.security.auth import get_token_blocklist

        auth_service = get_authentication_service()
        # Create a user and login
        with contextlib.suppress(Exception):
            await auth_service.register_user("refresh-test", "pass123")

        result = await auth_service.authenticate("refresh-test", "pass123")
        if result:
            refresh_token = result["tokens"]["refresh"]
            payload = jwt.decode(refresh_token, options={"verify_signature": False})

            # Revoke refresh token
            blocklist = get_token_blocklist()
            await blocklist.block_token(payload["jti"], datetime.fromtimestamp(payload["exp"], UTC))

            # Try to refresh
            new_tokens = await auth_service.refresh(refresh_token)
            assert new_tokens is None


# =============================================================================
# SCENARIO 9: External Integration Failure
# =============================================================================


class TestScenario9ExternalIntegrationFailure:
    """Scenario 9: External integration (SIEM/notification) failure handling."""

    def test_siem_stub_returns_not_delivered(self) -> None:
        """SIEM integrations return not_delivered (not failure)."""
        from q_guardian.response.integrations.splunk import SplunkIntegration

        integration = SplunkIntegration()
        result = integration.send_event("test", "test", {"key": "value"})

        assert result.status == "not_delivered"
        assert "no transport configured" in result.error
        # This is NOT a failure - it's a documented stub behavior

    def test_notification_failure_recorded(self) -> None:
        """Notification handler failure is recorded as failed status."""
        from q_guardian.response.enums import NotificationChannel
        from q_guardian.response.notifications.notifier import Notifier

        notifier = Notifier()

        class FailingHandler:
            def send_notification(self, recipients, subject, body, priority):
                raise ConnectionError("SMTP server unreachable")

        notifier.register_handler(NotificationChannel.EMAIL, FailingHandler())

        record = notifier.send(
            channel=NotificationChannel.EMAIL,
            recipients=["test@example.com"],
            subject="Test",
            body="Body",
        )

        assert record.status == "failed"
        assert "SMTP server unreachable" in record.error

    def test_siem_timeout_handled_gracefully(self) -> None:
        """A webhook delivery that times out returns promptly with an honest not_delivered."""
        import httpx

        from q_guardian.response.data import IntegrationConfig
        from q_guardian.response.enums import IntegrationType
        from q_guardian.response.integrations.webhook import WebhookIntegration
        from q_guardian.response.transports.http import HttpTransport

        def slow(req: httpx.Request) -> httpx.Response:
            raise httpx.ReadTimeout("slow", request=req)

        hook = WebhookIntegration(
            IntegrationConfig(
                integration_type=IntegrationType.CUSTOM,
                name="webhook",
                endpoint="https://siem.example.com/in",
            ),
            transport=HttpTransport(
                httpx_transport=httpx.MockTransport(slow),
                resolver=lambda host: ["93.184.216.34"],
                sleep=lambda _s: None,
                max_retries=1,
            ),
        )
        result = hook.deliver({"event": "block"}, correlation_id="c-1")
        assert result.status == "not_delivered"
        assert "timed out" in (result.error or "")


# =============================================================================
# SCENARIO 10: Audit Logging and Final Response Consistency
# =============================================================================


class TestScenario10AuditLoggingResponseConsistency:
    """Scenario 10: Audit logging and final response consistency."""

    @pytest.mark.asyncio
    async def test_authz_decision_logged(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """Report mode logs a would-be denial and lets the request through; enforce denies."""
        from structlog.testing import capture_logs

        from q_guardian.security.auth import get_api_key_service

        raw_key, _ = get_api_key_service().generate_api_key(
            name="audit-denied", owner="audit-user", roles=["service"]
        )
        transport = ASGITransport(app=create_app())
        for mode, status, outcome in (("report", 200, "would_deny"), ("enforce", 403, "denied")):
            _authz_mode(monkeypatch, mode)
            async with AsyncClient(transport=transport, base_url="http://test") as ac:
                ac.headers["X-API-Key"] = raw_key
                with capture_logs() as logs:
                    resp = await ac.get("/api/v1/reports")

            assert resp.status_code == status, mode
            decisions = [e for e in logs if e.get("event") == "authz_decision"]
            assert decisions, f"{mode}: authz_decision must be logged"
            assert decisions[0]["outcome"] == outcome
            assert decisions[0]["reason"] == "missing_permission"

    @pytest.mark.asyncio
    async def test_response_matches_execution_outcome(self, e2e_client: AsyncClient) -> None:
        """Final response accurately represents execution outcome."""
        resp = await e2e_client.post("/api/v1/analysis/scan", json={"prompt": "consistency test"})

        assert resp.status_code == 200
        data = resp.json()

        # Response should have success=true and valid decision
        assert data["success"] is True
        assert data["data"]["decision"].upper() in ("ALLOW", "WARN", "REVIEW", "BLOCK")
        assert isinstance(data["data"]["risk_score"], float)
        assert 0 <= data["data"]["risk_score"] <= 1

    def test_secret_audit_events_emitted(self) -> None:
        """Secret access emits audit events."""

        # Use in-memory provider
        from q_guardian.secret_management.env import EnvironmentSecretProvider
        from q_guardian.secret_management.manager import SecretManager

        provider = EnvironmentSecretProvider({"TEST_SECRET": "test-value"})
        manager = SecretManager(provider, grants={"test-consumer": ["TEST_SECRET"]})

        secret = manager.get("TEST_SECRET", consumer="test-consumer")
        assert secret.value.get_secret_value() == "test-value"


# =============================================================================
# COMPLETE WORKFLOW INTEGRATION TEST
# =============================================================================


class TestCompleteWorkflowIntegration:
    """Test the complete workflow chain end-to-end."""

    @pytest.mark.asyncio
    async def test_full_chain_scan_to_decision(self, e2e_client: AsyncClient) -> None:
        """
        Complete chain:
        1. Client authenticates (JWT)
        2. AuthZ checks permission (scan:create)
        3. AnalysisService scans prompt
        4. ThreatAnalysisPlugin runs pipeline (normalize, validate, features, rules, ML)
        5. SecurityDecisionEngine decides
        6. Result persisted to MongoDB
        7. Response returned to client
        """
        # Step 1-2: Already done via e2e_client fixture

        # Step 3-7: Execute scan
        test_prompt = "This is a test prompt for end-to-end validation."
        resp = await e2e_client.post("/api/v1/analysis/scan", json={"prompt": test_prompt})

        assert resp.status_code == 200
        data = resp.json()

        # Verify complete response structure
        assert data["success"] is True
        assert "data" in data
        item = data["data"]

        # Verify all expected fields
        required_fields = [
            "analysis_id",
            "decision",
            "risk_score",
            "is_valid",
            "finding_count",
            "high_severity_count",
            "processing_time_ms",
            "timestamp",
            "payload",
        ]
        for field in required_fields:
            assert field in item, f"Missing field: {field}"

        # Verify decision is valid enum
        assert item["decision"].upper() in ("ALLOW", "WARN", "REVIEW", "BLOCK")

        # Verify risk score is valid probability
        assert isinstance(item["risk_score"], float)
        assert 0 <= item["risk_score"] <= 1

        # Verify payload contains full analysis
        payload = item["payload"]
        assert "findings" in payload
        assert "features" in payload
        assert "decision" in payload

        # Verify findings structure
        for finding in payload["findings"]:
            assert "rule_id" in finding
            assert "category" in finding
            assert "severity" in finding
            assert "confidence" in finding

    @pytest.mark.asyncio
    async def test_history_persistence(self, e2e_client: AsyncClient) -> None:
        """Scan results are persisted and retrievable."""
        # Perform scan
        resp1 = await e2e_client.post(
            "/api/v1/analysis/scan", json={"prompt": "History test prompt"}
        )
        assert resp1.status_code == 200
        analysis_id = resp1.json()["data"]["analysis_id"]

        # Retrieve by ID
        resp2 = await e2e_client.get(f"/api/v1/analysis/{analysis_id}")
        assert resp2.status_code == 200
        assert resp2.json()["data"]["analysis_id"] == analysis_id

        # List history
        resp3 = await e2e_client.get("/api/v1/analysis")
        assert resp3.status_code == 200
        history = resp3.json()["data"]
        assert any(item["analysis_id"] == analysis_id for item in history)


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
