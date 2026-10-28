"""Synthetic loopback callback; the Gateway, DSH worker and HMAC verification are real."""

import hashlib
import hmac
import json
import time
from collections.abc import Iterator
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from threading import Event, Lock, Thread
from typing import Any
from urllib.error import HTTPError
from urllib.request import ProxyHandler, Request, build_opener
from uuid import uuid4

from agent_platform_api.agent.gateway_authentication import GatewayForwardVerifier

CONTEXT_KEY = "51" * 32  # Synthetic test secrets, never loaded from operator credentials.
FORWARD_KEY = "52" * 32
CALLBACK_PATH = "/internal/agent-invocations/execute"
CONTRACT = "platform-dsh-gateway/1"


def execution(mode: str = "query") -> dict[str, Any]:
    return {
        "contract_version": "1", "execution_id": str(uuid4()),
        "capability_id": f"test.{mode}", "capability_version": "1",
        "mode": mode, "tool": f"platform_{mode}", "principal_ref": str(uuid4()),
        "context": {"request_id": str(uuid4()), "trace_id": str(uuid4()),
                    "decision_ref": str(uuid4()), "environment": "TEST"},
        "input": {"invocation_ref": str(uuid4())},
        "idempotency_key": str(uuid4()), "timeout_ms": 15000,
    }


def encoded(value: dict[str, Any]) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":")).encode()


def post(endpoint: str, value: dict[str, Any] | bytes) -> tuple[int, bytes]:
    body = value if isinstance(value, bytes) else encoded(value)
    timestamp = str(int(time.time()))
    canonical = f"{timestamp}\nPOST\n/v1/executions\n{hashlib.sha256(body).hexdigest()}"
    signature = hmac.new(bytes.fromhex(CONTEXT_KEY), canonical.encode(), hashlib.sha256).hexdigest()
    request = Request(endpoint + "/v1/executions", data=body, headers={
        "Content-Type": "application/json", "X-Context-Timestamp": timestamp,
        "X-Context-Signature": signature,
    }, method="POST")
    try:
        with build_opener(ProxyHandler({})).open(request, timeout=10) as response:
            return response.status, response.read(65537)
    except HTTPError as error:
        with error:
            return error.code, error.read(65537)


def health(endpoint: str) -> dict[str, Any]:
    with build_opener(ProxyHandler({})).open(endpoint + "/health", timeout=2) as response:
        value = json.load(response)
    assert isinstance(value, dict)
    return value


def events(payload: bytes) -> list[dict[str, Any]]:
    frames = payload.decode().strip().split("\n\n")
    result: list[dict[str, Any]] = []
    for index, frame in enumerate(frames):
        label, data = frame.split("\n")
        assert data.startswith("data: ")
        item = json.loads(data[6:])
        assert isinstance(item, dict) and item["contract"] == CONTRACT
        assert label == f"event: {item['event']}" and item["sequence"] == index + 1
        result.append(item)
    return result


class Callback:
    """Only the callback is synthetic. Events synchronize a genuinely admitted execution."""

    def __init__(self) -> None:
        self.arrived, self.release = Event(), Event()
        self.blocked: set[str] = set()
        self.calls: list[str] = []
        self.errors: list[str] = []
        self.lock = Lock()
        self.endpoint = ""

    def handler(self) -> type[BaseHTTPRequestHandler]:
        owner = self
        verifier = GatewayForwardVerifier(bytes.fromhex(FORWARD_KEY))

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, format: str, *args: Any) -> None:
                pass  # No callback body, header, credential or network access log.

            def do_POST(self) -> None:
                try:
                    assert self.path == CALLBACK_PATH
                    length = int(self.headers["Content-Length"])
                    assert 0 < length <= 4096
                    verified = verifier.verify(self.rfile.read(length), dict(self.headers))
                    reference = str(verified.invocation_ref)
                    with owner.lock:
                        owner.calls.append(reference)
                        blocked = reference in owner.blocked
                    if blocked:
                        owner.arrived.set()
                        if not owner.release.wait(10):
                            raise AssertionError("synthetic_callback_release_timeout")
                    result = (
                        {"kind": "query", "data": {"items": []}} if verified.mode == "query"
                        else {"kind": "action", "command_ref": str(uuid4()), "state": "pending"}
                    )
                    body = encoded({
                        "contract": "platform-agent-invocation/1",
                        "invocation_ref": reference, "execution_id": str(verified.execution_id),
                        "trace_id": str(verified.trace_id), "mode": verified.mode,
                        "result_ref": str(uuid4()), "result": result,
                    })
                    self.send_response(200)
                    self.send_header("Content-Type", "application/json")
                    self.send_header("Content-Length", str(len(body)))
                    self.end_headers()
                    self.wfile.write(body)
                except (BrokenPipeError, ConnectionResetError):
                    pass  # Expected only when the owned Gateway is intentionally interrupted.
                except Exception as error:
                    with owner.lock:
                        owner.errors.append(type(error).__name__)
                    self.send_error(500, "synthetic_callback_failed")

        return Handler

    def block(self, value: dict[str, Any]) -> None:
        with self.lock:
            self.blocked.add(value["input"]["invocation_ref"])

    def count(self) -> int:
        with self.lock:
            return len(self.calls)


@contextmanager
def synthetic_callback() -> Iterator[Callback]:
    callback = Callback()
    server = ThreadingHTTPServer(("127.0.0.1", 0), callback.handler())
    server.daemon_threads = False
    callback.endpoint = f"http://127.0.0.1:{server.server_port}"
    thread = Thread(target=server.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True)
    thread.start()
    try:
        yield callback
    finally:
        callback.release.set()
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)
        assert not thread.is_alive(), "owned_callback_thread_did_not_stop"
        assert callback.errors == [], "synthetic callback failed"
