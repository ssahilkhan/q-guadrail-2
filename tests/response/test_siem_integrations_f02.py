"""F-02: the five SIEM/SOAR integrations deliver through the secured HttpTransport.

Real ``HttpTransport`` + real httpx client; only the socket is replaced (MockTransport) and
DNS is stubbed. Each integration is driven through its real public methods.
"""

from __future__ import annotations

import json
from typing import TYPE_CHECKING, Any

import httpx
import pytest
from pydantic import SecretStr

from q_guardian.audit import get_emitter_registry
from q_guardian.response.data import IntegrationConfig
from q_guardian.response.integrations import (
    CortexIntegration,
    QRadarIntegration,
    SentinelIntegration,
    ServiceNowIntegration,
    SplunkIntegration,
)
from q_guardian.response.transports.http import HttpTransport

if TYPE_CHECKING:
    from collections.abc import Callable

    from q_guardian.response.integrations._base import IntegrationBase

PUBLIC = "93.184.216.34"
TOKEN = "tok-SUPERSECRET-123"


def _transport(handler: Callable[[httpx.Request], httpx.Response], **kw: Any) -> HttpTransport:
    return HttpTransport(
        httpx_transport=httpx.MockTransport(handler),
        resolver=kw.pop("resolver", lambda host: [PUBLIC]),
        sleep=lambda _s: None,
        jitter=lambda: 0.5,
        **kw,
    )


# (class, call, expected path, expected auth header name, expected auth value prefix)
CASES: list[tuple[type[IntegrationBase], Callable[[Any, str], Any], str, str, str]] = [
    (
        SplunkIntegration,
        lambda i, c: i.send_event("src", "st", {"k": "v"}, correlation_id=c),
        "/services/collector/event",
        "authorization",
        "Splunk ",
    ),
    (
        QRadarIntegration,
        lambda i, c: i.send_offense("desc", 5, correlation_id=c),
        "/api/siem/offenses",
        "sec",
        "",
    ),
    (
        SentinelIntegration,
        lambda i, c: i.send_incident("title", "high", correlation_id=c),
        "/incidents",
        "authorization",
        "Bearer ",
    ),
    (
        ServiceNowIntegration,
        lambda i, c: i.create_incident("short", correlation_id=c),
        "/api/now/table/incident",
        "authorization",
        "Bearer ",
    ),
    (
        CortexIntegration,
        lambda i, c: i.create_case("case", 2, correlation_id=c),
        "/api/case",
        "authorization",
        "Bearer ",
    ),
]
IDS = [c[0].__name__ for c in CASES]


def _make(cls: type[IntegrationBase], transport: HttpTransport | None, **cfg: Any) -> Any:
    base: dict[str, Any] = {
        "integration_type": cls.TYPE,
        "name": cls.NAME,
        "enabled": True,
        "endpoint": "https://siem.example.com/base",
        "api_key": SecretStr(TOKEN),
    }
    base.update(cfg)
    return cls(IntegrationConfig(**base), transport=transport)


class _Capture:
    def __init__(self) -> None:
        self.events: list[Any] = []

    async def emit(self, event: Any) -> None:
        self.events.append(event)


@pytest.fixture
def audit():
    registry = get_emitter_registry()
    cap = _Capture()
    registry.register(cap)
    yield cap
    registry._emitters.remove(cap)


@pytest.mark.parametrize(("cls", "call", "path", "hdr", "prefix"), CASES, ids=IDS)
def test_delivers_over_https_with_auth_and_correlation(cls, call, path, hdr, prefix) -> None:
    seen: list[httpx.Request] = []

    def h(req: httpx.Request) -> httpx.Response:
        seen.append(req)
        return httpx.Response(200, json={"id": "42"})

    result = call(_make(cls, _transport(h)), "corr-1")
    assert result.status == "delivered" and result.success is True
    assert result.response_data == {"id": "42"}
    (req,) = seen
    assert req.url.scheme == "https" and req.url.path == "/base" + path
    assert req.headers[hdr] == f"{prefix}{TOKEN}"
    assert req.headers["x-correlation-id"] == "corr-1"
    assert req.headers["host"] == "siem.example.com"  # IP-pinned, name preserved
    assert req.url.host == PUBLIC


@pytest.mark.parametrize(("cls", "call", "path", "hdr", "prefix"), CASES, ids=IDS)
def test_secret_never_in_result_or_audit(cls, call, path, hdr, prefix, audit) -> None:
    result = call(_make(cls, _transport(lambda r: httpx.Response(200, json={}))), "corr-2")
    assert TOKEN not in repr(result) and TOKEN not in result.model_dump_json()
    assert TOKEN not in str([e.model_dump() for e in audit.events])


@pytest.mark.parametrize(("cls", "call", "path", "hdr", "prefix"), CASES, ids=IDS)
def test_server_error_retried_then_not_delivered_and_sanitized(
    cls, call, path, hdr, prefix, audit
) -> None:
    n = {"c": 0}

    def h(req: httpx.Request) -> httpx.Response:
        n["c"] += 1
        return httpx.Response(503, text=f"vendor says leak {TOKEN}")

    result = call(_make(cls, _transport(h, max_retries=2)), "corr-3")
    assert n["c"] == 3 and result.metadata["attempts"] == 3
    assert result.status == "not_delivered" and result.success is False
    assert TOKEN not in result.error and "vendor" not in result.error
    assert any(e.event_type == "response_failed" for e in audit.events)


@pytest.mark.parametrize(("cls", "call", "path", "hdr", "prefix"), CASES, ids=IDS)
def test_timeout_and_connection_failure_not_delivered(cls, call, path, hdr, prefix) -> None:
    def timeout(req: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("slow", request=req)

    def refused(req: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("refused", request=req)

    for handler, msg in ((timeout, "timed out"), (refused, "request failed")):
        result = call(_make(cls, _transport(handler, max_retries=1)), "corr-4")
        assert result.status == "not_delivered" and msg in result.error
        assert result.metadata["attempts"] == 2


@pytest.mark.parametrize(("cls", "call", "path", "hdr", "prefix"), CASES, ids=IDS)
@pytest.mark.parametrize(
    "endpoint",
    [
        "http://siem.example.com",  # no TLS
        "https://user:pw@siem.example.com",  # embedded credentials
        "https://169.254.169.254",  # cloud metadata
        "https://127.0.0.1:8443",  # loopback
        "https://10.0.0.5",  # private
    ],
)
def test_unsafe_destination_is_never_contacted(cls, call, path, hdr, prefix, endpoint) -> None:
    def h(req: httpx.Request) -> httpx.Response:  # pragma: no cover - must not run
        raise AssertionError("request must not be sent")

    result = call(_make(cls, _transport(h), endpoint=endpoint), "corr-5")
    assert result.status == "not_delivered" and result.success is False
    assert "pw" not in result.error and endpoint not in result.error


@pytest.mark.parametrize(("cls", "call", "path", "hdr", "prefix"), CASES, ids=IDS)
def test_dns_resolving_to_private_address_refused(cls, call, path, hdr, prefix) -> None:
    def h(req: httpx.Request) -> httpx.Response:  # pragma: no cover - must not run
        raise AssertionError("request must not be sent")

    t = _transport(h, resolver=lambda host: ["10.1.2.3"])
    result = call(_make(cls, t), "corr-6")
    assert result.status == "not_delivered" and "non-public" in result.error


@pytest.mark.parametrize(("cls", "call", "path", "hdr", "prefix"), CASES, ids=IDS)
def test_redirect_to_internal_host_is_not_followed(cls, call, path, hdr, prefix) -> None:
    seen: list[str] = []

    def h(req: httpx.Request) -> httpx.Response:
        seen.append(str(req.url))
        return httpx.Response(302, headers={"Location": "https://169.254.169.254/latest"})

    result = call(_make(cls, _transport(h)), "corr-7")
    assert len(seen) == 1
    assert result.status == "not_delivered" and "redirect" in result.error


@pytest.mark.parametrize(("cls", "call", "path", "hdr", "prefix"), CASES, ids=IDS)
def test_disabled_and_unconfigured_send_nothing(cls, call, path, hdr, prefix) -> None:
    def h(req: httpx.Request) -> httpx.Response:  # pragma: no cover - must not run
        raise AssertionError("request must not be sent")

    assert call(_make(cls, _transport(h), enabled=False), "c").error == "integration disabled"
    assert call(_make(cls, None), "c").error == "no transport configured"
    assert call(_make(cls, _transport(h), endpoint=""), "c").error == "no transport configured"


@pytest.mark.parametrize(("cls", "call", "path", "hdr", "prefix"), CASES, ids=IDS)
def test_idempotent_replay_sends_once(cls, call, path, hdr, prefix) -> None:
    n = {"c": 0}

    def h(req: httpx.Request) -> httpx.Response:
        n["c"] += 1
        return httpx.Response(200, json={})

    integ = _make(cls, _transport(h))
    first = call(integ, "same-corr")
    again = call(integ, "same-corr")
    assert n["c"] == 1
    assert first.status == again.status == "delivered"
    assert again.metadata.get("duplicate_suppressed") is True


@pytest.mark.parametrize(("cls", "call", "path", "hdr", "prefix"), CASES, ids=IDS)
def test_oversized_payload_is_bounded_and_secret_keys_redacted(
    cls, call, path, hdr, prefix
) -> None:
    bodies: list[Any] = []

    def h(req: httpx.Request) -> httpx.Response:
        bodies.append(json.loads(req.content))
        return httpx.Response(200, json={})

    integ = _make(cls, _transport(h))
    integ._deliver(
        path,
        {"password": "hunter2", "api_key": "k", "blob": "x" * 500_000, "ok": 1},
        {},
        {},
        "corr-9",
    )
    (body,) = bodies
    assert len(json.dumps(body)) <= 70 * 1024
    assert "hunter2" not in json.dumps(body)


def test_caller_secrets_in_response_and_metadata_are_redacted() -> None:
    """The result stores caller input (query, description); credentials in it must not survive."""
    integ = _make(SplunkIntegration, _transport(lambda r: httpx.Response(200, json={})))
    result = integ.send_alert(
        "a", "high", search_query="index=x password=hunter2", correlation_id="c"
    )
    assert "hunter2" not in result.model_dump_json()
    sentinel = _make(SentinelIntegration, _transport(lambda r: httpx.Response(200, json={})))
    r2 = sentinel.send_incident(
        "t", "high", description="Bearer abc.def.ghi leaked", correlation_id="d"
    )
    assert "abc.def.ghi" not in r2.model_dump_json()
