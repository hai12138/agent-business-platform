import json
from datetime import UTC, datetime, timedelta
from pathlib import Path
from types import SimpleNamespace
from uuid import UUID, uuid4

import pytest
from pydantic import ValidationError
from test_deepseek_protocol import configured
from test_provider_boundary import reference

from agent_platform_api import deepseek_protocol, openai_compatible_protocol
from agent_platform_api.agent.domain import AssembledCapability
from agent_platform_api.agent.errors import AgentError
from agent_platform_api.agent.routing_case_domain import (
    AgentRoutingCaseGenerationRequest,
    RoutingCaseOutput,
    RoutingCaseOutputPositive,
    validate_generated,
)
from agent_platform_api.provider_boundary import (
    ROUTING_CASE_EXECUTION_PROFILE,
    ROUTING_CASE_MAX_INPUT_BYTES,
    ROUTING_CASE_MAX_OUTPUT_BYTES,
    ProviderOperatorConfiguration,
)
from agent_platform_api.provider_execution import routing_cases
from agent_platform_api.provider_execution.configured_model import ModelExecutionPolicy
from agent_platform_api.provider_execution.routing_cases import (
    RealRoutingCaseProvider,
    routing_case_prompt,
)

ROOT = Path(__file__).resolve().parents[3]


def capability(n: int) -> AssembledCapability:
    digest = "ab" * 32
    return AssembledCapability(
        publication_id=UUID(int=n),
        candidate_id=UUID(int=n),
        digest=digest,
        business_id=UUID(int=1),
        business_version_id=UUID(int=2),
        business_hash=digest,
        capability_id=UUID(int=100 + n),
        capability_version="1",
    )


def routing_configuration(**changes: object) -> ProviderOperatorConfiguration:
    raw = configured().model_dump()
    raw["deepseek"]["max_tokens"] = 8192
    raw["evidence"] = raw["evidence"] | {"pool": "platform_ai", "task": "business_modeling"}
    raw.update(
        execution_profile=ROUTING_CASE_EXECUTION_PROFILE,
        allowed_context="routing-case-context/1",
        timeout_seconds=300,
        max_input_bytes=ROUTING_CASE_MAX_INPUT_BYTES,
        max_output_bytes=ROUTING_CASE_MAX_OUTPUT_BYTES,
    )
    return ProviderOperatorConfiguration.model_validate(raw | changes)


def test_prompt_text_is_the_recorded_text_and_egress_fields_are_exact() -> None:
    document = (ROOT / "docs/tasks/CR-PLATFORM-SIMPLIFY-001-20261106.md").read_text(
        encoding="utf-8"
    )
    block = document[document.index("  > Write realistic test utterances") :]
    recorded = " ".join(
        line.removeprefix("  >").strip() for line in block.splitlines() if line.startswith("  >")
    )
    appended = (
        "For each positive also return follow_up: one complete message the user would send if the "
        "assistant asked for more details, restating the request with the missing specifics; the "
        "assistant does not see earlier messages."
    )
    normalised = " ".join(document.split())
    assert "routing-case-prompt/2" in normalised and appended in normalised
    fixes = (ROOT / "docs/tasks/CR-LIVE-TEST-FIXES-20261221.md").read_text(encoding="utf-8")
    data_qa = (
        "For a capability of kind data_qa, a positive may ask only for the metrics, dimensions and "
        "synonyms its description lists; never ask for a metric or field it does not list."
    )
    assert "routing-case-prompt/3" in fixes and data_qa in " ".join(fixes.split())
    assert routing_cases.TASK == recorded + " " + appended + " " + data_qa
    prompt = routing_case_prompt(
        [{"name": "招聘", "description": "招聘流程"}],
        [
            {
                "publication_id": str(UUID(int=7)),
                "name": "发起招聘",
                "kind": "Action",
                "description": "开始招聘",
                "business_name": "招聘",
                "secret": "must not leave",
            }
        ],
        3,
        4,
    )
    assert prompt == {
        "schema": "routing-case-prompt/3",
        "task": routing_cases.TASK,
        "businesses": [{"name": "招聘", "description": "招聘流程"}],
        "capabilities": [
            {
                "publication_id": str(UUID(int=7)),
                "name": "发起招聘",
                "kind": "Action",
                "description": "开始招聘",
                "business_name": "招聘",
            }
        ],
        "positives_per_capability": 3,
        "negative_count": 4,
    }
    assert len(json.dumps(prompt, ensure_ascii=False).encode()) < ROUTING_CASE_MAX_INPUT_BYTES


def system_schema(message: bytes) -> dict[str, object]:
    content = json.loads(message)["messages"][0]["content"]
    return json.loads(content[content.index("Schema: ") + len("Schema: ") :])


def test_each_protocol_selects_the_schema_by_execution_profile() -> None:
    routed = routing_configuration()
    for prepare in (deepseek_protocol.prepare_request,):
        schema = system_schema(prepare(routed, {"x": 1}))
        assert set(schema["properties"]) == {"positives", "negatives"}  # type: ignore[arg-type]
    analyst = routing_configuration().model_dump()
    analyst.update(
        execution_profile="business-analyst-max/1",
        allowed_context="analyst-context/1",
        timeout_seconds=600,
        max_input_bytes=131072,
        max_output_bytes=262144,
    )
    analyst["deepseek"]["max_tokens"] = 65536
    plain = ProviderOperatorConfiguration.model_validate(analyst)
    assert "negatives" not in json.dumps(
        system_schema(deepseek_protocol.prepare_request(plain, {"x": 1}))
    )
    raw = routed.model_dump()
    raw.update(
        protocol="openai-compatible/1",
        endpoint="https://api.example.test/v1/chat/completions",
        deepseek=None,
        openai_compatible={
            "model_type": "Chat",
            "model": "example",
            "max_tokens": 8192,
            "input_minor_units_per_million": 2,
            "output_minor_units_per_million": 5,
            "price_reference": reference(89),
            "price_valid_until": datetime.now(UTC) + timedelta(days=1),
            "json_mode": True,
        },
    )
    openai = ProviderOperatorConfiguration.model_validate(raw)
    schema = system_schema(openai_compatible_protocol.prepare_request(openai, {"x": 1}))
    assert set(schema["properties"]) == {"positives", "negatives"}  # type: ignore[arg-type]


@pytest.mark.parametrize(
    "changes",
    [
        {"max_input_bytes": 1000},
        {"max_output_bytes": 1000},
        {"timeout_seconds": 301},
        {"allowed_context": "analyst-context/1"},
    ],
)
def test_profile_bounds_are_closed(changes: dict[str, object]) -> None:
    with pytest.raises(ValidationError):
        routing_configuration(**changes)
    raw = routing_configuration().model_dump()
    raw["deepseek"]["max_tokens"] = 8193
    with pytest.raises(ValidationError):
        routing_configuration(deepseek=raw["deepseek"])


def output(*positives: tuple[int, str], negatives: tuple[str, ...] = ()) -> RoutingCaseOutput:
    return RoutingCaseOutput(
        positives=tuple(
            RoutingCaseOutputPositive(publication_id=UUID(int=n), utterance=text)
            for n, text in positives
        ),
        negatives=negatives,
    )


def test_platform_validation_trims_dedupes_truncates_and_fails_whole_when_short() -> None:
    caps = (capability(1), capability(2))
    good = validate_generated(
        output(
            (1, "  办理A  "),
            (1, "办理A"),
            (1, "办理B"),
            (1, "办理C"),
            (2, "查进度甲"),
            (2, "查进度乙"),
            (9, "别的能力"),
            negatives=("今天天气", " 办理A ", "写首诗", "讲笑话"),
        ),
        caps,
        2,
        2,
    )
    assert good is not None
    positives, negatives = good
    assert [(p.publication_id.int, p.utterance) for p in positives] == [
        (1, "办理A"),
        (1, "办理B"),
        (2, "查进度甲"),
        (2, "查进度乙"),
    ]
    assert negatives == ("今天天气", "写首诗")
    assert (
        validate_generated(
            output((1, "办理A"), (1, "办理B"), (2, "查进度甲"), negatives=("a天气", "b诗")),
            caps,
            2,
            2,
        )
        is None
    )
    assert (
        validate_generated(
            output(
                (1, "办理A"), (1, "办理B"), (2, "x"), (2, "查进度乙"), negatives=("天气", "写诗")
            ),
            caps,
            2,
            2,
        )
        is None
    )
    assert (
        validate_generated(
            output(
                (1, "办理A"),
                (1, "办理B"),
                (2, "甲" * 201),
                (2, "查进度乙"),
                negatives=("天气", "写诗"),
            ),
            caps,
            2,
            2,
        )
        is None
    )
    assert (
        validate_generated(
            output(
                (1, "办理A"), (1, "办理B"), (2, "查进度甲"), (2, "查进度乙"), negatives=("天气",)
            ),
            caps,
            2,
            2,
        )
        is None
    )
    assert validate_generated(output((1, "办理A"), (2, "查进度甲")), caps, 1, 0) is not None


def test_request_bounds() -> None:
    base = {"expected_configuration_revision": 1, "channel": "web", "idempotency_key": "k"}
    request = AgentRoutingCaseGenerationRequest(**base)
    assert (request.positives_per_capability, request.negative_count) == (3, 4)
    for bad in (
        {"positives_per_capability": 0},
        {"positives_per_capability": 6},
        {"negative_count": 11},
        {"negative_count": -1},
    ):
        with pytest.raises(ValidationError):
            AgentRoutingCaseGenerationRequest(**base, **bad)


class FakeMetadata:
    def __init__(self, rows: list[dict[str, object]]) -> None:
        self.purpose_defaults = lambda: tuple(rows)


def runtime_with(rows: list[dict[str, object]], policy: object, closed: bool = False) -> object:
    return SimpleNamespace(closed=closed, metadata=FakeMetadata(rows), policy=lambda _id: policy)


def approved(**changes: object) -> ModelExecutionPolicy:
    policy = SimpleNamespace(
        allow_analyst=True,
        approved_by=str(uuid4()),
        approval_reference="model-usage-approval/x@1",
    )
    for key, value in changes.items():
        setattr(policy, key, value)
    return policy  # type: ignore[return-value]


def default_row(**changes: object) -> dict[str, object]:
    return {
        "purpose": "business_analysis",
        "registry_id": uuid4(),
        "disabled": False,
        "model_environment": "TEST",
        "model_type": "Chat",
    } | changes


@pytest.mark.parametrize(
    "rows",
    [
        [],
        [default_row(purpose="agent_default")],
        [default_row(disabled=True)],
        [default_row(model_environment="PROD")],
        [default_row(model_type="Embedding")],
    ],
)
def test_model_resolution_requires_a_usable_business_analysis_default(
    rows: list[dict[str, object]],
) -> None:
    provider = RealRoutingCaseProvider(lambda: runtime_with(rows, approved()))  # type: ignore[arg-type,return-value]
    assert provider.current() is None


def test_model_resolution_requires_a_current_business_analysis_approval(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(routing_cases, "ModelExecutionPolicy", SimpleNamespace)
    row = default_row()
    for policy in (None, approved(allow_analyst=False), approved(approved_by="not-a-uuid")):
        provider = RealRoutingCaseProvider(lambda policy=policy: runtime_with([row], policy))  # type: ignore[arg-type,return-value,misc]
        assert provider.current() is None
    provider = RealRoutingCaseProvider(lambda: runtime_with([row], approved(), closed=True))  # type: ignore[arg-type,return-value]
    assert provider.current() is None
    ok = approved()
    found = RealRoutingCaseProvider(lambda: runtime_with([row], ok)).current()  # type: ignore[arg-type,return-value]
    assert found is not None
    assert (found.registry_id, found.approved_by, found.approval_reference) == (
        row["registry_id"],
        UUID(str(ok.approved_by)),
        ok.approval_reference,  # type: ignore[attr-defined]
    )


def test_drift_between_request_and_worker_makes_no_provider_call(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(routing_cases, "ModelExecutionPolicy", SimpleNamespace)
    monkeypatch.setattr(routing_cases, "require_standalone_dispatch", lambda: None)
    row = default_row()
    runtime = runtime_with([row], approved())
    provider = RealRoutingCaseProvider(lambda: runtime)  # type: ignore[arg-type,return-value]
    pinned = provider.current()
    assert pinned is not None
    runtime.policy = lambda _id: approved()  # type: ignore[attr-defined]
    generation = SimpleNamespace(model=pinned)
    with pytest.raises(AgentError, match="routing_case_generation_model_changed"):
        provider.generate(generation, {})  # type: ignore[arg-type]


def test_generation_rule_is_named_and_omitted_keys_are_accepted() -> None:
    from agent_platform_api.agent.routing_case_domain import RoutingCaseOutput, check_generated

    assert RoutingCaseOutput.model_validate({}).positives == ()
    capability = SimpleNamespace(publication_id=UUID(int=1))
    assert check_generated(RoutingCaseOutput.model_validate({}), (capability,), 1, 0) == "coverage"  # type: ignore[arg-type]
    ok = RoutingCaseOutput.model_validate(
        {"positives": [{"publication_id": str(UUID(int=1)), "utterance": "我要办理"}]}
    )
    assert not isinstance(check_generated(ok, (capability,), 1, 0), str)  # type: ignore[arg-type]
