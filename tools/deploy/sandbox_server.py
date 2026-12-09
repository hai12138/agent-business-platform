"""DSH sandbox server (stdlib only): the network-less replacement for macOS `sandbox-exec`.

Runs in the `dsh-sandbox` container (network_mode none). Listens on a Unix socket; per connection:
 1. the client sends ONE JSON header line {"argv": [...], "env": {...}, "cwd": "..."};
 2. the server replies with ONE JSON line {"ok": true} or {"ok": false, "error": "<code>"} and, if refused,
    closes the connection;
 3. client -> server bytes are relayed to the child's stdin (client EOF closes the child's stdin);
 4. server -> client is FRAMED: 1 type byte + 4-byte big-endian length + payload; type b"O" carries child
    stdout bytes, type b"X" carries the exit status as ASCII digits (last frame; negative = killed by signal);
 5. when the client closes (EOF) the child's stdin is closed and the child is killed after a short grace if it
    keeps running; a failed send to a vanished client kills it at once; when the child exits the exit frame is
    sent and the connection is closed.
Only the two launch shapes used by the platform are accepted (see `validate`)."""

from __future__ import annotations

import hashlib
import json
import os
import signal
import socket
import struct
import subprocess
import sys
import threading
from pathlib import Path
from typing import Any

SOCKET = Path(os.environ.get("ABP_SANDBOX_SOCKET", "/run/abp-sandbox/sandbox.sock"))
WORK = Path(os.environ.get("ABP_SANDBOX_WORK", "/var/lib/abp/work"))
LOCK = Path(os.environ.get("ABP_ARTIFACTS_LOCK", "/opt/abp/artifacts.lock.json"))
MAX_CONCURRENT = 8
EOF_GRACE_SECONDS = float(os.environ.get("ABP_SANDBOX_EOF_GRACE", "10"))
HEADER_LIMIT = 65536
OFFLINE_ENV_KEYS = {
    "PATH",
    "PYTHONNOUSERSITE",
    "PYTHONPATH",
    "OFFLINE_PYTHON",
    "OFFLINE_CANONICAL",
}


class Refused(Exception):
    pass


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def load_lock(path: Path = LOCK) -> dict[str, Any]:
    raw = json.loads(path.read_text(encoding="utf-8"))
    return {entry["name"]: entry for entry in raw["artifacts"]}


def _artifact(lock: dict[str, Any], name: str) -> Path:
    entry = lock[name]
    path = Path(entry["path"])
    if _sha256(path) != entry["sha256"]:
        raise Refused("artifact_hash_mismatch")
    return path


def _under_work(value: object, work: Path) -> Path:
    if not isinstance(value, str) or not os.path.isabs(value):
        raise Refused("path_not_absolute")
    resolved = Path(os.path.normpath(value))
    if ".." in Path(value).parts or not resolved.is_relative_to(work):
        raise Refused("path_outside_work")
    return resolved


def validate(
    header: object, lock: dict[str, Any], work: Path = WORK
) -> tuple[list[str], dict[str, str], str]:
    """Returns (argv, env, cwd) or raises Refused."""
    if not isinstance(header, dict) or set(header) - {"argv", "env", "cwd"}:
        raise Refused("header_shape")
    argv, env, cwd = (
        header.get("argv"),
        header.get("env", {}),
        header.get("cwd", str(work)),
    )
    if (
        not isinstance(argv, list)
        or not argv
        or not all(isinstance(a, str) and "\x00" not in a for a in argv)
        or not isinstance(env, dict)
        or not all(isinstance(k, str) and isinstance(v, str) for k, v in env.items())
    ):
        raise Refused("header_types")
    cwd_path = _under_work(cwd, work)
    node = (
        str(_artifact(lock, "node"))
        if lock["node"].get("sha256")
        else lock["node"]["path"]
    )
    if argv[0] != node:
        raise Refused("executable_not_allowed")
    if len(argv) == 2:  # agent session: [node, agent-host bundle]
        if Path(argv[1]) != _artifact(lock, "agent-host") or env:
            raise Refused("agent_session_shape")
        return argv, {}, str(cwd_path)
    if (
        len(argv) == 6
    ):  # offline model host: [node, runner, bundle, bundle_sha256, python, index file]
        runner, bundle = _artifact(lock, "host-runner"), _artifact(lock, "model-host")
        python = Path(lock["python"]["path"])
        canonical = _artifact(lock, "canonical-hash")
        if (
            Path(argv[1]) != runner
            or Path(argv[2]) != bundle
            or argv[3] != lock["model-host"]["sha256"]
            or Path(argv[4]) != python
        ):
            raise Refused("model_host_shape")
        index = _under_work(argv[5], work)
        if index.suffix != ".json":
            raise Refused("index_path")
        if (
            set(env) != OFFLINE_ENV_KEYS
            or env["OFFLINE_PYTHON"] != argv[4]
            or env["OFFLINE_CANONICAL"] != str(canonical)
        ):
            raise Refused("model_host_env")
        if env["PYTHONPATH"].split(os.pathsep)[0] != str(runner.parent):
            raise Refused("model_host_env")
        return argv, dict(env), str(cwd_path)
    raise Refused("argv_shape")


def _send(connection: socket.socket, kind: bytes, payload: bytes) -> None:
    connection.sendall(kind + struct.pack(">I", len(payload)) + payload)


def _kill(child: subprocess.Popen[bytes]) -> None:
    """Kill the child's whole process group (it is its own session leader)."""
    try:
        os.killpg(child.pid, signal.SIGKILL)
    except (ProcessLookupError, PermissionError):
        child.kill()


def serve_connection(
    connection: socket.socket, lock: dict[str, Any], work: Path = WORK
) -> None:
    child: subprocess.Popen[bytes] | None = None
    try:
        buffer = b""
        while b"\n" not in buffer:
            chunk = connection.recv(4096)
            if not chunk or len(buffer) > HEADER_LIMIT:
                return
            buffer += chunk
        line, rest = buffer.split(b"\n", 1)
        try:
            argv, env, cwd = validate(json.loads(line), lock, work)
        except (Refused, ValueError, KeyError, OSError) as error:
            code = str(error) if isinstance(error, Refused) else "header_invalid"
            connection.sendall(
                json.dumps({"ok": False, "error": code}).encode() + b"\n"
            )
            return
        os.makedirs(cwd, exist_ok=True)
        child = subprocess.Popen(
            argv,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            env=env,
            cwd=cwd,
            close_fds=True,
            start_new_session=True,
        )
        connection.sendall(b'{"ok": true}\n')
        assert child.stdin is not None and child.stdout is not None
        stdin, stdout = child.stdin, child.stdout

        def pump_in() -> None:
            try:
                if rest:
                    stdin.write(rest)
                    stdin.flush()
                while data := connection.recv(65536):
                    stdin.write(data)
                    stdin.flush()
            except (OSError, ValueError):
                pass
            finally:
                try:
                    stdin.close()
                except OSError:
                    pass
                # A killed launcher closes the whole socket, a normal client half-closes after its last
                # frame: either way stdin is at EOF now and a child that ignores EOF is killed after a grace.
                try:
                    child.wait(timeout=EOF_GRACE_SECONDS)
                except subprocess.TimeoutExpired:
                    _kill(child)
                    child.wait()

        threading.Thread(target=pump_in, daemon=True).start()
        while data := os.read(stdout.fileno(), 65536):
            _send(connection, b"O", data)
        status = child.wait()
        _send(connection, b"X", str(status).encode())
    except OSError:
        pass
    finally:
        if child is not None and child.poll() is None:
            _kill(child)
            child.wait()
        try:
            connection.close()
        except OSError:
            pass


def bind(path: Path) -> socket.socket:
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        path.unlink()
    listener = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    listener.bind(str(path))
    os.chmod(path, 0o660)
    listener.listen(MAX_CONCURRENT)
    return listener


def _refuse_busy(connection: socket.socket) -> None:
    """Read the client's header line first so the refusal is never lost to a connection reset."""
    try:
        connection.settimeout(2)
        buffer = b""
        while b"\n" not in buffer and len(buffer) < HEADER_LIMIT:
            chunk = connection.recv(4096)
            if not chunk:
                break
            buffer += chunk
        connection.sendall(b'{"ok": false, "error": "busy"}\n')
    except OSError:
        pass
    finally:
        connection.close()


def serve(
    listener: socket.socket,
    lock: dict[str, Any],
    work: Path = WORK,
    limit: int = MAX_CONCURRENT,
) -> None:
    slots = threading.BoundedSemaphore(limit)
    while True:
        try:
            connection, _ = listener.accept()
        except OSError:
            return
        if not slots.acquire(blocking=False):
            _refuse_busy(connection)
            continue

        def run(c: socket.socket = connection) -> None:
            try:
                serve_connection(c, lock, work)
            finally:
                slots.release()

        threading.Thread(target=run, daemon=True).start()


def main() -> int:
    lock = load_lock()
    listener = bind(SOCKET)
    print("dsh sandbox ready", file=sys.stderr, flush=True)
    serve(listener, lock)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
