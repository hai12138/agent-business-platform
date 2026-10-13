"""Reproduce current connection/Analyst coupling. No network, database, or provider call."""

import inspect
import json
import os
import socket
import sys
from datetime import UTC, datetime, timedelta
from uuid import UUID

site = os.environ.get("OFFLINE_PYTHON_SITE")
if site:
    sys.path.append(site)

from pydantic import SecretStr, TypeAdapter, ValidationError

from agent_platform_api.analyst.domain import AnalystResponse
from agent_platform_api.business.domain import ResourceReference
from agent_platform_api.deepseek_protocol import prepare_request
from agent_platform_api.provider_boundary import ProviderBoundaryError, ProviderOperatorConfiguration, RealProviderEvidence
from agent_platform_api.provider_execution.domain import ExecutionError
from agent_platform_api.provider_execution.service import ProviderExecutionService
from agent_platform_api.provider_http import ProviderHttpClient


def reference(number: int) -> ResourceReference:
    return ResourceReference(resource_id=UUID(int=number), version="reviewed-revision-1")


def configured() -> ProviderOperatorConfiguration:
    return ProviderOperatorConfiguration(
        evidence=RealProviderEvidence(
            pool="platform_ai",
            task="business_modeling",
            provider=reference(1),
            model=reference(2),
            policy=reference(3),
            destination=reference(4),
            credential_reference=reference(5),
            approval=reference(6),
            egress_classification="synthetic-offline-reproduction",
        ),
        protocol="deepseek-chat/1",
        endpoint="https://api.deepseek.com/chat/completions",
        budget_reference=reference(7),
        currency="CNY",
        max_cost_minor_units=10,
        max_input_bytes=20000,
        max_output_bytes=20000,
        timeout_seconds=2,
        allowed_context="analyst-context/1",
        deepseek={
            "model": "deepseek-flash",
            "max_tokens": 1024,
            "input_minor_units_per_million": 1,
            "output_minor_units_per_million": 1,
            "price_reference": reference(8),
            "price_valid_until": datetime.now(UTC) + timedelta(days=1),
        },
    )


class Offline:
    def __init__(self, status: int, raw: bytes) -> None:
        self.status, self.raw, self.requests = status, raw, []

    def connect(self, host: str, port: int, timeout: int):
        return Connection(self)


class Connection:
    def __init__(self, wire: Offline) -> None:
        self.wire, self.sock = wire, self

    def settimeout(self, _timeout: float) -> None:
        return None

    def request(self, method: str, path: str, *, body: bytes, headers: dict[str, str]) -> None:
        self.wire.requests.append({"method": method, "path": path, "body": json.loads(body)})

    def getresponse(self):
        return Response(self.wire)

    def close(self) -> None:
        return None


class Response:
    def __init__(self, wire: Offline) -> None:
        self.wire, self.body, self.status = wire, wire.raw, wire.status

    def getheader(self, _name: str, _default: str = "") -> str:
        return "application/json"

    def read1(self, size: int) -> bytes:
        part, self.body = self.body[:size], self.body[size:]
        return part


def completion(content: str) -> bytes:
    return json.dumps(
        {
            "id": "offline-response",
            "object": "chat.completion",
            "created": 100,
            "model": "deepseek-flash",
            "system_fingerprint": "offline-fingerprint",
            "choices": [
                {
                    "index": 0,
                    "finish_reason": "stop",
                    "logprobs": None,
                    "message": {"role": "assistant", "content": content, "reasoning_content": None, "tool_calls": None},
                }
            ],
            "usage": {
                "prompt_tokens": 4,
                "completion_tokens": 1,
                "total_tokens": 5,
                "prompt_cache_hit_tokens": 0,
                "prompt_cache_miss_tokens": 4,
                "prompt_tokens_details": {"cached_tokens": 0},
                "completion_tokens_details": {"reasoning_tokens": 0},
            },
        }
    ).encode()


def balanced(source: str, marker: str) -> str:
    start = source.index(marker) + len(marker)
    depth = 0
    for index, char in enumerate(source[start:], start):
        if char == "(":
            depth += 1
        elif char == ")":
            depth -= 1
            if depth == 0:
                return source[start : index + 1]
    raise RuntimeError("diagnostic_expression_missing")


def diagnostic(error: Exception) -> tuple[str, str]:
    source = inspect.getsource(ProviderExecutionService.execute)
    code = eval(
        balanced(source, "diagnostic_code="),
        {"error": error, "TimeoutError": TimeoutError, "str": str, "isinstance": isinstance},
    )
    status = eval(
        balanced(source, 'status: Literal["unknown", "blocked"] ='),
        {
            "error": error,
            "isinstance": isinstance,
            "ExecutionError": ExecutionError,
            "ProviderBoundaryError": ProviderBoundaryError,
        },
    )
    return status, code


def call(status: int, raw: bytes) -> tuple[object, int]:
    socket.create_connection = lambda *args, **kwargs: (_ for _ in ()).throw(AssertionError("actual_network"))
    wire = Offline(status, raw)
    client = ProviderHttpClient(
        configured(),
        lambda ref: SecretStr("offline-synthetic-only"),
        connection_factory=wire.connect,
    )
    try:
        return client.generate_with_usage(
            evidence=configured().evidence,
            context_kind="analyst-context/1",
            context={"synthetic": "connection-text"},
        ), len(wire.requests)
    except Exception as error:
        error.sends = len(wire.requests)
        raise


def coupling() -> int:
    request = json.loads(prepare_request(configured(), {"synthetic": "connection-text"}))
    schema = json.dumps(request["messages"][0]["content"])
    print("R1 expected=probe_ok for complete text without AnalystResponse")
    print("R1 request_embeds_analyst_schema=" + str("questions" in schema and "interview" in schema))
    print("R1 request_stream=" + str(request["stream"]))
    direct = "accepted"
    try:
        TypeAdapter(AnalystResponse).validate_python("OK")
    except ValidationError as error:
        direct = "rejected:" + "+".join(sorted({item["type"] for item in error.errors()}))
    try:
        call(200, completion(json.dumps("OK")))
    except ProviderBoundaryError as error:
        status, code = diagnostic(error)
        print("R1 actual=" + error.code + " outcome_unknown=" + str(error.outcome_unknown))
        print("R1 service_status=" + status + " diagnostic=" + code)
        print("R1 direct_analyst_text=" + direct)
        print("R1 branch=deepseek_protocol.prepare_request schema; provider_http.py:305-320; service.execute:331 and diagnostic else")
        print("R1 simulated_sends=" + str(error.sends))
        print("R1 actual_network=0")
        return 1 if direct.startswith("rejected") else 2
    print("R1 actual=accepted")
    print("R1 direct_analyst_text=" + direct)
    return 2


def collapse() -> int:
    observed = []
    for status in (500, 429):
        try:
            call(status, b"")
            observed.append((status, "accepted", 0))
        except ProviderBoundaryError as error:
            receipt_status, code = diagnostic(error)
            observed.append((status, error.code, error.outcome_unknown, receipt_status, code, error.sends))
    print("R2 expected=500 and 429 remain distinct provider/http classes")
    print("R2 actual=" + json.dumps(observed))
    print("R2 branch=provider_http.py non-200 shared provider_response_unproven; service.execute diagnostic else unknown")
    print("R2 simulated_sends=" + str(sum(item[-1] for item in observed)))
    print("R2 actual_network=0")
    collapsed = len(observed) == 2 and observed[0][1:] == observed[1][1:]
    return 1 if collapsed else 2


def main() -> int:
    choice = sys.argv[1] if len(sys.argv) > 1 else "all"
    if choice == "coupling":
        return coupling()
    if choice == "collapse":
        return collapse()
    first, second = coupling(), collapse()
    return 1 if first == 1 and second == 1 else 2


if __name__ == "__main__":
    raise SystemExit(main())
