#!/usr/local/bin/python3 -I
"""Launcher with the argv shape of `sandbox-exec -f <profile> <cmd...>` that runs <cmd...> in the network-less
`dsh-sandbox` container instead (see sandbox_server.py for the wire protocol). The profile argument is ignored
(the container has no network). stdin/stdout are relayed; the exit status is the child's (from the final `X`
frame); 125 when the sandbox refuses or is unreachable. Killing this process closes the socket, which makes the
server close the child's stdin and kill it."""

from __future__ import annotations

import json
import os
import socket
import struct
import sys
import threading

SOCKET = os.environ.get("ABP_SANDBOX_SOCKET", "/run/abp-sandbox/sandbox.sock")
REFUSED = 125


def parse(argv: list[str]) -> list[str]:
    """`-f <profile> cmd...` -> cmd... (the profile is the macOS network deny rule, irrelevant here)."""
    if len(argv) < 4 or argv[0] != "-f":
        raise SystemExit(REFUSED)
    return argv[2:]


def _read_exact(connection: socket.socket, count: int) -> bytes | None:
    data = b""
    while len(data) < count:
        chunk = connection.recv(count - len(data))
        if not chunk:
            return None
        data += chunk
    return data


def run(
    command: list[str], env: dict[str, str], cwd: str, connection: socket.socket
) -> int:
    header = {"argv": command, "env": env, "cwd": cwd}
    connection.sendall(json.dumps(header).encode() + b"\n")
    reply = b""
    while not reply.endswith(b"\n"):
        chunk = connection.recv(1)
        if not chunk:
            return REFUSED
        reply += chunk
    if json.loads(reply).get("ok") is not True:
        return REFUSED

    def pump_stdin() -> None:
        try:
            while data := os.read(0, 65536):
                connection.sendall(data)
        except OSError:
            pass
        finally:
            try:
                connection.shutdown(socket.SHUT_WR)
            except OSError:
                pass

    threading.Thread(target=pump_stdin, daemon=True).start()
    status = REFUSED
    while True:
        head = _read_exact(connection, 5)
        if head is None:
            return status
        kind, length = head[:1], struct.unpack(">I", head[1:])[0]
        payload = _read_exact(connection, length) if length else b""
        if payload is None:
            return status
        if kind == b"O":
            os.write(1, payload)
        elif kind == b"X":
            code = int(payload.decode())
            status = code if code >= 0 else 128 - code


def main(argv: list[str] | None = None) -> int:
    command = parse(sys.argv[1:] if argv is None else argv)
    connection = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    try:
        connection.connect(SOCKET)
    except OSError:
        return REFUSED
    env = {
        key: value
        for key, value in os.environ.items()
        if key.startswith(("OFFLINE_", "PYTHON"))
    }
    env.update(
        {"PATH": os.environ["PATH"]}
        if "PATH" in os.environ and "PYTHONPATH" in os.environ
        else {}
    )
    return run(
        command, env, os.environ.get("ABP_SANDBOX_CWD", "/var/lib/abp/work"), connection
    )


if __name__ == "__main__":
    raise SystemExit(main())
