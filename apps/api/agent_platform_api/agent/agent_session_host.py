"""Network-denied DSH child for one agent-session turn (macOS sandbox-exec, empty environment).

The child sends one `http_request` per model step and `tool_request` frames; this class answers
them through callbacks owned by the trusted worker. Frames are single JSON lines.
"""

import hashlib
import json
import os
import queue
import shutil
import subprocess
import tempfile
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .agent_session import host_frame
from .errors import AgentError

SANDBOX_EXEC = "/usr/bin/sandbox-exec"
MAX_FRAME_BYTES = 8 * 1024 * 1024


@dataclass(frozen=True)
class AgentSessionArtifact:
    node: Path
    bundle: Path
    bundle_sha256: str
    profile: Path
    profile_sha256: str

    @classmethod
    def from_manifest(cls, path: Path) -> "AgentSessionArtifact":
        raw = json.loads(path.read_text(encoding="utf-8"))
        artifact = cls(
            node=Path(raw["node"]),
            bundle=Path(raw["bundle"]),
            bundle_sha256=raw["bundle_sha256"],
            profile=Path(raw["profile"]),
            profile_sha256=raw["profile_sha256"],
        )
        artifact.verify()
        return artifact

    def verify(self) -> None:
        for file, digest in (
            (self.bundle, self.bundle_sha256),
            (self.profile, self.profile_sha256),
        ):
            if hashlib.sha256(file.read_bytes()).hexdigest() != digest:
                raise AgentError("agent_session_artifact_mismatch")
        if (
            self.profile.read_text(encoding="utf-8")
            != "(version 1)\n(allow default)\n(deny network*)\n"
        ):
            raise AgentError("agent_session_profile_mismatch")


def _pump(process: "subprocess.Popen[str]", frames: "queue.Queue[str | None]") -> None:
    assert process.stdout is not None
    for line in process.stdout:
        frames.put(line)
    frames.put(None)


class AgentSessionHost:
    def __init__(self, artifact: AgentSessionArtifact, *, launcher: str | None = None) -> None:
        """`launcher`: PLATFORM_SANDBOX_EXEC (container) when unset, else macOS sandbox-exec."""
        self.artifact = artifact
        self.launcher = launcher or os.environ.get("PLATFORM_SANDBOX_EXEC") or SANDBOX_EXEC

    def run_turn(
        self,
        start: dict[str, Any],
        *,
        on_http: Callable[[dict[str, Any]], dict[str, Any]],
        on_tool: Callable[[dict[str, Any]], dict[str, Any]],
        cancelled: Callable[[], bool],
        timeout_seconds: float = 1800,
    ) -> dict[str, Any]:
        self.artifact.verify()
        workdir = tempfile.mkdtemp(prefix="agent-session-")
        try:
            return self._run(
                {**start, "index_path": str(Path(workdir) / "upload-index.json")},
                on_http,
                on_tool,
                cancelled,
                timeout_seconds,
            )
        finally:
            shutil.rmtree(workdir, ignore_errors=True)

    def _run(
        self,
        start: dict[str, Any],
        on_http: Callable[[dict[str, Any]], dict[str, Any]],
        on_tool: Callable[[dict[str, Any]], dict[str, Any]],
        cancelled: Callable[[], bool],
        timeout_seconds: float,
    ) -> dict[str, Any]:
        process = subprocess.Popen(
            [
                self.launcher,
                "-f",
                str(self.artifact.profile),
                str(self.artifact.node),
                str(self.artifact.bundle),
            ],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            env={},
            text=True,
            bufsize=1,
        )
        frames: queue.Queue[str | None] = queue.Queue()
        threading.Thread(target=_pump, args=(process, frames), daemon=True).start()
        stdin = process.stdin
        assert stdin is not None
        write_lock = threading.Lock()

        def send(frame: dict[str, Any]) -> None:
            with write_lock:
                stdin.write(json.dumps(frame, ensure_ascii=False) + "\n")
                stdin.flush()

        send({"type": "start", **start})
        deadline = time.monotonic() + timeout_seconds
        cancel_sent = False
        result: dict[str, Any] = {"end": None, "steps": 0}
        try:
            while True:
                if cancelled() and not cancel_sent:
                    cancel_sent = True
                    send({"type": "cancel"})
                if time.monotonic() > deadline:
                    raise AgentError("agent_session_timeout")
                try:
                    line = frames.get(timeout=0.2)
                except queue.Empty:
                    continue
                if line is None:
                    break
                if len(line) > MAX_FRAME_BYTES:
                    raise AgentError("agent_session_host_frame_invalid")
                frame = host_frame(line)
                kind = frame["type"]
                if kind == "http_request":
                    result["steps"] += 1
                    reply = on_http(frame)
                    try:
                        send({"type": "http_response", "id": frame["id"], **reply})
                    except (BrokenPipeError, OSError, ValueError):
                        # The child gave up waiting (its idle timeout) before the reply arrived.
                        raise AgentError("agent_session_host_idle_timeout") from None
                elif kind == "tool_request":
                    reply = on_tool(frame)
                    send({"type": "tool_result", "id": frame["id"], **reply})
                elif kind == "turn_end":
                    result["end"] = frame
                    break
        finally:
            if process.poll() is None:
                try:
                    stdin.close()
                    process.wait(timeout=5)
                except Exception:  # noqa: BLE001 -- the child is killed below either way
                    process.kill()
            process.wait()
        if result["end"] is None:
            raise AgentError("agent_session_host_failed")
        return result
