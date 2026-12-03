"""Phase 3: SDK-to-API Integration Verification.

This test suite verifies the integration (or lack thereof) between the Guardian SDK
and the Q-Guardian REST API.

CRITICAL FINDING: The Guardian SDK (src/q_guardian/sdk/guardian.py) is a FRAMEWORK FACADE
for plugin/event/hook management. It has NO HTTP client and does NOT communicate with
the Q-Guardian API. It is designed for in-process use only.

This test documents the gap and provides a test that would pass once an API client is added.
"""

from __future__ import annotations

import pytest

from q_guardian.sdk import Guardian


class TestSDKAPIIntegration:
    """Verify SDK-to-API integration (currently documents the gap)."""

    def test_guardian_is_framework_facade_not_api_client(self) -> None:
        """Guardian class has no HTTP client, no API endpoint configuration."""
        guardian = Guardian()

        # Guardian has plugin/event/hook management methods
        assert hasattr(guardian, "register_plugin")
        assert hasattr(guardian, "publish")
        assert hasattr(guardian, "subscribe")
        assert hasattr(guardian, "register_hook")
        assert hasattr(guardian, "scan_prompt")
        assert hasattr(guardian, "calculate_risk")
        assert hasattr(guardian, "enforce_policy")

        # Guardian has NO HTTP client methods
        assert not hasattr(guardian, "get")
        assert not hasattr(guardian, "post")
        assert not hasattr(guardian, "request")
        assert not hasattr(guardian, "api_base_url")
        assert not hasattr(guardian, "auth_headers")

        # Guardian cannot authenticate against API
        assert not hasattr(guardian, "login")
        assert not hasattr(guardian, "set_credentials")

    def test_guardian_scan_prompt_is_local_only(self) -> None:
        """Guardian.scan_prompt() dispatches to local plugins, not API."""
        guardian = Guardian()

        # This method exists but calls local plugin registry
        import inspect

        sig = inspect.signature(guardian.scan_prompt)
        assert "prompt" in sig.parameters
        assert "kwargs" in sig.parameters

        # No API-related parameters
        params = list(sig.parameters.keys())
        assert "api_key" not in params
        assert "bearer_token" not in params
        assert "endpoint" not in params

    def test_guardian_enforce_policy_is_local_only(self) -> None:
        """Guardian.enforce_policy() calls local policy plugins, not API."""
        guardian = Guardian()

        import inspect

        sig = inspect.signature(guardian.enforce_policy)
        assert "data" in sig.parameters

        # No API-related parameters
        params = list(sig.parameters.keys())
        assert "api_key" not in params
        assert "bearer_token" not in params

    @pytest.mark.skip(reason="No API client exists in SDK yet - future work")
    def test_sdk_can_authenticate_via_api(self) -> None:
        """SDK should be able to authenticate against Q-Guardian API (future)."""
        pass

    @pytest.mark.skip(reason="No API client exists in SDK yet - future work")
    def test_sdk_can_call_analysis_scan_via_api(self) -> None:
        """SDK should be able to call POST /api/v1/analysis/scan via API client."""
        pass

    @pytest.mark.skip(reason="No API client exists in SDK yet - future work")
    def test_sdk_can_manage_api_keys_via_api(self) -> None:
        """SDK should be able to create/list/revoke API keys via API."""
        pass

    @pytest.mark.skip(reason="No API client exists in SDK yet - future work")
    def test_sdk_handles_auth_failures_correctly(self) -> None:
        """SDK should handle 401/403 from API with appropriate exceptions."""
        pass

    @pytest.mark.skip(reason="No API client exists in SDK yet - future work")
    def test_sdk_handles_network_failures_with_retry(self) -> None:
        """SDK should retry on transient network failures."""
        pass

    @pytest.mark.skip(reason="No API client exists in SDK yet - future work")
    def test_sdk_supports_both_jwt_and_api_key_auth(self) -> None:
        """SDK should support both Bearer JWT and X-API-Key authentication."""
        pass


class TestSDKFrameworkLifecycle:
    """Test Guardian framework lifecycle (local, not API)."""

    @pytest.mark.asyncio
    async def test_guardian_start_shutdown(self) -> None:
        """Guardian can start and shutdown cleanly."""
        guardian = Guardian()

        await guardian.start()
        assert guardian.state.name == "RUNNING"

        await guardian.shutdown()
        assert guardian.state.name == "STOPPED"

    @pytest.mark.asyncio
    async def test_guardian_plugin_registration(self) -> None:
        """Guardian can register and manage plugins."""
        from q_guardian.plugins.base import Plugin

        class TestPlugin(Plugin):
            @property
            def name(self) -> str:
                return "test-plugin"

            @property
            def version(self) -> str:
                return "1.0.0"

            @property
            def interfaces(self) -> list[str]:
                return ["prompt_scanner"]

            async def initialize(self, context) -> None:
                pass

            async def start(self) -> None:
                pass

            async def stop(self) -> None:
                pass

            async def scan_prompt(self, prompt: str, **kwargs) -> dict:
                return {"result": "ok"}

        guardian = Guardian()
        await guardian.start()

        plugin = TestPlugin()
        guardian.register_plugin(plugin)

        plugins = guardian.list_plugins()
        assert any(p.name == "test-plugin" for p in plugins)

        await guardian.shutdown()


# =============================================================================
# GAP DOCUMENTATION
# =============================================================================

"""
SDK-to-API Integration Gap Analysis
===================================

CURRENT STATE:
- Guardian SDK: Local framework facade (plugin/event/hook management)
- Q-Guardian API: FastAPI HTTP service with JWT/API Key auth
- NO CONNECTION between them

WHAT'S NEEDED FOR INTEGRATION:
1. New class: QGuardianAPIClient (or add to Guardian)
   - HTTP client (httpx/aiohttp)
   - Base URL configuration
   - Auth header management (JWT + API Key)
   - Request/response serialization
   - Retry logic with exponential backoff
   - Timeout configuration

2. Authentication methods:
   - login(username, password) -> stores access/refresh tokens
   - set_api_key(api_key) -> sets X-API-Key header
   - set_bearer_token(token) -> sets Authorization header
   - auto-refresh on 401

3. API method mappings:
   - scan_prompt(prompt) -> POST /api/v1/analysis/scan
   - get_analysis(id) -> GET /api/v1/analysis/{id}
   - list_analyses(limit) -> GET /api/v1/analysis
   - create_api_key(name, owner, roles, scopes, ttl) -> POST /api/v1/api-keys
   - list_api_keys() -> GET /api/v1/api-keys
   - revoke_api_key(key_id) -> POST /api/v1/api-keys/{key_id}/revoke
   - rotate_api_key(key_id, ttl) -> POST /api/v1/api-keys/{key_id}/rotate

4. Error handling:
   - QGuardianAPIError(base)
   - AuthenticationError(401)
   - AuthorizationError(403)
   - ValidationError(422)
   - ServerError(5xx)
   - NetworkError

5. Integration tests needed:
   - Valid JWT auth flow
   - Valid API key auth flow
   - Expired token -> auto-refresh
   - Revoked token -> 401
   - Invalid credentials -> 401
   - Insufficient permissions -> 403 (enforce mode)
   - Scope violation -> 403
   - Network timeout -> retry -> success/fail
   - Server 503 -> retry with backoff

This is a NEW MODULE, not a modification of existing Guardian class.
"""
