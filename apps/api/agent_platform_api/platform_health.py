"""Readiness of the separate platform processes. This does not change authorization."""

import json
import os
import re
from collections.abc import Sequence
from pathlib import Path
from urllib.error import URLError
from urllib.parse import urlsplit
from urllib.request import urlopen

_CLASS = re.compile(r"^[A-Za-z][A-Za-z0-9_]{0,80}$")


class Component:
    """One process. The error class is a type name, never a message."""

    def __init__(self, name: str, up: bool, error_class: str = "") -> None:
        self.name, self.up, self.error_class = name, up, error_class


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
    path: str, *, pid: int, alive: bool = True, error_class_name: str = ""
) -> None:
    write_status(path, {"pid": pid, "alive": alive, "error_class": error_class_name})


def write_gateway_status(path: str, pid: int) -> None:
    write_status(path, {"pid": pid})


def _pid_alive(pid: object) -> bool:
    if type(pid) is not int or pid <= 0:
        return False
    try:
        os.kill(pid, 0)
    except OSError:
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
    up = body.get("alive") is True and _pid_alive(body.get("pid"))
    return Component("worker", up, kind)


def gateway_status(path: str) -> Component:
    return Component("gateway", _pid_alive(_read(path).get("pid")))


def api_status(url: str, opener=urlopen) -> Component:
    parts = urlsplit(url)
    if (
        parts.scheme != "https"
        or parts.hostname not in {"localhost", "127.0.0.1"}
        or parts.port is None
        or parts.path != "/health"
        or parts.username
        or parts.password
        or parts.query
        or parts.fragment
    ):
        return Component("api", False)
    try:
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
