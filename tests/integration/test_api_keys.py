"""Integration tests for API Key management endpoints."""

from __future__ import annotations

import pytest


@pytest.mark.usefixtures("in_memory_token_blocklist")
class TestAPIKeyEndpoints:
    """Test API key management endpoints."""

    async def test_create_api_key_requires_admin(
        self, app, authorized_client
    ) -> None:
        """Non-admin users cannot create API keys."""
        # authorized_client has admin role by default
        response = await authorized_client.post(
            "/api/v1/api-keys",
            json={"name": "test-key", "owner": "tests", "roles": ["service"]},
        )
        assert response.status_code == 201
        data = response.json()
        assert data["success"] is True
        assert "data" in data
        assert data["data"]["key_id"] is not None
        assert data["data"]["key_prefix"] is not None
        assert data["data"]["name"] == "test-key"
        assert data["data"]["roles"] == ["service"]
        # The raw key is returned exactly once so the caller can use it.
        assert data["data"]["api_key"].startswith("qg_")
        assert data["data"]["key_prefix"] == data["data"]["api_key"][:8]

    async def test_create_api_key_rejects_non_admin(
        self, app, client, auth_headers, monkeypatch
    ) -> None:
        """Analyst users cannot create API keys (need apikey:manage)."""
        # Create analyst token
        from q_guardian.security.auth import get_jwt_service
        token = await get_jwt_service().create_access_token(
            {"sub": "analyst-user", "roles": ["analyst"]}
        )
        analyst_headers = {"Authorization": f"Bearer {token}"}

        # Enable enforcement mode for this test
        monkeypatch.setenv("AUTHZ_MODE", "enforce")
        from q_guardian.config.settings import get_settings
        get_settings.cache_clear()

        response = await client.post(
            "/api/v1/api-keys",
            json={"name": "test-key", "owner": "tests", "roles": ["service"]},
            headers=analyst_headers,
        )
        assert response.status_code == 403
        assert response.json()["error"]["code"] == "AUTHORIZATION_ERROR"

    async def test_list_api_keys_admin_only(
        self, app, authorized_client
    ) -> None:
        """Admin can list API keys."""
        response = await authorized_client.get("/api/v1/api-keys")
        assert response.status_code == 200
        data = response.json()
        assert data["success"] is True
        assert isinstance(data["data"], list)

    @pytest.mark.parametrize(
        ("method", "path"),
        [
            ("GET", "/api/v1/api-keys"),
            ("POST", "/api/v1/api-keys"),
            ("GET", "/api/v1/api-keys/some-id"),
            ("POST", "/api/v1/api-keys/some-id/revoke"),
            ("POST", "/api/v1/api-keys/some-id/rotate"),
        ],
    )
    async def test_api_key_management_is_always_enforced_in_report_mode(
        self, app, client, monkeypatch, method: str, path: str
    ) -> None:
        """Report mode must not expose API-key management to non-admins."""
        from q_guardian.config.settings import get_settings
        from q_guardian.security.auth import get_jwt_service

        monkeypatch.setenv("AUTHZ_MODE", "report")
        get_settings.cache_clear()
        token = await get_jwt_service().create_access_token(
            {"sub": "analyst-user", "roles": ["analyst"]}
        )
        headers = {"Authorization": f"Bearer {token}"}
        response = await client.request(method, path, headers=headers, json={})
        assert response.status_code == 403, response.text
        assert response.json()["error"]["code"] == "AUTHORIZATION_ERROR"

    async def test_admin_still_manages_keys_in_report_mode(
        self, app, authorized_client, monkeypatch
    ) -> None:
        from q_guardian.config.settings import get_settings

        monkeypatch.setenv("AUTHZ_MODE", "report")
        get_settings.cache_clear()
        response = await authorized_client.get("/api/v1/api-keys")
        assert response.status_code == 200

    async def test_list_api_keys_filters_revoked(
        self, app, authorized_client
    ) -> None:
        """List endpoint can filter revoked keys."""
        # First create a key
        from q_guardian.security.auth import get_api_key_service
        api_key_service = get_api_key_service()
        _raw_key, record = api_key_service.generate_api_key(
            name="to-revoke", owner="tests", roles=["service"]
        )
        key_id = record.key_id

        # Revoke it
        api_key_service.revoke_api_key(key_id)

        # List without revoked
        response = await authorized_client.get(
            "/api/v1/api-keys?include_revoked=false"
        )
        assert response.status_code == 200
        data = response.json()
        key_ids = [k["key_id"] for k in data["data"]]
        assert key_id not in key_ids

        # List with revoked
        response = await authorized_client.get(
            "/api/v1/api-keys?include_revoked=true"
        )
        assert response.status_code == 200
        data = response.json()
        key_ids = [k["key_id"] for k in data["data"]]
        assert key_id in key_ids

    async def test_get_api_key_by_id(
        self, app, authorized_client
    ) -> None:
        """Get a specific API key by ID."""
        from q_guardian.security.auth import get_api_key_service
        api_key_service = get_api_key_service()
        _, record = api_key_service.generate_api_key(
            name="test-get", owner="tests", roles=["service"]
        )
        key_id = record.key_id

        response = await authorized_client.get(f"/api/v1/api-keys/{key_id}")
        assert response.status_code == 200
        data = response.json()
        assert data["success"] is True
        assert data["data"]["key_id"] == key_id
        assert data["data"]["name"] == "test-get"

    async def test_get_nonexistent_api_key(
        self, app, authorized_client
    ) -> None:
        """Getting non-existent API key returns 404."""
        response = await authorized_client.get(
            "/api/v1/api-keys/nonexistent-id"
        )
        assert response.status_code == 404

    async def test_revoke_api_key(
        self, app, authorized_client
    ) -> None:
        """Revoke an API key."""
        from q_guardian.security.auth import get_api_key_service
        api_key_service = get_api_key_service()
        _, record = api_key_service.generate_api_key(
            name="to-revoke", owner="tests", roles=["service"]
        )
        key_id = record.key_id

        response = await authorized_client.post(
            f"/api/v1/api-keys/{key_id}/revoke"
        )
        assert response.status_code == 200
        data = response.json()
        assert data["success"] is True
        assert data["data"]["key_id"] == key_id
        assert data["data"]["revoked"] is True

        # Verify key is actually revoked
        record = api_key_service.get_api_key_by_id(key_id)
        assert record.revoked is True

    async def test_revoke_nonexistent_key(
        self, app, authorized_client
    ) -> None:
        """Revoking non-existent key returns 404."""
        response = await authorized_client.post(
            "/api/v1/api-keys/nonexistent-id/revoke"
        )
        assert response.status_code == 404

    async def test_rotate_api_key(
        self, app, authorized_client
    ) -> None:
        """Rotate an API key (revoke old, create new with same metadata)."""
        from q_guardian.security.auth import get_api_key_service
        api_key_service = get_api_key_service()
        _, record = api_key_service.generate_api_key(
            name="to-rotate",
            owner="tests",
            roles=["service"],
            scopes=["analysis:read"],
        )
        key_id = record.key_id

        response = await authorized_client.post(
            f"/api/v1/api-keys/{key_id}/rotate",
            json={},
        )
        assert response.status_code == 200
        data = response.json()
        assert data["success"] is True
        assert data["data"]["key_id"] != key_id  # New key
        assert data["data"]["name"] == "to-rotate"
        assert data["data"]["owner"] == "tests"
        assert data["data"]["roles"] == ["service"]
        assert data["data"]["scopes"] == ["analysis:read"]
        assert data["data"]["api_key"].startswith("qg_")

        # Old key should be revoked
        old_record = api_key_service.get_api_key_by_id(key_id)
        assert old_record.revoked is True

        # New key should be active
        new_record = api_key_service.get_api_key_by_id(data["data"]["key_id"])
        assert new_record is not None
        assert new_record.revoked is False

    async def test_rotate_revoked_key_fails(
        self, app, authorized_client
    ) -> None:
        """Cannot rotate an already revoked key."""
        from q_guardian.security.auth import get_api_key_service
        api_key_service = get_api_key_service()
        _, record = api_key_service.generate_api_key(
            name="already-revoked", owner="tests", roles=["service"]
        )
        key_id = record.key_id

        # Revoke it first
        api_key_service.revoke_api_key(key_id)

        # Try to rotate
        response = await authorized_client.post(
            f"/api/v1/api-keys/{key_id}/rotate",
            json={},
        )
        assert response.status_code == 400
        # FastAPI HTTPException returns detail directly
        detail = response.json()["detail"]
        assert "revoked" in detail.get("message", "").lower()

    async def test_create_api_key_with_scopes(
        self, app, authorized_client
    ) -> None:
        """Create API key with custom scopes."""
        response = await authorized_client.post(
            "/api/v1/api-keys",
            json={
                "name": "scoped-key",
                "owner": "tests",
                "roles": ["service"],
                "scopes": ["scan:create", "analysis:read"],
                "ttl_days": 30,
            },
        )
        assert response.status_code == 201
        data = response.json()
        assert data["success"] is True
        assert data["data"]["scopes"] == ["scan:create", "analysis:read"]
        assert data["data"]["expires_at"] is not None
        key_id = data["data"]["key_id"]

        listed = await authorized_client.get("/api/v1/api-keys")
        entry = next(item for item in listed.json()["data"] if item["key_id"] == key_id)
        assert entry["scopes"] == ["scan:create", "analysis:read"]

        fetched = await authorized_client.get(f"/api/v1/api-keys/{key_id}")
        assert fetched.json()["data"]["scopes"] == ["scan:create", "analysis:read"]

    async def test_create_api_key_invalid_role(
        self, app, authorized_client
    ) -> None:
        """Creating key with invalid role fails."""
        response = await authorized_client.post(
            "/api/v1/api-keys",
            json={
                "name": "bad-role",
                "owner": "tests",
                "roles": ["invalid-role"],
            },
        )
        assert response.status_code == 422
        assert "invalid-role" in str(response.json())

    async def test_unauthenticated_access_denied(
        self, app, client
    ) -> None:
        """Unauthenticated requests to API key endpoints are rejected."""
        endpoints = [
            ("GET", "/api/v1/api-keys"),
            ("POST", "/api/v1/api-keys"),
            ("GET", "/api/v1/api-keys/some-id"),
            ("POST", "/api/v1/api-keys/some-id/revoke"),
            ("POST", "/api/v1/api-keys/some-id/rotate"),
        ]
        for method, path in endpoints:
            if method == "GET":
                response = await client.get(path)
            elif method == "POST":
                response = await client.post(path, json={})
            assert response.status_code == 401

    async def test_non_admin_cannot_manage_keys(
        self, app, client, monkeypatch
    ) -> None:
        """Service role cannot manage API keys."""
        from q_guardian.security.auth import get_jwt_service
        token = await get_jwt_service().create_access_token(
            {"sub": "service-user", "roles": ["service"]}
        )
        headers = {"Authorization": f"Bearer {token}"}

        # Enable enforcement mode for this test
        monkeypatch.setenv("AUTHZ_MODE", "enforce")
        from q_guardian.config.settings import get_settings
        get_settings.cache_clear()

        response = await client.post(
            "/api/v1/api-keys",
            json={"name": "test", "owner": "tests", "roles": ["service"]},
            headers=headers,
        )
        assert response.status_code == 403
