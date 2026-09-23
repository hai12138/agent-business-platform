import hashlib
import hmac
import json
import os
import subprocess
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen
from uuid import uuid4

import pytest


def request_body(mode: str = "query", **input_values: object) -> dict[str, object]:
    return {
        "contract_version": "1",
        "execution_id": str(uuid4()),
        "capability_id": f"gate.{mode}",
        "capability_version": "1",
        "mode": mode,
        "tool": f"conformance_{mode}",
        "principal_ref": str(uuid4()),
        "context": {
            "request_id": str(uuid4()),
            "trace_id": str(uuid4()),
            "decision_ref": str(uuid4()),
            "environment": "TEST",
        },
        "input": {"value": "known", **input_values},
        "idempotency_key": str(uuid4()),
        "timeout_ms": 3000,
    }


def signed_call(
    gateway: tuple[str, bytes], path: str, body: object, method: str = "POST"
) -> tuple[int, bytes]:
    base, key = gateway
    data = json.dumps(body, separators=(",", ":")).encode()
    timestamp = str(int(time.time()))
    message = (
        f"{timestamp}\n{method}\n{path}\n{hashlib.sha256(data).hexdigest()}".encode()
    )
    signature = hmac.new(key, message, hashlib.sha256).hexdigest()
    request = Request(
        base + path,
        data=data,
        method=method,
        headers={
            "Content-Type": "application/json",
            "X-Context-Timestamp": timestamp,
            "X-Context-Signature": signature,
        },
    )
    with urlopen(request, timeout=10) as response:
        return response.status, response.read()


def events(body: bytes) -> list[dict[str, object]]:
    return [
        json.loads(line[6:])
        for line in body.decode().splitlines()
        if line.startswith("data: ")
    ]


def test_standalone_query_returns_structured_result_and_ordered_lifecycle(
    gateway: tuple[str, bytes],
) -> None:
    request = request_body()
    status, raw = signed_call(gateway, "/v1/executions", request)
    records = events(raw)
    assert status == 200
    assert [record["event"] for record in records] == [
        "accepted",
        "running",
        "completed",
    ]
    assert [record["sequence"] for record in records] == [1, 2, 3]
    assert all(record["execution_id"] == request["execution_id"] for record in records)
    assert records[-1]["result"]["status"] == "success"
    assert records[-1]["result"]["data"] == {"value": "known"}
    assert records[-1]["result"]["runtime"]["dsh_commit"] == (
        "ddefc45fbc7f8e46dd73185e68295696d1297887"
    )


@pytest.mark.parametrize(
    "mode,values,status,expected",
    [
        ("action", {}, "success", {"accepted": True}),
        ("query", {"behavior": "empty"}, "empty", None),
        ("query", {"behavior": "error"}, "error", None),
        ("query", {"behavior": "delay", "delay_ms": 1000}, "timeout", None),
    ],
)
def test_real_tool_outcomes_are_structured(
    gateway: tuple[str, bytes],
    mode: str,
    values: dict[str, object],
    status: str,
    expected: object,
) -> None:
    body = request_body(mode, **values)
    if status == "timeout":
        body["timeout_ms"] = 200
    _, raw = signed_call(gateway, "/v1/executions", body)
    result = events(raw)[-1]["result"]
    assert result["status"] == status
    assert result["data"] == expected
    if status == "error":
        assert result["error"]["code"] == "tool_error"
        assert "simulated" not in raw.decode()


@pytest.mark.parametrize(
    "cancel_mode,behavior", [("soft", "delay"), ("hard", "noncooperative")]
)
def test_cancel_reaps_only_the_addressed_execution(
    gateway: tuple[str, bytes],
    cancel_mode: str,
    behavior: str,
) -> None:
    body = request_body("action", behavior=behavior, delay_ms=2000)
    other = request_body("query", behavior="delay", delay_ms=600)
    with ThreadPoolExecutor(max_workers=2) as pool:
        pending = pool.submit(signed_call, gateway, "/v1/executions", body)
        unaffected = pool.submit(signed_call, gateway, "/v1/executions", other)
        deadline = time.monotonic() + 3
        while time.monotonic() < deadline:
            with urlopen(gateway[0] + "/health", timeout=2) as response:
                if json.load(response)["active_executions"] == 2:
                    break
            time.sleep(0.02)
        status, receipt = signed_call(
            gateway,
            f"/v1/executions/{body['execution_id']}/cancel",
            {
                "principal_ref": body["principal_ref"],
                "trace_id": body["context"]["trace_id"],
                "mode": cancel_mode,
            },
        )
        assert status == 202 and json.loads(receipt)["state"] == "requested"
        final = events(pending.result(timeout=5)[1])[-1]["result"]
        assert final["status"] == "cancelled" and final["outcome_unknown"] is True
        assert (
            events(unaffected.result(timeout=5)[1])[-1]["result"]["status"] == "success"
        )
    with urlopen(gateway[0] + "/health", timeout=2) as response:
        assert json.load(response)["active_executions"] == 0


@pytest.mark.parametrize(
    "field,value,code",
    [
        ("principal_ref", "not-a-platform-id", 422),
        ("tool", "unknown", 403),
        ("capability_id", "unknown", 403),
        ("input", [], 422),
        ("extra", "prompt does not authorize", 422),
    ],
)
def test_invalid_context_and_unbound_requests_fail_closed(
    gateway: tuple[str, bytes],
    field: str,
    value: object,
    code: int,
) -> None:
    body = request_body()
    body[field] = value
    with pytest.raises(HTTPError) as error:
        signed_call(gateway, "/v1/executions", body)
    assert error.value.code == code
    with urlopen(gateway[0] + "/health", timeout=2) as response:
        assert json.load(response)["active_executions"] == 0


def test_unsigned_identity_cannot_invoke_and_duplicate_is_not_reexecuted(
    gateway: tuple[str, bytes],
) -> None:
    body = request_body("action")
    with pytest.raises(HTTPError) as denied:
        signed_call((gateway[0], b"wrong-key"), "/v1/executions", body)
    assert denied.value.code == 401
    first = signed_call(gateway, "/v1/executions", body)
    assert signed_call(gateway, "/v1/executions", body) == first
    body["execution_id"] = str(uuid4())
    with pytest.raises(HTTPError) as duplicate:
        signed_call(gateway, "/v1/executions", body)
    assert duplicate.value.code == 409


def test_interrupted_action_replays_unknown_after_restart(
    artifact_directory: Path,
    tmp_path: Path,
) -> None:
    config = tmp_path / "bindings.json"
    config.write_text(
        json.dumps(
            {
                "bindings": [
                    {
                        "capability_id": "gate.action",
                        "capability_version": "1",
                        "mode": "action",
                        "tool": "conformance_action",
                    }
                ]
            }
        )
    )
    key = os.urandom(32)
    command = [
        "node",
        str(artifact_directory / "gateway.mjs"),
        "0",
        str(config),
        str(tmp_path / "state"),
    ]

    def start():
        process = subprocess.Popen(
            command,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            env={**os.environ, "DSH_GATEWAY_CONTEXT_KEY": key.hex()},
            text=True,
        )
        assert process.stdout is not None
        port = json.loads(process.stdout.readline())["port"]
        return process, (f"http://127.0.0.1:{port}", key)

    process, endpoint = start()
    body = request_body("action", behavior="noncooperative", delay_ms=10000)
    body["timeout_ms"] = 15000
    try:
        with ThreadPoolExecutor(max_workers=1) as pool:
            pending = pool.submit(signed_call, endpoint, "/v1/executions", body)
            deadline = time.monotonic() + 3
            while time.monotonic() < deadline:
                with urlopen(endpoint[0] + "/health", timeout=2) as response:
                    if json.load(response)["active_executions"] == 1:
                        break
                time.sleep(0.02)
            else:
                pytest.fail("execution was not admitted")
            process.kill()
            process.communicate(timeout=5)
            try:
                pending.result(timeout=5)
            except (OSError, ValueError):
                pass  # Transport interruption is expected, never an execution success.
        process, endpoint = start()
        recovered = events(signed_call(endpoint, "/v1/executions", body)[1])
        assert recovered[-1]["event"] == "completed"
        assert recovered[-1]["result"]["status"] == "unknown"
        assert recovered[-1]["result"]["outcome_unknown"] is True
        assert [item["sequence"] for item in recovered] == list(
            range(1, len(recovered) + 1)
        )
        assert recovered[0]["event"] == "accepted"
    finally:
        process.terminate()
        process.communicate(timeout=5)
