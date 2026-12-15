# ruff: noqa: E501
"""The routing call on the wire: light, quiet, bounded; the analysis prompt is untouched."""

from __future__ import annotations

import json
from typing import Any

import pytest
import tiktoken
from test_gateway_transport import FakeGateway, chat_admission, run
from test_openai_compatible import admission, configuration, options

from agent_platform_api.provider_boundary import (
    ANALYST_CHAT_ROUTE_EXECUTION_PROFILE,
    ANALYST_CHAT_ROUTE_MAX_OUTPUT_BYTES,
    ANALYST_CHAT_ROUTE_MAX_TOKENS,
    ANALYST_CHAT_ROUTE_TIMEOUT_SECONDS,
)
from agent_platform_api.provider_execution.analyst_route import (
    SYSTEM_PROMPT,
    parse_route,
    route_messages,
)
from agent_platform_api.provider_execution.gateway import (
    GatewayTarget,
    thinking_off_arguments,
)
from agent_platform_api.provider_execution.gateway_transport import workload_messages


def route_admission(reasoning: str = "qwen") -> Any:
    raw = options("Chat", reasoning=reasoning).model_dump(mode="json")
    config = configuration(
        "Chat",
        openai_compatible=raw,
        execution_profile=ANALYST_CHAT_ROUTE_EXECUTION_PROFILE,
        timeout_seconds=ANALYST_CHAT_ROUTE_TIMEOUT_SECONDS,
        max_input_bytes=131072,
        max_output_bytes=ANALYST_CHAT_ROUTE_MAX_OUTPUT_BYTES,
    )
    return admission(config)


def message(index: int, role: str, text: str) -> dict[str, Any]:
    return {"id": f"m{index}", "role": role, "text": text}


CONTEXT: dict[str, Any] = {
    "authoritative_draft": {"metadata": {"name": "请假流程"}, "nodes": [{"id": "n"}]},
    "message": message(9, "user", "你好"),
    "conversation_history": [
        message(i, "user" if i % 2 else "assistant", f"第{i}条") for i in range(8)
    ]
    + [message(9, "user", "你好")],
    "directory_catalog": {"people": ["SECRET-CATALOG"]},
    "pending_proposal": {"interview": "SECRET-PROPOSAL"},
}


def test_the_route_prompt_is_short_and_carries_no_schema_catalog_or_draft_body() -> None:
    messages = route_messages(CONTEXT)
    text = json.dumps(messages, ensure_ascii=False)
    assert "SECRET-CATALOG" not in text and "SECRET-PROPOSAL" not in text and "$defs" not in text
    payload = json.loads(messages[1]["content"])
    assert payload["业务名称"] == "请假流程" and payload["已有业务草稿"] is True
    assert payload["当前消息"] == "你好" and len(payload["最近对话"]) == 6
    assert payload["最近对话"][-1]["内容"] == "第7条"
    assert len(tiktoken.get_encoding("cl100k_base").encode(SYSTEM_PROMPT)) < 600


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ('{"route":"analyze"}', {"kind": "analyze"}),
        ('{"route":"reply","text":"你好！"}', {"kind": "questions", "questions": ["你好！"]}),
        ("not json", None),
        ('{"route":"other"}', None),
        ('{"route":"reply","text":""}', None),
        ('{"route":"reply","text":"' + "字" * 301 + '"}', None),
        ('{"route":"analyze","extra":1}', None),
        ("[1]", None),
    ],
)
def test_only_a_clean_verdict_is_read_as_one(text: str, expected: Any) -> None:
    assert parse_route(text) == expected


def test_the_route_call_is_streamed_quiet_json_and_bounded() -> None:
    gateway = FakeGateway('{"route":"reply","text":"你好！请描述业务。"}')
    result = run(gateway, "analyst_job", route_admission(), CONTEXT)
    _, _, messages, kwargs = gateway.calls[0]
    assert messages == route_messages(CONTEXT)
    assert kwargs["quiet"] is True and kwargs["json_object"] is True and kwargs["stream"] is True
    assert kwargs["max_tokens"] == ANALYST_CHAT_ROUTE_MAX_TOKENS == 600
    assert not kwargs.get("max_reasoning")
    assert result.content_kind == "analyst_route"
    assert result.output == {"kind": "questions", "questions": ["你好！请描述业务。"]}


@pytest.mark.parametrize("content", ["garbage", "", '{"route":"reply","text":"' + "x" * 400 + '"}'])
def test_an_unreadable_or_oversized_verdict_means_analyze(content: str) -> None:
    result = run(FakeGateway(content), "analyst_job", route_admission(), CONTEXT)
    assert result.output == {"kind": "analyze"} and result.content_kind == "analyst_route"


def test_a_truncated_route_answer_means_analyze() -> None:
    result = run(
        FakeGateway('{"route":"reply","text":"ok"}', finish="length"),
        "analyst_job",
        route_admission(),
        CONTEXT,
    )
    assert result.output == {"kind": "analyze"}


def test_the_analysis_call_is_exactly_what_it_was_before() -> None:
    gateway = FakeGateway()
    adm = chat_admission()
    run(gateway, "analyst_job", adm, CONTEXT)
    _, _, messages, kwargs = gateway.calls[0]
    assert messages == workload_messages(adm.configuration, CONTEXT, reasoning=True)
    assert kwargs["max_reasoning"] is True and kwargs["stream"] is True
    assert "quiet" not in kwargs and "json_object" not in kwargs


def target(provider: str = "本地模型", reasoning: str | None = None) -> GatewayTarget:
    return GatewayTarget(
        provider=provider,
        model_id="m",
        api_base="https://example.test/v1",
        model_type="Chat",
        location="cloud",
        reasoning=reasoning,  # type: ignore[arg-type]
        timeout_seconds=30,
    )


@pytest.mark.parametrize(
    ("provider", "reasoning", "expected"),
    [
        ("DeepSeek", None, {"extra_body": {"thinking": {"type": "disabled"}}}),
        ("阿里百炼", None, {"extra_body": {"enable_thinking": False}}),
        ("本地模型", "openai_effort", {"reasoning_effort": "low"}),
        ("本地模型", "qwen", {"extra_body": {"enable_thinking": False}}),
        ("本地模型", "glm", {"extra_body": {"thinking": {"type": "disabled"}}}),
        (
            "本地模型",
            "vllm_template",
            {"extra_body": {"chat_template_kwargs": {"enable_thinking": False}}},
        ),
        ("本地模型", "ollama_think", {"extra_body": {"think": False}}),
        ("本地模型", None, {}),
    ],
)
def test_thinking_is_switched_off_in_the_targets_own_spelling(
    provider: str, reasoning: str | None, expected: dict[str, Any]
) -> None:
    assert thinking_off_arguments(target(provider, reasoning)) == expected
