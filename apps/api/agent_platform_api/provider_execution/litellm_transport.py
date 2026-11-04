"""Pinned LiteLLM translation; existing platform HTTP remains the only paid I/O."""

import base64
import http.client
import json
import os
import selectors
import subprocess
from collections.abc import Callable
from typing import Any, Literal, Protocol, cast
from urllib.parse import urlsplit

from pydantic import JsonValue, SecretStr

from agent_platform_api.business.domain import ResourceReference
from agent_platform_api.provider_http import ProviderHttpClient, ProviderUsageResult

from .deadline import NetworkDeadline
from .destination import PinnedHTTPSConnection, resolve_destination
from .domain import ExecutionError, ProviderAdmission

LITELLM_ADAPTER_ID = "litellm-deepseek-agent-intent"
LITELLM_ADAPTER_VERSION = "litellm-1.106.6-platform-pipe/1"
_FRAME_LIMIT = 2 * 1024 * 1024


class GatewayExchange(Protocol):
    def send(self, value: dict[str, Any]) -> None: ...
    def receive(self) -> dict[str, Any]: ...
    def close(self) -> None: ...


class ProcessExchange:
    """Operator-composed argv only; no input, key or URL becomes a command argument."""

    def __init__(self, command: tuple[str, ...], deadline: NetworkDeadline) -> None:
        self.deadline = deadline
        self.process = subprocess.Popen(
            command, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL
        )
        assert self.process.stdin is not None and self.process.stdout is not None
        self.input, self.output = self.process.stdin, self.process.stdout
        os.set_blocking(self.input.fileno(), False)
        os.set_blocking(self.output.fileno(), False)
        self.buffer = b""

    def _wait(self, fd: int, event: int) -> None:
        with selectors.DefaultSelector() as selector:
            selector.register(fd, event)
            if not selector.select(self.deadline.remaining()):
                raise TimeoutError("gateway_deadline")

    def send(self, value: dict[str, Any]) -> None:
        payload = json.dumps(value, ensure_ascii=False, allow_nan=False).encode() + b"\n"
        if len(payload) > _FRAME_LIMIT:
            raise ExecutionError("gateway_frame_limit")
        while payload:
            self._wait(self.input.fileno(), selectors.EVENT_WRITE)
            try:
                size = os.write(self.input.fileno(), payload[:4096])
            except BlockingIOError:
                continue
            payload = payload[size:]

    def receive(self) -> dict[str, Any]:
        while b"\n" not in self.buffer:
            self._wait(self.output.fileno(), selectors.EVENT_READ)
            try:
                part = os.read(self.output.fileno(), 65536)
            except BlockingIOError:
                continue
            if not part:
                raise ExecutionError("gateway_exchange_lost")
            self.buffer += part
            if len(self.buffer) > _FRAME_LIMIT:
                raise ExecutionError("gateway_frame_limit")
        line, self.buffer = self.buffer.split(b"\n", 1)
        value = json.loads(line)
        if not isinstance(value, dict):
            raise ExecutionError("gateway_frame_invalid")
        return value

    def close(self) -> None:
        self.input.close()
        self.output.close()
        if self.process.poll() is None:
            self.process.terminate()
        try:
            self.process.wait(timeout=1)
        except subprocess.TimeoutExpired:
            self.process.kill()
            self.process.wait(timeout=1)


def verify_normalized(raw: bytes, result: dict[str, Any]) -> None:
    """SDK defaults never replace raw upstream evidence used by the provider codec."""
    try:
        original = json.loads(raw)
        normalized = result["response"]
        if (
            result["type"] != "result"
            or type(result["upstream_requests"]) is not int
            or result["upstream_requests"] != 1
        ):
            raise ValueError
        for field in ("id", "model", "created", "object", "system_fingerprint"):
            if original[field] != normalized[field]:
                raise ValueError
        before, after = original["choices"], normalized["choices"]
        if len(before) != 1 or len(after) != 1:
            raise ValueError
        for field in ("index", "finish_reason"):
            if before[0][field] != after[0][field]:
                raise ValueError
        for field in ("role", "content"):
            if before[0]["message"][field] != after[0]["message"][field]:
                raise ValueError
        for field in ("prompt_tokens", "completion_tokens", "total_tokens"):
            a, b = original["usage"][field], normalized["usage"][field]
            if type(a) is not int or type(b) is not int or a <= 0 or a != b:
                raise ValueError
    except (KeyError, TypeError, ValueError, IndexError):
        raise ExecutionError("gateway_response_unproven") from None


class _BufferedResponse:
    def __init__(self, status: int, media: str, body: bytes) -> None:
        self.status, self.media, self.body = status, media, body

    def getheader(self, name: str, default: str = "") -> str:
        return self.media if name.lower() == "content-type" else default

    def read1(self, size: int) -> bytes:
        part, self.body = self.body[:size], self.body[size:]
        return part


class GatewayConnection:
    """HTTPConnection seam preserving the existing client deadline and key lifecycle."""

    def __init__(
        self,
        wire: http.client.HTTPSConnection,
        exchange: GatewayExchange,
        admission: ProviderAdmission,
        deadline: NetworkDeadline,
        cancelled: Callable[[], bool] = lambda: False,
    ) -> None:
        self.wire, self.exchange, self.admission, self.deadline = (
            wire,
            exchange,
            admission,
            deadline,
        )
        self.sent = False
        self.cancelled = cancelled

    @property
    def sock(self) -> Any:
        return self.wire.sock

    def connect(self) -> None:
        ready = self.exchange.receive()
        if ready != {"type": "ready", "protocol": "litellm-platform-pipe/1", "version": "1.106.6"}:
            raise ExecutionError("gateway_version_mismatch")
        self.wire.connect()

    def request(self, method: str, path: str, *, body: bytes, headers: dict[str, str]) -> None:
        if self.sent:
            raise ExecutionError("gateway_retry_forbidden")
        expected = json.loads(body)
        configuration = self.admission.configuration
        self.exchange.send(
            {
                "endpoint": configuration.endpoint,
                "request": expected,
                "timeout_seconds": configuration.timeout_seconds,
            }
        )
        proposal = self.exchange.receive()
        if (
            proposal
            != {
                "type": "request",
                "method": method,
                "url": configuration.endpoint,
                "body": expected,
            }
            or method != "POST"
            or path != urlsplit(configuration.endpoint).path
        ):
            raise ExecutionError("gateway_request_mismatch")
        self.deadline.remaining()
        if self.cancelled():
            raise ExecutionError("provider_cancelled")
        self.sent = True
        # Credentials stay on this already admitted platform connection.
        self.wire.request(method, path, body=body, headers=headers)

    def getresponse(self) -> http.client.HTTPResponse:
        response = self.wire.getresponse()
        media = response.getheader("Content-Type", "")
        maximum = self.admission.configuration.max_output_bytes
        chunks, size = [], 0
        while True:
            self.deadline.remaining()
            if self.cancelled():
                raise ExecutionError("provider_cancelled")
            part = response.read1(min(65536, maximum + 1 - size))
            if not part:
                break
            chunks.append(part)
            size += len(part)
            if size > maximum:
                raise ExecutionError("gateway_response_limit")
        raw = b"".join(chunks)
        if response.status == 200 and media.split(";")[0] == "application/json":
            self.exchange.send(
                {
                    "status": response.status,
                    "content_type": media,
                    "body_base64": base64.b64encode(raw).decode("ascii"),
                }
            )
            verify_normalized(raw, self.exchange.receive())
        # Invalid HTTP responses bypass SDK error normalization and reach the original codec.
        return cast(http.client.HTTPResponse, _BufferedResponse(response.status, media, raw))

    def close(self) -> None:
        try:
            self.wire.close()
        finally:
            self.exchange.close()


class LiteLLMExecutionTransport:
    evidence_kind: Literal["real_provider"] = "real_provider"

    def __init__(self, exchange: Callable[[NetworkDeadline], GatewayExchange]) -> None:
        self.exchange = exchange

    def run(
        self,
        admission: ProviderAdmission,
        context: JsonValue,
        resolve: Callable[[], SecretStr],
        cancelled: Callable[[], bool],
    ) -> ProviderUsageResult:
        if admission.configuration.protocol != "deepseek-chat/1":
            raise ExecutionError("gateway_protocol_unqualified")
        deadline = NetworkDeadline(admission.configuration.timeout_seconds)

        def credential(reference: ResourceReference) -> SecretStr:
            if reference != admission.configuration.evidence.credential_reference:
                raise ExecutionError("provider_credential_mismatch")
            return resolve()

        def connection(host: str, port: int, timeout: int) -> http.client.HTTPSConnection:
            if (host, port) != (origin, origin_port):
                raise ExecutionError("provider_destination_denied")
            wire = PinnedHTTPSConnection(host, port, address, deadline)
            return cast(
                http.client.HTTPSConnection,
                GatewayConnection(wire, self.exchange(deadline), admission, deadline, cancelled),
            )

        try:
            origin, origin_port, address = resolve_destination(admission, deadline)
            return ProviderHttpClient(
                admission.configuration, credential, connection_factory=connection
            ).generate_with_usage(
                evidence=admission.configuration.evidence,
                context_kind=admission.configuration.allowed_context,
                context=context,
                cancelled=cancelled,
                network_deadline=deadline,
            )
        finally:
            deadline.close()
