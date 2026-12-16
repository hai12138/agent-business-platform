"""One gateway for every model call: LiteLLM as an in-process library.

Chat (streaming or not, with tools), embeddings and rerank go through here and nowhere else.
The platform keeps what LiteLLM does not own: the destination rule before each call (cloud: HTTPS
and every resolved address public; local: resolved addresses inside the approved set), a single
dispatch (no retries), the API key only as a call argument, and finite failure codes. Reasoning
text is never stored, logged or returned. LITELLM_LOCAL_MODEL_COST_MAP is set by the package
`__init__`.
"""

from __future__ import annotations

import ipaddress
import re
import socket
import ssl
import time
from collections.abc import Callable, Iterator
from dataclasses import dataclass, field
from typing import Any, Literal
from urllib.parse import urlsplit

import httpx
from pydantic import SecretStr

from agent_platform_api.provider_boundary import (
    ProviderBoundaryError,
    ReasoningMode,
    model_destination_location,
)

from .deadline import NetworkDeadline
from .destination import permitted_destination


class _LazyLiteLLM:
    """litellm takes ~3 s to import: load it on the first model call (offline, no telemetry)."""

    def _load(self) -> Any:
        module: Any = self.__dict__.get("_module")
        if module is None:
            import litellm as loaded

            loaded.telemetry = False
            loaded.drop_params = False
            loaded.success_callback = []
            loaded.failure_callback = []
            loaded.callbacks = []
            loaded.suppress_debug_info = True
            module = loaded
            self.__dict__["_module"] = module
        return module

    def __getattr__(self, name: str) -> Any:
        return getattr(self._load(), name)


litellm: Any = _LazyLiteLLM()


def warm_up() -> None:
    """Import litellm in the background at start-up, so the first embedding or chat call of a fresh
    process does not spend 10+ seconds importing it inside its own deadline."""

    def load() -> None:
        try:
            litellm._load()
        except Exception:  # noqa: BLE001 - the first real call reports it
            pass

    import threading

    threading.Thread(target=load, name="litellm-warm-up", daemon=True).start()


DETAIL_LIMIT = 300
_SUFFIXES = ("/chat/completions", "/embeddings", "/reranks", "/rerank")
EMBED_BATCH = 10
CANCEL_CHECK_SECONDS = 1.0


class GatewayError(ProviderBoundaryError):
    """A ProviderBoundaryError carrying the sanitized vendor message (never a key)."""

    def __init__(self, code: str, *, outcome_unknown: bool = False, detail: str = "") -> None:
        super().__init__(code, outcome_unknown=outcome_unknown)
        self.detail = detail


@dataclass(frozen=True)
class GatewayTarget:
    provider: str
    model_id: str
    api_base: str
    model_type: Literal["Chat", "Embedding", "Vision", "Reranker"]
    location: Literal["cloud", "local"]
    reasoning: ReasoningMode | None
    timeout_seconds: int
    approved_addresses: tuple[str, ...] = ()
    allow_plaintext_public_http: bool = False


@dataclass(frozen=True)
class GatewayUsage:
    input_tokens: int
    output_tokens: int
    reasoning_tokens: int | None = None


@dataclass(frozen=True)
class ChatResult:
    content: str
    tool_calls: list[dict[str, Any]]
    finish_reason: str | None
    usage: GatewayUsage
    message: dict[str, Any] = field(default_factory=dict)


def api_root(endpoint: str) -> str:
    """The registered address as an API root: no trailing slash, no operation path."""
    root = endpoint.rstrip("/")
    for suffix in _SUFFIXES:
        if root.endswith(suffix):
            return root[: -len(suffix)]
    return root


def litellm_model(target: GatewayTarget) -> str:
    if target.provider == "DeepSeek":
        return f"deepseek/{target.model_id}"
    if target.provider == "阿里百炼":
        return f"dashscope/{target.model_id}"
    return f"openai/{target.model_id}"


_EXTRA_BODY: dict[str, dict[str, Any]] = {
    "deepseek": {"thinking": {"type": "enabled"}},
    "glm": {"thinking": {"type": "enabled"}},
    "qwen": {"enable_thinking": True},
    "vllm_template": {"chat_template_kwargs": {"enable_thinking": True}},
    "ollama_think": {"think": True},
}


_EXTRA_BODY_OFF: dict[str, dict[str, Any]] = {
    "deepseek": {"thinking": {"type": "disabled"}},
    "glm": {"thinking": {"type": "disabled"}},
    "qwen": {"enable_thinking": False},
    "vllm_template": {"chat_template_kwargs": {"enable_thinking": False}},
    "ollama_think": {"think": False},
}


def thinking_off_arguments(target: GatewayTarget) -> dict[str, Any]:
    """Answer without a thinking phase, spelled the way this target's reasoning mode spells it.
    A target without a reasoning switch is left at its default."""
    if target.provider == "DeepSeek":
        return {"extra_body": dict(_EXTRA_BODY_OFF["deepseek"])}
    if target.provider == "阿里百炼":
        return {"extra_body": dict(_EXTRA_BODY_OFF["qwen"])}
    if target.reasoning == "openai_effort":
        return {"reasoning_effort": "low"}
    if target.reasoning in _EXTRA_BODY_OFF:
        return {"extra_body": dict(_EXTRA_BODY_OFF[target.reasoning])}
    return {}


def reasoning_arguments(target: GatewayTarget) -> dict[str, Any]:
    """The highest reasoning for this target. LiteLLM knows DeepSeek and 阿里百炼; for any other
    OpenAI-compatible backend the administrator's `reasoning` mode says how it is spelled."""
    if target.provider in ("DeepSeek", "阿里百炼"):
        return {"reasoning_effort": "high"}
    if target.reasoning == "openai_effort":
        return {"reasoning_effort": "high"}
    if target.reasoning in _EXTRA_BODY:
        return {"extra_body": dict(_EXTRA_BODY[target.reasoning])}
    return {}


# ---- errors --------------------------------------------------------------------------------------
_SECRET_PATTERNS = (
    re.compile(r"(?i)bearer\s+[A-Za-z0-9._~+/=-]+"),
    re.compile(r"\bsk-[A-Za-z0-9_-]{6,}"),
    re.compile(r"(?i)(api[_-]?key|authorization|token|secret)(\"?\s*[:=]\s*\"?)[^\s\",}]+"),
)


def sanitize(text: str, key: str = "") -> str:
    cleaned = text
    if key:
        cleaned = cleaned.replace(key, "***")
    for pattern in _SECRET_PATTERNS:
        cleaned = pattern.sub(
            lambda m: (
                (m.group(1) + m.group(2) + "***") if m.lastindex and m.lastindex >= 2 else "***"
            ),
            cleaned,
        )
    return " ".join(cleaned.split())[:DETAIL_LIMIT]


def vendor_message(error: BaseException) -> str:
    message = getattr(error, "message", None)
    text = message if isinstance(message, str) and message else str(error)
    for prefix in ("litellm.", "Exception - "):
        if text.startswith(prefix):
            text = text.split(": ", 1)[-1] if ": " in text[:80] else text
    return text


_CONNECT_PHASE = (
    ConnectionError,
    socket.gaierror,
    ssl.SSLError,
    httpx.ConnectError,
    httpx.ConnectTimeout,
)


def _causes(error: BaseException) -> Iterator[BaseException]:
    seen: set[int] = set()
    current: BaseException | None = error
    while current is not None and id(current) not in seen and len(seen) < 8:
        seen.add(id(current))
        yield current
        current = current.__cause__ or current.__context__


def _failed_before_send(error: BaseException) -> bool:
    """The connection was never established: a connect-phase failure sits in the cause chain."""
    return any(isinstance(item, _CONNECT_PHASE) for item in _causes(error))


def _is_connection_error(error: BaseException) -> bool:
    """litellm sometimes reports a connection failure through another class: the text tells."""
    text = str(error)
    return "APIConnectionError" in text or (
        "Connection error" in text and "status" not in text.lower()
    )


def map_error(error: BaseException, key: str = "") -> GatewayError:
    """litellm exception -> finite code, outcome_unknown, sanitized vendor detail."""
    from litellm import exceptions as lx

    detail = sanitize(vendor_message(error), key)
    if isinstance(error, (lx.AuthenticationError, lx.PermissionDeniedError)):
        return GatewayError("provider_invalid_key", detail=detail)
    if isinstance(error, lx.NotFoundError):
        return GatewayError("provider_model_unsupported", detail=detail)
    if isinstance(
        error,
        (
            lx.BadRequestError,
            lx.UnprocessableEntityError,
            lx.ContextWindowExceededError,
            lx.ContentPolicyViolationError,
        ),
    ):
        return GatewayError("provider_request_rejected", detail=detail)
    if isinstance(error, lx.RateLimitError):
        return GatewayError("provider_rate_limited", detail=detail)
    if isinstance(error, (lx.Timeout, TimeoutError)):
        return GatewayError("provider_timeout", outcome_unknown=True, detail=detail)
    if isinstance(error, lx.APIConnectionError) or _is_connection_error(error):
        # No response at all. A failure while connecting (refused, unreachable, DNS, TLS handshake)
        # means nothing was sent; anything later may have reached the server.
        return GatewayError(
            "provider_connect_failed", outcome_unknown=not _failed_before_send(error), detail=detail
        )
    if isinstance(
        error,
        (lx.InternalServerError, lx.ServiceUnavailableError, lx.BadGatewayError),
    ):
        return GatewayError("provider_service_error", outcome_unknown=True, detail=detail)
    return GatewayError("provider_response_unproven", outcome_unknown=True, detail=detail)


# ---- destination ---------------------------------------------------------------------------------
def check_destination(target: GatewayTarget) -> None:
    """Resolve and check before the call (no IP pinning: LiteLLM opens the connection)."""
    parsed = urlsplit(target.api_base)
    host = parsed.hostname
    local = target.location == "local" and parsed.scheme == "http"
    plaintext = target.allow_plaintext_public_http and parsed.scheme == "http"
    if host is None or (parsed.scheme != "https" and not local and not plaintext):
        raise GatewayError("provider_destination_denied")
    port = parsed.port or (80 if parsed.scheme == "http" else 443)
    deadline = NetworkDeadline(min(float(target.timeout_seconds), 15.0))
    try:
        answers = deadline.resolve(lambda: socket.getaddrinfo(host, port, type=socket.SOCK_STREAM))
        addresses = {str(ipaddress.ip_address(row[4][0])) for row in answers}
        approved = target.approved_addresses
        if not approved:
            # No recorded set: only a cloud target, resolving to public addresses.
            if (
                target.location != "cloud"
                or model_destination_location(parsed.scheme, addresses, plaintext) != "cloud"
            ):
                raise ValueError("destination not allowed")
            approved = tuple(addresses)
        permitted_destination(parsed.scheme, addresses, approved, plaintext)
    except Exception:
        raise GatewayError("provider_destination_denied") from None
    finally:
        deadline.close()


# ---- results -------------------------------------------------------------------------------------
def _usage(raw: Any) -> GatewayUsage | None:
    if raw is None:
        return None
    prompt = getattr(raw, "prompt_tokens", None)
    completion = getattr(raw, "completion_tokens", None)
    if not isinstance(prompt, int) or not isinstance(completion, int):
        return None
    details = getattr(raw, "completion_tokens_details", None)
    reasoning = getattr(details, "reasoning_tokens", None) if details is not None else None
    return GatewayUsage(prompt, completion, reasoning if isinstance(reasoning, int) else None)


def _tool_call(raw: Any) -> dict[str, Any]:
    function = getattr(raw, "function", None)
    return {
        "id": getattr(raw, "id", None) or "",
        "type": "function",
        "function": {
            "name": getattr(function, "name", None) or "",
            "arguments": getattr(function, "arguments", None) or "",
        },
    }


def _result(
    content: str, calls: list[dict[str, Any]], finish: str | None, usage: GatewayUsage
) -> ChatResult:
    message: dict[str, Any] = {"role": "assistant", "content": content or None}
    if calls:
        message["tool_calls"] = calls
    return ChatResult(content, calls, finish, usage, message)


class ModelGateway:
    def _call_kwargs(self, target: GatewayTarget, api_key: SecretStr) -> dict[str, Any]:
        return {
            "model": litellm_model(target),
            "api_key": api_key.get_secret_value(),
            "api_base": api_root(target.api_base),
            "timeout": target.timeout_seconds,
            "num_retries": 0,
            "max_retries": 0,
        }

    def chat(
        self,
        target: GatewayTarget,
        api_key: SecretStr,
        messages: list[dict[str, Any]],
        *,
        tools: list[dict[str, Any]] | None = None,
        tool_choice: Any = None,
        max_reasoning: bool = False,
        json_object: bool = False,
        max_tokens: int | None = None,
        stream: bool = False,
        cancelled: Callable[[], bool] = lambda: False,
        temperature: float | None = None,
        thinking_off: bool = False,
        quiet: bool = False,
        on_delta: Callable[[str], None] | None = None,
    ) -> ChatResult:
        check_destination(target)
        key = api_key.get_secret_value()
        kwargs = self._call_kwargs(target, api_key)
        kwargs["messages"] = messages
        if tools:
            kwargs["tools"] = tools
        if tool_choice is not None:
            kwargs["tool_choice"] = tool_choice
        if max_tokens is not None:
            kwargs["max_tokens"] = max_tokens
        if temperature is not None:
            kwargs["temperature"] = temperature
        if quiet:
            # A short answer without a thinking phase; JSON mode as the backend supports it.
            kwargs.update(thinking_off_arguments(target))
            if json_object:
                kwargs["response_format"] = {"type": "json_object"}
        elif max_reasoning:
            kwargs.update(reasoning_arguments(target))
        elif thinking_off and target.provider == "DeepSeek":
            kwargs["extra_body"] = {"thinking": {"type": "disabled"}}
        elif json_object:
            kwargs["response_format"] = {"type": "json_object"}
        started = time.monotonic()
        try:
            if stream:
                kwargs["stream"] = True
                kwargs["stream_options"] = {"include_usage": True}
                return self._stream(kwargs, target.timeout_seconds, started, cancelled, on_delta)
            response = litellm.completion(**kwargs)
            choice = response.choices[0]
            message = choice.message
            calls = [_tool_call(call) for call in (getattr(message, "tool_calls", None) or [])]
            # A missing usage block proves no spend; record zero rather than guess.
            usage = _usage(getattr(response, "usage", None)) or GatewayUsage(0, 0, None)
            return _result(
                getattr(message, "content", None) or "", calls, choice.finish_reason, usage
            )
        except GatewayError:
            raise
        except Exception as error:
            raise map_error(error, key) from None

    def _stream(
        self,
        kwargs: dict[str, Any],
        timeout: int,
        started: float,
        cancelled: Callable[[], bool],
        on_delta: Callable[[str], None] | None = None,
    ) -> ChatResult:
        stream = litellm.completion(**kwargs)
        content: list[str] = []
        calls: dict[int, dict[str, Any]] = {}
        finish: str | None = None
        usage: GatewayUsage | None = None

        def close() -> None:
            closer = getattr(stream, "close", None)
            if callable(closer):
                try:
                    closer()
                except Exception:  # noqa: BLE001 - closing must never replace the outcome
                    pass

        last_checked = float("-inf")
        try:
            for chunk in stream:
                # The current-state check opens a transaction and reads authority; once a second is
                # enough for a stop or a lost workload to end the stream.
                moment = time.monotonic()
                if moment - last_checked >= CANCEL_CHECK_SECONDS:
                    last_checked = moment
                    if cancelled():
                        close()
                        raise GatewayError("provider_cancelled", outcome_unknown=True)
                if time.monotonic() - started > timeout:
                    close()
                    raise GatewayError("provider_timeout", outcome_unknown=True)
                found = _usage(getattr(chunk, "usage", None))
                if found is not None:
                    usage = found
                for choice in getattr(chunk, "choices", None) or ():
                    delta = getattr(choice, "delta", None)

                    text = getattr(delta, "content", None) if delta is not None else None
                    if isinstance(text, str):
                        content.append(text)
                        if on_delta is not None and text:
                            on_delta(text)
                    for part in (
                        (getattr(delta, "tool_calls", None) or []) if delta is not None else []
                    ):
                        slot = calls.setdefault(
                            getattr(part, "index", 0) or 0,
                            {
                                "id": "",
                                "type": "function",
                                "function": {"name": "", "arguments": ""},
                            },
                        )
                        if getattr(part, "id", None):
                            slot["id"] = part.id
                        function = getattr(part, "function", None)
                        if function is not None:
                            slot["function"]["name"] += getattr(function, "name", None) or ""
                            slot["function"]["arguments"] += (
                                getattr(function, "arguments", None) or ""
                            )
                    if getattr(choice, "finish_reason", None):
                        finish = choice.finish_reason
        finally:
            close()
        if usage is None:
            raise GatewayError("provider_usage_missing", outcome_unknown=True)
        return _result("".join(content), [calls[i] for i in sorted(calls)], finish, usage)

    def embed(
        self,
        target: GatewayTarget,
        api_key: SecretStr,
        inputs: list[str],
        *,
        dimensions: int | None = None,
    ) -> tuple[list[list[float]], GatewayUsage]:
        """Embeddings in order, `EMBED_BATCH` inputs per call (Bailian refuses more), one dispatch
        per chunk and no retry; a failure in any chunk fails the whole call."""
        check_destination(target)
        vectors: list[list[float]] = []
        tokens = 0
        started = time.monotonic()
        for start in range(0, max(len(inputs), 1), EMBED_BATCH):
            kwargs = self._call_kwargs(target, api_key)
            kwargs.pop("max_retries", None)
            # One overall deadline for all chunks.
            remaining = target.timeout_seconds - (time.monotonic() - started)
            if start and remaining <= 0:
                raise GatewayError("provider_timeout", outcome_unknown=True)
            kwargs["timeout"] = max(1.0, remaining)
            kwargs["input"] = inputs[start : start + EMBED_BATCH]
            if dimensions is not None:
                if litellm_model(target).startswith("openai/"):
                    # LiteLLM refuses a top-level `dimensions` for openai/ models it does not know;
                    # the compatible server accepts it in the body.
                    kwargs["extra_body"] = {"dimensions": dimensions}
                else:
                    kwargs["dimensions"] = dimensions
            try:
                response = litellm.embedding(**kwargs)
                vectors += [list(map(float, row["embedding"])) for row in response.data]
                usage = _usage(getattr(response, "usage", None)) or GatewayUsage(0, 0, None)
                tokens += usage.input_tokens
            except GatewayError:
                raise
            except Exception as error:
                raise map_error(error, api_key.get_secret_value()) from None
        return vectors, GatewayUsage(tokens, 0, None)

    def rerank(
        self,
        target: GatewayTarget,
        api_key: SecretStr,
        query: str,
        documents: list[str],
    ) -> tuple[list[tuple[int, float]], GatewayUsage]:
        check_destination(target)
        kwargs = self._call_kwargs(target, api_key)
        kwargs.pop("max_retries", None)
        if target.provider == "阿里百炼":
            # LiteLLM's DashScope rerank uses the vendor's own rerank address.
            kwargs.pop("api_base", None)
        kwargs.update(query=query, documents=documents)
        try:
            response = litellm.rerank(**kwargs)
            ranked = [
                (int(_field(row, "index")), float(_field(row, "relevance_score")))
                for row in (getattr(response, "results", None) or [])
            ]
            tokens = 0
            meta = getattr(response, "meta", None) or {}
            if isinstance(meta, dict):
                counted = (meta.get("tokens") or {}).get("input_tokens")
                tokens = counted if isinstance(counted, int) else 0
            return ranked, GatewayUsage(tokens, 0, None)
        except GatewayError:
            raise
        except Exception as error:
            raise map_error(error, api_key.get_secret_value()) from None


def _field(row: Any, name: str) -> Any:
    return row[name] if isinstance(row, dict) else getattr(row, name)
