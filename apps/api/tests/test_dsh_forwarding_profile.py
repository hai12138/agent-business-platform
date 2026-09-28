"""Strict opt-in forwarding profile through the public loopback SSE boundary."""

import json
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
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

PAYLOAD = "fd1dab0ecf95de844cab0b2b474a2fba14d8653ca311e070fb02d32183404c05"


@contextmanager
def forwarding_gateway(
    mutate: Callable[[dict[str, Any]], None] | None = None,
) -> Iterator[tuple[str, list[dict[str, Any]]]]:
    received: list[dict[str, Any]] = []

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self) -> None:
            request = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            received.append(request)
            receipt = {
                "contract": "platform-agent-invocation/1",
                "invocation_ref": request["input"]["invocation_ref"],
                "execution_id": request["execution_id"],
                "trace_id": request["context"]["trace_id"],
                "mode": request["mode"],
                "result_ref": "60000000-0000-4000-8000-000000000001",
                "result": {"kind": "query", "data": {"items": []}}
                if request["mode"] == "query"
                else {
                    "kind": "action",
                    "command_ref": "60000000-0000-4000-8000-000000000002",
                    "state": "pending",
                },
            }
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream")
            self.end_headers()
            for sequence, name in enumerate(("accepted", "running", "completed"), 1):
                event: dict[str, Any] = {
                    "contract": "platform-dsh-gateway/1",
                    "event": name,
                    "sequence": sequence,
                    "execution_id": request["execution_id"],
                    "trace_id": request["context"]["trace_id"],
                }
                if name == "completed":
                    event["result"] = {
                        "status": "success",
                        "data": receipt,
                        "error": None,
                        "outcome_unknown": False,
                        "runtime": {
                            "contract": "platform-dsh-gateway/1",
                            "gateway_version": "1.1.0",
                            "dsh_version": "0.1.6-alpha.2",
                            "dsh_commit": "ddefc45fbc7f8e46dd73185e68295696d1297887",
                            "runtime": "v24.13.0",
                            "streaming": "lifecycle",
                            "payload_sha256": PAYLOAD,
                        },
                    }
                    if mutate:
                        mutate(event["result"])
                self.wfile.write(f"event: {name}\ndata: {json.dumps(event)}\n\n".encode())

        def log_message(self, *args: object) -> None:
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{server.server_port}", received
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)


def request_for(mode: Literal["query", "action"] = "action") -> BusinessCapabilityRequest:
    return BusinessCapabilityRequest(
        capability_id=f"forward.{mode}",
        capability_version="1",
        mode=mode,
        principal_ref=str(uuid4()),
        context={},
        input={"invocation_ref": str(uuid4())},
        idempotency_key=str(uuid4()),
    )


def authorize(request: BusinessCapabilityRequest) -> AuthorizedExecution:
    return AuthorizedExecution(
        principal_ref=UUID(request.principal_ref),
        request_id=uuid4(),
        trace_id=uuid4(),
        decision_ref=uuid4(),
    )


def test_opt_in_forwarding_retains_correlated_pending_command_not_business_completion() -> None:
    request = request_for()
    execution_id = uuid4()
    with forwarding_gateway() as (endpoint, received):
        adapter = DshRuntimeAdapter(
            endpoint,
            b"p" * 32,
            bindings=(ToolBinding("forward.action", "1", "action", "platform_action"),),
            authorize=authorize,
            profile=DshGatewayProfile.PLATFORM_FORWARDING,
        )
        result = adapter.execute(request, execution_id=execution_id)
    assert result.status == "success"
    assert result.outcome_unknown is False
    assert result.data == {
        "contract": "platform-agent-invocation/1",
        "invocation_ref": request.input["invocation_ref"],
        "execution_id": str(execution_id),
        "trace_id": str(result.trace_id),
        "mode": "action",
        "result_ref": "60000000-0000-4000-8000-000000000001",
        "result": {
            "kind": "action",
            "command_ref": "60000000-0000-4000-8000-000000000002",
            "state": "pending",
        },
    }
    assert received[0]["input"] == request.input
    assert received[0]["tool"] == "platform_action"


@pytest.mark.parametrize(
    ("path", "replacement"),
    [
        (("data", "invocation_ref"), "60000000-0000-4000-8000-000000000003"),
        (("data", "execution_id"), "60000000-0000-4000-8000-000000000003"),
        (("data", "trace_id"), "60000000-0000-4000-8000-000000000003"),
        (("data", "mode"), "query"),
        (("data", "contract"), "platform-agent-invocation/2"),
        (("data", "result_ref"), "not-a-receipt"),
        (("data", "result", "command_ref"), "not-a-command"),
        (("data", "result", "state"), "business_completed"),
        (("data", "result", "kind"), "query"),
        (("data", "business_completed"), True),
        (("data", "result", "business_completed"), True),
        (("status",), "empty"),
    ],
)
def test_forwarding_rejects_uncorrelated_or_untyped_receipts(
    path: tuple[str, ...], replacement: Any
) -> None:
    def mutate(value: dict[str, Any]) -> None:
        target = value
        for name in path[:-1]:
            target = target[name]
        target[path[-1]] = replacement

    with forwarding_gateway(mutate) as (endpoint, _received):
        adapter = DshRuntimeAdapter(
            endpoint,
            b"p" * 32,
            bindings=(ToolBinding("forward.action", "1", "action", "platform_action"),),
            authorize=authorize,
            profile=DshGatewayProfile.PLATFORM_FORWARDING,
        )
        result = adapter.execute(request_for())
    assert result.status == "error"
    assert result.code == "protocol_error"
    assert result.data is None
    assert result.outcome_unknown is True


@pytest.mark.parametrize(
    ("mode", "tool"),
    [
        ("action", "conformance_action"),
        ("query", "conformance_query"),
        ("action", "platform_query"),
        ("query", "platform_action"),
        ("action", "arbitrary_tool"),
    ],
)
def test_forwarding_binding_cannot_select_arbitrary_or_cross_mode_tools(
    mode: Literal["query", "action"], tool: str
) -> None:
    with pytest.raises(ValueError, match="invalid_forwarding_binding"):
        DshRuntimeAdapter(
            "http://127.0.0.1:1",
            b"p" * 32,
            bindings=(ToolBinding("forward.action", "1", mode, tool),),
            authorize=authorize,
            profile=DshGatewayProfile.PLATFORM_FORWARDING,
        )


@pytest.mark.parametrize(
    "input_value",
    [
        {},
        {"invocation_ref": "not-a-reference"},
        {"invocation_ref": str(uuid4()), "actor": str(uuid4())},
        {"invocation_ref": str(uuid4()), "fields": {}},
        {"invocation_ref": str(uuid4()), "url": "http://example.invalid"},
    ],
)
def test_forwarding_rejects_additional_tool_authority_before_dispatch(input_value: Any) -> None:
    with forwarding_gateway() as (endpoint, received):
        adapter = DshRuntimeAdapter(
            endpoint,
            b"p" * 32,
            bindings=(ToolBinding("forward.action", "1", "action", "platform_action"),),
            authorize=authorize,
            profile=DshGatewayProfile.PLATFORM_FORWARDING,
        )
        result = adapter.execute(request_for().model_copy(update={"input": input_value}))
    assert result.status == "error"
    assert result.code == "malformed_input"
    assert result.outcome_unknown is False
    assert received == []


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("gateway_version", "1.0.0"),
        ("gateway_version", "1.1.1"),
        ("dsh_version", "0.1.6-alpha.3"),
        ("dsh_commit", "a" * 40),
        ("runtime", "v24.14.0"),
        ("streaming", "tokens"),
        ("contract", "platform-dsh-gateway/2"),
        ("payload_sha256", "0" * 64),
        ("payload_sha256", None),
    ],
)
def test_forwarding_requires_every_exact_reviewed_runtime_pin(field: str, value: Any) -> None:
    def mutate(result: dict[str, Any]) -> None:
        if value is None:
            result["runtime"].pop(field)
        else:
            result["runtime"][field] = value

    with forwarding_gateway(mutate) as (endpoint, _received):
        result = DshRuntimeAdapter(
            endpoint,
            b"p" * 32,
            bindings=(ToolBinding("forward.action", "1", "action", "platform_action"),),
            authorize=authorize,
            profile=DshGatewayProfile.PLATFORM_FORWARDING,
        ).execute(request_for())
    assert (result.status, result.code, result.data) == ("error", "protocol_error", None)
    assert result.outcome_unknown is True


@pytest.mark.parametrize("profile", ["1.1.0", "1.0.0", None, {"payload_sha256": PAYLOAD}])
def test_profile_is_closed_not_caller_supplied_versions_or_hashes(profile: Any) -> None:
    with pytest.raises(ValueError, match="unrecognized_gateway_profile"):
        DshRuntimeAdapter(
            "http://127.0.0.1:1",
            b"p" * 32,
            bindings=(ToolBinding("forward.action", "1", "action", "platform_action"),),
            authorize=authorize,
            profile=profile,
        )


@pytest.mark.parametrize("gateway_version", ["1.0.0", "1.1.0"])
def test_default_profile_remains_legacy_and_does_not_implicitly_opt_in(
    gateway_version: str,
) -> None:
    def legacy_result(value: dict[str, Any]) -> None:
        value["runtime"]["gateway_version"] = gateway_version
        value["data"] = {"accepted": True}

    with forwarding_gateway(legacy_result) as (endpoint, _received):
        result = DshRuntimeAdapter(
            endpoint,
            b"p" * 32,
            bindings=(ToolBinding("forward.action", "1", "action", "conformance_action"),),
            authorize=authorize,
        ).execute(request_for())
    if gateway_version == "1.0.0":
        assert result.status == "success"
        assert result.data == {"accepted": True}
    else:
        assert (result.status, result.code, result.data) == ("error", "protocol_error", None)


@pytest.mark.parametrize(
    "state", ["pending", "dispatching", "succeeded", "failed", "outcome_unknown"]
)
def test_command_state_is_preserved_separately_from_successful_transport(state: str) -> None:
    def command_result(value: dict[str, Any]) -> None:
        value["data"]["result"]["state"] = state

    with forwarding_gateway(command_result) as (endpoint, _received):
        result = DshRuntimeAdapter(
            endpoint,
            b"p" * 32,
            bindings=(ToolBinding("forward.action", "1", "action", "platform_action"),),
            authorize=authorize,
            profile=DshGatewayProfile.PLATFORM_FORWARDING,
        ).execute(request_for())
    assert result.status == "success"
    assert isinstance(result.data, dict)
    assert result.data["result"] == {
        "kind": "action",
        "command_ref": "60000000-0000-4000-8000-000000000002",
        "state": state,
    }


def test_forwarding_query_retains_structured_empty_data_in_a_correlated_receipt() -> None:
    with forwarding_gateway() as (endpoint, _received):
        result = DshRuntimeAdapter(
            endpoint,
            b"p" * 32,
            bindings=(ToolBinding("forward.query", "1", "query", "platform_query"),),
            authorize=authorize,
            profile=DshGatewayProfile.PLATFORM_FORWARDING,
        ).execute(request_for("query"))
    assert result.status == "success"
    assert isinstance(result.data, dict)
    assert result.data["result"] == {"kind": "query", "data": {"items": []}}
