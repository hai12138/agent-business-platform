"""Agent session steps for an OpenAI-compatible model (CR-AGENT-OPENAI-COMPATIBLE)."""

from __future__ import annotations

import json
from types import SimpleNamespace
from typing import Any

import pytest

from agent_platform_api.provider_boundary import ProviderBoundaryError, chat_operation_endpoint
from agent_platform_api.provider_execution import dsh_transport
from agent_platform_api.provider_execution.dsh_session import parse_sse, step_validator
from tests.test_agent_session import payload, sse, tool_schema

FIXED = "https://api.deepseek.com/chat/completions"


def admission(
    model: str = "qwen-chat", endpoint: str = "http://10.0.0.5:8000/v1", max_tokens: int = 1024
) -> Any:
    options = SimpleNamespace(
        model=model, max_tokens=max_tokens, model_type="Chat", price_valid_until=None
    )
    config = SimpleNamespace(
        protocol="openai-compatible/1",
        deepseek=None,
        openai_compatible=options,
        endpoint=endpoint,
        max_input_bytes=1048576,
    )
    return SimpleNamespace(configuration=config, model_name=model)


TOOLS = (tool_schema("query_1", "d", {"type": "object", "properties": {}}),)


def frame(**changes: Any) -> dict[str, Any]:
    changes.setdefault("model", "qwen-chat")
    return payload(**changes)


def test_a_valid_frame_passes_and_the_sent_body_has_no_thinking() -> None:
    sent = json.loads(step_validator(TOOLS)(admission(), frame()))
    assert "thinking" not in sent and sent["model"] == "qwen-chat"
    assert sent["stream"] is True and sent["stream_options"] == {"include_usage": True}
    tested = json.loads(step_validator(TOOLS, 0)(admission(), frame()))
    assert tested["temperature"] == 0 and "thinking" not in tested


def test_the_frame_is_refused_when_it_differs_from_the_approved_request() -> None:
    validate = step_validator(TOOLS)
    for bad in (
        frame(model="other"),
        frame(tools=[]),
        frame(stream=False),
        frame(thinking={"type": "enabled"}),
        frame(max_tokens=4096),
        frame(response_format={"type": "json_object"}),
        {**frame(), "url": "http://10.0.0.5:8000/v1/chat/completions"},
        {**frame(), "method": "GET"},
    ):
        with pytest.raises(ProviderBoundaryError):
            validate(admission(), bad)


def test_other_protocols_and_non_chat_options_are_refused() -> None:
    config = admission().configuration
    embedding = SimpleNamespace(
        configuration=SimpleNamespace(
            **{
                **vars(config),
                "openai_compatible": SimpleNamespace(
                    **{**vars(config.openai_compatible), "model_type": "Embedding"}
                ),
            }
        ),
        model_name="qwen-chat",
    )
    with pytest.raises(ProviderBoundaryError):
        step_validator(TOOLS)(embedding, frame())
    other = SimpleNamespace(
        configuration=SimpleNamespace(**{**vars(config), "protocol": "dashscope-compatible/1"}),
        model_name="qwen-chat",
    )
    with pytest.raises(ProviderBoundaryError):
        step_validator(TOOLS)(other, frame())


def test_a_reply_without_a_usage_chunk_is_an_unknown_outcome() -> None:
    with pytest.raises(ProviderBoundaryError) as error:
        parse_sse(sse({"choices": [{"delta": {"content": "x"}}]}))
    assert error.value.outcome_unknown


@pytest.mark.parametrize(
    ("saved", "protocol", "expected"),
    [
        (
            "http://10.0.0.5:8000/v1",
            "openai-compatible/1",
            "http://10.0.0.5:8000/v1/chat/completions",
        ),
        (
            "http://10.0.0.5:8000/v1/",
            "openai-compatible/1",
            "http://10.0.0.5:8000/v1/chat/completions",
        ),
        (
            "http://10.0.0.5:8000/v1/chat/completions",
            "openai-compatible/1",
            "http://10.0.0.5:8000/v1/chat/completions",
        ),
        (
            "https://dashscope.aliyuncs.com/compatible-mode/v1",
            "openai-compatible/1",
            "https://dashscope.aliyuncs.com/compatible-mode/v1/chat/completions",
        ),
        (FIXED, "deepseek-chat/1", FIXED),
    ],
)
def test_the_chat_destination_is_derived_from_the_saved_endpoint(
    saved: str, protocol: str, expected: str
) -> None:
    assert chat_operation_endpoint(saved, protocol) == expected


class FakeConnection:
    instances: list[Any] = []

    def __init__(self, kind: str, host: str, port: int, address: str, deadline: object) -> None:
        self.kind, self.host, self.port, self.path = kind, host, port, ""
        FakeConnection.instances.append(self)

    def connect(self) -> None: ...

    def request(self, method: str, path: str, **kwargs: Any) -> None:
        self.path = path
        raise RuntimeError("stop after the request line")

    def close(self) -> None: ...


@pytest.mark.parametrize(
    ("endpoint", "kind", "path", "port"),
    [
        ("http://10.0.0.5:8000/v1", "http", "/v1/chat/completions", 8000),
        ("http://10.0.0.5/v1/chat/completions", "http", "/v1/chat/completions", 80),
        ("https://models.example.com/v1", "https", "/v1/chat/completions", 443),
    ],
)
def test_the_step_goes_to_the_registered_endpoint_over_http_or_https(
    monkeypatch: pytest.MonkeyPatch, endpoint: str, kind: str, path: str, port: int
) -> None:
    from datetime import UTC, datetime, timedelta

    FakeConnection.instances.clear()
    adm = admission(endpoint=endpoint)
    adm.configuration.openai_compatible.price_valid_until = datetime.now(UTC) + timedelta(days=1)
    adm.configuration.timeout_seconds = 5
    monkeypatch.setattr(dsh_transport, "require_standalone_dispatch", lambda: None)
    monkeypatch.setattr(
        dsh_transport, "resolve_destination", lambda a, d: ("host", port, "10.0.0.5")
    )
    monkeypatch.setattr(
        dsh_transport,
        "PinnedHTTPConnection",
        lambda h, p, a, d: FakeConnection("http", h, p, a, d),
    )
    monkeypatch.setattr(
        dsh_transport,
        "PinnedHTTPSConnection",
        lambda h, p, a, d: FakeConnection("https", h, p, a, d),
    )
    monkeypatch.setattr(
        dsh_transport,
        "NetworkDeadline",
        lambda seconds: SimpleNamespace(
            limit=lambda *_: None, remaining=lambda: 5.0, close=lambda: None, track=lambda *_: None
        ),
    )
    validate = step_validator(TOOLS)
    with pytest.raises(ProviderBoundaryError):
        dsh_transport._https_exchange(
            adm,
            frame(),
            lambda: SimpleNamespace(get_secret_value=lambda: "dummy-key-123"),
            lambda: False,
            1e18,
            validate=validate,
        )
    used = FakeConnection.instances[-1]
    assert (used.kind, used.path) == (kind, path)


def _unsent_exchange(
    monkeypatch: pytest.MonkeyPatch, *, resolve_error: str | None, connect_error: str | None
):
    from agent_platform_api.provider_execution.domain import ExecutionError

    from datetime import UTC, datetime, timedelta

    adm = admission()
    adm.configuration.openai_compatible.price_valid_until = datetime.now(UTC) + timedelta(days=1)
    adm.configuration.timeout_seconds = 5
    monkeypatch.setattr(dsh_transport, "require_standalone_dispatch", lambda: None)

    def resolve(a: Any, d: Any) -> tuple[str, int, tuple[str, ...]]:
        if resolve_error:
            raise ExecutionError(resolve_error)
        return ("host", 8000, ("10.0.0.5",))

    class Refusing:
        def __init__(self, *args: Any) -> None: ...
        def connect(self) -> None:
            raise ExecutionError(connect_error or "provider_connect_failed")

        def close(self) -> None: ...

    monkeypatch.setattr(dsh_transport, "resolve_destination", resolve)
    monkeypatch.setattr(dsh_transport, "PinnedHTTPConnection", Refusing)
    monkeypatch.setattr(
        dsh_transport,
        "NetworkDeadline",
        lambda seconds: SimpleNamespace(
            limit=lambda *_: None, remaining=lambda: 5.0, close=lambda: None, track=lambda *_: None
        ),
    )
    with pytest.raises(ProviderBoundaryError) as caught:
        dsh_transport._https_exchange(
            adm,
            frame(),
            lambda: SimpleNamespace(get_secret_value=lambda: "dummy-key-123"),
            lambda: False,
            1e18,
            validate=step_validator(TOOLS),
        )
    return caught.value


def test_a_destination_refusal_and_a_connect_failure_keep_their_own_unsent_codes(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    denied = _unsent_exchange(
        monkeypatch, resolve_error="provider_destination_denied", connect_error=None
    )
    assert denied.code == "provider_destination_denied" and denied.outcome_unknown is False
    failed = _unsent_exchange(
        monkeypatch, resolve_error=None, connect_error="provider_connect_failed"
    )
    assert failed.code == "provider_connect_failed" and failed.outcome_unknown is False


def test_a_child_receipt_without_a_send_reports_the_platform_recorded_unsent_code(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from datetime import UTC, datetime, timedelta
    from uuid import uuid4

    from agent_platform_api.business.version import snapshot_hash
    from agent_platform_api.provider_execution import dsh_offline as dsh_offline_module
    from agent_platform_api.provider_execution.dsh_transport import DshExecutionTransport

    def run(recorded: str | None, error_code: str) -> ProviderBoundaryError:
        transport = DshExecutionTransport.__new__(DshExecutionTransport)
        transport.sent = 0
        transport.pre_send_code = None
        transport.last_observation = None
        transport.cleanup_status = "not_started"
        owner, admission_id, source = uuid4(), uuid4(), uuid4()
        options = SimpleNamespace(
            max_tokens=None, price_valid_until=datetime.now(UTC) + timedelta(days=1)
        )
        config = SimpleNamespace(
            protocol="deepseek-chat/1",
            deepseek=options,
            endpoint="https://api.deepseek.com/chat/completions",
            timeout_seconds=30,
        )
        adm = SimpleNamespace(
            id=admission_id,
            owner_id=owner,
            business_id=None,
            configuration=config,
            model_name="deepseek-chat",
            registry_id=uuid4(),
            credential_generation=uuid4(),
            policy_id=uuid4(),
            registry_revision=1,
            policy_revision=1,
        )
        context: dict[str, Any] = {"a": 1}
        claim = SimpleNamespace(
            admission_id=admission_id,
            owner_id=owner,
            source="connection_test",
            source_id=source,
            context_hash=snapshot_hash(context),
        )

        def exchange(request: dict[str, Any], *args: Any, **kwargs: Any) -> dict[str, Any]:
            transport.pre_send_code = recorded
            return {
                "contract": request["contract"],
                "execution_id": request["execution_id"],
                "source_id": request["source_id"],
                "purpose": request["purpose"],
                "snapshot_hash": snapshot_hash(request["snapshot"]),
                "evidence_kind": "real_provider",
                "dispatch_count": 0,
                "transport_state": "unknown",
                "error": {"stage": "transport", "code": error_code, "http_status": None},
            }

        monkeypatch.setattr(dsh_offline_module, "dsh_model_sandbox_available", lambda: True)
        monkeypatch.setattr(transport, "_exchange", exchange)
        monkeypatch.setattr(transport, "_http_handler", lambda *a: None)
        with pytest.raises(ProviderBoundaryError) as caught:
            transport._run_claim(claim, adm, context, lambda: None, lambda: False)  # type: ignore[arg-type]
        return caught.value

    for code in ("provider_destination_denied", "provider_connect_failed"):
        failure = run(code, "transport_error")
        assert failure.code == code and failure.outcome_unknown is False
    unproven = run(None, "transport_error")
    assert unproven.code == "provider_response_unproven" and unproven.outcome_unknown is False
