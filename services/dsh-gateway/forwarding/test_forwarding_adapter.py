"""Real packaged forwarding profile + Python adapter; Platform callback is a test stub."""

import hashlib
import hmac
import json
import os
import secrets
import subprocess
import sys
import time
from collections.abc import Iterator
from dataclasses import asdict
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Thread
from typing import Any, Literal
from uuid import UUID, uuid4

import pytest
from agent_platform_api.dsh.adapter import (
    AuthorizedExecution,
    BusinessCapabilityRequest,
    DshRuntimeAdapter,
    ToolBinding,
)
from agent_platform_api.dsh.profile import DshGatewayProfile


@pytest.fixture(scope="session")
def forwarding_artifact(tmp_path_factory: pytest.TempPathFactory) -> Path:
    gate = Path(__file__).resolve().parent
    source, tools = os.environ.get("DSH_GATE_SOURCE"), os.environ.get("DSH_GATE_TOOLS")
    if not source or not tools:
        pytest.fail(
            "DSH_GATE_SOURCE and DSH_GATE_TOOLS required: no skipped forwarding gate"
        )
    directory = tmp_path_factory.mktemp("forwarding-adapter")
    built = subprocess.run(
        [
            sys.executable,
            str(gate / "build.py"),
            "--source",
            source,
            "--tools",
            tools,
            "--output",
            str(directory / "build"),
        ],
        capture_output=True,
        text=True,
        check=True,
        timeout=60,
    )
    receipt = json.loads(built.stdout)
    recorded = json.loads((gate / "artifact.lock.json").read_text())
    artifact = directory / "build" / receipt["artifact"]
    assert hashlib.sha256(artifact.read_bytes()).hexdigest() == recorded["sha256"]
    assert receipt["payload_sha256"] == recorded["payload_sha256"]
    subprocess.run(
        [
            sys.executable,
            str(gate.parent / "install.py"),
            "--artifact",
            str(artifact),
            "--sha256",
            recorded["sha256"],
            "--output",
            str(directory / "installed"),
        ],
        capture_output=True,
        text=True,
        check=True,
        timeout=30,
    )
    return directory / "installed"


@pytest.fixture
def forwarding_gateway(
    forwarding_artifact: Path, tmp_path: Path
) -> Iterator[tuple[str, bytes, list[dict[str, Any]]]]:
    context_key, forward_key = secrets.token_bytes(32), secrets.token_bytes(32)
    observed: list[dict[str, Any]] = []

    class Callback(BaseHTTPRequestHandler):
        def do_POST(self) -> None:
            body = self.rfile.read(int(self.headers["Content-Length"]))
            timestamp = self.headers["X-Platform-Forward-Timestamp"]
            execution = self.headers["X-Platform-Execution-Id"]
            trace = self.headers["X-Platform-Trace-Id"]
            mode = self.headers["X-Platform-Invocation-Mode"]
            canonical = (
                f"platform-dsh-forward/1\n{timestamp}\nPOST\n{self.path}\n"
                f"{execution}\n{trace}\n{mode}\n{hashlib.sha256(body).hexdigest()}"
            ).encode()
            expected = hmac.new(forward_key, canonical, hashlib.sha256).hexdigest()
            if (
                self.path != "/internal/agent-invocations/execute"
                or abs(time.time() - int(timestamp)) > 30
                or not hmac.compare_digest(
                    expected, self.headers["X-Platform-Forward-Signature"]
                )
            ):
                self.send_error(403)
                return
            request = json.loads(body)
            if set(request) != {"invocation_ref"} or mode not in ("query", "action"):
                self.send_error(422)
                return
            UUID(request["invocation_ref"])
            receipt = {
                "contract": "platform-agent-invocation/1",
                **request,
                "execution_id": execution,
                "trace_id": trace,
                "mode": mode,
                "result_ref": str(uuid4()),
                "result": {"kind": "query", "data": {"items": [{"label": "synthetic"}]}}
                if mode == "query"
                else {
                    "kind": "action",
                    "command_ref": str(uuid4()),
                    "state": "pending",
                },
            }
            observed.append(receipt)
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(json.dumps(receipt).encode())

        def log_message(self, *args: object) -> None:
            pass

    callback = ThreadingHTTPServer(("127.0.0.1", 0), Callback)
    thread = Thread(target=callback.serve_forever, daemon=True)
    thread.start()
    configuration = tmp_path / "configuration.json"
    configuration.write_text(
        json.dumps(
            {
                "bindings": [
                    asdict(
                        ToolBinding("forward.query", "1", "query", "platform_query")
                    ),
                    asdict(
                        ToolBinding("forward.action", "1", "action", "platform_action")
                    ),
                ],
                "platform_callback_url": (
                    f"http://127.0.0.1:{callback.server_port}/internal/agent-invocations/execute"
                ),
                "callback_timeout_ms": 2000,
            }
        ),
        encoding="utf-8",
    )
    process = subprocess.Popen(
        [
            "node",
            str(forwarding_artifact / "gateway.mjs"),
            "0",
            str(configuration),
            str(tmp_path / "state"),
        ],
        cwd=tmp_path,
        env={
            "SystemRoot": os.environ.get("SystemRoot", ""),
            "TEMP": os.environ.get("TEMP", ""),
            "DSH_GATEWAY_CONTEXT_KEY": context_key.hex(),
            "DSH_PLATFORM_FORWARD_KEY": forward_key.hex(),
        },
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    try:
        assert process.stdout is not None
        ready = json.loads(process.stdout.readline())
        yield f"http://127.0.0.1:{ready['port']}", context_key, observed
    finally:
        process.terminate()
        process.communicate(timeout=10)
        callback.shutdown()
        callback.server_close()
        thread.join(timeout=2)


@pytest.mark.parametrize("mode", ["query", "action"])
def test_packaged_profile_forwards_via_real_dsh_and_adapter_without_inferring_business_success(
    forwarding_gateway: tuple[str, bytes, list[dict[str, Any]]],
    mode: Literal["query", "action"],
) -> None:
    endpoint, key, observed = forwarding_gateway
    principal, invocation, execution = uuid4(), uuid4(), uuid4()
    context = AuthorizedExecution(
        principal_ref=principal,
        request_id=uuid4(),
        trace_id=uuid4(),
        decision_ref=uuid4(),
    )

    def authorize(request: BusinessCapabilityRequest) -> AuthorizedExecution:
        assert request.principal_ref == str(principal)
        return context

    adapter = DshRuntimeAdapter(
        endpoint,
        key,
        bindings=(ToolBinding(f"forward.{mode}", "1", mode, f"platform_{mode}"),),
        authorize=authorize,
        profile=DshGatewayProfile.PLATFORM_FORWARDING,
    )
    request = BusinessCapabilityRequest(
        capability_id=f"forward.{mode}",
        capability_version="1",
        mode=mode,
        principal_ref=str(principal),
        context={},
        input={"invocation_ref": str(invocation)},
        idempotency_key=str(invocation),
    )
    result = adapter.execute(request, execution_id=execution)
    assert result.status == "success"
    assert result.code is None and result.outcome_unknown is False
    assert result.data == observed[0]
    assert observed[0]["invocation_ref"] == str(invocation)
    assert observed[0]["execution_id"] == str(execution)
    assert observed[0]["trace_id"] == str(context.trace_id)
    if mode == "action":
        assert observed[0]["result"]["state"] == "pending"
    else:
        assert observed[0]["result"] == {
            "kind": "query",
            "data": {"items": [{"label": "synthetic"}]},
        }
    assert adapter.execute(request, execution_id=execution) == result
    assert len(observed) == 1
