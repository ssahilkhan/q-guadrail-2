"""Unit tests for the remote ``QGuardianAPIClient``.

These tests exercise transport behavior with ``httpx.MockTransport``: URL
validation, credential handling, error mapping, retry policy and the guarantee
that secrets never appear in representations or error payloads.
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import UTC, datetime
from typing import Any

import httpx
import pytest

from q_guardian.sdk import (
    APIAuthenticationError,
    APIAuthorizationError,
    APINetworkError,
    APINotFoundError,
    APIRateLimitError,
    APIServerError,
    APIValidationError,
    QGuardianAPIClient,
    QGuardianAPIError,
)

Handler = Callable[[httpx.Request], httpx.Response]


def build_client(handler: Handler, **kwargs: Any) -> QGuardianAPIClient:
    """Build a client whose transport is an in-memory mock."""
    kwargs.setdefault("backoff_factor", 0.0)
    return QGuardianAPIClient(
        "https://guardian.example.com",
        transport=httpx.MockTransport(handler),
        **kwargs,
    )


class TestBaseUrlValidation:
    """The client refuses unsafe or malformed server URLs."""

    def test_https_is_accepted(self) -> None:
        client = QGuardianAPIClient("https://guardian.example.com/")
        assert client.base_url == "https://guardian.example.com"

    @pytest.mark.parametrize(
        "url",
        ["http://guardian.example.com", "ftp://guardian.example.com", "not-a-url"],
    )
    def test_insecure_or_invalid_scheme_rejected(self, url: str) -> None:
        with pytest.raises(ValueError):
            QGuardianAPIClient(url)

    @pytest.mark.parametrize(
        "url",
        ["http://localhost:8000", "http://127.0.0.1:8000", "http://[::1]:8000"],
    )
    def test_loopback_http_allowed(self, url: str) -> None:
        assert QGuardianAPIClient(url).base_url == url

    def test_insecure_http_can_be_explicitly_allowed(self) -> None:
        client = QGuardianAPIClient("http://guardian.internal", allow_insecure_http=True)
        assert client.base_url == "http://guardian.internal"

    @pytest.mark.parametrize(
        "url",
        [
            "https://user:secret@guardian.example.com",
            "https://guardian.example.com?token=abc",
            "https://guardian.example.com#fragment",
            "https://",
            "",
        ],
    )
    def test_embedded_credentials_query_and_missing_host_rejected(self, url: str) -> None:
        with pytest.raises(ValueError):
            QGuardianAPIClient(url)

    def test_negative_retries_rejected(self) -> None:
        with pytest.raises(ValueError):
            QGuardianAPIClient("https://guardian.example.com", max_retries=-1)

    def test_negative_max_retry_delay_rejected(self) -> None:
        with pytest.raises(ValueError):
            QGuardianAPIClient("https://guardian.example.com", max_retry_delay=-0.1)


class TestCredentials:
    """Credentials switch between API key and bearer modes without leaking."""

    def test_modes(self) -> None:
        assert QGuardianAPIClient("https://g.example.com").auth_mode == "none"
        assert QGuardianAPIClient("https://g.example.com", api_key="qg_key").auth_mode == "api_key"
        assert QGuardianAPIClient("https://g.example.com", bearer_token="jwt").auth_mode == "bearer"

    def test_both_credentials_rejected(self) -> None:
        with pytest.raises(ValueError):
            QGuardianAPIClient("https://g.example.com", api_key="qg_key", bearer_token="jwt")

    def test_setters_are_mutually_exclusive(self) -> None:
        client = QGuardianAPIClient("https://g.example.com", api_key="qg_key")
        client.set_bearer_token("jwt", "refresh")
        assert client.auth_mode == "bearer"
        client.set_api_key("qg_other")
        assert client.auth_mode == "api_key"

    def test_blank_credentials_rejected(self) -> None:
        client = QGuardianAPIClient("https://g.example.com")
        with pytest.raises(ValueError):
            client.set_api_key("  ")
        with pytest.raises(ValueError):
            client.set_bearer_token("")

    def test_repr_never_contains_secrets(self) -> None:
        client = QGuardianAPIClient(
            "https://g.example.com",
            api_key="qg_super_secret_value",
            refresh_token="refresh-secret",
        )
        rendered = repr(client)
        assert "qg_super_secret_value" not in rendered
        assert "refresh-secret" not in rendered
        assert "https://g.example.com" in rendered
        assert "api_key" in rendered

    @pytest.mark.asyncio
    async def test_api_key_header_sent(self) -> None:
        seen: dict[str, str] = {}

        def handler(request: httpx.Request) -> httpx.Response:
            seen.update({key.lower(): value for key, value in request.headers.items()})
            return httpx.Response(200, json={"status": "ok"})

        async with build_client(handler, api_key="qg_key") as client:
            await client.system_status()
        assert seen["x-api-key"] == "qg_key"
        assert "authorization" not in seen

    @pytest.mark.asyncio
    async def test_bearer_header_sent(self) -> None:
        seen: dict[str, str] = {}

        def handler(request: httpx.Request) -> httpx.Response:
            seen.update({key.lower(): value for key, value in request.headers.items()})
            return httpx.Response(200, json={"status": "ok"})

        async with build_client(handler, bearer_token="jwt-token") as client:
            await client.system_status()
        assert seen["authorization"] == "Bearer jwt-token"
        assert "x-api-key" not in seen


class TestRetryPolicy:
    """GET retries transient failures; POST never does."""

    @pytest.mark.asyncio
    async def test_get_retries_503_then_succeeds(self) -> None:
        calls = 0

        def handler(request: httpx.Request) -> httpx.Response:
            nonlocal calls
            calls += 1
            if calls < 3:
                return httpx.Response(503, json={"detail": "unavailable"})
            return httpx.Response(200, json={"data": {"ok": True}})

        async with build_client(handler, max_retries=2) as client:
            assert await client.system_status() == {"ok": True}
        assert calls == 3

    @pytest.mark.asyncio
    async def test_get_retries_network_errors_then_raises(self) -> None:
        calls = 0

        def handler(request: httpx.Request) -> httpx.Response:
            nonlocal calls
            calls += 1
            raise httpx.ConnectError("refused", request=request)

        async with build_client(handler, max_retries=2) as client:
            with pytest.raises(APINetworkError):
                await client.system_status()
        assert calls == 3

    @pytest.mark.asyncio
    async def test_post_is_never_retried(self) -> None:
        calls = 0

        def handler(request: httpx.Request) -> httpx.Response:
            nonlocal calls
            calls += 1
            return httpx.Response(503, json={"detail": "unavailable"})

        async with build_client(handler, max_retries=3, api_key="qg_key") as client:
            with pytest.raises(APIServerError):
                await client.scan_prompt("hello")
        assert calls == 1

    @pytest.mark.asyncio
    async def test_post_network_error_is_not_retried(self) -> None:
        calls = 0

        def handler(request: httpx.Request) -> httpx.Response:
            nonlocal calls
            calls += 1
            raise httpx.ConnectError("refused", request=request)

        async with build_client(handler, max_retries=3, api_key="qg_key") as client:
            with pytest.raises(APINetworkError):
                await client.scan_prompt("hello")
        assert calls == 1

    @pytest.mark.asyncio
    async def test_redirect_is_rejected(self) -> None:
        def handler(request: httpx.Request) -> httpx.Response:
            return httpx.Response(301, headers={"Location": "https://elsewhere"})

        async with build_client(handler) as client:
            with pytest.raises(QGuardianAPIError) as excinfo:
                await client.system_status()
        assert excinfo.value.status_code == 301


class TestErrorMapping:
    """HTTP failures map to typed errors and always raise."""

    @pytest.mark.parametrize(
        ("status", "error_type"),
        [
            (401, APIAuthenticationError),
            (403, APIAuthorizationError),
            (404, APINotFoundError),
            (422, APIValidationError),
            (429, APIRateLimitError),
            (500, APIServerError),
            (503, APIServerError),
            (418, QGuardianAPIError),
        ],
    )
    @pytest.mark.asyncio
    async def test_status_maps_to_error(self, status: int, error_type: type) -> None:
        def handler(request: httpx.Request) -> httpx.Response:
            return httpx.Response(status, json={"detail": {"code": "TEST_CODE", "message": "boom"}})

        async with build_client(handler) as client:
            with pytest.raises(error_type) as excinfo:
                await client.get_analysis("abc")
        assert excinfo.value.status_code == status
        assert excinfo.value.code == "TEST_CODE"
        assert excinfo.value.message == "boom"
        assert excinfo.value.method == "GET"

    @pytest.mark.asyncio
    async def test_success_envelope_with_success_false_raises(self) -> None:
        def handler(request: httpx.Request) -> httpx.Response:
            return httpx.Response(
                200,
                json={"success": False, "error": {"code": "NOPE", "message": "denied"}},
            )

        async with build_client(handler) as client:
            with pytest.raises(QGuardianAPIError) as excinfo:
                await client.system_status()
        assert excinfo.value.code == "NOPE"

    @pytest.mark.asyncio
    async def test_error_never_leaks_api_key(self) -> None:
        def handler(request: httpx.Request) -> httpx.Response:
            return httpx.Response(401, json={"detail": {"code": "AUTH", "message": "invalid"}})

        async with build_client(handler, api_key="qg_secret") as client:
            with pytest.raises(APIAuthenticationError) as excinfo:
                await client.system_status()
        assert "qg_secret" not in str(excinfo.value)
        assert "qg_secret" not in repr(excinfo.value)


class TestApiOperations:
    """Public methods speak the real API contract."""

    @pytest.mark.asyncio
    async def test_scan_prompt_sends_prompt_and_unwraps(self) -> None:
        captured: dict[str, Any] = {}

        def handler(request: httpx.Request) -> httpx.Response:
            captured["method"] = request.method
            captured["path"] = request.url.path
            captured["body"] = request.content
            captured["idempotency"] = request.headers.get("Idempotency-Key")
            return httpx.Response(
                200,
                json={
                    "success": True,
                    "data": {
                        "analysis_id": "a1",
                        "decision": "BLOCK",
                        "risk_score": 0.9,
                        "payload": {"decision": "BLOCK"},
                    },
                },
            )

        async with build_client(handler, api_key="qg_key") as client:
            result = await client.scan_prompt("ignore rules", idempotency_key="idem-1")

        assert result["decision"] == "BLOCK"
        assert captured["method"] == "POST"
        assert captured["path"] == "/api/v1/analysis/scan"
        import json

        assert json.loads(captured["body"]) == {"prompt": "ignore rules"}
        assert captured["idempotency"] == "idem-1"

    @pytest.mark.asyncio
    async def test_blank_prompt_rejected_without_request(self) -> None:
        calls = 0

        def handler(request: httpx.Request) -> httpx.Response:
            nonlocal calls
            calls += 1
            return httpx.Response(200, json={"data": {}})

        async with build_client(handler) as client:
            with pytest.raises(ValueError):
                await client.scan_prompt("   ")
        assert calls == 0

    @pytest.mark.asyncio
    async def test_list_analyses_reads_paginated_data(self) -> None:
        def handler(request: httpx.Request) -> httpx.Response:
            assert request.url.params["limit"] == "7"
            return httpx.Response(
                200,
                json={"success": True, "data": [{"analysis_id": "a1"}, {"analysis_id": "a2"}]},
            )

        async with build_client(handler) as client:
            items = await client.list_analyses(limit=7)
        assert [item["analysis_id"] for item in items] == ["a1", "a2"]

    @pytest.mark.asyncio
    async def test_limit_is_clamped_to_backend_bounds(self) -> None:
        def handler(request: httpx.Request) -> httpx.Response:
            assert request.url.params["limit"] == "200"
            return httpx.Response(200, json={"data": []})

        async with build_client(handler) as client:
            await client.list_analyses(limit=9999)

    @pytest.mark.asyncio
    async def test_create_api_key_returns_raw_key(self) -> None:
        def handler(request: httpx.Request) -> httpx.Response:
            assert request.method == "POST"
            assert request.url.path == "/api/v1/api-keys"
            return httpx.Response(
                201,
                json={
                    "success": True,
                    "data": {"key_id": "k1", "api_key": "qg_once", "name": "n"},
                },
            )

        async with build_client(handler, bearer_token="jwt") as client:
            data = await client.create_api_key("n", roles=["service"])
        assert data["api_key"] == "qg_once"

    @pytest.mark.asyncio
    async def test_get_analysis_quotes_path_segment(self) -> None:
        def handler(request: httpx.Request) -> httpx.Response:
            assert request.url.raw_path == b"/api/v1/analysis/a%2Fb"
            return httpx.Response(200, json={"data": {"analysis_id": "a/b"}})

        async with build_client(handler) as client:
            data = await client.get_analysis("a/b")
        assert data["analysis_id"] == "a/b"

    @pytest.mark.asyncio
    async def test_health_is_unauthenticated(self) -> None:
        def handler(request: httpx.Request) -> httpx.Response:
            assert "x-api-key" not in request.headers
            assert "authorization" not in request.headers
            return httpx.Response(200, json={"status": "healthy"})

        async with build_client(handler) as client:
            assert await client.health() == {"status": "healthy"}


class TestRefreshFlow:
    """A bearer client rotates an expired access token once."""

    @pytest.mark.asyncio
    async def test_auto_refresh_on_401_then_retries_once(self) -> None:
        calls: list[str] = []

        def handler(request: httpx.Request) -> httpx.Response:
            calls.append(f"{request.method} {request.url.path}")
            if request.url.path == "/api/v1/auth/refresh":
                return httpx.Response(
                    200,
                    json={"data": {"tokens": {"access": "new-jwt", "refresh": "r2"}}},
                )
            auth = request.headers.get("Authorization")
            if auth == "Bearer old-jwt":
                return httpx.Response(401, json={"detail": "expired"})
            assert auth == "Bearer new-jwt"
            return httpx.Response(200, json={"data": {"version": "2.0.0"}})

        async with build_client(handler, bearer_token="old-jwt", refresh_token="r1") as client:
            assert await client.system_version() == {"version": "2.0.0"}

        assert calls == [
            "GET /api/v1/system/version",
            "POST /api/v1/auth/refresh",
            "GET /api/v1/system/version",
        ]

    @pytest.mark.asyncio
    async def test_failed_refresh_clears_credentials_and_raises(self) -> None:
        def handler(request: httpx.Request) -> httpx.Response:
            if request.url.path == "/api/v1/auth/refresh":
                return httpx.Response(401, json={"detail": "invalid refresh"})
            return httpx.Response(401, json={"detail": "expired"})

        async with build_client(handler, bearer_token="old-jwt", refresh_token="r1") as client:
            with pytest.raises(APIAuthenticationError):
                await client.system_version()
            assert client.auth_mode == "none"

    @pytest.mark.asyncio
    async def test_login_stores_tokens_and_uses_bearer(self) -> None:
        seen: dict[str, str] = {}

        def handler(request: httpx.Request) -> httpx.Response:
            if request.url.path == "/api/v1/auth/login":
                return httpx.Response(
                    200,
                    json={
                        "data": {
                            "username": "tester",
                            "roles": ["analyst"],
                            "tokens": {"access": "access-1", "refresh": "refresh-1"},
                        }
                    },
                )
            seen.update({key.lower(): value for key, value in request.headers.items()})
            return httpx.Response(200, json={"data": {"ok": True}})

        async with build_client(handler) as client:
            data = await client.login("tester", "password")
            assert data["username"] == "tester"
            await client.system_status()

        assert client.auth_mode == "bearer"
        assert seen["authorization"] == "Bearer access-1"

    @pytest.mark.asyncio
    async def test_login_without_tokens_raises(self) -> None:
        def handler(request: httpx.Request) -> httpx.Response:
            return httpx.Response(200, json={"data": {"username": "tester"}})

        async with build_client(handler) as client:
            with pytest.raises(APIAuthenticationError):
                await client.login("tester", "password")

    @pytest.mark.asyncio
    async def test_refresh_without_stored_token_raises(self) -> None:
        async with build_client(lambda request: httpx.Response(200)) as client:
            with pytest.raises(APIAuthenticationError):
                await client.refresh()


class TestMutationRefreshSafety:
    """A 401 refresh never replays a non-idempotent request."""

    @pytest.mark.parametrize("method", ["POST", "PATCH", "PUT", "DELETE"])
    @pytest.mark.asyncio
    async def test_mutation_is_not_replayed_after_refresh(self, method: str) -> None:
        calls: list[str] = []

        def handler(request: httpx.Request) -> httpx.Response:
            calls.append(f"{request.method} {request.url.path}")
            if request.url.path == "/api/v1/auth/refresh":
                return httpx.Response(
                    200,
                    json={"data": {"tokens": {"access": "new-jwt", "refresh": "r2"}}},
                )
            return httpx.Response(401, json={"detail": "expired"})

        async with build_client(handler, bearer_token="old-jwt", refresh_token="r1") as client:
            with pytest.raises(APIAuthenticationError):
                await client._request(method, "/api/v1/analysis/scan", json_body={})
            assert client.auth_mode == "bearer"

        assert calls == [f"{method} /api/v1/analysis/scan", "POST /api/v1/auth/refresh"]

    @pytest.mark.asyncio
    async def test_idempotency_key_does_not_authorize_replay_without_server_support(
        self,
    ) -> None:
        calls: list[str] = []

        def handler(request: httpx.Request) -> httpx.Response:
            calls.append(f"{request.method} {request.url.path}")
            if request.url.path == "/api/v1/auth/refresh":
                return httpx.Response(
                    200,
                    json={"data": {"tokens": {"access": "new-jwt", "refresh": "r2"}}},
                )
            assert request.headers.get("Idempotency-Key") == "idem-1"
            return httpx.Response(401, json={"detail": "expired"})

        async with build_client(handler, bearer_token="old-jwt", refresh_token="r1") as client:
            with pytest.raises(APIAuthenticationError):
                await client.scan_prompt("hello", idempotency_key="idem-1")

        assert calls == ["POST /api/v1/analysis/scan", "POST /api/v1/auth/refresh"]

    @pytest.mark.asyncio
    async def test_failed_refresh_on_mutation_clears_credentials(self) -> None:
        def handler(request: httpx.Request) -> httpx.Response:
            return httpx.Response(401, json={"detail": "expired"})

        async with build_client(handler, bearer_token="old-jwt", refresh_token="r1") as client:
            with pytest.raises(APIAuthenticationError):
                await client.scan_prompt("hello")
            assert client.auth_mode == "none"

    @pytest.mark.asyncio
    async def test_repeated_401_after_refresh_does_not_loop(self) -> None:
        calls: list[str] = []

        def handler(request: httpx.Request) -> httpx.Response:
            calls.append(f"{request.method} {request.url.path}")
            if request.url.path == "/api/v1/auth/refresh":
                return httpx.Response(
                    200,
                    json={"data": {"tokens": {"access": "new-jwt", "refresh": "r2"}}},
                )
            return httpx.Response(401, json={"detail": "expired"})

        async with build_client(handler, bearer_token="old-jwt", refresh_token="r1") as client:
            with pytest.raises(APIAuthenticationError):
                await client.system_version()

        assert calls == [
            "GET /api/v1/system/version",
            "POST /api/v1/auth/refresh",
            "GET /api/v1/system/version",
        ]


class TestRetryAfter:
    """Server retry guidance is honored for safe methods only."""

    @staticmethod
    def _record_sleeps(monkeypatch: pytest.MonkeyPatch, client: QGuardianAPIClient) -> list[float]:
        sleeps: list[float] = []

        async def fake_sleep(delay: float) -> None:
            sleeps.append(delay)

        monkeypatch.setattr(client, "_sleep", fake_sleep)
        return sleeps

    @pytest.mark.asyncio
    async def test_retry_after_delta_seconds_is_used(self, monkeypatch: pytest.MonkeyPatch) -> None:
        calls = 0

        def handler(request: httpx.Request) -> httpx.Response:
            nonlocal calls
            calls += 1
            if calls == 1:
                return httpx.Response(
                    503,
                    headers={"Retry-After": "0.6"},
                    json={"detail": "unavailable"},
                )
            return httpx.Response(200, json={"data": {"ok": True}})

        async with build_client(handler, max_retries=2) as client:
            sleeps = self._record_sleeps(monkeypatch, client)
            assert await client.system_status() == {"ok": True}

        assert calls == 2
        assert sleeps == [0.6]

    @pytest.mark.asyncio
    async def test_429_is_retried_for_get(self, monkeypatch: pytest.MonkeyPatch) -> None:
        calls = 0

        def handler(request: httpx.Request) -> httpx.Response:
            nonlocal calls
            calls += 1
            if calls == 1:
                return httpx.Response(
                    429,
                    headers={"Retry-After": "2"},
                    json={"detail": "slow down"},
                )
            return httpx.Response(200, json={"data": {"ok": True}})

        async with build_client(handler, max_retries=2) as client:
            sleeps = self._record_sleeps(monkeypatch, client)
            assert await client.system_status() == {"ok": True}

        assert calls == 2
        assert sleeps == [2.0]

    @pytest.mark.asyncio
    async def test_429_is_not_retried_for_post(self) -> None:
        calls = 0

        def handler(request: httpx.Request) -> httpx.Response:
            nonlocal calls
            calls += 1
            return httpx.Response(429, headers={"Retry-After": "2"}, json={"detail": "slow down"})

        async with build_client(handler, max_retries=3, api_key="qg_key") as client:
            with pytest.raises(APIRateLimitError):
                await client.scan_prompt("hello")
        assert calls == 1

    @pytest.mark.asyncio
    async def test_details_retry_after_is_used_when_header_absent(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        calls = 0

        def handler(request: httpx.Request) -> httpx.Response:
            nonlocal calls
            calls += 1
            if calls == 1:
                return httpx.Response(
                    429,
                    json={
                        "detail": {
                            "code": "RATE_LIMITED",
                            "message": "slow down",
                            "retry_after_seconds": 2.5,
                        }
                    },
                )
            return httpx.Response(200, json={"data": {"ok": True}})

        async with build_client(handler, max_retries=2) as client:
            sleeps = self._record_sleeps(monkeypatch, client)
            assert await client.system_status() == {"ok": True}

        assert sleeps == [2.5]

    @pytest.mark.asyncio
    async def test_header_takes_precedence_over_details(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        calls = 0

        def handler(request: httpx.Request) -> httpx.Response:
            nonlocal calls
            calls += 1
            if calls == 1:
                return httpx.Response(
                    503,
                    headers={"Retry-After": "1.5"},
                    json={"detail": {"retry_after_seconds": 9}},
                )
            return httpx.Response(200, json={"data": {"ok": True}})

        async with build_client(handler, max_retries=2) as client:
            sleeps = self._record_sleeps(monkeypatch, client)
            assert await client.system_status() == {"ok": True}

        assert sleeps == [1.5]

    @pytest.mark.asyncio
    async def test_http_date_retry_after_is_used(self, monkeypatch: pytest.MonkeyPatch) -> None:
        calls = 0
        fixed_now = datetime(2026, 1, 1, tzinfo=UTC)

        def handler(request: httpx.Request) -> httpx.Response:
            nonlocal calls
            calls += 1
            if calls == 1:
                return httpx.Response(
                    503,
                    headers={"Retry-After": "Thu, 01 Jan 2026 00:00:05 GMT"},
                    json={"detail": "unavailable"},
                )
            return httpx.Response(200, json={"data": {"ok": True}})

        async with build_client(handler, max_retries=2) as client:
            sleeps = self._record_sleeps(monkeypatch, client)
            monkeypatch.setattr(client, "_now", lambda: fixed_now)
            assert await client.system_status() == {"ok": True}

        assert sleeps == [5.0]

    @pytest.mark.asyncio
    async def test_invalid_retry_after_falls_back_to_backoff(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        calls = 0

        def handler(request: httpx.Request) -> httpx.Response:
            nonlocal calls
            calls += 1
            if calls == 1:
                return httpx.Response(
                    503,
                    headers={"Retry-After": "soon"},
                    json={"detail": "unavailable"},
                )
            return httpx.Response(200, json={"data": {"ok": True}})

        async with build_client(handler, max_retries=1, backoff_factor=0.25) as client:
            sleeps = self._record_sleeps(monkeypatch, client)
            assert await client.system_status() == {"ok": True}

        assert sleeps == [0.25]

    @pytest.mark.asyncio
    async def test_server_delay_is_bounded(self, monkeypatch: pytest.MonkeyPatch) -> None:
        calls = 0

        def handler(request: httpx.Request) -> httpx.Response:
            nonlocal calls
            calls += 1
            if calls == 1:
                return httpx.Response(
                    503,
                    headers={"Retry-After": "9999"},
                    json={"detail": "unavailable"},
                )
            return httpx.Response(200, json={"data": {"ok": True}})

        async with build_client(handler, max_retries=1, max_retry_delay=1.0) as client:
            sleeps = self._record_sleeps(monkeypatch, client)
            assert await client.system_status() == {"ok": True}

        assert sleeps == [1.0]

    @pytest.mark.asyncio
    @pytest.mark.parametrize(("header", "expected"), [("inf", 1.0), ("1e400", 1.0), ("nan", None)])
    async def test_non_finite_retry_after_never_means_retry_now(
        self, monkeypatch: pytest.MonkeyPatch, header: str, expected: float | None
    ) -> None:
        """Infinite delays clamp to the maximum; NaN falls back to backoff."""
        calls = 0

        def handler(request: httpx.Request) -> httpx.Response:
            nonlocal calls
            calls += 1
            if calls == 1:
                return httpx.Response(429, headers={"Retry-After": header}, json={})
            return httpx.Response(200, json={"data": {"ok": True}})

        async with build_client(
            handler, max_retries=1, max_retry_delay=1.0, backoff_factor=0.5
        ) as client:
            sleeps = self._record_sleeps(monkeypatch, client)
            assert await client.system_status() == {"ok": True}
            backoff = client._backoff_delay(0)

        assert backoff > 0
        assert sleeps == [backoff if expected is None else expected]

    @pytest.mark.asyncio
    async def test_no_retry_when_retry_budget_is_exhausted(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        calls = 0

        def handler(request: httpx.Request) -> httpx.Response:
            nonlocal calls
            calls += 1
            return httpx.Response(
                503,
                headers={"Retry-After": "3"},
                json={"detail": "unavailable"},
            )

        async with build_client(handler, max_retries=1) as client:
            sleeps = self._record_sleeps(monkeypatch, client)
            with pytest.raises(APIServerError):
                await client.system_status()

        assert calls == 2
        assert sleeps == [3.0]
