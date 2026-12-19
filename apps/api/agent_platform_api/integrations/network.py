"""Address classes for plaintext database connections: loopback and RFC1918 only."""

from __future__ import annotations

import ipaddress
from collections.abc import Iterable

PRIVATE_NETWORKS = tuple(
    ipaddress.ip_network(text) for text in ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16")
)


def is_private_or_loopback(address: str) -> bool:
    ip = ipaddress.ip_address(address)
    return ip.is_loopback or any(ip in network for network in PRIVATE_NETWORKS if ip.version == 4)


def plaintext_allowed(addresses: Iterable[str]) -> bool:
    """True only when every pinned address is loopback or a private (RFC1918) IPv4 address."""
    found = list(addresses)
    return bool(found) and all(is_private_or_loopback(a) for a in found)
