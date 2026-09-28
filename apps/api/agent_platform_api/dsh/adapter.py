"""Trusted platform dispatch to an isolated, pinned, loopback Gateway.

The injected authorizer is a server-owned current-policy boundary, not a caller boolean.
No SDK, prompt, session or private runtime object crosses this public interface.
"""

import hashlib
import hmac
import json
import time
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from threading import Event, Thread
from typing import Any, Literal, Protocol, Self
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, ProxyHandler, Request, build_opener
from uuid import UUID, uuid4

from pydantic import Field, JsonValue, model_validator

from agent_platform_api.capability.models import ContractModel
from agent_platform_api.dsh.profile import (
    FORWARDING_PAYLOAD_SHA256,
    DshGatewayProfile,
    require_forwarding_input,
    require_forwarding_receipt,
)

DSH_COMMIT = "ddefc45fbc7f8e46dd73185e68295696d1297887"
WIRE = "platform-dsh-gateway/1"


class BusinessCapabilityRequest(ContractModel):
    contract_version: Literal["1"] = "1"
    capability_id: str = Field(min_length=1, max_length=200)
    capability_version: str = Field(min_length=1, max_length=50)
    mode: Literal["query", "action"]
    principal_ref: str = Field(min_length=1)
    context: dict[str, JsonValue]
    input: dict[str, JsonValue]
    idempotency_key: str | None = Field(default=None, min_length=1, max_length=200)

    @model_validator(mode="after")
    def action_key(self) -> Self:
        if self.mode == "action" and not self.idempotency_key:
            raise ValueError("Action requires idempotency_key")
        return self


class AuthorizedExecution(ContractModel):
    principal_ref: UUID
    request_id: UUID
    trace_id: UUID
    decision_ref: UUID
    environment: Literal["TEST"] = "TEST"


class CapabilityResult(ContractModel):
    status: Literal["success", "empty", "error", "timeout", "cancelled", "unknown"]
    data: JsonValue = None
    code: str | None = None
    outcome_unknown: bool = False
    execution_id: UUID
    trace_id: UUID | None = None


@dataclass(frozen=True)
class ToolBinding:
    capability_id: str
    capability_version: str
    mode: Literal["query", "action"]
    tool: str


class BusinessCapabilityRuntime(Protocol):
    def execute(self, request: BusinessCapabilityRequest) -> CapabilityResult: ...


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args: Any, **kwargs: Any) -> None:
        return None


class DshRuntimeAdapter:
    """Pinned transport: forwarding success is a receipt, never Business completion.

    Callers retain the full correlated envelope and inspect its Query/Command result;
    Command state is not promoted into a Business outcome by this adapter.
    """

    def __init__(
        self,
        endpoint: str,
        context_key: bytes,
        *,
        bindings: tuple[ToolBinding, ...],
        authorize: Callable[[BusinessCapabilityRequest], AuthorizedExecution],
        profile: DshGatewayProfile = DshGatewayProfile.CONFORMANCE,
    ) -> None:
        if not isinstance(profile, DshGatewayProfile):
            raise ValueError("unrecognized_gateway_profile")
        self._profile = profile
        parsed = urlsplit(endpoint)
        if (
            parsed.scheme != "http"
            or parsed.hostname != "127.0.0.1"
            or not parsed.port
            or parsed.username
            or parsed.password
            or parsed.path not in ("", "/")
            or parsed.query
            or parsed.fragment
            or len(context_key) != 32
        ):
            raise ValueError("Gate supports explicitly configured loopback with a 256-bit key only")
        self.endpoint, self._key, self._authorize = endpoint.rstrip("/"), context_key, authorize
        self._bindings = {(b.capability_id, b.capability_version): b for b in bindings}
        if len(self._bindings) != len(bindings):
            raise ValueError("duplicate binding")
        if profile is DshGatewayProfile.PLATFORM_FORWARDING and any(
            binding.mode not in ("query", "action") or binding.tool != f"platform_{binding.mode}"
            for binding in bindings
        ):
            raise ValueError("invalid_forwarding_binding")
        self._http = build_opener(ProxyHandler({}), NoRedirect())

    def _request(self, path: str, body: dict[str, Any]) -> Request:
        data = json.dumps(body, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()
        if len(data) > 65536:
            raise ValueError("request_too_large")
        timestamp = str(int(time.time()))
        message = f"{timestamp}\nPOST\n{path}\n{hashlib.sha256(data).hexdigest()}".encode()
        signature = hmac.new(self._key, message, hashlib.sha256).hexdigest()
        return Request(
            self.endpoint + path,
            data=data,
            method="POST",
            headers={
                "Content-Type": "application/json",
                "X-Context-Timestamp": timestamp,
                "X-Context-Signature": signature,
            },
        )

    def execute(
        self,
        request: BusinessCapabilityRequest,
        *,
        execution_id: UUID | None = None,
        request_timeout: float = 5,
        runtime_timeout_ms: int = 3000,
        cancel_event: Event | None = None,
        cancel_mode: Literal["soft", "hard"] = "hard",
    ) -> CapabilityResult:
        final: CapabilityResult | None = None
        for event in self.stream(
            request,
            execution_id=execution_id,
            request_timeout=request_timeout,
            runtime_timeout_ms=runtime_timeout_ms,
            cancel_event=cancel_event,
            cancel_mode=cancel_mode,
        ):
            if event["event"] == "completed":
                final = CapabilityResult.model_validate(event["result"])
        assert final is not None  # stream always produces one normalized terminal result
        return final

    def stream(
        self,
        request: BusinessCapabilityRequest,
        *,
        execution_id: UUID | None = None,
        request_timeout: float = 5,
        runtime_timeout_ms: int = 3000,
        cancel_event: Event | None = None,
        cancel_mode: Literal["soft", "hard"] = "hard",
    ) -> Iterator[dict[str, Any]]:
        identity = execution_id or uuid4()
        context: AuthorizedExecution | None = None

        def terminal(
            status: str, code: str | None, data: JsonValue = None, unknown: bool = False
        ) -> dict[str, Any]:
            result = CapabilityResult.model_validate(
                {
                    "status": status,
                    "code": code,
                    "data": data,
                    "execution_id": identity,
                    "trace_id": context.trace_id if context else None,
                    "outcome_unknown": unknown,
                }
            )
            return {"event": "completed", "result": result.model_dump(mode="json")}

        if not 0 < request_timeout <= 60 or not 50 <= runtime_timeout_ms <= 30000:
            yield terminal("error", "invalid_timeout")
            return
        try:
            request = BusinessCapabilityRequest.model_validate(request.model_dump(mode="json"))
            context = self._authorize(request)
            context = AuthorizedExecution.model_validate(context.model_dump(mode="json"))
            if str(context.principal_ref) != request.principal_ref:
                raise ValueError("principal_mismatch")
        except Exception:
            yield terminal("error", "authorization_denied")
            return
        binding = self._bindings.get((request.capability_id, request.capability_version))
        if binding is None or binding.mode != request.mode:
            yield terminal("error", "unbound_capability")
            return
        if self._profile is DshGatewayProfile.PLATFORM_FORWARDING:
            try:
                require_forwarding_input(request.input)
            except ValueError:
                yield terminal("error", "malformed_input")
                return
        body = {
            "contract_version": "1",
            "execution_id": str(identity),
            "capability_id": request.capability_id,
            "capability_version": request.capability_version,
            "mode": request.mode,
            "tool": binding.tool,
            "principal_ref": request.principal_ref,
            "context": context.model_dump(mode="json", exclude={"principal_ref"}),
            "input": request.input,
            "idempotency_key": request.idempotency_key or str(identity),
            "timeout_ms": runtime_timeout_ms,
        }
        stopped = Event()

        def cancellation() -> None:
            assert context is not None and cancel_event is not None
            while not stopped.wait(0.02):
                if not cancel_event.is_set():
                    continue
                try:
                    command = self._request(
                        f"/v1/executions/{identity}/cancel",
                        {
                            "principal_ref": request.principal_ref,
                            "trace_id": str(context.trace_id),
                            "mode": cancel_mode,
                        },
                    )
                    with self._http.open(command, timeout=2) as response:
                        response.read(4096)
                except (OSError, ValueError):
                    pass  # Failed cancellation is never reported as successful cancellation.
                return

        watcher = Thread(target=cancellation, daemon=True) if cancel_event is not None else None
        started = False
        try:
            command = self._request("/v1/executions", body)
            deadline = time.monotonic() + request_timeout
            with self._http.open(command, timeout=request_timeout) as response:
                started = True
                if response.headers.get_content_type() != "text/event-stream":
                    raise ValueError("invalid_content_type")
                if watcher is not None:
                    watcher.start()
                expected = ["accepted", "running", "completed"]
                total, position = 0, 0
                while line := response.readline(262145 - total):
                    total += len(line)
                    if total > 262144:
                        raise ValueError("response_too_large")
                    if time.monotonic() > deadline:
                        raise TimeoutError()
                    if not line.startswith(b"data: "):
                        continue
                    event = json.loads(line[6:])
                    if not isinstance(event, dict):
                        raise ValueError("invalid_event")
                    name = event.get("event")
                    # A worker can time out/fail before it announces running.
                    if name == "completed" and position == 1:
                        expected = ["accepted", "completed"]
                    if (
                        position >= len(expected)
                        or name != expected[position]
                        or event.get("sequence") != position + 1
                        or event.get("contract") != WIRE
                        or event.get("execution_id") != str(identity)
                        or event.get("trace_id") != str(context.trace_id)
                    ):
                        raise ValueError("invalid_stream")
                    position += 1
                    if name != "completed":
                        yield {"event": name, "execution_id": str(identity)}
                        continue
                    raw = event["result"]
                    metadata = raw["runtime"]
                    if (
                        metadata["dsh_commit"] != DSH_COMMIT
                        or metadata["dsh_version"] != "0.1.6-alpha.2"
                        or metadata["contract"] != WIRE
                        or metadata["streaming"] != "lifecycle"
                        or metadata["runtime"] != "v24.13.0"
                        or metadata["gateway_version"] != self._profile.value
                        or (
                            self._profile is DshGatewayProfile.PLATFORM_FORWARDING
                            and metadata["payload_sha256"] != FORWARDING_PAYLOAD_SHA256
                        )
                    ):
                        raise ValueError("runtime_pin_mismatch")
                    status = raw["status"]
                    if len(expected) == 2 and status in ("success", "empty"):
                        raise ValueError("missing_running_event")
                    if not isinstance(raw["outcome_unknown"], bool):
                        raise ValueError("invalid_result")
                    error = raw["error"]
                    if status in ("success", "empty") and (
                        error is not None or raw["outcome_unknown"]
                    ):
                        raise ValueError("invalid_result")
                    if self._profile is DshGatewayProfile.PLATFORM_FORWARDING:
                        if status == "success":
                            require_forwarding_receipt(
                                raw["data"],
                                invocation_ref=request.input.get("invocation_ref"),
                                execution_id=identity,
                                trace_id=context.trace_id,
                                mode=request.mode,
                            )
                        elif status == "empty" or raw["data"] is not None:
                            raise ValueError("invalid_forwarding_result")
                    final = terminal(
                        status,
                        error["code"] if error else None,
                        raw["data"],
                        raw["outcome_unknown"],
                    )
                    # Require EOF after terminal: duplicates/extra frames are not accepted results.
                    if response.read(262145 - total).strip():
                        raise ValueError("extra_terminal_data")
                    yield final
                    return
                raise ValueError("missing_terminal_result")
        except HTTPError as error:
            code = {
                401: "invalid_identity",
                403: "gateway_denied",
                409: "execution_conflict",
                422: "malformed_input",
                413: "request_too_large",
            }.get(error.code, "gateway_unavailable")
            yield terminal(
                "error",
                code,
                unknown=request.mode == "action" and error.code not in (401, 403, 422, 413),
            )
        except TimeoutError:
            yield terminal("timeout", "request_timeout", unknown=request.mode == "action")
        except URLError as error:
            timeout = isinstance(error.reason, TimeoutError)
            yield terminal(
                "timeout" if timeout else "error",
                "request_timeout" if timeout else "gateway_unavailable",
                unknown=request.mode == "action",
            )
        except (ValueError, KeyError, TypeError, OSError):
            yield terminal("error", "protocol_error", unknown=started and request.mode == "action")
        finally:
            stopped.set()
