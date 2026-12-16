"""The deployment location of a model, derived from where its address resolves.

`cloud`: every address is public. `local`: every address is loopback or private (the existing
local rule, which also refuses link-local and the platform container's own Docker networks).
A mixed answer, an unresolvable name or a refused address is an error with a finite code; the
stored `location` of a model is only a record of the last derivation."""

from __future__ import annotations

import ipaddress
import socket
import threading
import time
from typing import Any, Literal
from urllib.parse import urlsplit

from agent_platform_api.provider_boundary import model_address_allowed

from .deadline import NetworkDeadline

Location = Literal["cloud", "local"]
CACHE_SECONDS = 30.0

MESSAGES = {
    "endpoint_http_requires_private": (
        "公网 HTTP 地址会以明文传输 API 密钥和对话内容；请改用 HTTPS，"
        "或在模型配置里勾选“我了解风险，仍使用 HTTP”后保存"
    ),
    "endpoint_mixed_addresses": "该地址同时解析到公网和内网地址，无法判断部署位置",
    "endpoint_unresolvable": "无法解析模型地址",
    "endpoint_not_allowed": "该地址解析到不允许的地址（链路本地、保留地址或平台自己的容器网络）",
}


class LocationError(Exception):
    def __init__(self, code: str, host: str = "") -> None:
        super().__init__(code)
        self.code, self.host = code, host[:120]


_lock = threading.Lock()
_cache: dict[str, tuple[float, Any]] = {}


def clear_cache() -> None:
    with _lock:
        _cache.clear()


def _addresses(host: str, port: int) -> tuple[str, ...]:
    try:
        return (str(ipaddress.ip_address(host.strip("[]"))),)
    except ValueError:
        pass
    deadline = NetworkDeadline(5.0)
    try:
        answers = deadline.resolve(lambda: socket.getaddrinfo(host, port, type=socket.SOCK_STREAM))
    except Exception:
        raise LocationError("endpoint_unresolvable", host) from None
    finally:
        deadline.close()
    found = {str(ipaddress.ip_address(row[4][0])) for row in answers}
    if not found:
        raise LocationError("endpoint_unresolvable", host)
    return tuple(sorted(found))


def _derive(endpoint: str) -> Location:
    try:
        parts = urlsplit(endpoint)
        port = parts.port or (443 if parts.scheme == "https" else 80)
    except ValueError:
        raise LocationError("endpoint_unresolvable") from None
    host = parts.hostname
    if parts.scheme not in ("http", "https") or not host:
        raise LocationError("endpoint_unresolvable", host or "")
    addresses = _addresses(host, port)
    kinds = set()
    for address in addresses:
        if model_address_allowed(address, "cloud"):
            kinds.add("cloud")
        elif model_address_allowed(address, "local"):
            kinds.add("local")
        else:
            raise LocationError("endpoint_not_allowed", host)
    if len(kinds) != 1:
        raise LocationError("endpoint_mixed_addresses", host)
    return "cloud" if kinds == {"cloud"} else "local"


def derive_location(endpoint: str) -> Location:
    """cloud | local, or LocationError (cached briefly: status reads must not resolve each time)."""
    now = time.monotonic()
    with _lock:
        hit = _cache.get(endpoint)
    if hit is not None and now - hit[0] <= CACHE_SECONDS:
        if isinstance(hit[1], LocationError):
            raise LocationError(hit[1].code, hit[1].host)
        return hit[1]  # type: ignore[no-any-return]
    try:
        value: Any = _derive(endpoint)
    except LocationError as error:
        value = error
    with _lock:
        _cache[endpoint] = (now, value)
    if isinstance(value, LocationError):
        raise LocationError(value.code, value.host)
    return value  # type: ignore[no-any-return]


def effective_location(endpoint: str, stored: str) -> Location:
    """The derived location; the stored value only when the address cannot be derived right now."""
    try:
        return derive_location(endpoint)
    except LocationError:
        return "local" if stored == "local" else "cloud"


def location_for_save(
    endpoint: str, provider: str, stored: str, allow_plaintext: bool = False
) -> Location:
    """The location to record when saving: derived for a generic address; DeepSeek and Bailian keep
    their fixed cloud rules; unchanged when the address cannot be derived or plain http would be
    recorded as public (the model stays saveable; approval and readiness name the problem)."""
    fallback: Location = "local" if stored == "local" else "cloud"
    if provider in ("DeepSeek", "阿里百炼"):
        return fallback
    try:
        derived = derive_location(endpoint)
    except LocationError:
        return fallback
    if derived == "cloud" and urlsplit(endpoint).scheme == "http" and not allow_plaintext:
        return fallback
    return derived


def endpoint_problem(endpoint: str, allow_plaintext: bool = False) -> LocationError | None:
    """Why a generic (non-DeepSeek, non-Bailian) address cannot be used, or None."""
    try:
        location = derive_location(endpoint)
    except LocationError as error:
        return error
    if location == "cloud" and urlsplit(endpoint).scheme == "http" and not allow_plaintext:
        return LocationError("endpoint_http_requires_private", urlsplit(endpoint).hostname or "")
    return None
