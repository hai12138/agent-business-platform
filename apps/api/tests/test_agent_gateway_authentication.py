"""The inbound Gateway transport proves correlation, never a Human or permission grant."""

import hashlib
import hmac
import json
from uuid import uuid4

import pytest

from agent_platform_api.agent.gateway_authentication import (
    ForwardingAuthenticationError,
    GatewayForwardVerifier,
)


def test_signed_gateway_request_verifies_exact_reference_and_correlation() -> None:
    key = bytes(range(32))  # Synthetic, test-only material.
    invocation, execution, trace = uuid4(), uuid4(), uuid4()
    body = ('{"invocation_ref":"' + str(invocation) + '"}').encode()
    timestamp = "1790200000"
    canonical = "\n".join(
        (
            "platform-dsh-forward/1",
            timestamp,
            "POST",
            "/internal/agent-invocations/execute",
            str(execution),
            str(trace),
            "query",
            hashlib.sha256(body).hexdigest(),
        )
    ).encode()
    headers = {
        "X-Platform-Forward-Timestamp": timestamp,
        "X-Platform-Execution-Id": str(execution),
        "X-Platform-Trace-Id": str(trace),
        "X-Platform-Invocation-Mode": "query",
        "X-Platform-Forward-Signature": hmac.new(key, canonical, hashlib.sha256).hexdigest(),
    }
    verifier = GatewayForwardVerifier(key, clock=lambda: 1790200000.0)
    result = verifier.verify(body, headers)
    assert (result.invocation_ref, result.execution_id, result.trace_id, result.mode) == (
        invocation,
        execution,
        trace,
        "query",
    )
    assert set(result.model_dump()) == {"invocation_ref", "execution_id", "trace_id", "mode"}
    with pytest.raises(ForwardingAuthenticationError):
        verifier.verify(body, {**headers, "X-Platform-Invocation-Mode": "action"})


def signed_headers(
    body: bytes, *, mode: str = "query", timestamp: str = "1790200000"
) -> dict[str, str]:
    execution, trace = str(uuid4()), str(uuid4())
    content = "\n".join(
        (
            "platform-dsh-forward/1",
            timestamp,
            "POST",
            "/internal/agent-invocations/execute",
            execution,
            trace,
            mode,
            hashlib.sha256(body).hexdigest(),
        )
    ).encode()
    return {
        "X-Platform-Forward-Timestamp": timestamp,
        "X-Platform-Execution-Id": execution,
        "X-Platform-Trace-Id": trace,
        "X-Platform-Invocation-Mode": mode,
        "X-Platform-Forward-Signature": hmac.new(
            bytes(range(32)), content, hashlib.sha256
        ).hexdigest(),
    }


@pytest.mark.parametrize(
    "shape", ["array_pairs", "extra_actor", "duplicate_ref", "null", "nested", "oversized"]
)
def test_even_signed_input_must_have_one_closed_invocation_reference(shape: str) -> None:
    identifier = str(uuid4())
    body = {
        "array_pairs": json.dumps([["invocation_ref", identifier]]).encode(),
        "extra_actor": json.dumps({"invocation_ref": identifier, "actor_id": identifier}).encode(),
        "duplicate_ref": (
            '{"invocation_ref":"' + identifier + '","invocation_ref":"' + identifier + '"}'
        ).encode(),
        "null": b"null",
        "nested": json.dumps({"invocation_ref": {"owner": identifier}}).encode(),
        "oversized": b" " * 4097,
    }[shape]
    with pytest.raises(ForwardingAuthenticationError):
        GatewayForwardVerifier(bytes(range(32)), clock=lambda: 1790200000.0).verify(
            body, signed_headers(body)
        )


@pytest.mark.parametrize(
    "changed",
    ["expired", "future", "mode", "execution", "trace", "body", "direction", "duplicate_header"],
)
def test_stale_modified_or_wrong_direction_forwarding_is_denied(changed: str) -> None:
    body = json.dumps({"invocation_ref": str(uuid4())}).encode()
    headers = signed_headers(body)
    if changed == "expired":
        headers = signed_headers(body, timestamp="1790199969")
    elif changed == "future":
        headers = signed_headers(body, timestamp="1790200031")
    elif changed in ("mode", "execution", "trace"):
        field = {
            "mode": "X-Platform-Invocation-Mode",
            "execution": "X-Platform-Execution-Id",
            "trace": "X-Platform-Trace-Id",
        }[changed]
        headers[field] = "action" if changed == "mode" else str(uuid4())
    elif changed == "body":
        body = json.dumps({"invocation_ref": str(uuid4())}).encode()
    elif changed == "direction":
        canonical = f"1790200000\nPOST\n/v1/executions\n{hashlib.sha256(body).hexdigest()}".encode()
        headers["X-Platform-Forward-Signature"] = hmac.new(
            bytes(range(32)), canonical, hashlib.sha256
        ).hexdigest()
    else:
        headers["x-platform-forward-signature"] = headers["X-Platform-Forward-Signature"]
    with pytest.raises(ForwardingAuthenticationError):
        GatewayForwardVerifier(bytes(range(32)), clock=lambda: 1790200000.0).verify(body, headers)
