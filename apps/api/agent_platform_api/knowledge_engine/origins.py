"""Which hosts the knowledge-engine/broker TLS origins may name.

The local installation talks to everything on `localhost` over loopback and nothing else is accepted.
A container installation names its internal services (`platform`, `ragflow`): `configure_container`
is called once at startup, only when the runtime profile says `"installation": "container"`; TLS
server-name pinning then uses the configured name and addresses must be private (not public)."""

from __future__ import annotations

import ipaddress
from collections.abc import Iterable

LOCAL_HOST = "localhost"
_internal: frozenset[str] = frozenset()
_upstream: tuple[str, int] = (LOCAL_HOST, 19380)


def configure_container(
    hosts: Iterable[str], engine_upstream: tuple[str, int] | None = None
) -> None:
    global _internal, _upstream
    names = frozenset(hosts)
    if not names or any(
        not name.replace("-", "").isalnum() or name == LOCAL_HOST for name in names
    ):
        raise ValueError("container_hosts_invalid")
    _internal = names
    if engine_upstream is not None:
        _upstream = engine_upstream


def reset() -> None:
    global _internal, _upstream
    _internal, _upstream = frozenset(), (LOCAL_HOST, 19380)


def engine_upstream() -> tuple[str, int]:
    """The plaintext RAGFlow hop behind the engine edge: localhost:19380 locally, the internal service in a container."""
    return _upstream


def host_allowed(host: str | None) -> bool:
    return host == LOCAL_HOST or (host is not None and host in _internal)


def upstream_address_allowed(address: str) -> bool:
    host = _upstream[0]
    return (
        address_allowed(host, address)
        if host != LOCAL_HOST
        else ipaddress.ip_address(address).is_loopback
    )


def address_allowed(host: str, address: str) -> bool:
    ip = ipaddress.ip_address(address)
    if host == LOCAL_HOST:
        return ip.is_loopback
    return host in _internal and (ip.is_private or ip.is_loopback)


def origin_pattern(host: str) -> str:
    return f"https://{host}"


def listen_host(origin_host: str) -> str:
    """Bind address of a secondary TLS listener: loopback name locally, all interfaces in a container."""
    return LOCAL_HOST if origin_host == LOCAL_HOST else "0.0.0.0"  # noqa: S104 -- container network only


def primary_host_allowed(host: str) -> bool:
    if host == LOCAL_HOST:
        return True
    if host == "0.0.0.0" and _internal:  # noqa: S104
        return True
    try:
        return ipaddress.ip_address(host).is_loopback
    except ValueError:
        return False
