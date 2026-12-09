"""Sandbox server + launcher: allowed/refused argv, env filtering, path confinement, relay, kill, exit."""

from __future__ import annotations

import hashlib
import json
import os
import socket
import stat
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

import pytest

from tools.deploy import sandbox_exec, sandbox_server


def _write(path: Path, text: str, executable: bool = False) -> str:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)
    if executable:
        path.chmod(path.stat().st_mode | stat.S_IXUSR)
    return hashlib.sha256(text.encode()).hexdigest()


@pytest.fixture
def box(tmp_path: Path):
    art, work = tmp_path / "art", tmp_path / "work"
    work.mkdir()
    node = art / "node"
    node_sha = _write(
        node,
        '#!/bin/sh\nif [ "$1" = die ]; then exit 7; fi\nif [ "$1" = sleep ]; then sleep 30; fi\nwhile read line; do echo "$line"; done\n',
        True,
    )
    host = art / "agent-host.mjs"
    host_sha = _write(host, "agent")
    runner = art / "model-validation" / "host-runner.mjs"
    runner_sha = _write(runner, "runner")
    model = art / "model-host.mjs"
    model_sha = _write(model, "model")
    canonical = art / "model-validation" / "canonical_hash.py"
    canon_sha = _write(canonical, "canon")
    python = art / "python"
    py_sha = _write(python, "#!/bin/sh\n", True)
    lock = {
        "node": {"path": str(node), "sha256": node_sha},
        "python": {"path": str(python), "sha256": py_sha},
        "agent-host": {"path": str(host), "sha256": host_sha},
        "host-runner": {"path": str(runner), "sha256": runner_sha},
        "model-host": {"path": str(model), "sha256": model_sha},
        "canonical-hash": {"path": str(canonical), "sha256": canon_sha},
    }
    sock = Path(tempfile.mkdtemp(prefix="sbx", dir="/tmp")) / "s.sock"
    listener = sandbox_server.bind(sock)
    threading.Thread(
        target=sandbox_server.serve, args=(listener, lock, work, 2), daemon=True
    ).start()
    yield {"lock": lock, "sock": sock, "work": work, "art": art}
    listener.close()


def offline_header(box, **override):
    lock = box["lock"]
    runner = lock["host-runner"]["path"]
    argv = [
        lock["node"]["path"],
        runner,
        lock["model-host"]["path"],
        lock["model-host"]["sha256"],
        lock["python"]["path"],
        str(box["work"] / "index" / "x.json"),
    ]
    env = {
        "PATH": "/usr/bin",
        "PYTHONNOUSERSITE": "1",
        "PYTHONPATH": str(Path(runner).parent) + ":/app",
        "OFFLINE_PYTHON": lock["python"]["path"],
        "OFFLINE_CANONICAL": lock["canonical-hash"]["path"],
    }
    return {
        "argv": override.get("argv", argv),
        "env": override.get("env", env),
        "cwd": str(box["work"]),
    }


def open_conn(box, header):
    c = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    c.connect(str(box["sock"]))
    c.sendall(json.dumps(header).encode() + b"\n")
    reply = b""
    while not reply.endswith(b"\n"):
        reply += c.recv(1)
    return c, json.loads(reply)


def test_validate_accepts_the_two_launch_shapes_and_refuses_everything_else(
    box,
) -> None:
    lock, work = box["lock"], box["work"]
    node, host = lock["node"]["path"], lock["agent-host"]["path"]
    assert (
        sandbox_server.validate(
            {"argv": [node, host], "env": {}, "cwd": str(work)}, lock, work
        )[1]
        == {}
    )
    sandbox_server.validate(offline_header(box), lock, work)
    bad = [
        {"argv": ["/bin/sh", host]},
        {"argv": [node, "/etc/passwd"]},
        {"argv": [node, host], "env": {"PATH": "/x"}},
        {"argv": [node]},
        {"argv": [node, host], "cwd": "/etc"},
        {"argv": [node, host], "cwd": str(work) + "/../etc"},
        {"argv": [node, host], "extra": 1},
        offline_header(box, env={"PATH": "/usr/bin"}),
        offline_header(box, env={**offline_header(box)["env"], "LD_PRELOAD": "x"}),
    ]
    for header in bad:
        with pytest.raises(sandbox_server.Refused):
            sandbox_server.validate(header, lock, work)
    wrong_index = offline_header(box)
    wrong_index["argv"][5] = "/etc/index.json"
    with pytest.raises(sandbox_server.Refused, match="path_outside_work"):
        sandbox_server.validate(wrong_index, lock, work)
    wrong_hash = offline_header(box)
    wrong_hash["argv"][3] = "0" * 64
    with pytest.raises(sandbox_server.Refused, match="model_host_shape"):
        sandbox_server.validate(wrong_hash, lock, work)


def test_a_changed_artifact_is_refused(box) -> None:
    Path(box["lock"]["agent-host"]["path"]).write_text("tampered")
    with pytest.raises(sandbox_server.Refused, match="artifact_hash_mismatch"):
        sandbox_server.validate(
            {"argv": [box["lock"]["node"]["path"], box["lock"]["agent-host"]["path"]]},
            box["lock"],
            box["work"],
        )


def frames(c: socket.socket):
    out, status = b"", None
    while True:
        head = b""
        while len(head) < 5:
            chunk = c.recv(5 - len(head))
            if not chunk:
                return out, status
            head += chunk
        size = int.from_bytes(head[1:], "big")
        data = b""
        while len(data) < size:
            data += c.recv(size - len(data))
        if head[:1] == b"O":
            out += data
        else:
            status = int(data)


def test_server_relays_json_lines_and_reports_the_exit_status(box) -> None:
    node, host = box["lock"]["node"]["path"], box["lock"]["agent-host"]["path"]
    c, reply = open_conn(
        box, {"argv": [node, host], "env": {}, "cwd": str(box["work"])}
    )
    assert reply == {"ok": True}
    c.sendall(b'{"a":1}\n{"b":2}\n')
    c.shutdown(socket.SHUT_WR)
    out, status = frames(c)
    assert out == b'{"a":1}\n{"b":2}\n' and status == 0


def test_refused_header_closes_the_connection_with_a_code(box) -> None:
    c, reply = open_conn(box, {"argv": ["/bin/sh"], "cwd": str(box["work"])})
    assert reply == {"ok": False, "error": "executable_not_allowed"}
    assert c.recv(1) == b""


def test_bounded_concurrency_and_kill_on_client_close(box, monkeypatch) -> None:
    monkeypatch.setattr(sandbox_server, "EOF_GRACE_SECONDS", 0.2)
    lock = box["lock"]
    # node `sleep` argument is not an allowed shape, so exercise kill through a long-running agent child:
    # the fake node reads stdin forever; closing the client closes its stdin and it exits by itself.
    c1, r1 = open_conn(
        box,
        {
            "argv": [lock["node"]["path"], lock["agent-host"]["path"]],
            "cwd": str(box["work"]),
        },
    )
    c2, r2 = open_conn(
        box,
        {
            "argv": [lock["node"]["path"], lock["agent-host"]["path"]],
            "cwd": str(box["work"]),
        },
    )
    _c3, r3 = open_conn(
        box,
        {
            "argv": [lock["node"]["path"], lock["agent-host"]["path"]],
            "cwd": str(box["work"]),
        },
    )
    assert r1["ok"] and r2["ok"] and r3 == {"ok": False, "error": "busy"}
    c1.close()
    # The server frees the slot once the killed/finished child is reaped: poll that condition (bounded)
    # instead of sleeping a fixed time.
    deadline = time.monotonic() + 15
    while True:
        c4, r4 = open_conn(
            box,
            {
                "argv": [lock["node"]["path"], lock["agent-host"]["path"]],
                "cwd": str(box["work"]),
            },
        )
        if r4.get("ok") is True or time.monotonic() > deadline:
            break
        assert r4 == {"ok": False, "error": "busy"}
        c4.close()
    assert r4["ok"] is True
    c2.close()
    c4.close()


def test_launcher_runs_through_the_socket_relays_stdio_and_returns_the_status(
    box, tmp_path: Path
) -> None:
    lock = box["lock"]
    env = {
        "ABP_SANDBOX_SOCKET": str(box["sock"]),
        "ABP_SANDBOX_CWD": str(box["work"]),
    }
    launcher = Path(sandbox_exec.__file__)
    done = subprocess.run(
        [
            sys.executable,
            str(launcher),
            "-f",
            "/ignored/profile.sb",
            lock["node"]["path"],
            lock["agent-host"]["path"],
        ],
        input=b'{"x":1}\n',
        capture_output=True,
        env=env,
        timeout=20,
        check=False,
    )
    assert done.returncode == 0 and done.stdout == b'{"x":1}\n'
    refused = subprocess.run(
        [sys.executable, str(launcher), "-f", "p", "/bin/sh", "-c", "id"],
        capture_output=True,
        env=env,
        timeout=20,
        check=False,
    )
    assert refused.returncode == sandbox_exec.REFUSED and refused.stdout == b""
    unreachable = subprocess.run(
        [sys.executable, str(launcher), "-f", "p", "x"],
        capture_output=True,
        env={**env, "ABP_SANDBOX_SOCKET": str(tmp_path / "none.sock")},
        timeout=20,
        check=False,
    )
    assert unreachable.returncode == sandbox_exec.REFUSED


def test_killing_the_launcher_ends_the_child(box, monkeypatch) -> None:
    monkeypatch.setattr(sandbox_server, "EOF_GRACE_SECONDS", 0.3)
    lock = box["lock"]
    pid_file = box["work"] / "pid"
    node = Path(lock["node"]["path"])
    text = f"#!/bin/sh\necho $$ > {pid_file}\nsleep 60\n"
    node.write_text(text)
    lock["node"]["sha256"] = hashlib.sha256(text.encode()).hexdigest()
    env = {
        "ABP_SANDBOX_SOCKET": str(box["sock"]),
        "ABP_SANDBOX_CWD": str(box["work"]),
    }
    launcher = subprocess.Popen(
        [
            sys.executable,
            sandbox_exec.__file__,
            "-f",
            "p",
            str(node),
            lock["agent-host"]["path"],
        ],
        stdin=subprocess.PIPE,
        env=env,
    )
    for _ in range(50):
        if pid_file.exists() and pid_file.read_text().strip():
            break
        time.sleep(0.1)
    pid = int(pid_file.read_text())
    launcher.kill()
    launcher.wait()
    for _ in range(100):
        try:
            os.kill(pid, 0)
        except ProcessLookupError:
            return
        time.sleep(0.1)
    os.kill(pid, 9)
    pytest.fail("the child outlived the killed launcher")


def test_parse_drops_the_profile_argument() -> None:
    assert sandbox_exec.parse(["-f", "p.sb", "/usr/local/bin/node", "a.mjs"]) == [
        "/usr/local/bin/node",
        "a.mjs",
    ]
    with pytest.raises(SystemExit):
        sandbox_exec.parse(["node"])
