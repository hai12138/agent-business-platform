"""Start the pinned out-of-process Gateway. Paths and keys come from the operator."""

import json
import os
import re
import select
import stat
import subprocess
from collections.abc import Mapping, Sequence
from contextlib import ExitStack
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.parse import urlsplit

_KEY = re.compile(r"^[0-9a-f]{64}$")
_CAPABILITY_ID = re.compile(r"^[\w.:-]{1,200}$")
_CAPABILITY_VERSION = re.compile(r"^[\w.-]{1,50}$")
_FIELDS = ("capability_id", "capability_version", "mode", "tool")


class GatewayStart:
    """One launched process and the loopback port it reported. No key material."""

    def __init__(
        self, process: subprocess.Popen[str], port: int, resources: ExitStack | None = None,
    ) -> None:
        self.process, self.port = process, port
        self._resources = resources

    def close(self) -> None:
        # Never release STATE while the owned process may still be writing its journal.
        _stop(self.process)
        if self.process.stdout is not None:
            self.process.stdout.close()
        if self._resources is not None:
            self._resources.close()
            self._resources = None


def _required(name: str) -> str:
    value = os.environ.get(name, "")
    if not value or "\x00" in value:
        raise ValueError("platform_gateway_unavailable")
    return value


def _file(name: str) -> Path:
    path = Path(_required(name))
    if not path.is_absolute() or not path.is_file():
        raise ValueError("platform_gateway_unavailable")
    return path


def _directory(name: str) -> Path:
    path = Path(_required(name))
    if not path.is_absolute() or not path.is_dir():
        raise ValueError("platform_gateway_unavailable")
    return path


def _state_lock(state: Path) -> int:
    if os.name != "posix":
        raise ValueError("platform_gateway_unavailable")
    import fcntl

    metadata = state.stat(follow_symlinks=False)
    if (
        not stat.S_ISDIR(metadata.st_mode) or metadata.st_uid != os.geteuid()
        or metadata.st_mode & 0o077
    ):
        raise ValueError("platform_gateway_unavailable")
    descriptor = os.open(
        state / ".platform-gateway.lock", os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW, 0o600,
    )
    try:
        lock = os.fstat(descriptor)
        if (
            not stat.S_ISREG(lock.st_mode) or lock.st_uid != os.geteuid()
            or lock.st_mode & 0o077 or lock.st_nlink != 1
        ):
            raise ValueError("platform_gateway_unavailable")
        fcntl.flock(descriptor, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BaseException:
        os.close(descriptor)
        raise
    # Do not unlink or explicitly unlock: the child shares this open file description.
    return descriptor


def _callback(value: str) -> str:
    parts = urlsplit(value)
    if (
        parts.scheme != "http"
        or parts.hostname != "127.0.0.1"
        or parts.port is None
        or parts.username
        or parts.password
        or parts.query
        or parts.fragment
        or not parts.path.startswith("/")
    ):
        raise ValueError("platform_gateway_unavailable")
    return value


def _bindings(path: Path) -> tuple[dict[str, str], ...]:
    raw = path.read_bytes()
    if len(raw) > 65536:
        raise ValueError("platform_gateway_unavailable")
    try:
        parsed = json.loads(raw)
    except json.JSONDecodeError:
        raise ValueError("platform_gateway_unavailable") from None
    if type(parsed) is not list or not 1 <= len(parsed) <= 100:
        raise ValueError("platform_gateway_unavailable")
    seen: set[str] = set()
    cleaned: list[dict[str, str]] = []
    for item in parsed:
        if type(item) is not dict or set(item) != set(_FIELDS):
            raise ValueError("platform_gateway_unavailable")
        mode = item["mode"]
        if mode not in {"query", "action"} or item["tool"] != f"platform_{mode}":
            raise ValueError("platform_gateway_unavailable")
        if not all(type(item[field]) is str for field in _FIELDS):
            raise ValueError("platform_gateway_unavailable")
        if _CAPABILITY_ID.fullmatch(item["capability_id"]) is None:
            raise ValueError("platform_gateway_unavailable")
        if _CAPABILITY_VERSION.fullmatch(item["capability_version"]) is None:
            raise ValueError("platform_gateway_unavailable")
        identity = f"{item['capability_id']}@{item['capability_version']}"
        if identity in seen:
            raise ValueError("platform_gateway_unavailable")
        seen.add(identity)
        cleaned.append({field: item[field] for field in _FIELDS})
    return tuple(cleaned)


def _keys() -> tuple[str, str]:
    context, forward = _required("DSH_GATEWAY_CONTEXT_KEY"), _required("DSH_PLATFORM_FORWARD_KEY")
    if _KEY.fullmatch(context) is None or _KEY.fullmatch(forward) is None or context == forward:
        raise ValueError("platform_gateway_unavailable")
    return context, forward


def _configuration(bindings: tuple[dict[str, str], ...], callback: str) -> dict[str, object]:
    return {
        "bindings": list(bindings),
        "platform_callback_url": callback,
        "callback_timeout_ms": 5000,
    }


def _write_configuration(directory: Path, body: Mapping[str, object]) -> Path:
    destination = directory / "gateway.json"
    descriptor = os.open(destination, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
    with os.fdopen(descriptor, "w", encoding="utf-8") as stream:
        json.dump(body, stream, separators=(",", ":"))
        stream.write("\n")
    return destination


def _stop(process: subprocess.Popen[str]) -> None:
    if process.poll() is None:
        process.terminate()
        try:
            process.wait(timeout=2)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait(timeout=2)


def _read_port(process: subprocess.Popen[str], timeout: float) -> int:
    stream = process.stdout
    if stream is None or not select.select([stream], [], [], timeout)[0]:
        raise ValueError("platform_gateway_unavailable")
    try:
        reported = json.loads(stream.readline())
    except json.JSONDecodeError:
        raise ValueError("platform_gateway_unavailable") from None
    port = reported.get("port") if type(reported) is dict else None
    if type(port) is not int or not 1 <= port <= 65535 or set(reported) != {"port"}:
        raise ValueError("platform_gateway_unavailable")
    return port


def start_gateway() -> GatewayStart:
    """Spawn the operator's pinned artifact. The child receives only its two keys."""
    node, artifact = _file("PLATFORM_GATEWAY_NODE"), _file("PLATFORM_GATEWAY_ARTIFACT")
    state = _directory("PLATFORM_GATEWAY_STATE")
    bindings = _bindings(_file("PLATFORM_GATEWAY_BINDINGS"))
    callback = _callback(_required("PLATFORM_GATEWAY_CALLBACK"))
    context, forward = _keys()
    resources = ExitStack()
    process = None
    try:
        descriptor = _state_lock(state)
        resources.callback(os.close, descriptor)
        run = Path(resources.enter_context(TemporaryDirectory(prefix=".launcher-", dir=state)))
        configuration = _write_configuration(run, _configuration(bindings, callback))
        process = subprocess.Popen(
            [str(node), str(artifact), "0", str(configuration), str(state)],
            cwd=run,
            env={"DSH_GATEWAY_CONTEXT_KEY": context, "DSH_PLATFORM_FORWARD_KEY": forward},
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            text=True,
            start_new_session=True,
            pass_fds=(descriptor,),
        )
        port = _read_port(process, 5)
    except BaseException:
        if process is not None:
            _stop(process)
            if process.stdout is not None:
                process.stdout.close()
        resources.close()
        raise
    return GatewayStart(process, port, resources)


def main(argv: Sequence[str] | None = None) -> int:
    if argv not in (None, []):
        print("FAIL: platform gateway unavailable", flush=True)
        return 1
    if os.environ.get("PLATFORM_GATEWAY") != "enabled":
        print("FAIL: platform gateway not enabled", flush=True)
        return 1
    try:
        started = start_gateway()
    except Exception:
        print("FAIL: platform gateway unavailable", flush=True)
        return 1
    print(f"gateway port={started.port}", flush=True)
    try:
        return 0 if started.process.wait() == 0 else 1
    except KeyboardInterrupt:
        return 0
    finally:
        started.close()


if __name__ == "__main__":
    raise SystemExit(main())
