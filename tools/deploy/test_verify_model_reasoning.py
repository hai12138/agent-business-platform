"""verify_model_reasoning: only finite facts are printed, never the key, content or reasoning."""

from __future__ import annotations

import io
import json
from typing import Any

from agent_platform_api.provider_execution.gateway import (
    ChatResult,
    GatewayError,
    GatewayUsage,
    ModelGateway,
)

from tools.deploy import verify_model_reasoning as tool

KEY = "sk-secret-0123456789"
ADDRESSES = ("93.184.216.34",)
QUESTIONS = json.dumps({"kind": "questions", "questions": ["SECRET-CONTENT"]})
BROKEN = json.dumps(
    {"kind": "interview", "interview": {"statement": "s", "operations": [{"op": "x"}]}}
)
USAGE = GatewayUsage(100, 900, 700)


class Fake(ModelGateway):
    def __init__(self, *contents: str, error: Exception | None = None) -> None:
        self.contents, self.error = list(contents), error
        self.calls: list[tuple[str, Any, dict[str, Any]]] = []

    def chat(
        self, target: Any, api_key: Any, messages: Any, **kwargs: Any
    ) -> ChatResult:  # type: ignore[override]
        assert api_key.get_secret_value() == KEY
        self.calls.append(("chat", target, {"messages": messages, **kwargs}))
        if self.error:
            raise self.error
        content = self.contents.pop(0) if self.contents else "ok"
        return ChatResult(content, [], "stop", USAGE, {})

    def embed(self, target: Any, api_key: Any, inputs: Any, **kwargs: Any) -> Any:  # type: ignore[override]
        self.calls.append(("embed", target, {"inputs": inputs}))
        return [[0.1, 0.2, 0.3]], GatewayUsage(4, 0, None)

    def rerank(self, target: Any, api_key: Any, query: Any, documents: Any) -> Any:  # type: ignore[override]
        self.calls.append(("rerank", target, {"query": query}))
        return [(1, 0.9)], GatewayUsage(0, 0, None)


def run(argv: list[str], gateway: Fake, key: str = KEY) -> tuple[int, str]:
    lines: list[str] = []
    code = tool.main(argv, io.StringIO(key), lines.append, gateway, ADDRESSES)
    return code, "\n".join(lines)


def test_probe_per_type_goes_through_the_matching_gateway_method() -> None:
    gateway = Fake()
    for kind, method in (
        ("chat", "chat"),
        ("embedding", "embed"),
        ("rerank", "rerank"),
    ):
        code, text = run(
            [
                "--case",
                "probe",
                "--provider",
                "bailian",
                "--type",
                kind,
                "--model",
                "m",
            ],
            gateway,
        )
        assert code == 0 and "status: passed" in text and gateway.calls[-1][0] == method
        assert KEY not in text
        assert kind != "embedding" or "dimensions: 3" in text
    target = gateway.calls[0][1]
    assert (
        target.provider == "阿里百炼"
        and target.api_base == "https://dashscope.aliyuncs.com/compatible-mode/v1"
    )


def test_a_failure_prints_the_code_and_the_vendor_detail_only() -> None:
    gateway = Fake(
        error=GatewayError("provider_model_unsupported", detail="Unsupported model x")
    )
    code, text = run(
        ["--case", "probe", "--provider", "deepseek", "--model", "m"], gateway
    )
    assert code == 1 and "status: blocked" in text
    assert "failure_code: provider_model_unsupported" in text
    assert "failure_detail: Unsupported model x" in text and KEY not in text


def test_the_analyst_runs_streamed_with_max_reasoning_and_prints_no_content() -> None:
    gateway = Fake(QUESTIONS)
    code, text = run(
        ["--case", "analyst", "--provider", "deepseek", "--model", "m"], gateway
    )
    _, _, kwargs = gateway.calls[0]
    assert code == 0 and kwargs["max_reasoning"] is True and kwargs["stream"] is True
    assert "outcome_kind: questions" in text and "output_validated: True" in text
    assert (
        "reasoning_tokens: 700" in text
        and "SECRET-CONTENT" not in text
        and KEY not in text
    )


def test_the_schema_option_picks_the_prompt_text_the_platform_would_send() -> None:
    sent: dict[str, str] = {}
    for option in ("full", "compact", None):
        gateway = Fake(QUESTIONS)
        args = ["--case", "analyst", "--provider", "deepseek", "--model", "m"]
        code, text = run(args + (["--schema", option] if option else []), gateway)
        system = gateway.calls[0][2]["messages"][0]["content"]
        sent[option or "default"] = system
        assert code == 0 and "schema: " + (option or "compact") in text
        assert "SECRET-CONTENT" not in text and KEY not in text
    assert sent["compact"] == sent["default"] and len(sent["compact"]) < len(sent["full"]) * 0.8
    assert '"title": "Kind"' in sent["full"] and '"title":"Kind"' not in sent["compact"]


def test_repair_makes_exactly_one_more_call_and_prints_paths_only() -> None:
    gateway = Fake(BROKEN, QUESTIONS)
    code, text = run(
        [
            "--case",
            "analyst",
            "--provider",
            "openai",
            "--endpoint",
            "https://api.example.com/v1",
            "--model",
            "m",
            "--reasoning",
            "qwen",
            "--repair",
        ],
        gateway,
    )
    assert code == 0 and len(gateway.calls) == 2
    assert (
        "outcome_code: schema" in text
        and "problem_paths:" in text
        and "--- repair call ---" in text
    )
    assert (
        "repair: attempted" in text
        and "outcome_kind: questions" in text.split("--- repair call ---")[1]
    )
    sent = gateway.calls[1][2]["messages"][-1]["content"]
    assert "按以上问题修正后重新生成" in sent
    assert gateway.calls[0][1].reasoning == "qwen"
    twice = Fake(BROKEN, BROKEN)
    run(
        ["--case", "analyst", "--provider", "deepseek", "--model", "m", "--repair"],
        twice,
    )
    assert len(twice.calls) == 2
    valid = Fake(QUESTIONS)
    _, text = run(
        ["--case", "analyst", "--provider", "deepseek", "--model", "m", "--repair"],
        valid,
    )
    assert len(valid.calls) == 1 and "repair: not_needed" in text


def test_an_agent_step_is_checked_through_the_host_sse_shape() -> None:
    gateway = Fake("ok")
    code, text = run(
        ["--case", "agent-step", "--provider", "deepseek", "--model", "m"], gateway
    )
    _, _, kwargs = gateway.calls[0]
    assert code == 0 and kwargs["stream"] is True and kwargs["thinking_off"] is True
    assert "output_validated: True" in text and not kwargs.get("max_reasoning")


def test_argument_and_key_checks() -> None:
    gateway = Fake()
    assert (
        run(["--case", "probe", "--provider", "openai", "--model", "m"], gateway)[0]
        == 2
    )
    assert (
        run(
            [
                "--case",
                "analyst",
                "--provider",
                "deepseek",
                "--model",
                "m",
                "--type",
                "embedding",
            ],
            gateway,
        )[0]
        == 2
    )
    assert (
        run(
            ["--case", "probe", "--provider", "deepseek", "--model", "m"],
            gateway,
            key="bad key",
        )[0]
        == 2
    )
    assert gateway.calls == []
