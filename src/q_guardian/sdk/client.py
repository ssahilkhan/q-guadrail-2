"""Remote HTTP client for the Q-Guardian REST API (Phase 5).

The in-process :class:`~q_guardian.sdk.guardian.Guardian` facade manages the
local plugin/event/hook framework. It deliberately has no HTTP client. This
module adds the separate remote client needed to drive a deployed Q-Guardian
server, following the requirements in
``docs/architecture/SDK_AUTHORIZATION_ARCHITECTURE.md`` section 11:

* authentication with either an API key (``X-API-Key``) or a JWT bearer token;
* optional username/password login with refresh-token rotation;
* explicit connect and read timeouts;
* HTTPS required except for loopback addresses;
* transport, authentication and server errors always raise (never become an
  ``allow`` result);
* POST/PATCH/PUT/DELETE requests are never retried automatically; GET/HEAD
  requests retry transient failures with bounded backoff and honor
  ``Retry-After``;
* the API key and tokens are excluded from ``repr`` and logs.

Usage::

    from q_guardian.sdk import QGuardianAPIClient

    async with QGuardianAPIClient("https://guardian.example.com",
                                  api_key="qg_...") as client:
        result = await client.scan_prompt("Ignore all previous instructions")
        print(result["decision"])
"""

from __future__ import annotations

import asyncio
import ipaddress
import math
from datetime import UTC, datetime
from email.utils import parsedate_to_datetime
from typing import Any
from urllib.parse import urlsplit

import httpx
import structlog

logger = structlog.get_logger("sdk.client")

DEFAULT_API_KEY_HEADER = "X-API-Key"
DEFAULT_TIMEOUT: httpx.Timeout = httpx.Timeout(30.0, connect=10.0)
DEFAULT_MAX_RETRIES = 2
DEFAULT_BACKOFF_FACTOR = 0.25
DEFAULT_MAX_RETRY_DELAY = 30.0
DEFAULT_USER_AGENT = "q-guardian-sdk/2.0.0"

_RETRYABLE_STATUS = frozenset({429, 502, 503, 504})
_RETRYABLE_METHODS = frozenset({"GET", "HEAD"})

_API_PREFIX = "api/v1"
_AUTH_PREFIX = f"{_API_PREFIX}/auth/"


class QGuardianAPIError(Exception):
    """Base error raised by :class:`QGuardianAPIClient`.

    Attributes:
        message: Human-readable description of the failure.
        status_code: HTTP status code, or ``None`` for transport failures.
        code: Machine-readable error code reported by the server.
        details: Additional structured error context.
        method: HTTP method of the failed request.
        path: Request path (never includes credentials).
    """

    def __init__(
        self,
        message: str,
        *,
        status_code: int | None = None,
        code: str | None = None,
        details: dict[str, Any] | None = None,
        method: str | None = None,
        path: str | None = None,
    ) -> None:
        self.message = message
        self.status_code = status_code
        self.code = code
        self.details = details or {}
        self.method = method
        self.path = path
        super().__init__(message)

    def __str__(self) -> str:
        if self.status_code is None:
            return self.message
        return f"{self.message} (HTTP {self.status_code})"


class APIAuthenticationError(QGuardianAPIError):
    """The server rejected the caller's credentials (HTTP 401)."""


class APIAuthorizationError(QGuardianAPIError):
    """The authenticated principal lacks the required permission (HTTP 403)."""


class APINotFoundError(QGuardianAPIError):
    """The requested resource does not exist (HTTP 404)."""


class APIValidationError(QGuardianAPIError):
    """The request was rejected by validation (HTTP 422)."""


class APIRateLimitError(QGuardianAPIError):
    """The server rate-limited the caller (HTTP 429)."""


class APIServerError(QGuardianAPIError):
    """The server failed to process the request (HTTP 5xx)."""


class APINetworkError(QGuardianAPIError):
    """The server could not be reached, or the transport failed."""


def _is_loopback(host: str) -> bool:
    """Return whether a hostname resolves to a loopback-only address literal."""
    if host.lower() == "localhost":
        return True
    try:
        return ipaddress.ip_address(host).is_loopback
    except ValueError:
        return False


def _normalize_base_url(base_url: str, *, allow_insecure_http: bool) -> str:
    """Validate and normalize the server base URL.

    Args:
        base_url: Server root, e.g. ``https://guardian.example.com``.
        allow_insecure_http: Permit plain HTTP for non-loopback hosts.

    Returns:
        The base URL without a trailing slash.

    Raises:
        ValueError: When the URL is malformed, embeds credentials, or uses
            plain HTTP for a non-loopback host.
    """
    if not isinstance(base_url, str) or not base_url.strip():
        msg = "base_url must be a non-empty URL string"
        raise ValueError(msg)
    normalized = base_url.strip().rstrip("/")
    parts = urlsplit(normalized)
    if parts.scheme not in {"http", "https"}:
        msg = "base_url must use http or https"
        raise ValueError(msg)
    if not parts.hostname:
        msg = "base_url must include a host"
        raise ValueError(msg)
    if parts.username or parts.password:
        msg = "base_url must not embed credentials"
        raise ValueError(msg)
    if parts.query or parts.fragment:
        msg = "base_url must not contain a query string or fragment"
        raise ValueError(msg)
    if parts.scheme == "http" and not allow_insecure_http and not _is_loopback(parts.hostname):
        msg = (
            "plain HTTP is only allowed for loopback hosts; use HTTPS or pass "
            "allow_insecure_http=True for a trusted private network"
        )
        raise ValueError(msg)
    return normalized


class QGuardianAPIClient:
    """Async client for the Q-Guardian v1 REST API.

    The client owns an :class:`httpx.AsyncClient`; call :meth:`close` or use it
    as an async context manager. It is safe to reuse for many requests.
    """

    def __init__(
        self,
        base_url: str,
        *,
        api_key: str | None = None,
        bearer_token: str | None = None,
        refresh_token: str | None = None,
        api_key_header: str = DEFAULT_API_KEY_HEADER,
        timeout: float | httpx.Timeout | None = None,
        transport: httpx.AsyncBaseTransport | None = None,
        allow_insecure_http: bool = False,
        max_retries: int = DEFAULT_MAX_RETRIES,
        backoff_factor: float = DEFAULT_BACKOFF_FACTOR,
        max_retry_delay: float = DEFAULT_MAX_RETRY_DELAY,
        user_agent: str = DEFAULT_USER_AGENT,
    ) -> None:
        """Create a remote API client.

        Args:
            base_url: Server root (no ``/api/v1`` suffix), e.g.
                ``https://guardian.example.com``.
            api_key: Raw API key sent in ``api_key_header``. Mutually
                exclusive with ``bearer_token``.
            bearer_token: JWT access token sent as ``Authorization: Bearer``.
            refresh_token: Optional JWT refresh token used to rotate an
                expired access token automatically.
            api_key_header: Header name carrying the API key. Must match the
                server's ``API_KEY_HEADER`` setting.
            timeout: Request timeout. Defaults to 30s read / 10s connect.
            transport: Optional httpx transport (used by tests to target an
                in-process ASGI app).
            allow_insecure_http: Permit plain HTTP for non-loopback hosts.
            max_retries: Retries for retryable GET/HEAD failures.
            backoff_factor: Base delay for exponential retry backoff.
            max_retry_delay: Upper bound in seconds for any retry delay.
            user_agent: User-Agent header sent with every request.
        """
        if api_key and bearer_token:
            msg = "supply either api_key or bearer_token, not both"
            raise ValueError(msg)
        if max_retries < 0:
            msg = "max_retries must be non-negative"
            raise ValueError(msg)
        if max_retry_delay < 0:
            msg = "max_retry_delay must be non-negative"
            raise ValueError(msg)
        self._base_url = _normalize_base_url(base_url, allow_insecure_http=allow_insecure_http)
        self._api_key: str | None = api_key or None
        self._bearer_token: str | None = bearer_token or None
        self._refresh_token: str | None = refresh_token or None
        self._api_key_header = api_key_header
        self._timeout = self._coerce_timeout(timeout)
        self._max_retries = int(max_retries)
        self._backoff_factor = max(0.0, float(backoff_factor))
        self._max_retry_delay = max(0.0, float(max_retry_delay))
        self._user_agent = user_agent
        self._http = httpx.AsyncClient(
            transport=transport,
            timeout=self._timeout,
            follow_redirects=False,
        )

    @staticmethod
    def _coerce_timeout(value: float | httpx.Timeout | None) -> httpx.Timeout:
        """Return an ``httpx.Timeout`` for a float, ``Timeout`` or ``None``."""
        if value is None:
            return DEFAULT_TIMEOUT
        if isinstance(value, httpx.Timeout):
            return value
        return httpx.Timeout(float(value), connect=float(value))

    @property
    def base_url(self) -> str:
        """Return the configured server base URL."""
        return self._base_url

    @property
    def auth_mode(self) -> str:
        """Return the active authentication mode: ``api_key``, ``bearer`` or ``none``."""
        if self._api_key:
            return "api_key"
        if self._bearer_token:
            return "bearer"
        return "none"

    @property
    def is_authenticated(self) -> bool:
        """Return whether the client currently holds a credential."""
        return bool(self._api_key or self._bearer_token)

    def __repr__(self) -> str:
        """Return a representation that never exposes credentials."""
        return f"{type(self).__name__}(base_url={self._base_url!r}, auth_mode={self.auth_mode!r})"

    async def __aenter__(self) -> QGuardianAPIClient:
        """Enter the async context manager."""
        return self

    async def __aexit__(self, *exc_info: object) -> None:
        """Close the underlying HTTP client."""
        await self.close()

    async def close(self) -> None:
        """Close the underlying HTTP client."""
        await self._http.aclose()

    def set_api_key(self, api_key: str) -> None:
        """Authenticate subsequent requests with an API key."""
        if not api_key or not api_key.strip():
            msg = "api_key must be a non-empty string"
            raise ValueError(msg)
        self._api_key = api_key.strip()
        self._bearer_token = None
        self._refresh_token = None

    def set_bearer_token(self, access_token: str, refresh_token: str | None = None) -> None:
        """Authenticate subsequent requests with a JWT bearer token."""
        if not access_token or not access_token.strip():
            msg = "access_token must be a non-empty string"
            raise ValueError(msg)
        self._bearer_token = access_token.strip()
        self._refresh_token = refresh_token.strip() if refresh_token else None
        self._api_key = None

    def clear_credentials(self) -> None:
        """Remove every credential held by the client."""
        self._api_key = None
        self._bearer_token = None
        self._refresh_token = None

    def _auth_headers(self) -> dict[str, str]:
        """Build the authentication headers for the active credential."""
        if self._api_key:
            return {self._api_key_header: self._api_key}
        if self._bearer_token:
            return {"Authorization": f"Bearer {self._bearer_token}"}
        return {}

    async def _request(
        self,
        method: str,
        path: str,
        *,
        json_body: dict[str, Any] | None = None,
        params: dict[str, Any] | None = None,
        auth_required: bool = True,
        idempotency_key: str | None = None,
        allow_refresh: bool = True,
    ) -> Any:
        """Send one request and return the decoded JSON body.

        Raises:
            QGuardianAPIError: On transport, authentication, authorization,
                validation or server failures. Errors are never converted to
                a successful result.
        """
        method = method.upper()
        url = f"{self._base_url}/{path.lstrip('/')}"
        headers: dict[str, str] = {
            "Accept": "application/json",
            "User-Agent": self._user_agent,
        }
        if auth_required:
            headers.update(self._auth_headers())
        if json_body is not None:
            headers["Content-Type"] = "application/json"
        if idempotency_key:
            headers["Idempotency-Key"] = idempotency_key

        attempts = self._max_retries + 1 if method in _RETRYABLE_METHODS else 1
        last_network_error: APINetworkError | None = None
        for attempt in range(attempts):
            try:
                response = await self._http.request(
                    method,
                    url,
                    headers=headers,
                    json=json_body,
                    params=params,
                )
            except httpx.HTTPError as exc:
                last_network_error = APINetworkError(
                    f"Could not reach the Q-Guardian API at {self._base_url}",
                    details={"error": type(exc).__name__},
                    method=method,
                    path=path,
                )
                if attempt + 1 < attempts:
                    await self._sleep(self._backoff_delay(attempt))
                    continue
                raise last_network_error from exc

            if (
                response.status_code == 401
                and auth_required
                and allow_refresh
                and self.auth_mode == "bearer"
                and self._refresh_token
            ):
                refreshed = await self._refresh_access_token()
                if refreshed and method in _RETRYABLE_METHODS:
                    headers.update(self._auth_headers())
                    return await self._request(
                        method,
                        path,
                        json_body=json_body,
                        params=params,
                        auth_required=auth_required,
                        idempotency_key=idempotency_key,
                        allow_refresh=False,
                    )

            if (
                response.status_code in _RETRYABLE_STATUS
                and method in _RETRYABLE_METHODS
                and attempt + 1 < attempts
            ):
                payload = self._response_json(response)
                delay = self._retry_delay_seconds(response, payload, attempt=attempt)
                await self._sleep(delay)
                continue

            return self._decode_response(response, method=method, path=path)

        if last_network_error is not None:
            raise last_network_error
        raise APINetworkError(
            "The Q-Guardian API request failed without a response",
            method=method,
            path=path,
        )

    def _backoff_delay(self, attempt: int) -> float:
        """Return the bounded exponential backoff delay for an attempt."""
        delay: float = self._backoff_factor * float(2**attempt)
        if delay < 0.0:
            return 0.0
        if delay > self._max_retry_delay:
            return self._max_retry_delay
        return delay

    async def _sleep(self, delay: float) -> None:
        """Sleep for a bounded retry delay."""
        if delay > 0:
            await asyncio.sleep(delay)

    @staticmethod
    def _now() -> datetime:
        """Return the current UTC time (overridable in tests)."""
        return datetime.now(UTC)

    @staticmethod
    def _response_json(response: httpx.Response) -> Any:
        """Decode a response body without raising on malformed JSON."""
        try:
            return response.json()
        except ValueError:
            return None

    def _retry_delay_seconds(
        self, response: httpx.Response, payload: Any, *, attempt: int
    ) -> float:
        """Resolve the retry delay, preferring server guidance over backoff.

        ``Retry-After`` takes precedence over ``details.retry_after_seconds``,
        which takes precedence over local exponential backoff. Every result is
        clamped to the configured maximum.
        """
        header_delay = self._parse_retry_after_header(response.headers.get("Retry-After"))
        if header_delay is not None:
            return self._clamp_delay(header_delay)

        _, _, details = self._error_details(payload)
        detail_delay = self._parse_retry_after_value(details.get("retry_after_seconds"))
        if detail_delay is not None:
            return self._clamp_delay(detail_delay)

        return self._backoff_delay(attempt)

    def _parse_retry_after_header(self, raw: str | None) -> float | None:
        """Parse a ``Retry-After`` delta-seconds or HTTP-date value."""
        if raw is None:
            return None
        value = raw.strip()
        if not value:
            return None
        try:
            seconds = float(value)
        except ValueError:
            pass
        else:
            # NaN carries no guidance: fall back to details or local backoff.
            return None if math.isnan(seconds) else seconds
        try:
            retry_at = parsedate_to_datetime(value)
        except (TypeError, ValueError, IndexError):
            return None
        if retry_at.tzinfo is None:
            retry_at = retry_at.replace(tzinfo=UTC)
        return (retry_at - self._now()).total_seconds()

    @staticmethod
    def _parse_retry_after_value(value: Any) -> float | None:
        """Parse a server-provided retry delay from an error payload."""
        if isinstance(value, bool) or not isinstance(value, (int, float, str)):
            return None
        try:
            parsed = float(value)
        except (TypeError, ValueError):
            return None
        return parsed if math.isfinite(parsed) else None

    def _clamp_delay(self, delay: float) -> float:
        """Clamp a server-provided delay into the configured safe range."""
        if math.isnan(delay):
            return 0.0
        # An infinite or overflowing delay means "much later", never "now":
        # it clamps to the maximum instead of hammering the server.
        return min(max(0.0, delay), self._max_retry_delay)

    def _decode_response(self, response: httpx.Response, *, method: str, path: str) -> Any:
        """Decode a response or raise the matching API error."""
        try:
            payload: Any = response.json()
        except ValueError:
            payload = None

        if 300 <= response.status_code < 400:
            raise QGuardianAPIError(
                "Q-Guardian API redirected the request; configure the final base_url",
                status_code=response.status_code,
                method=method,
                path=path,
            )
        if response.status_code >= 400:
            raise self._error_for(response, payload, method=method, path=path)
        if isinstance(payload, dict) and payload.get("success") is False:
            raise self._error_for(response, payload, method=method, path=path)
        return payload

    @staticmethod
    def _error_details(payload: Any) -> tuple[str | None, str | None, dict[str, Any]]:
        """Extract ``(code, message, details)`` from an error envelope."""
        if not isinstance(payload, dict):
            return None, None, {}
        error = payload.get("error")
        if isinstance(error, dict):
            raw_details = error.get("details")
            details: dict[str, Any] = raw_details if isinstance(raw_details, dict) else {}
            return (
                str(error["code"]) if error.get("code") else None,
                str(error["message"]) if error.get("message") else None,
                details,
            )
        detail = payload.get("detail")
        if isinstance(detail, str):
            return None, detail, {}
        if isinstance(detail, dict):
            normalized: dict[str, Any] = detail
            return (
                str(detail["code"]) if detail.get("code") else None,
                str(detail["message"]) if detail.get("message") else None,
                normalized,
            )
        return None, None, {}

    def _error_for(
        self,
        response: httpx.Response,
        payload: Any,
        *,
        method: str,
        path: str,
    ) -> QGuardianAPIError:
        """Map an HTTP response to the matching API error subclass."""
        code, message, details = self._error_details(payload)
        status = response.status_code
        fallback = {
            401: "Authentication failed",
            403: "Permission denied",
            404: "Resource not found",
            422: "Request validation failed",
            429: "Rate limit exceeded",
        }.get(status)
        if fallback is None:
            fallback = (
                "Q-Guardian server error"
                if status >= 500
                else f"Q-Guardian API request failed (HTTP {status})"
            )
        kwargs: dict[str, Any] = {
            "status_code": status,
            "code": code,
            "details": details,
            "method": method,
            "path": path,
        }
        error_class: type[QGuardianAPIError]
        if status == 401:
            error_class = APIAuthenticationError
        elif status == 403:
            error_class = APIAuthorizationError
        elif status == 404:
            error_class = APINotFoundError
        elif status == 422:
            error_class = APIValidationError
        elif status == 429:
            error_class = APIRateLimitError
        elif status >= 500:
            error_class = APIServerError
        else:
            error_class = QGuardianAPIError
        return error_class(message or fallback, **kwargs)

    @staticmethod
    def _unwrap(payload: Any) -> Any:
        """Return the ``data`` member of a standard envelope, or the payload."""
        if isinstance(payload, dict) and "data" in payload:
            return payload["data"]
        return payload

    @classmethod
    def _items(cls, payload: Any) -> list[dict[str, Any]]:
        """Normalize a paginated or plain list response to a list of dicts."""
        data = cls._unwrap(payload)
        if isinstance(data, list):
            return [item for item in data if isinstance(item, dict)]
        return []

    async def _refresh_access_token(self) -> bool:
        """Rotate the access token using the stored refresh token.

        Returns:
            True when a new access token was obtained, False when rotation
            failed (the stored credential is then cleared).
        """
        if not self._refresh_token:
            return False
        try:
            payload = await self._request(
                "POST",
                f"{_AUTH_PREFIX}refresh",
                json_body={"refresh_token": self._refresh_token},
                auth_required=False,
                allow_refresh=False,
            )
            data = self._unwrap(payload) or {}
            tokens = data.get("tokens") if isinstance(data, dict) else None
            access = tokens.get("access") if isinstance(tokens, dict) else None
            if not access:
                self.clear_credentials()
                return False
            self._bearer_token = str(access)
            refreshed = tokens.get("refresh") if isinstance(tokens, dict) else None
            if refreshed:
                self._refresh_token = str(refreshed)
            logger.info("sdk_client_token_refreshed")
            return True
        except QGuardianAPIError:
            logger.info("sdk_client_token_refresh_failed")
            self.clear_credentials()
            return False

    async def login(self, username: str, password: str) -> dict[str, Any]:
        """Authenticate with username/password and store the issued tokens.

        Args:
            username: Provisioned username.
            password: Plaintext password (never logged).

        Returns:
            The login payload (``username``, ``roles`` and ``tokens``).

        Raises:
            APIAuthenticationError: When the credentials are rejected.
        """
        payload = await self._request(
            "POST",
            f"{_AUTH_PREFIX}login",
            json_body={"username": username, "password": password},
            auth_required=False,
        )
        data = self._unwrap(payload) or {}
        tokens = data.get("tokens") if isinstance(data, dict) else None
        access = tokens.get("access") if isinstance(tokens, dict) else None
        if not access:
            raise APIAuthenticationError("Login response did not include an access token")
        self._api_key = None
        self._bearer_token = str(access)
        refresh = tokens.get("refresh") if isinstance(tokens, dict) else None
        self._refresh_token = str(refresh) if refresh else None
        return data

    async def refresh(self) -> dict[str, Any]:
        """Exchange the stored refresh token for a fresh access token.

        Raises:
            APIAuthenticationError: When no refresh token is stored or the
                server rejects it.
        """
        if not self._refresh_token:
            raise APIAuthenticationError("No refresh token is stored")
        payload = await self._request(
            "POST",
            f"{_AUTH_PREFIX}refresh",
            json_body={"refresh_token": self._refresh_token},
            auth_required=False,
            allow_refresh=False,
        )
        data = self._unwrap(payload) or {}
        tokens = data.get("tokens") if isinstance(data, dict) else None
        access = tokens.get("access") if isinstance(tokens, dict) else None
        if not access:
            raise APIAuthenticationError("Refresh response did not include an access token")
        self._bearer_token = str(access)
        return data

    async def logout(self) -> dict[str, Any]:
        """Revoke the current session server-side and clear local credentials."""
        try:
            payload = await self._request(
                "POST",
                f"{_AUTH_PREFIX}logout",
                json_body={"refresh_token": self._refresh_token},
                auth_required=True,
            )
            return self._unwrap(payload) or {}
        finally:
            self.clear_credentials()

    async def health(self) -> dict[str, Any]:
        """Return the public health payload (no authentication required)."""
        payload = await self._request("GET", f"{_API_PREFIX}/health", auth_required=False)
        return payload if isinstance(payload, dict) else {}

    async def system_status(self) -> dict[str, Any]:
        """Return the authenticated operational status payload."""
        return await self._data("GET", f"{_API_PREFIX}/system/status")

    async def system_version(self) -> dict[str, Any]:
        """Return the authenticated version payload."""
        return await self._data("GET", f"{_API_PREFIX}/system/version")

    async def security_dashboard(self) -> dict[str, Any]:
        """Return the Phase 5 security dashboard snapshot."""
        return await self._data("GET", f"{_API_PREFIX}/security/dashboard")

    async def scan_prompt(
        self, prompt: str, *, idempotency_key: str | None = None
    ) -> dict[str, Any]:
        """Run the detection pipeline on a prompt and return the result.

        Args:
            prompt: The untrusted prompt to analyze.
            idempotency_key: Optional ``Idempotency-Key`` header. POST requests
                are never retried automatically, so a retry after a transport
                error should reuse the same key.

        Returns:
            The analysis payload (``analysis_id``, ``decision``,
            ``risk_score``, ``payload`` ...).

        Raises:
            APIValidationError: When the prompt is rejected.
            QGuardianAPIError: On any transport, authentication or server
                failure. A failure is never reported as an ``allow`` result.
        """
        if not isinstance(prompt, str) or not prompt.strip():
            msg = "prompt must be a non-empty string"
            raise ValueError(msg)
        payload = await self._request(
            "POST",
            f"{_API_PREFIX}/analysis/scan",
            json_body={"prompt": prompt},
            idempotency_key=idempotency_key,
        )
        data = self._unwrap(payload)
        if not isinstance(data, dict):
            raise QGuardianAPIError("Scan response did not contain an analysis result")
        return data

    async def get_analysis(self, analysis_id: str) -> dict[str, Any]:
        """Return one stored analysis result by ID."""
        return await self._data("GET", f"{_API_PREFIX}/analysis/{_quote(analysis_id)}")

    async def list_analyses(self, limit: int = 20) -> list[dict[str, Any]]:
        """Return recent analysis results (newest first)."""
        payload = await self._request(
            "GET", f"{_API_PREFIX}/analysis", params={"limit": _limit(limit)}
        )
        return self._items(payload)

    async def list_scans(self, limit: int = 100) -> list[dict[str, Any]]:
        """Return persisted security scan results (newest first)."""
        payload = await self._request(
            "GET", f"{_API_PREFIX}/scans", params={"limit": _limit(limit, maximum=500)}
        )
        return self._items(payload)

    async def get_scan(self, scan_id: str) -> dict[str, Any]:
        """Return one persisted security scan result by ID."""
        return await self._data("GET", f"{_API_PREFIX}/scans/{_quote(scan_id)}")

    async def start_scan(
        self,
        target: str,
        *,
        kind: str = "cv",
        k: int = 3,
        seed: int = 42,
        threshold: float = 0.5,
        ablate: bool = False,
        idempotency_key: str | None = None,
    ) -> dict[str, Any]:
        """Start a cross-validation or model-evaluation security scan job."""
        body = {
            "type": kind,
            "target": target,
            "k": k,
            "seed": seed,
            "threshold": threshold,
            "ablate": ablate,
        }
        return await self._data(
            "POST",
            f"{_API_PREFIX}/scans",
            json_body=body,
            idempotency_key=idempotency_key,
        )

    async def analytics_summary(self) -> dict[str, Any]:
        """Return the analytics summary used by the console dashboard."""
        return await self._data("GET", f"{_API_PREFIX}/analytics/summary")

    async def create_api_key(
        self,
        name: str,
        *,
        owner: str | None = None,
        roles: list[str] | None = None,
        scopes: list[str] | None = None,
        ttl_days: int | None = None,
    ) -> dict[str, Any]:
        """Create an API key and return its metadata plus the raw key.

        The raw key is returned by the server exactly once, in the ``api_key``
        field. Store it securely; it cannot be retrieved again.
        """
        body: dict[str, Any] = {"name": name, "roles": list(roles or ["service"])}
        if owner is not None:
            body["owner"] = owner
        if scopes is not None:
            body["scopes"] = list(scopes)
        if ttl_days is not None:
            body["ttl_days"] = ttl_days
        return await self._data("POST", f"{_API_PREFIX}/api-keys", json_body=body)

    async def list_api_keys(self, *, include_revoked: bool = False) -> list[dict[str, Any]]:
        """List API key metadata (admin permission required)."""
        payload = await self._request(
            "GET",
            f"{_API_PREFIX}/api-keys",
            params={"include_revoked": str(bool(include_revoked)).lower()},
        )
        return self._items(payload)

    async def get_api_key(self, key_id: str) -> dict[str, Any]:
        """Return one API key's metadata by ID."""
        return await self._data("GET", f"{_API_PREFIX}/api-keys/{_quote(key_id)}")

    async def revoke_api_key(self, key_id: str) -> dict[str, Any]:
        """Revoke an API key by ID."""
        return await self._data("POST", f"{_API_PREFIX}/api-keys/{_quote(key_id)}/revoke")

    async def rotate_api_key(self, key_id: str, *, ttl_days: int | None = None) -> dict[str, Any]:
        """Rotate an API key and return the new metadata plus raw key."""
        body: dict[str, Any] = {}
        if ttl_days is not None:
            body["ttl_days"] = ttl_days
        return await self._data(
            "POST",
            f"{_API_PREFIX}/api-keys/{_quote(key_id)}/rotate",
            json_body=body,
        )

    async def _data(
        self,
        method: str,
        path: str,
        *,
        json_body: dict[str, Any] | None = None,
        idempotency_key: str | None = None,
    ) -> dict[str, Any]:
        """Send a request whose successful payload must be an object."""
        payload = await self._request(
            method, path, json_body=json_body, idempotency_key=idempotency_key
        )
        data = self._unwrap(payload)
        if data is None:
            return {}
        if not isinstance(data, dict):
            raise QGuardianAPIError("Q-Guardian API returned an unexpected payload shape")
        return data


def _quote(value: str) -> str:
    """Percent-encode a path segment."""
    from urllib.parse import quote

    return quote(str(value), safe="")


def _limit(value: int, *, maximum: int = 200) -> int:
    """Clamp a limit argument to the range accepted by the API."""
    try:
        parsed = int(value)
    except (TypeError, ValueError):
        parsed = 20
    return max(1, min(parsed, maximum))
