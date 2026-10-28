"""Readiness of the separate platform processes. This does not change authorization."""

import json
import math
import os
import re
import time
from collections.abc import Callable, Sequence
from email.message import Message
from pathlib import Path
from typing import IO, Any
from urllib.error import URLError
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, ProxyHandler, Request, build_opener

_CLASS = re.compile(r"^[A-Za-z][A-Za-z0-9_]{0,80}$")
WORKER_HEARTBEAT_MAX_AGE_SECONDS = 30.0


class Component:
    """One process. The error class is a type name, never a message."""

    def __init__(
        self, name: str, up: bool, error_class: str = "", last_success_at: float | None = None
    ) -> None:
        self.name, self.up, self.error_class = name, up, error_class
        self.last_success_at = last_success_at


def error_class(error: BaseException) -> str:
    name = type(error).__name__
    return name if _CLASS.fullmatch(name) else "Error"


def _path(value: str) -> Path:
    path = Path(value)
    if not value or "\x00" in value or not path.is_absolute():
        raise ValueError("platform_health_unavailable")
    return path


def write_status(path: str, payload: dict[str, object]) -> None:
    destination = _path(path)
    temporary = destination.with_name(destination.name + ".next")
    descriptor = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_TRUNC | os.O_NOFOLLOW, 0o600)
    with os.fdopen(descriptor, "w", encoding="utf-8") as stream:
        json.dump(payload, stream, separators=(",", ":"))
        stream.write("\n")
    os.replace(temporary, destination)


def write_worker_status(
    path: str,
    *,
    pid: int,
    alive: bool = True,
    error_class_name: str = "",
    last_success_at: float | None = None,
) -> None:
    if alive and last_success_at is None:
        last_success_at = time.time()
    write_status(
        path,
        {
            "pid": pid,
            "alive": alive,
            "error_class": error_class_name,
            "last_success_at": last_success_at,
        },
    )


def write_gateway_status(path: str, pid: int) -> None:
    write_status(path, {"pid": pid})


def _pid_alive(pid: object) -> bool:
    if type(pid) is not int or pid <= 0:
        return False
    try:
        os.kill(pid, 0)
    except (OSError, OverflowError):
        return False
    return True


def _read(path: str) -> dict[str, object]:
    try:
        parsed = json.loads(_path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return parsed if type(parsed) is dict else {}


def worker_status(path: str) -> Component:
    body = _read(path)
    name = body.get("error_class")
    kind = name if type(name) is str and _CLASS.fullmatch(name) else ""
    last_success_at = _timestamp(body.get("last_success_at"))
    fresh = (
        last_success_at is not None
        and 0 <= time.time() - last_success_at <= WORKER_HEARTBEAT_MAX_AGE_SECONDS
    )
    up = body.get("alive") is True and fresh and _pid_alive(body.get("pid"))
    return Component("worker", up, kind, last_success_at)


def _timestamp(value: object) -> float | None:
    if not isinstance(value, (int, float)) or type(value) is bool:
        return None
    try:
        timestamp = float(value)
    except (ValueError, OverflowError):
        return None
    return timestamp if math.isfinite(timestamp) else None


def gateway_status(path: str) -> Component:
    return Component("gateway", _pid_alive(_read(path).get("pid")))


class _RejectRedirects(HTTPRedirectHandler):
    def redirect_request(
        self, req: Request, fp: IO[bytes], code: int, msg: str, headers: Message, newurl: str
    ) -> None:
        return None


def api_status(url: str, opener: Callable[..., Any] | None = None) -> Component:
    try:
        # Validate the original configuration before urlsplit can discard whitespace.
        if any(ord(character) <= 32 or ord(character) == 127 for character in url):
            return Component("api", False)
        parts = urlsplit(url)
        if (
            parts.scheme != "https"
            or parts.hostname not in {"localhost", "127.0.0.1"}
            or parts.port is None
            or parts.port == 0
            or parts.path != "/health"
            or parts.username
            or parts.password
            or parts.query
            or parts.fragment
        ):
            return Component("api", False)
        if opener is None:
            opener = build_opener(ProxyHandler({}), _RejectRedirects()).open
        with opener(url, timeout=2) as response:
            body = json.loads(response.read(256))
    except (OSError, URLError, ValueError, TimeoutError):
        return Component("api", False)
    return Component("api", type(body) is dict and body.get("status") == "ok")


def readiness(components: Sequence[Component]) -> bool:
    return bool(components) and all(item.up for item in components)


def report(components: Sequence[Component]) -> str:
    lines = [
        f"{item.name} {'up' if item.up else 'down'}"
        + (f" error_class={item.error_class}" if item.error_class else "")
        + (f" last_success_at={item.last_success_at}" if item.last_success_at is not None else "")
        for item in components
    ]
    lines.append("ready yes" if readiness(components) else "ready no")
    return "\n".join(lines) + "\n"


def main(argv: Sequence[str] | None = None) -> int:
    if argv not in (None, []):
        print("ready no", flush=True)
        return 1
    components = [
        api_status(os.environ.get("PLATFORM_HEALTH_API", "")),
        worker_status(os.environ.get("PLATFORM_WORKER_STATUS", "")),
    ]
    if os.environ.get("PLATFORM_GATEWAY") == "enabled":
        components.append(gateway_status(os.environ.get("PLATFORM_GATEWAY_STATUS", "")))
    print(report(components), end="", flush=True)
    return 0 if readiness(components) else 1


if __name__ == "__main__":
    raise SystemExit(main())
