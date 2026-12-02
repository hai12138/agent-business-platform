"""Network guard for the agent browser: a pure decision per request URL.

Only http/https to public hosts is allowed. Loopback, private, link-local, CGNAT, multicast,
unspecified and reserved addresses are blocked in every spelling (IPv6, IPv4-mapped, NAT64,
decimal/octal/hex/short IPv4 forms), as are local names and the platform's own hosts. Hostnames
are resolved per request and every resolved address must be public. Residual risk: DNS can
answer differently between this check and the browser's own lookup (rebinding); the sandbox
network must additionally restrict egress in a formal deployment."""

from __future__ import annotations

import ipaddress
import re
import socket
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from urllib.parse import urlsplit

ALLOWED_SCHEMES = ("http", "https")
BLOCKED_NAMES = frozenset({"localhost", "host.docker.internal", "gateway.docker.internal"})
BLOCKED_SUFFIXES = (".localhost", ".local", ".localdomain", ".internal", ".home.arpa")
_NAT64 = ipaddress.ip_network("64:ff9b::/96")
_EXTRA_BLOCKED = tuple(
    ipaddress.ip_network(n)
    for n in ("100.64.0.0/10", "192.0.0.0/24", "198.18.0.0/15", "240.0.0.0/4", "fc00::/7", "::/96")
)

_NAME = re.compile(r"^[a-z0-9_]([a-z0-9_.-]*[a-z0-9_])?$")

Resolver = Callable[[str], Iterable[str]]


@dataclass(frozen=True)
class Decision:
    allowed: bool
    reason: str = ""


def system_resolver(host: str) -> list[str]:
    return sorted(
        {str(item[4][0]) for item in socket.getaddrinfo(host, None, proto=socket.IPPROTO_TCP)}
    )


def _inet_aton_parts(host: str) -> int | None:
    """The address a classic C resolver would read from `host`, or None when it is not numeric.

    Accepts 1-4 dot-separated parts, each decimal, 0x-hex or 0-octal, the last part filling the
    remaining bytes (so `2130706433`, `0x7f000001`, `0177.0.0.1` and `127.1` are all 127.0.0.1)."""
    parts = host.split(".")
    if not 1 <= len(parts) <= 4 or any(not part for part in parts):
        return None
    numbers: list[int] = []
    for part in parts:
        try:
            if part.lower().startswith("0x"):
                numbers.append(int(part[2:] or "0", 16))
            elif len(part) > 1 and part.startswith("0"):
                numbers.append(int(part, 8))
            elif part.isdigit():
                numbers.append(int(part, 10))
            else:
                return None
        except ValueError:
            return None
    *head, last = numbers
    if any(n > 255 for n in head) or last >= 256 ** (4 - len(head)):
        return None
    value = last
    for position, number in enumerate(head):
        value |= number << (8 * (3 - position))
    return value


def address_blocked(address: ipaddress.IPv4Address | ipaddress.IPv6Address) -> bool:
    if isinstance(address, ipaddress.IPv6Address):
        if address.ipv4_mapped is not None:
            return address_blocked(address.ipv4_mapped)
        if address in _NAT64:
            return address_blocked(ipaddress.IPv4Address(int(address) & 0xFFFFFFFF))
        if address.sixtofour is not None:
            return address_blocked(address.sixtofour)
    if any(address in network for network in _EXTRA_BLOCKED if network.version == address.version):
        return True
    return (not address.is_global) or address.is_multicast or address.is_unspecified


def check_url(
    url: str,
    resolver: Resolver = system_resolver,
    own_hosts: Iterable[str] = (),
) -> Decision:
    """Decide one request URL (navigation, redirect hop, subresource or WebSocket)."""
    try:
        parts = urlsplit(url)
        host = parts.hostname
        port = parts.port
    except ValueError:
        return Decision(False, "url_invalid")
    if parts.scheme.lower() not in ALLOWED_SCHEMES and parts.scheme.lower() not in ("ws", "wss"):
        return Decision(False, "scheme_not_allowed")
    if not host:
        return Decision(False, "host_missing")
    host = host.strip("[]").rstrip(".").lower()
    if not host:
        return Decision(False, "host_missing")
    own = {h.lower().rstrip(".") for h in own_hosts}
    if host in BLOCKED_NAMES or host in own or host.endswith(BLOCKED_SUFFIXES):
        return Decision(False, "host_blocked")
    if port is not None and port == 0:
        return Decision(False, "port_invalid")
    if ":" not in host:
        try:
            host = host.encode("idna").decode("ascii")
        except UnicodeError:
            return Decision(False, "host_invalid")
        if not _NAME.match(host):
            return Decision(False, "host_invalid")
    literal = None
    if ":" in host:
        try:
            literal = ipaddress.ip_address(host.split("%", 1)[0])
        except ValueError:
            return Decision(False, "host_invalid")
    else:
        packed = _inet_aton_parts(host)
        if packed is not None:
            literal = ipaddress.IPv4Address(packed)
    if literal is not None:
        return Decision(False, "address_blocked") if address_blocked(literal) else Decision(True)
    try:
        resolved = list(resolver(host))
    except OSError:
        return Decision(False, "dns_unresolved")
    if not resolved:
        return Decision(False, "dns_unresolved")
    for item in resolved:
        try:
            address = ipaddress.ip_address(item.split("%", 1)[0])
        except ValueError:
            return Decision(False, "dns_invalid")
        if address_blocked(address):
            return Decision(False, "address_blocked")
    return Decision(True)
