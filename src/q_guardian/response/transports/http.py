"""HTTP transport: timeout, bounded response, retry with backoff+jitter, sanitized errors."""

from __future__ import annotations

import random
import time
from collections.abc import Callable, Collection
from dataclasses import dataclass
from typing import Any
from urllib.parse import urlsplit, urlunsplit

import structlog

from q_guardian.response.transports.ssrf import EndpointRejectedError, Resolver, resolve_endpoint

logger = structlog.get_logger(__name__)

# (url, headers, json_body, timeout, pinned_ip) -> (status_code, body_bytes)
Sender = Callable[[str, dict[str, str], Any, float, str | None], tuple[int, bytes]]
_RETRYABLE = {408, 425, 429, 500, 502, 503, 504}


@dataclass(frozen=True)
class TransportResult:
    ok: bool
    status_code: int = 0
    body: bytes = b""
    error: str = ""  # sanitized: a fixed phrase, never vendor text, URL or headers
    attempts: int = 0


def _pinned(url: str, ip: str) -> tuple[str, dict[str, str], dict[str, Any]]:
    """Rewrite ``url`` to connect to ``ip`` while keeping Host, SNI and cert checks on the name."""
    parts = urlsplit(url)
    host = parts.hostname or ""
    netloc_host = f"[{ip}]" if ":" in ip else ip
    port = f":{parts.port}" if parts.port else ""
    host_header = f"{host}{port}"
    rewritten = urlunsplit((parts.scheme, f"{netloc_host}{port}", parts.path, parts.query, ""))
    return rewritten, {"Host": host_header}, {"sni_hostname": host}


def _httpx_sender(max_bytes: int, httpx_transport: Any = None) -> Sender:
    def send(
        url: str, headers: dict[str, str], body: Any, timeout: float, ip: str | None
    ) -> tuple[int, bytes]:
        import httpx

        extensions: dict[str, Any] = {}
        if ip:
            url, extra, extensions = _pinned(url, ip)
            headers = {**headers, **extra}
        # verify=True: certificates are always checked. Redirects are never followed.
        with (
            httpx.Client(
                timeout=timeout, follow_redirects=False, verify=True, transport=httpx_transport
            ) as c,
            c.stream("POST", url, headers=headers, json=body, extensions=extensions) as r,
        ):
            buf = b""
            for chunk in r.iter_bytes():
                buf += chunk
                if len(buf) > max_bytes:
                    raise OverflowError
            return r.status_code, buf

    return send


class HttpTransport:
    def __init__(
        self,
        *,
        timeout_seconds: float = 10.0,
        max_retries: int = 3,
        total_deadline_seconds: float = 30.0,
        max_response_bytes: int = 1_000_000,
        backoff_base_seconds: float = 0.5,
        allow_hosts: Collection[str] = (),
        allow_private: bool = False,
        sender: Sender | None = None,
        httpx_transport: Any = None,
        resolver: Resolver | None = None,
        sleep: Callable[[float], None] = time.sleep,
        clock: Callable[[], float] = time.monotonic,
        jitter: Callable[[], float] = random.random,
    ) -> None:
        self._timeout = timeout_seconds
        self._retries = max(0, max_retries)
        self._deadline = total_deadline_seconds
        self._clock = clock
        self._max_bytes = max_response_bytes
        self._base = backoff_base_seconds
        self._allow_hosts = allow_hosts
        self._allow_private = allow_private
        self._sender = sender or _httpx_sender(max_response_bytes, httpx_transport)
        self._resolver = resolver
        self._sleep = sleep
        self._jitter = jitter

    def post(self, url: str, body: Any, headers: dict[str, str] | None = None) -> TransportResult:
        kw: dict[str, Any] = {
            "allow_hosts": self._allow_hosts,
            "allow_private": self._allow_private,
        }
        if self._resolver is not None:
            kw["resolver"] = self._resolver
        try:
            _, ips = resolve_endpoint(url, **kw)
        except EndpointRejectedError as e:
            return TransportResult(False, error=str(e), attempts=0)
        ip = ips[0] if ips else None
        attempts = 0
        started = self._clock()
        result = TransportResult(False, error="request failed")
        while attempts <= self._retries:
            remaining = self._deadline - (self._clock() - started)
            if attempts and remaining <= 0:
                return TransportResult(False, error="delivery deadline exceeded", attempts=attempts)
            attempts += 1
            # The per-request timeout is kept but can never outlast the overall deadline.
            result = self._once(url, body, headers or {}, attempts, ip, max(0.001, remaining))
            if result.ok or not self._retryable(result) or attempts > self._retries:
                break
            delay = self._base * (2 ** (attempts - 1)) * (0.5 + self._jitter())
            if delay >= self._deadline - (self._clock() - started):
                return TransportResult(False, error="delivery deadline exceeded", attempts=attempts)
            self._sleep(delay)
        return result

    @staticmethod
    def _retryable(r: TransportResult) -> bool:
        if r.status_code == 0:
            return r.error != "response too large"
        return r.status_code in _RETRYABLE

    def _once(
        self,
        url: str,
        body: Any,
        headers: dict[str, str],
        attempts: int,
        ip: str | None,
        remaining: float,
    ) -> TransportResult:
        try:
            status, data = self._sender(url, headers, body, min(self._timeout, remaining), ip)
        except OverflowError:
            return TransportResult(False, error="response too large", attempts=attempts)
        except TimeoutError:
            return TransportResult(False, error="request timed out", attempts=attempts)
        except Exception as e:
            name = type(e).__name__
            logger.warning("http_transport_error", error_type=name)
            err = "request timed out" if "Timeout" in name else "request failed"
            return TransportResult(False, error=err, attempts=attempts)
        if len(data) > self._max_bytes:
            return TransportResult(False, status, error="response too large", attempts=attempts)
        if 200 <= status < 300:
            return TransportResult(True, status, data, attempts=attempts)
        if 300 <= status < 400:  # never followed: a redirect can point at an internal host
            return TransportResult(False, status, error="redirect refused", attempts=attempts)
        if status in (401, 403):
            return TransportResult(False, status, error="authentication failed", attempts=attempts)
        return TransportResult(False, status, error=f"http status {status}", attempts=attempts)
