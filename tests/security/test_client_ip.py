"""Trusted-proxy-aware client IP resolution shared by both rate limiters."""

from __future__ import annotations

from pathlib import Path

import pytest
from httpx import ASGITransport, AsyncClient
from pydantic import ValidationError
from starlette.requests import Request

from q_guardian.config.settings import RateLimitSettings, get_settings

REPO_ROOT = Path(__file__).resolve().parents[2]
PROXY = "10.0.0.5"
TRUSTED = '["10.0.0.0/8", "2001:db8:ffff::/48"]'


@pytest.fixture(autouse=True)
def _fresh_settings(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.delenv("RATE_LIMIT_TRUSTED_PROXIES", raising=False)
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


def _trust(monkeypatch: pytest.MonkeyPatch, value: str = TRUSTED) -> None:
    monkeypatch.setenv("RATE_LIMIT_TRUSTED_PROXIES", value)
    get_settings.cache_clear()


def _resolve(peer: str | None, *forwarded: str) -> str:
    from q_guardian.security.client_ip import resolve_client_ip

    scope = {
        "type": "http",
        "headers": [(b"x-forwarded-for", value.encode()) for value in forwarded],
        "client": (peer, 40000) if peer is not None else None,
    }
    return resolve_client_ip(Request(scope))


def test_no_proxy_is_trusted_by_default() -> None:
    assert RateLimitSettings(_env_file=None).trusted_proxies == []
    assert _resolve("127.0.0.1", "198.51.100.1") == "127.0.0.1"


def test_untrusted_peer_cannot_set_its_identity(monkeypatch: pytest.MonkeyPatch) -> None:
    _trust(monkeypatch)
    assert _resolve("203.0.113.9", "198.51.100.1") == "203.0.113.9"


@pytest.mark.parametrize(
    ("forwarded", "expected"),
    [
        (("198.51.100.7",), "198.51.100.7"),
        # The client wrote the left entry; the proxy appended the right one.
        (("1.1.1.1, 198.51.100.7",), "198.51.100.7"),
        (("198.51.100.7, 10.1.1.1, 10.2.2.2",), "198.51.100.7"),
        # A second header line must not let the first (client-sent) one win.
        (("1.1.1.1", "198.51.100.7"), "198.51.100.7"),
        (("garbage, 198.51.100.7",), "198.51.100.7"),
        (("10.9.9.9, 10.1.1.1",), "10.9.9.9"),
        ((), PROXY),
        (("",), PROXY),
        (("198.51.100.7, not-an-ip",), PROXY),
        (("198.51.100.7:5555",), PROXY),
    ],
)
def test_trusted_peer_chain_is_read_right_to_left(
    monkeypatch: pytest.MonkeyPatch, forwarded: tuple[str, ...], expected: str
) -> None:
    _trust(monkeypatch)
    assert _resolve(PROXY, *forwarded) == expected


def test_ipv6_proxy_and_client_spelling_is_canonical(monkeypatch: pytest.MonkeyPatch) -> None:
    _trust(monkeypatch)
    assert _resolve("2001:db8:ffff::1", "2001:0DB8:0000::0001") == "2001:db8::1"


def test_ipv4_mapped_peer_matches_ipv4_network(monkeypatch: pytest.MonkeyPatch) -> None:
    _trust(monkeypatch)
    assert _resolve("::ffff:10.0.0.5", "198.51.100.7") == "198.51.100.7"


def test_non_ip_and_missing_peers(monkeypatch: pytest.MonkeyPatch) -> None:
    _trust(monkeypatch)
    assert _resolve("testclient", "198.51.100.7") == "testclient"
    assert _resolve(None, "198.51.100.7") == "unknown"


@pytest.mark.parametrize(
    ("peer", "forwarded", "expected"),
    [
        # Direct IPv6 client: its header is ignored.
        ("2001:db8:1::9", "198.51.100.1", "2001:db8:1::9"),
        # Mixed families across two trusted proxies.
        (PROXY, "1.1.1.1, 2001:db8:1::9, 2001:db8:ffff::2", "2001:db8:1::9"),
        ("2001:db8:ffff::1", "1.1.1.1, 198.51.100.7, 10.1.1.1", "198.51.100.7"),
        # An IPv4-mapped hop is the same client, and the same proxy, as plain IPv4.
        (PROXY, "::ffff:198.51.100.7", "198.51.100.7"),
        (PROXY, "198.51.100.7, ::ffff:10.1.1.1", "198.51.100.7"),
        (PROXY, "  198.51.100.7  ,10.1.1.1", "198.51.100.7"),
        # Malformed at or inside the trusted part of the chain: fall back to the peer.
        (PROXY, "198.51.100.7,", PROXY),
        (PROXY, ",,,", PROXY),
        (PROXY, "198.51.100.7, unknown, 10.1.1.1", PROXY),
        (PROXY, "[2001:db8::1]", PROXY),
        (PROXY, "198.51.100.0/24", PROXY),
    ],
)
def test_proxy_chain_edge_cases(
    monkeypatch: pytest.MonkeyPatch, peer: str, forwarded: str, expected: str
) -> None:
    _trust(monkeypatch)
    assert _resolve(peer, forwarded) == expected


@pytest.mark.parametrize("proxy", ["192.0.2.10", "2001:db8::10"])
def test_single_address_entry_trusts_only_that_address(
    monkeypatch: pytest.MonkeyPatch, proxy: str
) -> None:
    _trust(monkeypatch, f'["{proxy}"]')
    assert _resolve(proxy, "198.51.100.7") == "198.51.100.7"
    neighbour = proxy[:-1] + "1"
    assert _resolve(neighbour, "198.51.100.7") == neighbour


def test_other_forwarding_headers_are_not_read(monkeypatch: pytest.MonkeyPatch) -> None:
    from q_guardian.security.client_ip import resolve_client_ip

    _trust(monkeypatch)
    scope = {
        "type": "http",
        "headers": [(b"x-real-ip", b"198.51.100.1"), (b"forwarded", b"for=198.51.100.2")],
        "client": (PROXY, 40000),
    }
    assert resolve_client_ip(Request(scope)) == PROXY


@pytest.mark.parametrize(
    "value", ['["*"]', '["proxy.internal"]', '["10.0.0.1/8"]', '["0.0.0.0/0"]', '["::/0"]']
)
def test_invalid_or_trust_everyone_configuration_is_rejected(
    monkeypatch: pytest.MonkeyPatch, value: str
) -> None:
    monkeypatch.setenv("RATE_LIMIT_TRUSTED_PROXIES", value)
    with pytest.raises(ValidationError):
        RateLimitSettings(_env_file=None)


@pytest.mark.asyncio
async def test_login_limit_follows_the_client_behind_a_trusted_proxy(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from q_guardian.api.app import create_app

    _trust(monkeypatch)
    transport = ASGITransport(app=create_app(), client=(PROXY, 40000))
    async with AsyncClient(transport=transport, base_url="http://test") as client:

        async def attempt(forwarded: str) -> int:
            response = await client.post(
                "/api/v1/auth/login",
                json={"username": "proxied-probe", "password": "wrong-password"},
                headers={"X-Forwarded-For": forwarded},
            )
            return response.status_code

        # Rotating the client-written prefix does not buy a new bucket.
        spoofed = [await attempt(f"192.0.2.{i}, 198.51.100.20") for i in range(6)]
        other_client = await attempt("198.51.100.21")

    assert spoofed[5] == 429, spoofed
    assert 429 not in spoofed[:5], spoofed
    assert other_client != 429


@pytest.mark.asyncio
async def test_api_limit_follows_the_client_behind_a_trusted_proxy(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from q_guardian.api.app import create_app

    monkeypatch.setenv("RATE_LIMIT_ENABLED", "true")
    monkeypatch.setenv("RATE_LIMIT_REQUESTS", "3")
    _trust(monkeypatch)
    transport = ASGITransport(app=create_app(), client=(PROXY, 40000))
    async with AsyncClient(transport=transport, base_url="http://test") as client:

        async def get(forwarded: str) -> int:
            response = await client.get(
                "/api/v1/health", headers={"X-Forwarded-For": forwarded}
            )
            return response.status_code

        spoofed = [await get(f"192.0.2.{i}, 198.51.100.30") for i in range(4)]
        other_client = await get("198.51.100.31")

    assert spoofed[3] == 429, spoofed
    assert 429 not in spoofed[:3], spoofed
    assert other_client != 429


@pytest.mark.parametrize("launcher", ["docker/Dockerfile", "Makefile"])
def test_server_launchers_disable_uvicorn_proxy_headers(launcher: str) -> None:
    lines = (REPO_ROOT / launcher).read_text(encoding="utf-8").splitlines()
    commands = [line for line in lines if "uvicorn " in line and "--host" in line]
    assert commands
    assert all("--no-proxy-headers" in line for line in commands), commands


def test_run_script_disables_uvicorn_proxy_headers() -> None:
    assert "proxy_headers=False" in (REPO_ROOT / "run.py").read_text(encoding="utf-8")
