import json
from collections.abc import Callable
from typing import Literal, Protocol, runtime_checkable
from urllib.parse import urlsplit

from pydantic import JsonValue, SecretStr

from agent_platform_api.business.domain import ResourceReference
from agent_platform_api.provider_boundary import (
    dashscope_compatible_endpoint,
    openai_compatible_endpoint,
    openai_operation_endpoint,
)
from agent_platform_api.provider_http import ProviderHttpClient, ProviderUsageResult

from .deadline import NetworkDeadline
from .destination import (
    PinnedHTTPConnection,
    PinnedHTTPSConnection,
    resolve_destination,
)
from .domain import ExecutionError, ProviderAdmission, ProviderClaim
from .observer import ProviderStage, exception_class, observe_failure


class ExecutionTransport(Protocol):
    @property
    def evidence_kind(self) -> Literal["real_provider", "synthetic_transport"]: ...

    def run(
        self,
        admission: ProviderAdmission,
        context: JsonValue,
        resolve: Callable[[], SecretStr],
        cancelled: Callable[[], bool],
    ) -> ProviderUsageResult: ...


@runtime_checkable
class ClaimExecutionTransport(Protocol):
    """A transport receiving the platform's already-reserved execution identity.

    The claim owns purpose and identity; neither comes from model input. Legacy
    transports remain unchanged, and production composition is not selected here.
    """

    @property
    def evidence_kind(self) -> Literal["real_provider", "synthetic_transport"]: ...

    def run_claim(
        self,
        claim: ProviderClaim,
        admission: ProviderAdmission,
        context: JsonValue,
        resolve: Callable[[], SecretStr],
        cancelled: Callable[[], bool],
    ) -> ProviderUsageResult: ...


class AdmittedHTTPStransport:
    """Explicitly composed only after actual operator/provider protocol qualification."""

    evidence_kind: Literal["real_provider"] = "real_provider"

    def run(
        self,
        admission: ProviderAdmission,
        context: JsonValue,
        resolve: Callable[[], SecretStr],
        cancelled: Callable[[], bool],
    ) -> ProviderUsageResult:
        protocol = admission.configuration.protocol
        if protocol == "dashscope-compatible/1":
            return self._probe_dashscope(admission, resolve, cancelled)
        if protocol == "openai-compatible/1":
            options = admission.configuration.openai_compatible
            if options is not None and options.model_type != "Chat":
                return self._probe_openai(admission, resolve, cancelled)
        if protocol not in ("deepseek-chat/1", "openai-compatible/1"):
            raise ExecutionError("provider_protocol_unqualified")
        deadline = NetworkDeadline(admission.configuration.timeout_seconds)

        def credential(reference: ResourceReference) -> SecretStr:
            if reference != admission.configuration.evidence.credential_reference:
                raise ExecutionError("provider_credential_mismatch")
            return resolve()

        plain_http = urlsplit(admission.configuration.endpoint).scheme == "http"

        def connection(
            request_host: str, request_port: int, timeout: int
        ) -> "PinnedHTTPConnection | PinnedHTTPSConnection":
            if (request_host, request_port) != (host, port):
                raise ExecutionError("provider_destination_denied")
            if plain_http:
                return PinnedHTTPConnection(host, port, address, deadline)
            return PinnedHTTPSConnection(host, port, address, deadline)

        try:
            host, port, address = resolve_destination(admission, deadline)
            return ProviderHttpClient(
                admission.configuration, credential, connection_factory=connection
            ).generate_with_usage(
                evidence=admission.configuration.evidence,
                context_kind=admission.configuration.allowed_context,
                context=context,
                cancelled=cancelled,
                network_deadline=deadline,
            )
        except Exception as error:
            observe_failure(
                ProviderStage.DISPATCH_FAILED, exception_class(ProviderStage.DISPATCH_FAILED, error)
            )
            raise
        finally:
            deadline.close()

    def _probe_dashscope(
        self,
        admission: ProviderAdmission,
        resolve: Callable[[], SecretStr],
        cancelled: Callable[[], bool],
    ) -> ProviderUsageResult:
        """One short compatible-mode call. Vectors and completions are not stored."""
        options = admission.configuration.embedding
        endpoint = admission.configuration.endpoint
        if options is None or not dashscope_compatible_endpoint(endpoint):
            raise ExecutionError("provider_protocol_unqualified")
        deadline = NetworkDeadline(admission.configuration.timeout_seconds)
        connection: PinnedHTTPSConnection | None = None
        try:
            if cancelled():
                raise ExecutionError("provider_cancelled")
            host, port, address = resolve_destination(admission, deadline)
            connection = PinnedHTTPSConnection(host, port, address, deadline)
            connection.connect()
            secret = resolve().get_secret_value()
            printable = bool(secret) and len(secret) <= 8192
            printable = printable and all(33 <= ord(char) <= 126 for char in secret)
            if not printable:
                raise ExecutionError("provider_credential_unavailable")
            path = urlsplit(endpoint).path.rstrip("/")
            model = admission.model_name
            rerank = path.endswith("/reranks")
            if path.endswith("/embeddings"):
                request_body: dict[str, object] = {"model": model, "input": "ping"}
                if options.dimensions is not None:
                    request_body["dimensions"] = options.dimensions
            elif rerank:
                # China Bailian text rerank is not the OpenAI-compatible embeddings path.
                path = "/api/v1/services/rerank/text-rerank/text-rerank"
                request_body = {
                    "model": model,
                    "input": {"query": "ping", "documents": ["pong"]},
                    "parameters": {"top_n": 1, "return_documents": False},
                }
            else:
                request_body = {
                    "model": model,
                    "messages": [{"role": "user", "content": "ping"}],
                    "max_tokens": 1,
                    "stream": False,
                }
            body = json.dumps(request_body, separators=(",", ":")).encode()
            connection.request(
                "POST",
                path,
                body=body,
                headers={
                    "Content-Type": "application/json",
                    "Accept": "application/json",
                    "Authorization": "Bearer " + secret,
                },
            )
            del secret
            response = connection.getresponse()
            payload = response.read(65537)
            if response.status != 200 or len(payload) > 65536:
                raise ExecutionError("provider_rejected")
            parsed = json.loads(payload)
            if not isinstance(parsed, dict) or "error" in parsed:
                raise ExecutionError("provider_rejected")
            if path.endswith("/embeddings"):
                rows = parsed.get("data")
                vector = (
                    rows[0].get("embedding")
                    if isinstance(rows, list) and rows and isinstance(rows[0], dict)
                    else None
                )
                if not isinstance(vector, list) or not vector:
                    raise ExecutionError("provider_rejected")
                if options.dimensions is not None and len(vector) != options.dimensions:
                    raise ExecutionError("provider_rejected")
                if any(type(item) not in (int, float) or item != item for item in vector):
                    raise ExecutionError("provider_rejected")
            elif rerank:
                output = parsed.get("output")
                results = parsed.get("results")
                if results is None and isinstance(output, dict):
                    results = output.get("results")
                if not isinstance(results, list) or not results or not isinstance(results[0], dict):
                    raise ExecutionError("provider_rejected")
                score = results[0].get("relevance_score")
                if not isinstance(score, (int, float)) or score != score:
                    raise ExecutionError("provider_rejected")
            elif not isinstance(parsed.get("choices"), list) or not parsed["choices"]:
                raise ExecutionError("provider_rejected")
            usage = parsed.get("usage") if isinstance(parsed, dict) else None
            tokens = usage.get("prompt_tokens") if isinstance(usage, dict) else None
            return ProviderUsageResult(
                output="ok",
                cost_minor_units=1,
                input_tokens=tokens if isinstance(tokens, int) and tokens > 0 else 1,
                output_tokens=0,
                content_kind="connection_probe",
            )
        finally:
            deadline.close()
            if connection is not None:
                connection.close()

    def _probe_openai(
        self,
        admission: ProviderAdmission,
        resolve: Callable[[], SecretStr],
        cancelled: Callable[[], bool],
    ) -> ProviderUsageResult:
        """One short OpenAI-compatible embedding/rerank call; vectors are not stored."""
        options = admission.configuration.openai_compatible
        endpoint = admission.configuration.endpoint
        if (
            options is None
            or options.model_type == "Chat"
            or not openai_compatible_endpoint(endpoint)
        ):
            raise ExecutionError("provider_protocol_unqualified")
        deadline = NetworkDeadline(admission.configuration.timeout_seconds)
        connection: PinnedHTTPSConnection | PinnedHTTPConnection | None = None
        try:
            if cancelled():
                raise ExecutionError("provider_cancelled")
            host, port, address = resolve_destination(admission, deadline)
            plain = urlsplit(endpoint).scheme == "http"
            connection = (
                PinnedHTTPConnection(host, port, address, deadline)
                if plain
                else PinnedHTTPSConnection(host, port, address, deadline)
            )
            connection.connect()
            secret = resolve().get_secret_value()
            printable = bool(secret) and len(secret) <= 8192
            printable = printable and all(33 <= ord(char) <= 126 for char in secret)
            if not printable:
                raise ExecutionError("provider_credential_unavailable")
            path = urlsplit(
                openai_operation_endpoint(endpoint, options.model_type)
            ).path
            if options.model_type == "Embedding":
                request_body: dict[str, object] = {
                    "model": options.model,
                    "input": ["ping"],
                }
            else:
                request_body = {
                    "model": options.model,
                    "query": "ping",
                    "documents": ["pong"],
                }
            body = json.dumps(request_body, separators=(",", ":")).encode()
            connection.request(
                "POST",
                path,
                body=body,
                headers={
                    "Content-Type": "application/json",
                    "Accept": "application/json",
                    "Authorization": "Bearer " + secret,
                },
            )
            del secret
            response = connection.getresponse()
            payload = response.read(65537)
            if response.status != 200 or len(payload) > 65536:
                raise ExecutionError("provider_rejected")
            parsed = json.loads(payload)
            if not isinstance(parsed, dict) or "error" in parsed:
                raise ExecutionError("provider_rejected")
            if options.model_type == "Embedding":
                rows = parsed.get("data")
                vector = (
                    rows[0].get("embedding")
                    if isinstance(rows, list) and rows and isinstance(rows[0], dict)
                    else None
                )
                if (
                    not isinstance(vector, list)
                    or not vector
                    or any(
                        type(item) not in (int, float) or item != item for item in vector
                    )
                ):
                    raise ExecutionError("provider_rejected")
            else:
                results = parsed.get("results")
                if not isinstance(results, list) or not results:
                    raise ExecutionError("provider_rejected")
                first = results[0]
                score = first.get("relevance_score")
                if (
                    not isinstance(first, dict)
                    or type(first.get("index")) is not int
                    or type(score) not in (int, float)
                    or score != score
                ):
                    raise ExecutionError("provider_rejected")
            usage = parsed.get("usage") if isinstance(parsed, dict) else None
            tokens = usage.get("prompt_tokens") if isinstance(usage, dict) else None
            return ProviderUsageResult(
                output="ok",
                cost_minor_units=1,
                input_tokens=tokens if isinstance(tokens, int) and tokens > 0 else 1,
                output_tokens=0,
                content_kind="connection_probe",
            )
        finally:
            deadline.close()
            if connection is not None:
                connection.close()
