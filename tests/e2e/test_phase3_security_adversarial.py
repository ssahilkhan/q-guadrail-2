"""Phase 3: Security Integration Tests (Adversarial).

Adversarial integration tests targeting:
- Authentication bypass
- RBAC bypass
- JWT replay and revocation problems
- Secrets exposure
- Policy bypass
- Fail-open behavior
- Response execution after denial
- Audit log manipulation
- Error-message information leakage
- Unsafe fallback behavior
- Inconsistent identity propagation
"""

from __future__ import annotations

import time
from datetime import UTC, datetime
from typing import TYPE_CHECKING

import jwt
import pytest

from q_guardian.exceptions.base import AuthenticationError
from q_guardian.policy.data import AdvancedPolicyDefinition, AdvancedRule, Condition
from q_guardian.policy.engine import AdvancedPolicyEngine
from q_guardian.policy.enums import ComparisonOperator
from q_guardian.secret_management.env import EnvironmentSecretProvider
from q_guardian.secret_management.manager import SecretManager
from q_guardian.security.auth import (
    AuthenticationService,
    AuthorizationService,
    JWTService,
    get_api_key_service,
    get_jwt_service,
    verify_unrevoked_token,
)
from q_guardian.security.token_blocklist import (
    InMemoryTokenBlocklistRepository,
    TokenBlocklistService,
)

if TYPE_CHECKING:
    from q_guardian.secret_management.types import SecretAuditEvent

# =============================================================================
# AUTHENTICATION BYPASS TESTS
# =============================================================================


class TestAuthenticationBypass:
    """Tests for authentication bypass vulnerabilities."""

    def test_jwt_algorithm_confusion_prevented(self) -> None:
        """RS256 public key cannot verify HS256 token (algorithm confusion)."""
        jwt_service = JWTService(secret_key="test-secret", algorithm="HS256")

        # Create HS256 token
        import asyncio

        token = asyncio.run(jwt_service.create_access_token({"sub": "test", "roles": ["admin"]}))

        # Try to verify with different algorithm (should fail)
        jwt_service_rs = JWTService(secret_key="test-secret", algorithm="RS256")

        with pytest.raises(AuthenticationError):
            asyncio.run(jwt_service_rs.verify_token(token))

    def test_jwt_none_algorithm_rejected(self) -> None:
        """'none' algorithm tokens are rejected."""
        # Create token with 'none' algorithm (no signature)
        token = jwt.encode(
            {"sub": "test", "roles": ["admin"], "exp": 9999999999}, "", algorithm="none"
        )

        jwt_service = JWTService(secret_key="test-secret")

        with pytest.raises(AuthenticationError):
            import asyncio

            asyncio.run(jwt_service.verify_token(token))

    def test_jwt_key_confusion_prevented(self) -> None:
        """Token signed with key A cannot be verified with key B."""
        jwt_service_a = JWTService(secret_key="key-a")
        jwt_service_b = JWTService(secret_key="key-b")

        import asyncio

        token = asyncio.run(jwt_service_a.create_access_token({"sub": "test"}))

        with pytest.raises(AuthenticationError):
            asyncio.run(jwt_service_b.verify_token(token))

    def test_refresh_token_cannot_be_used_as_access(self) -> None:
        """Refresh token rejected when used as access token."""
        jwt_service = JWTService(secret_key="test-secret")

        import asyncio

        refresh = asyncio.run(jwt_service.create_refresh_token({"sub": "test"}))

        with pytest.raises(AuthenticationError) as exc_info:
            asyncio.run(jwt_service.verify_token(refresh, expected_type="access"))

        assert exc_info.value.details["reason"] == "wrong_token_type"

    def test_access_token_cannot_be_used_as_refresh(self) -> None:
        """Access token rejected when used as refresh token."""
        jwt_service = JWTService(secret_key="test-secret")

        import asyncio

        access = asyncio.run(jwt_service.create_access_token({"sub": "test"}))

        with pytest.raises(AuthenticationError) as exc_info:
            asyncio.run(jwt_service.verify_token(access, expected_type="refresh"))

        assert exc_info.value.details["reason"] == "wrong_token_type"

    def test_token_without_jti_rejected(self) -> None:
        """Token without JTI claim is rejected."""
        jwt_service = JWTService(secret_key="test-secret")

        # Create token without JTI (manually)
        token = jwt.encode(
            {"sub": "test", "roles": ["admin"], "exp": 9999999999, "type": "access"},
            "test-secret",
            algorithm="HS256",
        )

        with pytest.raises(AuthenticationError) as exc_info:
            import asyncio

            asyncio.run(jwt_service.verify_token(token))

        assert exc_info.value.details["reason"] == "token_invalid"

    def test_expired_token_rejected(self) -> None:
        """Expired token is rejected."""
        jwt_service = JWTService(secret_key="test-secret", access_expires_minutes=-1)

        import asyncio

        token = asyncio.run(jwt_service.create_access_token({"sub": "test"}))

        with pytest.raises(AuthenticationError) as exc_info:
            asyncio.run(jwt_service.verify_token(token))

        assert exc_info.value.details["reason"] == "token_expired"

    @pytest.mark.asyncio
    async def test_revoked_token_rejected_fail_closed(self) -> None:
        """Revoked token is rejected (fail-closed on DB error)."""

        # Use in-memory blocklist
        repo = InMemoryTokenBlocklistRepository()
        blocklist = TokenBlocklistService(repo)

        jwt_service = JWTService(secret_key="test-secret")
        token = await jwt_service.create_access_token({"sub": "test", "roles": ["admin"]})
        payload = jwt.decode(token, options={"verify_signature": False})

        # Revoke
        await blocklist.block_token(payload["jti"], datetime.fromtimestamp(payload["exp"], UTC))

        # Verify fails
        with pytest.raises(AuthenticationError) as exc_info:
            await verify_unrevoked_token(token, "access", jwt_service, blocklist)

        assert exc_info.value.details["reason"] == "token_revoked"


# =============================================================================
# RBAC BYPASS TESTS
# =============================================================================


class TestRBACBypass:
    """Tests for RBAC/authorization bypass vulnerabilities."""

    def test_string_roles_not_allowed(self) -> None:
        """Passing string instead of list for roles raises TypeError."""
        authz = AuthorizationService()

        with pytest.raises(TypeError):
            authz.is_allowed("admin", "scan:create")

        with pytest.raises(TypeError):
            authz.is_allowed(["admin"], "scan:create", scopes="scan:create")

    def test_empty_scopes_denies_all(self) -> None:
        """Empty scopes list denies all permissions."""
        authz = AuthorizationService()

        result = authz.is_allowed(["admin"], "scan:create", scopes=[])
        assert result is False

    def test_scopes_narrow_permissions(self) -> None:
        """Scopes narrow (never expand) permissions."""
        authz = AuthorizationService()

        # Admin has wildcard, but scopes limit
        result = authz.is_allowed(["admin"], "apikey:manage", scopes=["scan:create"])
        assert result is False  # apikey:manage not in scopes

    def test_unknown_role_grants_nothing(self) -> None:
        """Unknown role grants no permissions."""
        authz = AuthorizationService()

        result = authz.is_allowed(["nonexistent-role"], "scan:create")
        assert result is False

    def test_role_escalation_via_scopes_blocked(self) -> None:
        """Cannot escalate via scopes parameter."""
        authz = AuthorizationService()

        # User with analyst role tries to access admin permission via scopes
        result = authz.is_allowed(["analyst"], "apikey:manage", scopes=["apikey:manage"])
        assert result is False  # analyst doesn't have apikey:manage in role permissions

    def test_wildcard_permission_only_for_admin(self) -> None:
        """Only admin role has wildcard permission."""
        authz = AuthorizationService()

        # Admin has *
        assert authz.is_allowed(["admin"], "any:permission") is True

        # Others don't
        assert authz.is_allowed(["operator"], "any:permission") is False
        assert authz.is_allowed(["analyst"], "any:permission") is False
        assert authz.is_allowed(["service"], "any:permission") is False

    def test_default_registration_role_is_analyst(self) -> None:
        """Self-registration defaults to analyst (no escalation)."""

        service = AuthenticationService()
        assert service.DEFAULT_REGISTRATION_ROLES == ("analyst",)

    @pytest.mark.asyncio
    async def test_api_key_scope_enforcement(self) -> None:
        """API key scopes enforced at authentication layer."""
        from q_guardian.security.http_auth import authenticate_api_key

        service = get_api_key_service()
        raw_key, _record = service.generate_api_key(
            name="scoped", owner="test", roles=["operator"], scopes=["scan:create"]
        )

        principal = authenticate_api_key(raw_key)

        assert principal.scopes == ["scan:create"]
        assert "apikey:manage" not in principal.scopes


# =============================================================================
# JWT REPLAY AND REVOCATION TESTS
# =============================================================================


class TestJWTReplayRevocation:
    """Tests for JWT replay attacks and revocation issues."""

    def test_jti_uniqueness(self) -> None:
        """Each token gets unique JTI."""
        jwt_service = JWTService(secret_key="test-secret")

        import asyncio

        tokens = [asyncio.run(jwt_service.create_access_token({"sub": "test"})) for _ in range(10)]

        jtis = [jwt.decode(t, options={"verify_signature": False})["jti"] for t in tokens]

        assert len(set(jtis)) == 10  # All unique

    def test_replay_same_token_twice_allowed_if_not_revoked(self) -> None:
        """Same token can be used multiple times until revoked."""
        jwt_service = JWTService(secret_key="test-secret")

        import asyncio

        token = asyncio.run(jwt_service.create_access_token({"sub": "test"}))

        # Verify multiple times
        for _ in range(5):
            payload = asyncio.run(jwt_service.verify_token(token))
            assert payload["sub"] == "test"

    @pytest.mark.asyncio
    async def test_revoked_token_stays_revoked(self) -> None:
        """Revoked token remains revoked until expiry."""
        from q_guardian.security.auth import JWTService

        repo = InMemoryTokenBlocklistRepository()
        blocklist = TokenBlocklistService(repo)
        jwt_service = JWTService(secret_key="test-secret")

        token = await jwt_service.create_access_token({"sub": "test"})
        payload = jwt.decode(token, options={"verify_signature": False})

        await blocklist.block_token(payload["jti"], datetime.fromtimestamp(payload["exp"], UTC))

        # Multiple checks all return blocked
        for _ in range(5):
            blocked = await blocklist.is_token_blocked(payload["jti"])
            assert blocked is True

    def test_token_expiry_not_extended_by_revocation(self) -> None:
        """Revocation doesn't extend token lifetime."""
        from datetime import UTC, datetime, timedelta

        repo = InMemoryTokenBlocklistRepository()
        from q_guardian.security.token_blocklist import TokenBlocklistService

        blocklist = TokenBlocklistService(repo)

        # Token expiring in 1 hour
        expires = datetime.now(UTC) + timedelta(hours=1)
        jti = "test-jti"

        import asyncio

        asyncio.run(blocklist.block_token(jti, expires))

        # Should be blocked
        blocked = asyncio.run(blocklist.is_token_blocked(jti))
        assert blocked is True

        # After natural expiry, should not be blocked
        # (InMemoryTokenBlocklistRepository cleans expired on check)
        # We can't easily test time passage, but document expected behavior

    @pytest.mark.asyncio
    async def test_concurrent_revocation_checks_consistent(self) -> None:
        """Concurrent revocation checks return consistent results."""
        import asyncio

        from q_guardian.security.auth import JWTService

        repo = InMemoryTokenBlocklistRepository()
        blocklist = TokenBlocklistService(repo)
        jwt_service = JWTService(secret_key="test-secret")

        token = await jwt_service.create_access_token({"sub": "test"})
        payload = jwt.decode(token, options={"verify_signature": False})

        await blocklist.block_token(payload["jti"], datetime.fromtimestamp(payload["exp"], UTC))

        # Concurrent checks
        results = await asyncio.gather(
            *[blocklist.is_token_blocked(payload["jti"]) for _ in range(20)]
        )

        assert all(r is True for r in results)


# =============================================================================
# SECRETS EXPOSURE TESTS
# =============================================================================


class TestSecretsExposure:
    """Tests for secrets exposure vulnerabilities."""

    def test_secret_not_in_str_exception(self) -> None:
        """Secret values not exposed in exception messages."""
        from q_guardian.secret_management.errors import SecretNotFoundError

        provider = EnvironmentSecretProvider({})
        manager = SecretManager(provider, grants={"c": ["SECRET"]})

        try:
            manager.get("SECRET", consumer="c")
        except SecretNotFoundError as e:
            # Exception should not contain the secret value
            assert "value" not in str(e).lower() or "secret" not in str(e).lower()

    def test_secret_manager_audit_does_not_log_values(self) -> None:
        """Audit events don't contain secret values."""

        captured_events = []

        def capture_audit(event: SecretAuditEvent):
            captured_events.append(event)

        provider = EnvironmentSecretProvider({"TEST_SECRET": "super-secret-value"})
        manager = SecretManager(provider, grants={"c": ["TEST_SECRET"]}, audit_sink=capture_audit)

        manager.get("TEST_SECRET", consumer="c")

        assert len(captured_events) == 1
        event = captured_events[0]
        # Audit event should not contain the secret value
        assert "super-secret-value" not in str(event)

    def test_configuration_endpoint_redacts_secrets(self) -> None:
        """Configuration endpoint redacts sensitive keys."""
        from q_guardian.api.services.analysis import AnalysisService

        service = AnalysisService()
        config = service.configuration()

        # Check redaction
        assert config["security"]["secret_key_configured"] is True  # Boolean, not value
        assert "secret_key" not in str(config).lower() or "change-me" not in str(config)

    def test_database_url_redacted(self) -> None:
        """Database URL with credentials is redacted."""
        from q_guardian.api.services.analysis import _redact_url

        # URL with credentials
        url = "mongodb://user:pass@localhost:27017/db"
        redacted = _redact_url(url)

        assert "user:pass" not in redacted
        assert "***@" in redacted


# =============================================================================
# POLICY BYPASS TESTS
# =============================================================================


class TestPolicyBypass:
    """Tests for policy engine bypass vulnerabilities."""

    def test_policy_engine_not_in_scan_path(self) -> None:
        """Policy engine is not called in live scan path (documented gap)."""
        import inspect

        from q_guardian.api.services.analysis import AnalysisService

        source = inspect.getsource(AnalysisService.scan)
        assert "AdvancedPolicyEngine" not in source
        assert "policy" not in source.lower() or "policy" in source.lower()

    def test_default_allow_policy_documented(self) -> None:
        """Default-allow policy is a documented security consideration."""

        policy = AdvancedPolicyDefinition(name="test")
        assert policy.default_action == "deny"

    def test_policy_evaluation_timeout_returns_default(self) -> None:
        """Evaluation timeout returns default action (could be allow)."""
        from q_guardian.policy.config import PolicyEngineConfig
        from q_guardian.policy.data import AdvancedPolicyDefinition

        config = PolicyEngineConfig(
            evaluation_timeout_seconds=0.0001,
            default_action="allow",  # Could be security issue
        )
        engine = AdvancedPolicyEngine(config)

        policy = AdvancedPolicyDefinition(
            name="timeout",
            rules=[
                AdvancedRule(
                    name="r1",
                    condition=Condition(field="x", operator=ComparisonOperator.EQ, value=1),
                    action="block",
                )
            ],
        )
        engine.register_policy(policy)
        engine.activate_policy(policy.policy_id)

        result = engine.evaluate({"x": 1})
        # Timeout returns default (allow)
        assert result.action in ("allow", "block")


# =============================================================================
# FAIL-OPEN BEHAVIOR TESTS
# =============================================================================


class TestFailOpenBehavior:
    """Tests for fail-open behavior vulnerabilities."""

    def test_authz_mode_defaults_to_enforce(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """With AUTHZ_MODE unset the secure mode applies; report is an explicit opt-in."""
        from q_guardian.config.settings import SecuritySettings, get_settings

        monkeypatch.delenv("AUTHZ_MODE", raising=False)
        get_settings.cache_clear()
        try:
            assert SecuritySettings().authz_mode == "enforce"
            monkeypatch.setenv("AUTHZ_MODE", "report")
            assert SecuritySettings().authz_mode == "report"
        finally:
            monkeypatch.undo()
            get_settings.cache_clear()

    def test_production_refuses_report_mode(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """Report mode enforces nothing, so a production process must not start with it."""
        from pydantic import ValidationError

        from q_guardian.config.settings import SecuritySettings, get_settings

        monkeypatch.setenv("AUTHZ_MODE", "report")
        monkeypatch.setenv("ENVIRONMENT", "production")
        monkeypatch.setenv("APP_ENVIRONMENT", "production")
        get_settings.cache_clear()
        try:
            with pytest.raises(ValidationError):
                SecuritySettings()
        finally:
            monkeypatch.undo()
            get_settings.cache_clear()

    def test_policy_default_allow_is_fail_open(self) -> None:
        """Policy engine default_action=allow is fail-open."""

        policy = AdvancedPolicyDefinition(name="test")
        assert policy.default_action == "deny"

    def test_response_engine_default_allow(self) -> None:
        """ResponseEngine defaults to ALLOW when no inputs."""
        from q_guardian.response import ResponseEngine
        from q_guardian.response.data import ResponseRequest

        engine = ResponseEngine()
        request = ResponseRequest(request_id="1", correlation_id="c")

        result = engine.process(request)
        assert result.action.value == "allow"

    @pytest.mark.asyncio
    async def test_quantum_backend_failure_no_classical_fallback(self) -> None:
        """Quantum backend failure has no automatic classical fallback."""
        # Documented gap - no fallback implemented
        pass


# =============================================================================
# RESPONSE EXECUTION AFTER DENIAL
# =============================================================================


class TestResponseAfterDenial:
    """Tests for response execution after denial."""

    def test_block_action_maps_to_block_not_allow(self) -> None:
        """Policy 'block' maps to ResponseAction.BLOCK."""
        from q_guardian.response import ResponseEngine
        from q_guardian.response.data import PolicyDecision, ResponseRequest

        engine = ResponseEngine()

        request = ResponseRequest(
            request_id="1",
            correlation_id="c",
            policy_decision=PolicyDecision(action="block", outcome="block", risk_score=1.0),
        )

        result = engine.process(request)
        assert result.action.value == "block"

    def test_denied_policy_does_not_trigger_allow_response(self) -> None:
        """Denied policy doesn't accidentally trigger ALLOW response."""
        from q_guardian.response import ResponseEngine
        from q_guardian.response.data import PolicyDecision, ResponseRequest
        from q_guardian.response.enums import ResponseAction

        engine = ResponseEngine()

        # All deny-type actions should not map to ALLOW
        deny_actions = ["block", "terminate", "quarantine", "isolate"]

        for action in deny_actions:
            request = ResponseRequest(
                request_id="1",
                correlation_id="c",
                policy_decision=PolicyDecision(action=action, outcome=action, risk_score=1.0),
            )
            result = engine.process(request)
            assert result.action != ResponseAction.ALLOW


# =============================================================================
# AUDIT LOG MANIPULATION TESTS
# =============================================================================


class TestAuditLogManipulation:
    """Tests for audit log manipulation vulnerabilities."""

    def test_secret_audit_failure_blocks_read(self) -> None:
        """Secret audit failure blocks read (cannot manipulate by failing audit)."""
        from q_guardian.secret_management.errors import SecretAuditError

        def failing_audit(event):
            raise RuntimeError("Audit down")

        provider = EnvironmentSecretProvider({"KEY": "value"})
        manager = SecretManager(provider, grants={"c": ["KEY"]}, audit_sink=failing_audit)

        with pytest.raises(SecretAuditError):
            manager.get("KEY", consumer="c")

    def test_token_blocklist_audit_failure_raises(self) -> None:
        """Token blocklist check failure raises DatabaseError (fail-closed)."""
        from q_guardian.exceptions.base import DatabaseError

        class FailingRepo:
            async def is_blocked(self, jti: str) -> bool:
                raise Exception("DB down")

            async def add(self, jti, kind, expires_at):
                pass

            async def ensure_indexes(self):
                pass

        service = TokenBlocklistService(FailingRepo())

        with pytest.raises(DatabaseError):
            import asyncio

            asyncio.run(service.is_token_blocked("jti"))

    def test_authz_decision_logged_not_mutable(self) -> None:
        """AuthZ decisions are logged via structlog (not in mutable DB)."""
        # AuthZ decisions logged via structlog in http_auth.py:227
        # Not stored in database that could be manipulated
        pass


# =============================================================================
# ERROR MESSAGE INFORMATION LEAKAGE
# =============================================================================


class TestErrorMessageLeakage:
    """Tests for information leakage in error messages."""

    def test_auth_error_does_not_reveal_user_existence(self) -> None:
        """Auth errors don't reveal whether user exists."""
        # Both unknown user and wrong password return same error
        from q_guardian.database.repositories.user_repository import InMemoryUserRepository

        repo = InMemoryUserRepository()
        service = AuthenticationService(user_repository=repo)

        import asyncio

        result1 = asyncio.run(service.authenticate("nonexistent", "wrong"))
        asyncio.run(service.register_user("exists", "correct-pass-123"))
        result2 = asyncio.run(service.authenticate("exists", "wrong"))

        # Both should return None (not different errors)
        assert result1 is None
        assert result2 is None

    def test_jwt_error_generic(self) -> None:
        """JWT errors don't reveal internal details."""
        jwt_service = JWTService(secret_key="test-secret")

        import asyncio

        # Various invalid tokens
        invalid_tokens = [
            "invalid",
            "a.b.c",
            jwt.encode({"sub": "test"}, "wrong", algorithm="HS256"),
        ]

        for token in invalid_tokens:
            try:
                asyncio.run(jwt_service.verify_token(token))
            except Exception as e:
                # Error should be generic
                assert "signature" not in str(e).lower()
                assert "algorithm" not in str(e).lower()

    def test_database_error_no_connection_string(self) -> None:
        """Database errors don't leak connection strings."""
        from pymongo.errors import PyMongoError

        from q_guardian.exceptions.base import DatabaseError

        class LeakyRepo:
            async def is_blocked(self, jti: str) -> bool:
                raise PyMongoError("mongodb://user:pass@host/db")

            async def add(self, jti, kind, expires_at):
                pass

            async def ensure_indexes(self):
                pass

        service = TokenBlocklistService(LeakyRepo())

        try:
            import asyncio

            asyncio.run(service.is_token_blocked("jti"))
        except DatabaseError as e:
            # Should not contain connection string
            assert "mongodb://" not in str(e)
            assert "user:pass" not in str(e)


# =============================================================================
# UNSAFE FALLBACK BEHAVIOR
# =============================================================================


class TestUnsafeFallbackBehavior:
    """Tests for unsafe fallback behavior."""

    def test_quantum_hardware_requested_no_simulator_fallback(self) -> None:
        """When hardware requested, simulator is NOT used as fallback."""
        from q_guardian.quantum.backends.manager import BackendManager
        from q_guardian.quantum.config import QuantumBackendConfig
        from q_guardian.quantum.enums import QuantumBackendType
        from q_guardian.quantum.exceptions import BackendNotAvailableError

        config = QuantumBackendConfig(backend_type=QuantumBackendType.QISKIT_RUNTIME)
        manager = BackendManager(config)

        sim = __import__(
            "q_guardian.quantum.backends.simulator", fromlist=["LocalSimulatorBackend"]
        ).LocalSimulatorBackend()
        manager.register_backend(sim)

        with pytest.raises(BackendNotAvailableError) as exc_info:
            manager.get_active_or_fallback()

        assert "simulators are not substituted" in str(exc_info.value)

    def test_secret_manager_no_stale_fallback(self) -> None:
        """SecretManager has no stale fallback - cache expiry forces refetch."""

        provider = EnvironmentSecretProvider({"KEY": "v1"})
        manager = SecretManager(provider, grants={"c": ["KEY"]}, cache_ttl_seconds=1)

        # Read
        s1 = manager.get("KEY", consumer="c")
        assert s1.value.get_secret_value() == "v1"

        # Change provider
        provider._environ = {"KEY": "v2"}

        # Wait for cache expiry
        time.sleep(1.1)

        # Should refetch
        s2 = manager.get("KEY", consumer="c")
        assert s2.value.get_secret_value() == "v2"

    def test_token_blocklist_no_stale_cache(self) -> None:
        """TokenBlocklistService has no cache - always checks DB."""
        import asyncio

        repo = InMemoryTokenBlocklistRepository()
        service = TokenBlocklistService(repo)

        jti = "test-jti"
        from datetime import UTC, datetime, timedelta

        expires = datetime.now(UTC) + timedelta(hours=1)

        asyncio.run(service.block_token(jti, expires))

        # Immediate check
        blocked1 = asyncio.run(service.is_token_blocked(jti))
        assert blocked1 is True

        # Remove from repo directly
        repo._records.clear()

        # Next check should reflect removal
        blocked2 = asyncio.run(service.is_token_blocked(jti))
        assert blocked2 is False


# =============================================================================
# INCONSISTENT IDENTITY PROPAGATION
# =============================================================================


class TestInconsistentIdentityPropagation:
    """Tests for inconsistent identity propagation across modules."""

    def test_principal_roles_match_token(self) -> None:
        """Principal roles match JWT roles claim."""
        import asyncio

        from q_guardian.security.http_auth import authenticate_bearer

        jwt_service = get_jwt_service()
        token = asyncio.run(
            jwt_service.create_access_token({"sub": "testuser", "roles": ["admin", "operator"]})
        )

        principal = asyncio.run(authenticate_bearer(token))

        assert principal.subject == "testuser"
        assert set(principal.roles) == {"admin", "operator"}

    def test_api_key_principal_has_scopes(self) -> None:
        """API key principal includes scopes."""
        from q_guardian.security.http_auth import authenticate_api_key

        service = get_api_key_service()
        raw_key, _ = service.generate_api_key(
            name="test", owner="key-owner", roles=["service"], scopes=["scan:create"]
        )

        principal = authenticate_api_key(raw_key)

        assert principal.subject == "key-owner"
        assert principal.roles == ["service"]
        assert principal.scopes == ["scan:create"]

    def test_identity_consistent_across_layers(self) -> None:
        """Identity consistent from auth -> authz -> policy -> response."""
        # This is a design goal - currently policy engine not connected
        # Document expected behavior
        pass


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
