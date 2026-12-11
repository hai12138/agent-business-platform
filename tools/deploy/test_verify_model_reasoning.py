"""verify_model_reasoning: valid in-memory objects, only finite facts printed, never the key."""

from __future__ import annotations

import io
from types import SimpleNamespace
from typing import Any

import pytest
from agent_platform_api.provider_boundary import ProviderBoundaryError

from tools.deploy import verify_model_reasoning as tool

KEY = "sk-secret-0123456789"
ADDRESSES = ("93.184.216.34",)


class Direct:
    last_observation = None

    def __init__(self, outcome: Any = None, error: Exception | None = None) -> None:
        self.outcome, self.error, self.admissions = outcome, error, []

    def run(self, admission: Any, context: Any, resolve: Any, cancelled: Any) -> Any:
        self.admissions.append(admission)
        assert resolve().get_secret_value() == KEY
        if self.error:
            raise self.error
        return self.outcome


class Child(Direct):
    def __init__(self, outcome: Any = None, error: Exception | None = None) -> None:
        super().__init__(outcome, error)
        self.last_observation = {"usage": {"reasoning_tokens": 321}}

    def run_claim(
        self, claim: Any, admission: Any, context: Any, resolve: Any, cancelled: Any
    ) -> Any:
        self.claim = claim
        return super().run(admission, context, resolve, cancelled)


def usage(output: Any) -> Any:
    return SimpleNamespace(output=output, input_tokens=100, output_tokens=900)


def run(argv: list[str], transport: Any, key: str = KEY) -> tuple[int, str]:
    lines: list[str] = []
    code = tool.main(argv, io.StringIO(key), lines.append, transport, ADDRESSES)
    return code, "\n".join(lines)


def test_openai_analyst_builds_a_valid_streaming_admission_and_reports_counts() -> None:
    transport = Direct(usage({"kind": "questions", "questions": ["x"]}))
    code, text = run(
        ["--case", "openai-analyst", "--endpoint", "https://dashscope.aliyuncs.com/compatible-mode/v1",
         "--model", "qwen-plus", "--reasoning", "qwen"],
        transport,
    )  # fmt: skip
    assert code == 0
    admission = transport.admissions[0]
    assert admission.configuration.openai_compatible.reasoning == "qwen"
    assert admission.configuration.execution_profile == "business-analyst-max/1"
    assert (
        admission.configuration.timeout_seconds == 600
        and admission.business_id is not None
    )
    assert (
        "status: passed" in text
        and "input_tokens: 100" in text
        and "output_validated: True" in text
    )
    assert KEY not in text and "outcome_kind: questions" in text and '"x"' not in text


def test_deepseek_cases_use_the_child_route_and_report_reasoning_tokens() -> None:
    for case, source in (
        ("deepseek-probe", "connection_test"),
        ("deepseek-analyst", "analyst_job"),
    ):
        transport = Child(usage({"kind": "questions", "questions": ["x"]}))
        code, text = run(["--case", case, "--model", "deepseek-flash"], transport)
        assert code == 0 and transport.claim.source == source
        assert "reasoning_tokens: 321" in text
        assert transport.admissions[0].configuration.protocol == "deepseek-chat/1"


def test_a_rejected_key_prints_the_code_and_status_without_any_secret() -> None:
    error = ProviderBoundaryError("provider_invalid_key", outcome_unknown=True)
    code, text = run(["--case", "deepseek-probe"], Child(error=error))
    assert (
        code == 1
        and "failure_code: provider_invalid_key" in text
        and "status: unknown" in text
    )
    assert KEY not in text


def test_a_sandbox_refusal_is_a_blocked_status() -> None:
    code, text = run(
        ["--case", "deepseek-analyst"],
        Child(error=ProviderBoundaryError("provider_sandbox_unavailable")),
    )
    assert (
        code == 1
        and "status: blocked" in text
        and "provider_sandbox_unavailable" in text
    )


@pytest.mark.parametrize("key", ["", "has space", "x" * 9000])
def test_the_key_must_come_from_stdin_and_be_printable(key: str) -> None:
    code, text = run(["--case", "deepseek-probe"], Child(), key=key)
    assert code == 2 and "stdin" in text


def test_openai_analyst_requires_its_inputs() -> None:
    code, text = run(["--case", "openai-analyst"], Direct())
    assert code == 2 and "--endpoint" in text


def rejected(code: str = "schema") -> Any:
    problems = [
        {
            "path": "interview.operations[4]",
            "type": "missing",
            "message": "Field required",
        }
    ]
    return usage(
        {
            "kind": "content_rejected",
            "code": code,
            "problems": problems if code == "schema" else [],
        }
    )


class Sequence(Direct):
    def __init__(self, *outcomes: Any) -> None:
        super().__init__()
        self.outcomes = list(outcomes)
        self.contexts: list[Any] = []

    def run(self, admission: Any, context: Any, resolve: Any, cancelled: Any) -> Any:
        self.contexts.append(context)
        return self.outcomes.pop(0)


OPENAI = [
    "--case",
    "openai-analyst",
    "--endpoint",
    "https://api.example.com/v1",
    "--model",
    "m",
    "--reasoning",
    "qwen",
]


def test_repair_makes_one_more_call_with_the_problems_and_prints_only_paths() -> None:
    transport = Sequence(rejected(), usage({"kind": "questions", "questions": ["x"]}))
    code, text = run([*OPENAI, "--repair"], transport)
    assert code == 0 and len(transport.contexts) == 2
    assert (
        "outcome_code: schema" in text
        and 'problem_paths: ["interview.operations[4]"]' in text
    )
    assert "repair: attempted" in text and "--- repair call ---" in text
    assert "outcome_kind: questions" in text.split("--- repair call ---")[1]
    sent = transport.contexts[1]["conversation"]
    assert (
        "interview.operations[4]" in sent[-2]["text"]
        and sent[-1]["text"] == "按以上问题修正后重新生成"
    )
    assert "Field required" not in text


def test_a_second_rejection_ends_the_run_and_a_valid_answer_needs_no_repair() -> None:
    twice = Sequence(rejected(), rejected("invalid_json"))
    _, text = run([*OPENAI, "--repair"], twice)
    assert (
        len(twice.contexts) == 2
        and "outcome_code: invalid_json" in text.split("--- repair call ---")[1]
    )
    once = Sequence(usage({"kind": "questions", "questions": ["x"]}))
    _, text = run([*OPENAI, "--repair"], once)
    assert len(once.contexts) == 1 and "repair: not_needed" in text
    plain = Sequence(rejected())
    run(OPENAI, plain)
    assert len(plain.contexts) == 1
