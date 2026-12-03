"""F-02: IPv6 transition-address SSRF bypasses and the overall delivery deadline."""

from __future__ import annotations

import httpx
import pytest

from q_guardian.response.transports.http import HttpTransport
from q_guardian.response.transports.ssrf import EndpointRejectedError, validate_endpoint

# IPv6 forms that make a router/kernel connect to an internal IPv4 host.
EMBEDDED_PRIVATE = [
    "::ffff:127.0.0.1",  # IPv4-mapped loopback
    "::ffff:169.254.169.254",  # IPv4-mapped metadata service
    "64:ff9b::7f00:1",  # NAT64 -> 127.0.0.1
    "64:ff9b::a9fe:a9fe",  # NAT64 -> 169.254.169.254
    "64:ff9b::a00:5",  # NAT64 -> 10.0.0.5
    "64:ff9b:1::c0a8:101",  # local-use NAT64 -> 192.168.1.1
    "2002:7f00:1::",  # 6to4 -> 127.0.0.1
    "2002:a9fe:a9fe::1",  # 6to4 -> 169.254.169.254
    "2002:0a00:0005::",  # 6to4 -> 10.0.0.5
    "2001:0:4136:e378:8000:63bf:80ff:fffe",  # Teredo client 127.0.0.1
]
PLAIN_PRIVATE = [
    "127.0.0.1",
    "10.1.2.3",
    "172.16.0.9",
    "192.168.0.1",
    "169.254.169.254",
    "100.64.0.1",
    "0.0.0.0",
    "::1",
    "fe80::1",
    "fc00::1",
    "224.0.0.1",
]


@pytest.mark.parametrize("addr", EMBEDDED_PRIVATE + PLAIN_PRIVATE)
def test_literal_address_to_internal_host_rejected(addr: str) -> None:
    with pytest.raises(EndpointRejectedError):
        validate_endpoint(f"https://[{addr}]/x" if ":" in addr else f"https://{addr}/x")


@pytest.mark.parametrize("addr", EMBEDDED_PRIVATE)
def test_dns_answer_with_transition_address_rejected(addr: str) -> None:
    with pytest.raises(EndpointRejectedError):
        validate_endpoint("https://evil.example.com", resolver=lambda h: [addr])


def test_any_bad_answer_in_a_multi_record_response_rejects() -> None:
    with pytest.raises(EndpointRejectedError):
        validate_endpoint(
            "https://evil.example.com", resolver=lambda h: ["93.184.216.34", "64:ff9b::7f00:1"]
        )


def test_public_addresses_including_public_nat64_still_allowed() -> None:
    assert validate_endpoint("https://ok.example.com", resolver=lambda h: ["93.184.216.34"])
    # NAT64 wrapping a PUBLIC IPv4 (93.184.216.34) is legitimate
    assert validate_endpoint("https://ok.example.com", resolver=lambda h: ["64:ff9b::5db8:d822"])


def test_redirect_to_prohibited_destination_not_followed() -> None:
    hits: list[str] = []

    def h(req: httpx.Request) -> httpx.Response:
        hits.append(str(req.url))
        return httpx.Response(307, headers={"Location": "https://[64:ff9b::7f00:1]/"})

    t = HttpTransport(
        httpx_transport=httpx.MockTransport(h),
        resolver=lambda x: ["93.184.216.34"],
        sleep=lambda _s: None,
    )
    r = t.post("https://hooks.example.com/in", {})
    assert not r.ok and r.error == "redirect refused" and len(hits) == 1


class _Clock:
    def __init__(self) -> None:
        self.now = 0.0

    def __call__(self) -> float:
        return self.now

    def sleep(self, seconds: float) -> None:
        self.now += seconds


def test_total_deadline_stops_retries_and_caps_request_timeout() -> None:
    clock = _Clock()
    timeouts: list[float] = []

    def sender(url, headers, body, timeout, ip):
        timeouts.append(timeout)
        clock.now += 4.0  # every attempt burns 4s
        return 503, b""

    t = HttpTransport(
        sender=sender,
        resolver=lambda h: ["93.184.216.34"],
        timeout_seconds=10.0,
        max_retries=10,
        backoff_base_seconds=1.0,
        total_deadline_seconds=10.0,
        sleep=clock.sleep,
        clock=clock,
        jitter=lambda: 0.5,
    )
    r = t.post("https://hooks.example.com/in", {})
    assert not r.ok and r.error == "delivery deadline exceeded"
    assert r.attempts < 11  # retries did not run to max_retries
    assert clock.now <= 10.0 + 4.0  # never more than one attempt past the deadline
    assert timeouts[0] == 10.0 and all(x <= 10.0 for x in timeouts)
    assert timeouts[-1] < timeouts[0]  # later attempts get only the remaining budget


def test_deadline_does_not_affect_a_fast_success() -> None:
    t = HttpTransport(
        sender=lambda *a: (200, b"{}"),
        resolver=lambda h: ["93.184.216.34"],
        total_deadline_seconds=5.0,
    )
    assert t.post("https://hooks.example.com/in", {}).ok


@pytest.mark.parametrize("ip", ["::127.0.0.1", "::10.0.0.1", "::a9fe:a9fe", "fec0::1"])
def test_deprecated_ipv6_ranges_are_rejected(ip: str) -> None:
    from q_guardian.response.transports.ssrf import EndpointRejectedError, resolve_endpoint

    with pytest.raises(EndpointRejectedError):
        resolve_endpoint(f"https://[{ip}]/")
    with pytest.raises(EndpointRejectedError):
        resolve_endpoint("https://x.example.com/", resolver=lambda h: ["93.184.216.34", ip])
