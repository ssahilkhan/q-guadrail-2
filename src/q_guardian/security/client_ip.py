"""Client IP resolution for requests that may arrive through reverse proxies.

This module is the only interpreter of ``X-Forwarded-For``. The server must
run with Uvicorn's own proxy-header handling disabled
(``--no-proxy-headers`` / ``proxy_headers=False``); otherwise Uvicorn
rewrites ``request.client`` under a second, separate trust list
(``FORWARDED_ALLOW_IPS``) before the application sees it. The only trust
list used here is ``RATE_LIMIT_TRUSTED_PROXIES``.
"""

from __future__ import annotations

import ipaddress
from typing import TYPE_CHECKING

from q_guardian.config.settings import get_settings

if TYPE_CHECKING:
    from starlette.requests import Request

_Address = ipaddress.IPv4Address | ipaddress.IPv6Address


def _parse_ip(value: str) -> _Address | None:
    """Parse an IP address, unwrapping IPv4-mapped IPv6; None if malformed."""
    try:
        address = ipaddress.ip_address(value.strip())
    except ValueError:
        return None
    return getattr(address, "ipv4_mapped", None) or address


def resolve_client_ip(request: Request) -> str:
    """Return the address of the client that sent a request.

    The direct peer is the client unless it is a configured trusted proxy.
    Behind a trusted proxy, ``X-Forwarded-For`` is read right to left (each
    proxy appends, so anything left of the first untrusted hop is
    client-written) and the first address that is not itself a trusted proxy
    wins. If every hop is trusted, the leftmost one is returned. A missing or
    malformed entry falls back to the peer.

    Args:
        request: The incoming HTTP request.

    Returns:
        The client address, the raw peer value when it is not trusted, or
        ``"unknown"`` when the server reports no peer.
    """
    peer = request.client.host if request.client else "unknown"
    networks = [ipaddress.ip_network(n) for n in get_settings().rate_limit.trusted_proxies]

    def is_trusted(address: _Address) -> bool:
        return any(address in network for network in networks)

    peer_ip = _parse_ip(peer)
    if peer_ip is None or not is_trusted(peer_ip):
        return peer

    client = peer
    hops = ",".join(request.headers.getlist("x-forwarded-for")).split(",")
    for hop in reversed(hops):
        address = _parse_ip(hop)
        if address is None:
            return peer
        client = str(address)
        if not is_trusted(address):
            break
    return client
