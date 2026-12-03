"""Endpoint validation (E-D6): https only, no userinfo, no private/link-local/metadata targets."""

from __future__ import annotations

import ipaddress
import socket
from collections.abc import Callable, Collection
from urllib.parse import urlsplit

Resolver = Callable[[str], list[str]]


class EndpointRejectedError(ValueError):
    """The endpoint is not allowed. The message never contains the URL."""


def _resolve(host: str) -> list[str]:
    return [str(i[4][0]) for i in socket.getaddrinfo(host, None)]


_NAT64 = ipaddress.ip_network("64:ff9b::/96")
_NAT64_LOCAL = ipaddress.ip_network("64:ff9b:1::/48")
_SIXTOFOUR = ipaddress.ip_network("2002::/16")
_TEREDO = ipaddress.ip_network("2001::/32")
# Deprecated ranges Python does not flag as non-global: IPv4-compatible and site-local.
_V4_COMPAT = ipaddress.ip_network("::/96")
_SITE_LOCAL = ipaddress.ip_network("fec0::/10")


def _embedded_v4(ip: ipaddress.IPv6Address) -> ipaddress.IPv4Address | None:
    """The IPv4 address an IPv6 transition address would reach, if it carries one."""
    if ip.ipv4_mapped:
        return ip.ipv4_mapped
    if ip in _NAT64 or ip in _NAT64_LOCAL:
        return ipaddress.IPv4Address(ip.packed[-4:])
    if ip in _SIXTOFOUR:
        return ipaddress.IPv4Address(ip.packed[2:6])
    if ip in _TEREDO:  # client address is stored XOR 0xFFFFFFFF in the last 32 bits
        return ipaddress.IPv4Address(int.from_bytes(ip.packed[-4:], "big") ^ 0xFFFFFFFF)
    return None


def _is_ip(host: str) -> bool:
    try:
        ipaddress.ip_address(host)
    except ValueError:
        return False
    return True


def validate_endpoint(
    url: str,
    *,
    allow_hosts: Collection[str] = (),
    allow_private: bool = False,
    resolver: Resolver = _resolve,
) -> str:
    """Return the hostname if ``url`` may be called, else raise EndpointRejectedError."""
    return resolve_endpoint(
        url, allow_hosts=allow_hosts, allow_private=allow_private, resolver=resolver
    )[0]


def resolve_endpoint(
    url: str,
    *,
    allow_hosts: Collection[str] = (),
    allow_private: bool = False,
    resolver: Resolver = _resolve,
) -> tuple[str, list[str]]:
    """Validate ``url`` and return ``(hostname, vetted_ips)``.

    Callers connect to a returned IP instead of re-resolving the name, which closes the
    DNS-rebinding window between validation and connection. ``vetted_ips`` is empty for an
    operator-allowlisted host: the operator vouched for the name, so it is not pinned.
    """
    try:
        parts = urlsplit(url)
        host = parts.hostname or ""
    except ValueError as e:
        raise EndpointRejectedError("malformed endpoint") from e
    if parts.scheme != "https":
        raise EndpointRejectedError("endpoint scheme must be https")
    if parts.username or parts.password:
        raise EndpointRejectedError("endpoint must not embed credentials")
    if not host:
        raise EndpointRejectedError("endpoint has no host")
    if host.lower() in {h.lower() for h in allow_hosts}:
        return host, []  # explicit allowlist: the operator vouched for this host
    try:
        addrs = [host] if _is_ip(host) else resolver(host)
    except OSError as e:
        raise EndpointRejectedError("endpoint host did not resolve") from e
    if not addrs:
        raise EndpointRejectedError("endpoint host did not resolve")
    if not allow_private:
        for a in addrs:
            ip = ipaddress.ip_address(a.split("%")[0])
            # Transition addresses (IPv4-mapped, NAT64, 6to4, Teredo) reach the embedded IPv4
            # host, so that address is vetted as well as the IPv6 one.
            if isinstance(ip, ipaddress.IPv6Address) and (ip in _V4_COMPAT or ip in _SITE_LOCAL):
                raise EndpointRejectedError("endpoint resolves to a non-public address")
            checked: list[ipaddress.IPv4Address | ipaddress.IPv6Address] = [ip]
            if isinstance(ip, ipaddress.IPv6Address):
                inner = _embedded_v4(ip)
                if inner is not None:
                    checked.append(inner)
            for candidate in checked:
                if not candidate.is_global or candidate.is_multicast:
                    raise EndpointRejectedError("endpoint resolves to a non-public address")
    return host, [a.split("%")[0] for a in addrs]
