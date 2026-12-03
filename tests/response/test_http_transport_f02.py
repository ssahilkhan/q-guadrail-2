"""F-02: real httpx client path (MockTransport at the socket boundary) + integration delivery.

No local TLS server is used (no cert tooling in the env), so TLS certificate verification is
asserted via client configuration, not by a handshake against a bad certificate.
"""

from __future__ import annotations

import json
from typing import Any

import httpx
import pytest

from q_guardian.response.data import IntegrationConfig
from q_guardian.response.enums import IntegrationType
from q_guardian.response.integrations.webhook import WebhookIntegration
from q_guardian.response.transports.http import HttpTransport

PUBLIC = "93.184.216.34"
URL = "https://hooks.example.com/in?x=1"


def _transport(handler, resolver=None, **kw: Any) -> HttpTransport:
    return HttpTransport(
        httpx_transport=httpx.MockTransport(handler),
        resolver=resolver or (lambda host: [PUBLIC]),
        sleep=lambda _s: None,
        jitter=lambda: 0.5,
        **kw,
    )


def test_success_pins_ip_and_keeps_host_header() -> None:
    seen: list[httpx.Request] = []

    def h(req: httpx.Request) -> httpx.Response:
        seen.append(req)
        return httpx.Response(200, json={"ok": True})

    r = _transport(h).post(URL, {"a": 1}, {"Authorization": "Bearer t"})
    assert r.ok and r.attempts == 1
    assert seen[0].url.host == PUBLIC  # connect target is the vetted IP, no second resolution
    assert seen[0].headers["host"] == "hooks.example.com"
    assert seen[0].extensions["sni_hostname"] == "hooks.example.com"
    assert json.loads(seen[0].content) == {"a": 1}


def test_dns_rebinding_second_answer_is_never_used() -> None:
    answers = iter([[PUBLIC], ["10.0.0.5"]])
    seen: list[str] = []

    def h(req: httpx.Request) -> httpx.Response:
        seen.append(req.url.host)
        return httpx.Response(503) if len(seen) == 1 else httpx.Response(200)

    r = _transport(h, resolver=lambda host: next(answers)).post(URL, {})
    assert r.ok and seen == [PUBLIC, PUBLIC]  # retry reuses the vetted IP


@pytest.mark.parametrize(
    "ip", ["127.0.0.1", "10.1.2.3", "169.254.169.254", "::1", "::ffff:10.0.0.1"]
)
def test_private_destinations_rejected_without_sending(ip: str) -> None:
    calls = []
    r = _transport(lambda q: calls.append(q) or httpx.Response(200), resolver=lambda h: [ip]).post(
        URL, {}
    )
    assert not r.ok and r.attempts == 0 and not calls


@pytest.mark.parametrize(
    "url",
    ["http://hooks.example.com/", "https://user:pw@hooks.example.com/", "ftp://x.example.com"],
)
def test_invalid_destination_rejected(url: str) -> None:
    r = _transport(lambda q: httpx.Response(200)).post(url, {})
    assert not r.ok and r.attempts == 0
    assert "pw" not in (r.error or "")


def test_redirect_is_refused_not_followed() -> None:
    hits: list[str] = []

    def h(req: httpx.Request) -> httpx.Response:
        hits.append(str(req.url))
        return httpx.Response(302, headers={"Location": "https://169.254.169.254/latest"})

    r = _transport(h).post(URL, {})
    assert not r.ok and r.error == "redirect refused" and len(hits) == 1


@pytest.mark.parametrize("status", [401, 403])
def test_auth_failure_not_retried(status: int) -> None:
    n = []
    r = _transport(lambda q: n.append(1) or httpx.Response(status)).post(URL, {})
    assert not r.ok and r.error == "authentication failed" and r.attempts == 1 and len(n) == 1


def test_timeout_is_retried_then_reported() -> None:
    def h(req: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("slow", request=req)

    r = _transport(h, max_retries=2).post(URL, {})
    assert not r.ok and r.error == "request timed out" and r.attempts == 3


def test_unreachable_is_reported() -> None:
    def h(req: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("refused", request=req)

    r = _transport(h, max_retries=1).post(URL, {})
    assert not r.ok and r.error == "request failed" and r.attempts == 2


def test_oversized_response_rejected() -> None:
    r = _transport(lambda q: httpx.Response(200, content=b"x" * 5000), max_response_bytes=100).post(
        URL, {}
    )
    assert not r.ok and r.error == "response too large"


def _hook(handler) -> WebhookIntegration:
    return WebhookIntegration(
        IntegrationConfig(
            integration_type=IntegrationType.CUSTOM,
            name="webhook",
            endpoint=URL,
            api_key="tok-123",
        ),
        transport=_transport(handler),
    )


def test_malformed_2xx_body_is_delivered_without_parsed_data() -> None:
    res = _hook(lambda q: httpx.Response(200, content=b"<<not json")).deliver({"a": 1}, "c1")
    assert res.status == "delivered" and res.response_data == {}


def test_secrets_redacted_and_payload_bounded() -> None:
    sent: list[bytes] = []

    def h(req: httpx.Request) -> httpx.Response:
        sent.append(req.content)
        return httpx.Response(200, json={})

    _hook(h).deliver(
        {"password": "hunter2", "note": "x" * 10_000, "nested": {"api_key": "k", "ok": 1}}, "c2"
    )
    body = sent[0].decode()
    assert "hunter2" not in body and '"api_key":"[REDACTED]"' in body
    assert len(body) < 5000


def test_duplicate_delivery_suppressed_after_success() -> None:
    n = []
    hook = _hook(
        lambda q: n.append(q.headers.get("idempotency-key")) or httpx.Response(200, json={})
    )
    a = hook.deliver({"a": 1}, "same")
    b = hook.deliver({"a": 1}, "same")
    assert a.status == b.status == "delivered" and len(n) == 1
    assert b.metadata["duplicate_suppressed"] is True
    hook.deliver({"a": 2}, "same")  # different content is a new delivery
    assert len(n) == 2


def test_failed_delivery_is_not_remembered_so_retry_can_succeed() -> None:
    state = {"ok": False}
    hook = _hook(lambda q: httpx.Response(200 if state["ok"] else 401))
    assert hook.deliver({"a": 1}, "cid").status != "delivered"
    state["ok"] = True
    assert hook.deliver({"a": 1}, "cid").status == "delivered"


def test_api_key_never_in_result_or_repr() -> None:
    res = _hook(lambda q: httpx.Response(200, json={})).deliver({"a": 1}, "c3")
    assert "tok-123" not in res.model_dump_json()
    assert "tok-123" not in repr(IntegrationConfig(api_key="tok-123"))
