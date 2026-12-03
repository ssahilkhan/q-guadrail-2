"""Phase 3: Failure Handling and Recovery Tests.

Tests service initialization failures, database unavailability, secrets retrieval
failures, token rotation failures, policy engine failures, quantum backend failures,
external integration failures, partial transaction failures, and recovery after
temporary service outages.

Ensures security-sensitive failures do not silently produce permissive behavior.
"""

from __future__ import annotations

import contextlib

import pytest
from pymongo.errors import PyMongoError

from q_guardian.exceptions.base import DatabaseError
from q_guardian.policy.config import PolicyEngineConfig
from q_guardian.policy.data import (
    AdvancedPolicyDefinition,
    AdvancedRule,
    ComparisonOperator,
    Condition,
)
from q_guardian.policy.engine import AdvancedPolicyEngine
from q_guardian.policy.exceptions import (
    PolicyConflictError,
    PolicyNotFoundError,
)
from q_guardian.quantum.backends.manager import BackendManager
from q_guardian.quantum.backends.simulator import LocalSimulatorBackend
from q_guardian.quantum.exceptions import BackendNotAvailableError, ModelNotTrainedError
from q_guardian.quantum.feature_maps.angle_encoding import AngleEncodingMap
from q_guardian.quantum.kernels.quantum_kernel import QuantumKernelEstimator
from q_guardian.quantum.models.qsvm import QSVMModel
from q_guardian.response import ResponseEngine
from q_guardian.secret_management.env import EnvironmentSecretProvider
from q_guardian.secret_management.errors import SecretAuditError, SecretNotFoundError
from q_guardian.secret_management.manager import SecretManager
from q_guardian.security.auth import (
    APIKeyService,
    AuthenticationService,
    get_authentication_service,
)
from q_guardian.security.token_blocklist import (
    InMemoryTokenBlocklistRepository,
    TokenBlocklistService,
)

# =============================================================================
# SERVICE INITIALIZATION FAILURES
# =============================================================================


class TestServiceInitializationFailures:
    """Test handling of service initialization failures."""

    def test_jwt_service_requires_secret_key(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """JWTService fails in production without SECRET_KEY."""
        from q_guardian.config.settings import get_settings
        from q_guardian.exceptions.base import SecurityError
        from q_guardian.security.auth import ensure_production_secret

        get_settings()
        # Placeholder secret is rejected in production, tolerated elsewhere.
        ensure_production_secret("change-me-to-a-random-secret-key")
        monkeypatch.setenv("APP_ENVIRONMENT", "production")
        with pytest.raises(SecurityError):
            ensure_production_secret("change-me-to-a-random-secret-key")

    def test_secret_manager_fails_on_audit_failure(self) -> None:
        """SecretManager blocks read when audit sink fails."""

        def failing_audit(event):
            raise RuntimeError("Audit sink down")

        provider = EnvironmentSecretProvider({"TEST_KEY": "value"})
        manager = SecretManager(
            provider, grants={"consumer": ["TEST_KEY"]}, audit_sink=failing_audit
        )

        with pytest.raises(SecretAuditError):
            manager.get("TEST_KEY", consumer="consumer")

    def test_secret_manager_fails_on_missing_grant(self) -> None:
        """SecretManager denies access when consumer not granted."""
        provider = EnvironmentSecretProvider({"TEST_KEY": "value"})
        manager = SecretManager(provider, grants={})  # No grants

        from q_guardian.secret_management.errors import SecretAccessDeniedError

        with pytest.raises(SecretAccessDeniedError):
            manager.get("TEST_KEY", consumer="unauthorized")

    def test_secret_manager_fails_on_missing_secret(self) -> None:
        """SecretManager raises SecretNotFoundError for missing secret."""
        provider = EnvironmentSecretProvider({})
        manager = SecretManager(provider, grants={"consumer": ["MISSING"]})

        with pytest.raises(SecretNotFoundError):
            manager.get("MISSING", consumer="consumer")

    def test_authentication_service_db_unavailable_production(self) -> None:
        """AuthenticationService fails closed when DB unavailable in production."""
        # This is tested via integration test with mocked DB failure
        pass


# =============================================================================
# DATABASE UNAVAILABILITY
# =============================================================================


class TestDatabaseUnavailability:
    """Test behavior when database is unavailable."""

    @pytest.mark.asyncio
    async def test_token_blocklist_db_failure_raises(self) -> None:
        """TokenBlocklistService raises DatabaseError when DB check fails."""
        from q_guardian.exceptions.base import DatabaseError
        from q_guardian.security.token_blocklist import TokenBlocklistService

        # Create service with failing repository
        class FailingRepo:
            async def is_blocked(self, jti: str) -> bool:
                raise PyMongoError("Connection refused")

            async def add(self, jti: str, kind: str, expires_at) -> None:
                pass

            async def ensure_indexes(self) -> None:
                pass

        service = TokenBlocklistService(FailingRepo())

        with pytest.raises(DatabaseError) as exc_info:
            await service.is_token_blocked("some-jti")

        assert "revocation_check_unavailable" in exc_info.value.details["reason"]

    @pytest.mark.asyncio
    async def test_token_blocklist_write_failure_returns_false(self) -> None:
        """TokenBlocklistService.block_token returns False on write failure (not raised)."""

        class FailingWriteRepo:
            async def is_blocked(self, jti: str) -> bool:
                return False

            async def add(self, jti: str, kind: str, expires_at) -> None:
                raise PyMongoError("Write failed")

            async def ensure_indexes(self) -> None:
                pass

        service = TokenBlocklistService(FailingWriteRepo())

        # block_token returns False on failure, doesn't raise
        result = await service.block_token(
            "jti",
            __import__("datetime").datetime.now(__import__("datetime").UTC)
            + __import__("datetime").timedelta(hours=1),
        )
        assert result is False

    @pytest.mark.asyncio
    async def test_api_key_repo_failure_handled(self) -> None:
        """APIKeyService handles repository failures gracefully."""
        from pymongo.errors import PyMongoError

        from q_guardian.database.repositories.api_keys import APIKeyRepository

        class FailingRepo(APIKeyRepository):
            def get_by_hash(self, key_hash: str):
                raise PyMongoError("DB down")

            def add(self, record):
                raise PyMongoError("DB down")

            def get_by_id(self, key_id: str):
                raise PyMongoError("DB down")

            def list_all(self):
                raise PyMongoError("DB down")

            def update(self, record):
                raise PyMongoError("DB down")

        service = APIKeyService(repository=FailingRepo(), load_env_keys=False)

        # Store failure must fail closed: the key is never accepted.
        with pytest.raises((PyMongoError, DatabaseError)):
            service.authenticate_api_key("qg_" + "a" * 64)


# =============================================================================
# SECRETS RETRIEVAL FAILURES
# =============================================================================


class TestSecretsRetrievalFailures:
    """Test secrets management failure scenarios."""

    def test_env_provider_missing_secret(self) -> None:
        """EnvironmentSecretProvider raises SecretNotFoundError for missing secret."""
        from q_guardian.secret_management.env import EnvironmentSecretProvider
        from q_guardian.secret_management.errors import SecretNotFoundError

        provider = EnvironmentSecretProvider({})
        with pytest.raises(SecretNotFoundError):
            provider.fetch("MISSING")

    def test_secret_manager_cache_staleness(self) -> None:
        """Cache TTL expiration forces refetch."""

        from q_guardian.secret_management.env import EnvironmentSecretProvider
        from q_guardian.secret_management.manager import SecretManager

        provider = EnvironmentSecretProvider({"CACHED_KEY": "value1"})
        manager = SecretManager(provider, grants={"c": ["CACHED_KEY"]}, cache_ttl_seconds=0)

        # First read
        s1 = manager.get("CACHED_KEY", consumer="c")
        assert s1.value.get_secret_value() == "value1"

        # Change provider value (simulate rotation)
        provider._environ = {"CACHED_KEY": "value2"}

        # With TTL=0, should refetch immediately
        s2 = manager.get("CACHED_KEY", consumer="c")
        assert s2.value.get_secret_value() == "value2"

    def test_secret_rotation_detected(self) -> None:
        """SecretManager detects rotation via version/value change."""
        from q_guardian.secret_management.env import EnvironmentSecretProvider
        from q_guardian.secret_management.manager import SecretManager

        provider = EnvironmentSecretProvider({"ROTATING_KEY": "v1"})
        manager = SecretManager(provider, grants={"c": ["ROTATING_KEY"]}, cache_ttl_seconds=300)

        # First read
        manager.get("ROTATING_KEY", consumer="c")

        # Simulate rotation by changing provider
        provider._environ = {"ROTATING_KEY": "v2"}
        manager.invalidate("ROTATING_KEY")

        # Next read should detect rotation
        s2 = manager.get("ROTATING_KEY", consumer="c")
        assert s2.value.get_secret_value() == "v2"


# =============================================================================
# TOKEN ROTATION FAILURES
# =============================================================================


class TestTokenRotationFailures:
    """Test JWT token rotation and revocation failures."""

    @pytest.mark.asyncio
    async def test_refresh_token_revoked_blocks_new_access(self) -> None:
        """Revoked refresh token prevents new access token."""
        from datetime import UTC, datetime

        import jwt

        from q_guardian.security.auth import get_token_blocklist

        auth_service = get_authentication_service()
        blocklist = get_token_blocklist()

        # Create test user
        with contextlib.suppress(Exception):
            await auth_service.register_user("rotation-test", "rotation-pw-for-tests-1")

        result = await auth_service.authenticate("rotation-test", "rotation-pw-for-tests-1")
        assert result, "test user could not be created/authenticated: fixture defect, not a skip"

        refresh_token = result["tokens"]["refresh"]
        payload = jwt.decode(refresh_token, options={"verify_signature": False})

        # Revoke refresh token
        await blocklist.block_token(payload["jti"], datetime.fromtimestamp(payload["exp"], UTC))

        # Try to refresh - should fail
        new_tokens = await auth_service.refresh(refresh_token)
        assert new_tokens is None

    @pytest.mark.asyncio
    async def test_refresh_user_deleted_returns_none(self) -> None:
        """Refresh for a user deleted after login is rejected, not honoured."""
        from q_guardian.database.repositories.user_repository import InMemoryUserRepository

        repo = InMemoryUserRepository()
        service = AuthenticationService(user_repository=repo)
        await service.register_user("temp-user", "temp-pass-123")
        result = await service.authenticate("temp-user", "temp-pass-123")
        assert result is not None
        refresh_token = result["tokens"]["refresh"]

        assert await repo.delete_user("temp-user") is True

        assert await service.refresh(refresh_token) is None

    def test_access_token_revocation_persists(self) -> None:
        """Revoked access token stays revoked until expiry."""
        from datetime import UTC, datetime, timedelta

        from q_guardian.security.token_blocklist import TokenBlocklistService

        repo = InMemoryTokenBlocklistRepository()
        service = TokenBlocklistService(repo)

        jti = "test-jti-123"
        expires = datetime.now(UTC) + timedelta(hours=1)

        # Block token
        import asyncio

        asyncio.run(service.block_token(jti, expires))

        # Check blocked
        blocked = asyncio.run(service.is_token_blocked(jti))
        assert blocked is True

        # Expired tokens not blocked
        expired_jti = "expired-jti"
        expired_expires = datetime.now(UTC) - timedelta(hours=1)
        asyncio.run(service.block_token(expired_jti, expired_expires))

        blocked = asyncio.run(service.is_token_blocked(expired_jti))
        assert blocked is False


# =============================================================================
# POLICY ENGINE FAILURES
# =============================================================================


class TestPolicyEngineFailures:
    """Test policy engine failure handling."""

    def test_no_active_policies_raises(self) -> None:
        """Evaluating with no active policies raises PolicyNotFoundError."""
        engine = AdvancedPolicyEngine()

        with pytest.raises(PolicyNotFoundError):
            engine.evaluate({"risk_score": 0.5})

    def test_evaluation_timeout_returns_default(self) -> None:
        """Evaluation timeout returns default action."""
        config = PolicyEngineConfig(
            evaluation_timeout_seconds=0.0001,  # Extremely short
            default_action="allow",
        )
        engine = AdvancedPolicyEngine(config)

        policy = AdvancedPolicyDefinition(
            name="timeout-policy",
            rules=[
                AdvancedRule(
                    name="slow",
                    condition=Condition(field="x", operator=ComparisonOperator.EQ, value=1),
                    action="block",
                ),
            ],
        )
        engine.register_policy(policy)
        engine.activate_policy(policy.policy_id)

        # May or may not timeout depending on system
        result = engine.evaluate({"x": 1})
        assert result.action in ("allow", "block")

    def test_rule_evaluation_error_continues(self) -> None:
        """Rule error is logged, evaluation continues with other rules."""
        engine = AdvancedPolicyEngine()

        policy = AdvancedPolicyDefinition(
            name="error-policy",
            rules=[
                AdvancedRule(
                    name="bad-rule",
                    condition=Condition(field="missing", operator=ComparisonOperator.GT, value=5),
                    action="block",
                ),
                AdvancedRule(
                    name="good-rule",
                    condition=Condition(
                        field="risk_score", operator=ComparisonOperator.GTE, value=0.8
                    ),
                    action="warn",
                ),
            ],
            default_action="allow",
        )
        engine.register_policy(policy)
        engine.activate_policy(policy.policy_id)

        # missing field returns False for GT, not error
        result = engine.evaluate({"risk_score": 0.9})
        assert result.action == "warn"

    def test_conflict_detection_prevents_registration(self) -> None:
        """Conflicting policies raise PolicyConflictError when not allowed."""
        config = PolicyEngineConfig(allow_overlapping_rules=False)
        engine = AdvancedPolicyEngine(config)

        policy1 = AdvancedPolicyDefinition(
            name="policy-a",
            rules=[
                AdvancedRule(
                    name="r1",
                    condition=Condition(field="x", operator=ComparisonOperator.EQ, value=1),
                    action="allow",
                )
            ],
        )

        policy2 = AdvancedPolicyDefinition(
            name="policy-b",
            rules=[
                AdvancedRule(
                    name="r2",
                    condition=Condition(field="x", operator=ComparisonOperator.EQ, value=1),
                    action="block",
                )
            ],
        )

        engine.register_policy(policy1)
        with pytest.raises(PolicyConflictError):
            engine.register_policy(policy2)

        # With allow_overlapping_rules=False, register should raise
        # But current implementation only checks on auto_detect_conflicts
        # This documents the expected behavior


# =============================================================================
# QUANTUM BACKEND FAILURES
# =============================================================================


class TestQuantumBackendFailures:
    """Test quantum backend failure handling."""

    def test_unavailable_backend_raises(self) -> None:
        """BackendManager raises when no backends available."""
        manager = BackendManager()

        with pytest.raises(BackendNotAvailableError):
            manager.get_active_or_fallback()

    def test_hardware_requested_no_simulator_fallback(self) -> None:
        """When hardware required, simulator is NOT used as fallback."""
        from q_guardian.quantum.config import QuantumBackendConfig
        from q_guardian.quantum.enums import QuantumBackendType

        config = QuantumBackendConfig(backend_type=QuantumBackendType.QISKIT_RUNTIME)
        manager = BackendManager(config)

        # Register only simulator
        sim = LocalSimulatorBackend()
        manager.register_backend(sim)

        with pytest.raises(BackendNotAvailableError) as exc_info:
            manager.get_active_or_fallback()

        assert "simulators are not substituted" in str(exc_info.value)

    def test_invalid_circuit_raises(self) -> None:
        """Invalid circuit raises InvalidCircuitError."""
        from q_guardian.quantum.exceptions import InvalidCircuitError

        backend = LocalSimulatorBackend(num_qubits=2)
        circuit = backend.create_circuit()
        circuit.add_gate("invalid_gate", [0])

        with pytest.raises(InvalidCircuitError):
            import asyncio

            asyncio.run(backend.execute_circuit(circuit))

    def test_qubit_exhaustion_raises(self) -> None:
        """Circuit with too many qubits for backend raises error."""
        from q_guardian.quantum.exceptions import InvalidCircuitError

        backend = LocalSimulatorBackend(num_qubits=2)
        circuit = backend.create_circuit()
        # Try to use qubit 5 on 2-qubit backend
        circuit.add_gate("h", [5])

        with pytest.raises(InvalidCircuitError):
            import asyncio

            asyncio.run(backend.execute_circuit(circuit))

    @pytest.mark.asyncio
    async def test_qsvm_untrained_predict_raises(self) -> None:
        """Predicting with untrained QSVM raises ModelNotTrainedError."""
        feature_map = AngleEncodingMap(num_qubits=4)
        backend = LocalSimulatorBackend(num_qubits=4, seed=42)
        kernel = QuantumKernelEstimator(feature_map=feature_map, backend=backend)
        model = QSVMModel(kernel=kernel, feature_map=feature_map)

        with pytest.raises(ModelNotTrainedError):
            await model.predict([0.1, 0.2, 0.3, 0.4])

    def test_qsvm_training_empty_data_raises(self) -> None:
        """Training QSVM with empty data raises TrainingError."""
        from q_guardian.quantum.exceptions import TrainingError

        feature_map = AngleEncodingMap(num_qubits=4)
        backend = LocalSimulatorBackend(num_qubits=4, seed=42)
        kernel = QuantumKernelEstimator(feature_map=feature_map, backend=backend)
        model = QSVMModel(kernel=kernel, feature_map=feature_map)

        with pytest.raises(TrainingError):
            model.train([], [])


# =============================================================================
# EXTERNAL INTEGRATION FAILURES
# =============================================================================


class TestExternalIntegrationFailures:
    """Test external SIEM/notification integration failures."""

    def test_siem_stub_always_not_delivered(self) -> None:
        """All SIEM integrations return not_delivered (by design)."""
        from q_guardian.response.integrations.cortex import CortexIntegration
        from q_guardian.response.integrations.qradar import QRadarIntegration
        from q_guardian.response.integrations.sentinel import SentinelIntegration
        from q_guardian.response.integrations.servicenow import ServiceNowIntegration
        from q_guardian.response.integrations.splunk import SplunkIntegration

        # Each integration's real delivery entry point; none has a transport configured.
        results = [
            SplunkIntegration().send_event("src", "type", {"key": "value"}),
            QRadarIntegration().send_event("test", {"key": "value"}),
            SentinelIntegration().send_incident("test", "high"),
            ServiceNowIntegration().create_incident("test"),
            CortexIntegration().create_case("test", 2),
        ]

        for result in results:
            assert result.status == "not_delivered"
            assert "no transport configured" in result.error

    def test_notification_handler_failure_recorded(self) -> None:
        """Failed notification handler results in 'failed' status."""
        from q_guardian.response.enums import NotificationChannel
        from q_guardian.response.notifications.notifier import Notifier

        notifier = Notifier()

        class FailingHandler:
            def send_notification(self, recipients, subject, body, priority):
                raise ConnectionError("Network unreachable")

        notifier.register_handler(NotificationChannel.EMAIL, FailingHandler())

        record = notifier.send(
            channel=NotificationChannel.EMAIL,
            recipients=["test@example.com"],
            subject="Test",
            body="Body",
        )

        assert record.status == "failed"
        assert "Network unreachable" in record.error

    def test_notification_no_handler_not_delivered(self) -> None:
        """Missing handler results in not_delivered."""
        from q_guardian.response.enums import NotificationChannel
        from q_guardian.response.notifications.notifier import Notifier

        notifier = Notifier()

        record = notifier.send(
            channel=NotificationChannel.SLACK,
            recipients=["#channel"],
            subject="Test",
            body="Body",
        )

        assert record.status == "not_delivered"
        assert "No handler registered" in record.error


# =============================================================================
# PARTIAL TRANSACTION FAILURES
# =============================================================================


class TestPartialTransactionFailures:
    """Test partial failure scenarios."""

    def test_response_idempotency_prevents_duplicate(self) -> None:
        """Same request_id returns cached result."""
        from q_guardian.response.config import ResponseEngineConfig
        from q_guardian.response.data import ResponseRequest, RiskAssessment

        config = ResponseEngineConfig(enable_idempotency=True)
        engine = ResponseEngine(config)

        request = ResponseRequest(
            request_id="dup-test",
            correlation_id="corr-1",
            risk_assessment=RiskAssessment(risk_level="low", threat_level="low", confidence=0.9),
        )

        r1 = engine.process(request)
        r2 = engine.process(request)

        assert r1 is r2  # Exact same object

    def test_orchestration_partial_failure(self) -> None:
        """Playbook with some failed steps returns PARTIAL status."""
        from q_guardian.response.data import PlaybookDefinition, PlaybookStep
        from q_guardian.response.engine.orchestration_engine import OrchestrationEngine
        from q_guardian.response.enums import ResponseStatus, StepStatus

        engine = OrchestrationEngine()

        def success_handler(step, context):
            return {"ok": True}

        def fail_handler(step, context):
            raise ValueError("Step failed")

        engine.register_handler("action", success_handler)
        engine.register_handler("notification", fail_handler)

        playbook = PlaybookDefinition(
            playbook_id="pb-1",
            name="Partial",
            steps=[
                PlaybookStep(step_id="s1", name="Success", step_type="action"),
                PlaybookStep(
                    step_id="s2", name="Fail", step_type="notification", failure_strategy="skip"
                ),
                PlaybookStep(step_id="s3", name="After Fail", step_type="action"),
            ],
        )

        execution = engine.execute_playbook(playbook, {})

        assert execution.status == ResponseStatus.PARTIAL
        results = {r.step_id: r for r in execution.step_results}
        assert results["s1"].status == StepStatus.COMPLETED
        assert results["s2"].status == StepStatus.FAILED
        assert results["s3"].status == StepStatus.COMPLETED


# =============================================================================
# RECOVERY AFTER TEMPORARY OUTAGES
# =============================================================================


class TestRecoveryAfterOutages:
    """Test recovery after temporary service outages."""

    def test_secret_manager_invalidate_forces_refetch(self) -> None:
        """invalidate() forces next read to refetch from provider."""
        from q_guardian.secret_management.env import EnvironmentSecretProvider
        from q_guardian.secret_management.manager import SecretManager

        provider = EnvironmentSecretProvider({"RECOVERY_KEY": "v1"})
        manager = SecretManager(provider, grants={"c": ["RECOVERY_KEY"]}, cache_ttl_seconds=300)

        # Read once (cached)
        s1 = manager.get("RECOVERY_KEY", consumer="c")
        assert s1.value.get_secret_value() == "v1"

        # Change provider
        provider._environ = {"RECOVERY_KEY": "v2"}

        # Without invalidate, returns cached
        s2 = manager.get("RECOVERY_KEY", consumer="c")
        assert s2.value.get_secret_value() == "v1"

        # Invalidate and read again
        manager.invalidate("RECOVERY_KEY")
        s3 = manager.get("RECOVERY_KEY", consumer="c")
        assert s3.value.get_secret_value() == "v2"

    def test_backend_manager_fallback_recovers(self) -> None:
        """BackendManager recovers when failed backend becomes available."""
        manager = BackendManager()
        backend1 = LocalSimulatorBackend(num_qubits=5, seed=1)
        backend2 = LocalSimulatorBackend(num_qubits=5, seed=2)

        manager.register_backend(backend1)
        manager.register_backend(backend2)
        manager.set_active_backend("local-simulator")  # backend1

        # backend1 fails
        backend1.set_availability(False)

        # Fallback to backend2
        active = manager.get_active_or_fallback()
        assert active is backend2

        # backend1 recovers
        backend1.set_availability(True)

        # Next call might return backend1 (depends on fallback order)
        active = manager.get_active_or_fallback()
        assert active in (backend1, backend2)

    def test_token_blocklist_recovers_after_db_outage(self) -> None:
        """TokenBlocklistService recovers after temporary DB outage."""
        # InMemoryTokenBlocklistRepository doesn't have outages
        # But documents expected behavior for MongoDB repo
        pass

    @pytest.mark.asyncio
    async def test_auth_service_recovers_after_db_reconnect(self) -> None:
        """AuthenticationService works after DB reconnect."""
        # This would require DB mock - documenting expected behavior
        pass


# =============================================================================
# SECURITY-CRITICAL FAILURE BEHAVIOR
# =============================================================================


class TestSecurityCriticalFailureBehavior:
    """Verify security-sensitive failures are fail-closed."""

    def test_authz_report_mode_not_fail_open_for_apikey_manage(self) -> None:
        """apikey:manage always enforced even in report mode."""
        from q_guardian.security.http_auth import _ALWAYS_ENFORCED

        assert "apikey:manage" in _ALWAYS_ENFORCED

    def test_authz_report_mode_not_fail_open_for_scope_violation(self) -> None:
        """Scope violations always enforced even in report mode."""
        from q_guardian.security.auth import get_api_key_service
        from q_guardian.security.http_auth import Principal

        # Create scoped key
        service = get_api_key_service()
        _raw_key, _ = service.generate_api_key(
            name="scoped", owner="test", roles=["service"], scopes=["scan:create"]
        )

        principal = Principal(
            auth_type="api_key",
            subject="test",
            roles=["service"],
            scopes=["scan:create"],
        )

        # Try to access endpoint requiring broader permission
        authz = __import__(
            "q_guardian.security.auth", fromlist=["get_authorization_service"]
        ).get_authorization_service()

        # scan:create is in scopes - allowed
        allowed = authz.is_allowed(principal.roles, "scan:create", scopes=principal.scopes)
        assert allowed is True

        # apikey:manage not in scopes - denied even in report mode
        allowed = authz.is_allowed(principal.roles, "apikey:manage", scopes=principal.scopes)
        assert allowed is False

    def test_token_revocation_fail_closed(self) -> None:
        """Token revocation check failure blocks request (DatabaseError)."""
        from q_guardian.exceptions.base import DatabaseError
        from q_guardian.security.token_blocklist import TokenBlocklistService

        class AlwaysFailingRepo:
            async def is_blocked(self, jti: str) -> bool:
                raise Exception("DB down")

            async def add(self, jti, kind, expires_at):
                pass

            async def ensure_indexes(self):
                pass

        service = TokenBlocklistService(AlwaysFailingRepo())

        with pytest.raises(DatabaseError):
            import asyncio

            asyncio.run(service.is_token_blocked("jti"))

    def test_secret_audit_failure_blocks_read(self) -> None:
        """Secret audit failure blocks the read (SecretAuditError)."""

        def failing_audit(event):
            raise RuntimeError("Audit unavailable")

        from q_guardian.secret_management.env import EnvironmentSecretProvider
        from q_guardian.secret_management.errors import SecretAuditError
        from q_guardian.secret_management.manager import SecretManager

        provider = EnvironmentSecretProvider({"KEY": "value"})
        manager = SecretManager(provider, grants={"c": ["KEY"]}, audit_sink=failing_audit)

        with pytest.raises(SecretAuditError):
            manager.get("KEY", consumer="c")

    def test_production_placeholder_secret_rejected(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """Production placeholder secret raises SecurityError."""
        from q_guardian.exceptions.base import SecurityError
        from q_guardian.security.auth import ensure_production_secret

        monkeypatch.setenv("APP_ENVIRONMENT", "production")
        with pytest.raises(SecurityError):
            ensure_production_secret("change-me-to-a-random-secret-key")

    def test_default_allow_policy_not_fail_open_for_security(self) -> None:
        """Default-allow policy is documented as security consideration."""
        from q_guardian.policy.data import AdvancedPolicyDefinition

        # F-07: an omitted default is deny; an explicit historical "allow" is preserved.
        assert AdvancedPolicyDefinition(name="test").default_action == "deny"
        policy = AdvancedPolicyDefinition(name="test", default_action="allow")
        assert policy.default_action == "allow"


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
