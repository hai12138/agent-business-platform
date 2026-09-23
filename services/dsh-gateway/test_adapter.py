import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from threading import Event, Thread, Timer
from uuid import UUID, uuid4

import pytest
from agent_platform_api.dsh.adapter import (
    AuthorizedExecution,
    BusinessCapabilityRequest,
    DshRuntimeAdapter,
    ToolBinding,
)


def adapter_for(gateway: tuple[str, bytes], allowed: bool = True) -> DshRuntimeAdapter:
    def authorize(request: BusinessCapabilityRequest) -> AuthorizedExecution:
        if not allowed:
            raise PermissionError("denied")
        return AuthorizedExecution(
            principal_ref=UUID(request.principal_ref),
            request_id=uuid4(),
            trace_id=uuid4(),
            decision_ref=uuid4(),
        )

    return DshRuntimeAdapter(
        gateway[0],
        gateway[1],
        bindings=(
            ToolBinding("gate.query", "1", "query", "conformance_query"),
            ToolBinding("gate.action", "1", "action", "conformance_action"),
        ),
        authorize=authorize,
    )


def business_request(mode: str = "query", **values: object) -> BusinessCapabilityRequest:
    return BusinessCapabilityRequest.model_validate(
        {
            "contract_version": "1",
            "capability_id": f"gate.{mode}",
            "capability_version": "1",
            "mode": mode,
            "principal_ref": str(uuid4()),
            "context": {},
            "input": {"value": "known", **values},
            "idempotency_key": str(uuid4()),
        }
    )


def test_platform_adapter_hides_gateway_types_and_normalizes_public_results(
    gateway: tuple[str, bytes],
) -> None:
    adapter = adapter_for(gateway)
    request = business_request()
    result = adapter.execute(request)
    assert result.status == "success" and result.data == {"value": "known"}
    assert adapter.execute(business_request(behavior="empty")).status == "empty"
    assert adapter.execute(business_request("action")).data == {"accepted": True}
    assert adapter.execute(business_request(behavior="error")).code == "tool_error"
    assert adapter_for(gateway, False).execute(request).code == "authorization_denied"
    assert (
        adapter_for(("http://127.0.0.1:1", gateway[1])).execute(request).code
        == "gateway_unavailable"
    )


def test_adapter_distinguishes_request_deadline_and_explicit_cancel(
    gateway: tuple[str, bytes],
) -> None:
    adapter = adapter_for(gateway)
    timed = adapter.execute(
        business_request("action", behavior="delay", delay_ms=800),
        request_timeout=0.15,
        runtime_timeout_ms=1500,
    )
    assert timed.status == "timeout" and timed.code == "request_timeout" and timed.outcome_unknown
    cancellation = Event()
    timer = Timer(0.2, cancellation.set)
    timer.start()
    try:
        cancelled = adapter.execute(
            business_request("action", behavior="noncooperative", delay_ms=2000),
            cancel_event=cancellation,
            cancel_mode="hard",
        )
    finally:
        timer.cancel()
    assert cancelled.status == "cancelled" and cancelled.code == "hard_cancelled"


def test_adapter_rejects_unknown_capability_and_nonlocal_endpoint(
    gateway: tuple[str, bytes],
) -> None:
    request = business_request().model_copy(update={"capability_id": "unknown"})
    assert adapter_for(gateway).execute(request).code == "unbound_capability"
    with pytest.raises(ValueError):
        adapter_for(("http://example.test", gateway[1]))


def test_adapter_normalizes_denied_context_unknown_tool_and_bad_tool_input(
    gateway: tuple[str, bytes],
) -> None:
    request = business_request()
    assert adapter_for((gateway[0], b"x" * 32)).execute(request).code == "invalid_identity"
    assert adapter_for(gateway).execute(business_request(value=123)).code == "tool_error"

    def authorize(value: BusinessCapabilityRequest) -> AuthorizedExecution:
        return AuthorizedExecution(
            principal_ref=UUID(value.principal_ref),
            request_id=uuid4(),
            trace_id=uuid4(),
            decision_ref=uuid4(),
        )

    unknown_tool = DshRuntimeAdapter(
        gateway[0],
        gateway[1],
        bindings=(ToolBinding("gate.query", "1", "query", "unknown"),),
        authorize=authorize,
    )
    assert unknown_tool.execute(request).code == "gateway_denied"
    timed = adapter_for(gateway).execute(
        business_request(behavior="noncooperative", delay_ms=500), runtime_timeout_ms=100
    )
    assert timed.status == "timeout" and timed.code == "runtime_timeout"


@pytest.mark.parametrize(
    "payload",
    [
        b"data: []\n\n",
        b"data: null\n\n",
        b"data: {}\n\n",
        b"data: {broken}\n\n",
        b"data: " + b"x" * 262145 + b"\n\n",
    ],
    ids=["array", "null", "empty", "invalid-json", "oversized"],
)
def test_adapter_normalizes_malformed_gateway_http_stream(payload: bytes) -> None:
    class Handler(BaseHTTPRequestHandler):
        def do_POST(self) -> None:
            json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream")
            self.end_headers()
            self.wfile.write(payload)

        def log_message(self, *args: object) -> None:
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        result = adapter_for((f"http://127.0.0.1:{server.server_port}", b"x" * 32)).execute(
            business_request("action")
        )
        assert result.status == "error" and result.code == "protocol_error"
        assert result.outcome_unknown is True
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)
