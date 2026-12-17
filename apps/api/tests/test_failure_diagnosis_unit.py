# ruff: noqa: E501
import json
from datetime import UTC, datetime, timedelta
from pathlib import Path
from types import SimpleNamespace
from uuid import UUID

import pytest
from pydantic import ValidationError
from test_provider_boundary import reference
from test_routing_case_unit import (
    approved,
    default_row,
    routing_configuration,
    runtime_with,
    system_schema,
)

from agent_platform_api import deepseek_protocol, openai_compatible_protocol
from agent_platform_api.agent.errors import AgentError
from agent_platform_api.agent.failure_diagnosis import classify_failures
from agent_platform_api.agent.failure_diagnosis_domain import (
    AgentFailureDiagnosisRequest,
    FailureDiagnosisOutput,
    OutputCapabilityFix,
    OutputCase,
    OutputCorpusFix,
    PreparationEntry,
    validate_diagnosis,
)
from agent_platform_api.agent.routing_evaluation_domain import (
    AgentRoutingEvaluationCase,
    routing_gate,
)
from agent_platform_api.business.version import snapshot_hash
from agent_platform_api.provider_boundary import (
    FAILURE_DIAGNOSIS_EXECUTION_PROFILE,
    FAILURE_DIAGNOSIS_MAX_INPUT_BYTES,
    FAILURE_DIAGNOSIS_MAX_OUTPUT_BYTES,
    ProviderOperatorConfiguration,
)
from agent_platform_api.provider_execution import failure_diagnosis
from agent_platform_api.provider_execution.failure_diagnosis import (
    RealFailureDiagnosisProvider,
    failure_diagnosis_prompt,
)

ROOT = Path(__file__).resolve().parents[3]
A, B = UUID(int=1), UUID(int=2)


def diagnosis_configuration(**changes: object) -> ProviderOperatorConfiguration:
    raw = routing_configuration().model_dump()
    raw["deepseek"]["max_tokens"] = 8192
    raw.update(
        execution_profile=FAILURE_DIAGNOSIS_EXECUTION_PROFILE,
        allowed_context="failure-diagnosis-context/1",
        timeout_seconds=300,
        max_input_bytes=FAILURE_DIAGNOSIS_MAX_INPUT_BYTES,
        max_output_bytes=FAILURE_DIAGNOSIS_MAX_OUTPUT_BYTES,
    )
    return ProviderOperatorConfiguration.model_validate(raw | changes)


def test_prompt_text_is_the_recorded_text_and_egress_fields_are_exact() -> None:
    document = (ROOT / "docs/tasks/CR-PLATFORM-SIMPLIFY-001-20261106.md").read_text(
        encoding="utf-8"
    )
    start = document.index("> You diagnose why a business assistant failed")
    lines = []
    for line in document[start:].splitlines():
        if not line.strip().startswith(">"):
            break
        lines.append(line.strip().removeprefix(">").strip())
    assert failure_diagnosis.TASK == " ".join(lines)
    case = {
        "case_index": 3,
        "utterance": "初试通过",
        "expected": "办理「初试」·批准",
        "category": "not_recognized",
        "selected": "",
        "preparation": "prepared",
        "secret": "no",
    }
    prompt = failure_diagnosis_prompt(
        {"name": "招聘", "description": "招聘流程", "secret": "no"},
        [
            {
                "name": "初试",
                "kind": "human_task",
                "handling_role": "面试官",
                "actions": ["approve"],
                "extra": "no",
            }
        ],
        [
            {
                "publication_id": str(A),
                "name": "办理「初试」·批准",
                "kind": "Action",
                "description": "d",
                "step": "初试",
                "action": "approve",
                "business_name": "no",
            }
        ],
        "当前说明",
        [case],
        [{**case, "case_index": 4, "category": "capability_unavailable"}],
        [{"utterance": "我要发起", "capability": "发起", "extra": "no"}],
    )
    keys = {
        "case_index",
        "utterance",
        "expected",
        "category",
        "selected",
        "preparation",
        "follow_ups",
    }
    assert set(prompt) == {
        "schema",
        "task",
        "business",
        "workflow_steps",
        "capabilities",
        "current_instruction",
        "cases_to_classify",
        "platform_flow_cases",
        "passed_cases",
        "data_qa_models",
    }
    assert prompt["data_qa_models"] == []
    assert prompt["schema"] == "routing-failure-diagnosis-prompt/2"
    assert prompt["business"] == {"name": "招聘", "description": "招聘流程"}
    assert prompt["workflow_steps"] == [
        {"name": "初试", "kind": "human_task", "handling_role": "面试官", "actions": ["approve"]}
    ]
    assert [set(item) for item in prompt["capabilities"]] == [  # type: ignore[attr-defined]
        {"publication_id", "name", "kind", "description", "step", "action"}
    ]
    assert all(set(item) == keys for item in prompt["cases_to_classify"])  # type: ignore[attr-defined]
    assert all(set(item) == keys for item in prompt["platform_flow_cases"])  # type: ignore[attr-defined]
    assert all(isinstance(item["follow_ups"], list) for item in prompt["cases_to_classify"])  # type: ignore[attr-defined]
    assert prompt["passed_cases"] == [{"utterance": "我要发起", "capability": "发起"}]
    assert len(json.dumps(prompt, ensure_ascii=False).encode()) < FAILURE_DIAGNOSIS_MAX_INPUT_BYTES


def test_each_protocol_selects_the_diagnosis_schema_by_execution_profile() -> None:
    config = diagnosis_configuration()
    schema = system_schema(deepseek_protocol.prepare_request(config, {"x": 1}))
    assert set(schema["properties"]) == {
        "cases",
        "corpus_fixes",
        "instruction",
        "capability_fixes",
        "flow_request",
    }  # type: ignore[arg-type]
    assert "class" in json.dumps(schema)
    raw = config.model_dump()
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
    other = system_schema(openai_compatible_protocol.prepare_request(openai, {"x": 1}))
    assert set(other["properties"]) == set(schema["properties"])  # type: ignore[arg-type]


@pytest.mark.parametrize(
    "changes",
    [
        {"max_input_bytes": 1000},
        {"max_output_bytes": 1000},
        {"timeout_seconds": 301},
        {"allowed_context": "instruction-repair-context/1"},
        {"allowed_context": "routing-case-context/1"},
    ],
)
def test_profile_bounds_are_closed(changes: dict[str, object]) -> None:
    with pytest.raises(ValidationError):
        diagnosis_configuration(**changes)
    raw = diagnosis_configuration().model_dump()
    # R4 (880a1cf5) removed the platform output-token ceiling: a larger max output is accepted
    raw["deepseek"]["max_tokens"] = 8193
    accepted = diagnosis_configuration(deepseek=raw["deepseek"]).model_dump()
    assert accepted["deepseek"]["max_tokens"] == 8193


def test_other_profiles_cannot_use_the_diagnosis_context() -> None:
    with pytest.raises(ValidationError):
        routing_configuration(allowed_context="failure-diagnosis-context/1")


def test_request_closes_the_preparation_codes() -> None:
    ok = ["prepared", "action_not_offered", "step_unreachable", "environment", "intervention:x_1.2"]
    request = AgentFailureDiagnosisRequest(
        idempotency_key="k",
        preparation=tuple(PreparationEntry(case_index=i, code=c) for i, c in enumerate(ok)),
    )
    assert len(request.preparation) == 5
    for bad in ("other", "intervention:", "intervention:" + "a" * 65, "Prepared", ""):
        with pytest.raises(ValidationError):
            PreparationEntry(case_index=0, code=bad)


def _analysed(*items: tuple[int, str]) -> tuple[SimpleNamespace, ...]:
    return tuple(SimpleNamespace(case_index=i, category=c) for i, c in items)


def test_platform_pre_classification() -> None:
    analysed = _analysed(
        (0, "passed"),
        (1, "not_recognized"),
        (2, "clarification"),
        (3, "wrong_capability"),
        (4, "negative_matched"),
        (5, "capability_unavailable"),
        (6, "capability_unavailable"),
        (7, "capability_unavailable"),
        (8, "capability_unavailable"),
        (9, "capability_unavailable"),
        (10, "error"),
    )
    prep = {
        5: "action_not_offered",
        6: "step_unreachable",
        7: "intervention:assignee_missing",
        8: "environment",
        9: "prepared",
    }
    to_classify, flow, environment = classify_failures(analysed, prep)
    assert to_classify == (1, 2, 3, 4)
    assert flow == (5, 6, 7)
    assert environment == (8, 9, 10)
    assert classify_failures(_analysed((1, "capability_unavailable")), {})[2] == (1,)


def _output(**changes: object) -> FailureDiagnosisOutput:
    base: dict[str, object] = {
        "cases": (OutputCase(case_index=1, klass="instruction", reason="缺少业务背景"),),
        "corpus_fixes": (),
        "instruction": "新说明",
        "capability_fixes": (),
        "flow_request": None,
    }
    return FailureDiagnosisOutput.model_validate(base | changes)


def _check(output: FailureDiagnosisOutput, to=(1,), flow=(), others=frozenset({"别的话"})):  # type: ignore[no-untyped-def]
    return validate_diagnosis(
        output,
        to_classify=to,
        platform_flow=flow,
        publication_ids=frozenset({A, B}),
        other_utterances=others,
    )


def test_valid_outputs_per_class() -> None:
    body = _check(_output())
    assert body is not None and body.instruction == "新说明"
    corpus = _output(
        cases=(OutputCase(case_index=1, klass="corpus", reason="r"),),
        instruction=None,
        corpus_fixes=(
            OutputCorpusFix(
                case_index=1, utterance=" 我想办理初试 ", expected_publication_id=A, reason="更自然"
            ),
        ),
    )
    result = _check(corpus)
    assert result is not None and result.corpus_fixes[0].utterance == "我想办理初试"
    capability = _output(
        cases=(OutputCase(case_index=1, klass="capability", reason="r"),),
        instruction=None,
        capability_fixes=(OutputCapabilityFix(publication_id=A, description="新描述"),),
    )
    assert _check(capability) is not None
    flow = _output(
        cases=(OutputCase(case_index=1, klass="flow", reason="r"),),
        instruction=None,
        flow_request="请增加一个动作",
    )
    assert _check(flow) is not None
    assert _check(_output(cases=(), instruction=None, flow_request="请改流程"), to=(), flow=(5,))


@pytest.mark.parametrize(
    "mutation",
    [
        {"cases": ()},
        {"cases": (OutputCase(case_index=2, klass="instruction", reason="r"),)},
        {"cases": (OutputCase(case_index=1, klass="instruction", reason="r" * 201),)},
        {"instruction": None},
        {"instruction": "x" * 4001},
        {"flow_request": "多余的流程请求"},
        {"capability_fixes": (OutputCapabilityFix(publication_id=A, description="多余"),)},
        {
            "corpus_fixes": (
                OutputCorpusFix(
                    case_index=1, utterance="多余改写", expected_publication_id=None, reason="r"
                ),
            )
        },
    ],
)
def test_inconsistent_outputs_fail_as_a_whole(mutation: dict[str, object]) -> None:
    assert _check(_output(**mutation)) is None


def test_corpus_and_capability_rules() -> None:
    def corpus(utterance: str, expected: UUID | None = A):  # type: ignore[no-untyped-def]
        return _output(
            cases=(OutputCase(case_index=1, klass="corpus", reason="r"),),
            instruction=None,
            corpus_fixes=(
                OutputCorpusFix(
                    case_index=1, utterance=utterance, expected_publication_id=expected, reason="r"
                ),
            ),
        )

    assert _check(corpus("别的话")) is None
    assert _check(corpus("x")) is None
    assert _check(corpus("我想办理初试", UUID(int=99))) is None
    assert _check(corpus("我想办理初试", None)) is not None
    missing = _output(
        cases=(OutputCase(case_index=1, klass="corpus", reason="r"),), instruction=None
    )
    assert _check(missing) is None
    foreign = _output(
        cases=(OutputCase(case_index=1, klass="capability", reason="r"),),
        instruction=None,
        capability_fixes=(OutputCapabilityFix(publication_id=UUID(int=99), description="d"),),
    )
    assert _check(foreign) is None
    duplicate = _output(
        cases=(OutputCase(case_index=1, klass="capability", reason="r"),),
        instruction=None,
        capability_fixes=(
            OutputCapabilityFix(publication_id=A, description="d"),
            OutputCapabilityFix(publication_id=A, description="e"),
        ),
    )
    assert _check(duplicate) is None
    long = _output(
        cases=(OutputCase(case_index=1, klass="capability", reason="r"),),
        instruction=None,
        capability_fixes=(OutputCapabilityFix(publication_id=A, description="d" * 2001),),
    )
    assert _check(long) is None


def test_rewrites_may_not_duplicate_each_other() -> None:
    output = _output(
        cases=(
            OutputCase(case_index=1, klass="corpus", reason="r"),
            OutputCase(case_index=2, klass="corpus", reason="r"),
        ),
        instruction=None,
        corpus_fixes=(
            OutputCorpusFix(
                case_index=1, utterance="同一句话", expected_publication_id=A, reason="r"
            ),
            OutputCorpusFix(
                case_index=2, utterance="同一句话", expected_publication_id=B, reason="r"
            ),
        ),
    )
    assert _check(output, to=(1, 2)) is None


def test_rewritten_from_keeps_stored_case_payloads_and_hashes_unchanged() -> None:
    plain = AgentRoutingEvaluationCase(utterance="查进度", expected_publication_id=A)
    assert plain.model_dump(mode="json") == {
        "utterance": "查进度",
        "expected_publication_id": str(A),
    }
    stored = {"utterance": "查进度", "expected_publication_id": str(A)}
    assert snapshot_hash(plain.model_dump(mode="json")) == snapshot_hash(stored)
    again = AgentRoutingEvaluationCase.model_validate(stored)
    assert again == plain
    marked = AgentRoutingEvaluationCase(
        utterance="新说法", expected_publication_id=A, rewritten_from="原话"
    )
    assert marked.model_dump(mode="json")["rewritten_from"] == "原话"
    assert AgentRoutingEvaluationCase.model_validate(marked.model_dump(mode="json")) == marked


def _run(cases: list[AgentRoutingEvaluationCase]) -> SimpleNamespace:
    return SimpleNamespace(
        id=UUID(int=7),
        integrity_hash="c" * 64,
        created_at=datetime.now(UTC),
        capabilities=(SimpleNamespace(publication_id=A), SimpleNamespace(publication_id=B)),
        cases=tuple(cases),
    )


def test_gate_coverage_counts_only_cases_that_were_not_rewritten() -> None:
    cases = [
        AgentRoutingEvaluationCase(utterance="一", expected_publication_id=A),
        AgentRoutingEvaluationCase(
            utterance="二", expected_publication_id=B, rewritten_from="原二"
        ),
        AgentRoutingEvaluationCase(utterance="三"),
    ]
    results = tuple(SimpleNamespace(case_index=i, verdict="passed") for i in range(3))
    gate = routing_gate(_run(cases), results)  # type: ignore[arg-type]
    assert not gate.passed and gate.uncovered_publication_ids == (B,) and gate.rate_percent == 100
    cases.append(AgentRoutingEvaluationCase(utterance="四", expected_publication_id=B))
    results += (SimpleNamespace(case_index=3, verdict="passed"),)
    assert routing_gate(_run(cases), results).passed  # type: ignore[arg-type]


def test_model_resolution_and_drift_use_the_business_analysis_approval(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    for rows in (
        [],
        [default_row(purpose="agent_default")],
        [default_row(disabled=True)],
        [default_row(model_environment="PROD")],
        [default_row(model_type="Embedding")],
    ):
        provider = RealFailureDiagnosisProvider(lambda rows=rows: runtime_with(rows, approved()))  # type: ignore[arg-type,return-value,misc]
        assert provider.current() is None
    monkeypatch.setattr(failure_diagnosis, "ModelExecutionPolicy", SimpleNamespace)
    monkeypatch.setattr(failure_diagnosis, "require_standalone_dispatch", lambda: None)
    row = default_row()
    for policy in (None, approved(allow_analyst=False), approved(approved_by="not-a-uuid")):
        assert (
            RealFailureDiagnosisProvider(
                lambda policy=policy: runtime_with([row], policy)
            ).current()
            is None
        )  # type: ignore[arg-type,return-value,misc]
    runtime = runtime_with([row], approved())
    provider = RealFailureDiagnosisProvider(lambda: runtime)  # type: ignore[arg-type,return-value]
    pinned = provider.current()
    assert pinned is not None
    runtime.policy = lambda _id: approved()  # type: ignore[attr-defined]
    with pytest.raises(AgentError, match="failure_diagnosis_model_changed"):
        provider.generate(SimpleNamespace(model=pinned), {})  # type: ignore[arg-type]


def _with(output: FailureDiagnosisOutput, **changes: object) -> FailureDiagnosisOutput:
    return FailureDiagnosisOutput.model_validate(output.model_dump(by_alias=True) | changes)


def test_omitted_nullable_and_list_keys_are_accepted_but_extra_keys_are_not() -> None:
    minimal = FailureDiagnosisOutput.model_validate(
        {"cases": [{"case_index": 1, "class": "instruction", "reason": "r"}], "instruction": "x"}
    )
    assert (
        minimal.flow_request is None
        and minimal.capability_fixes == ()
        and minimal.corpus_fixes == ()
    )
    assert _check(minimal) is not None
    assert FailureDiagnosisOutput.model_validate({}).cases == ()
    with pytest.raises(ValidationError):
        FailureDiagnosisOutput.model_validate({"cases": [], "note": "extra"})


@pytest.mark.parametrize(
    ("mutation", "rule"),
    [
        ({"cases": ()}, "coverage"),
        ({"cases": [{"case_index": 1, "class": "instruction", "reason": "r"}] * 2}, "coverage"),
        ({"cases": [{"case_index": 1, "class": "instruction", "reason": "r" * 201}]}, "too_long"),
        ({"instruction": None}, "class_fix_mismatch"),
        ({"instruction": "x" * 4001}, "too_long"),
        ({"flow_request": "多余"}, "class_fix_mismatch"),
        (
            {"capability_fixes": [{"publication_id": str(A), "description": "多余"}]},
            "class_fix_mismatch",
        ),
        (
            {
                "cases": [{"case_index": 1, "class": "capability", "reason": "r"}],
                "instruction": None,
                "capability_fixes": [{"publication_id": str(UUID(int=99)), "description": "d"}],
            },
            "unknown_publication",
        ),
        (
            {
                "cases": [{"case_index": 1, "class": "capability", "reason": "r"}],
                "instruction": None,
                "capability_fixes": [{"publication_id": str(A), "description": "d" * 2001}],
            },
            "too_long",
        ),
        (
            {
                "cases": [{"case_index": 1, "class": "corpus", "reason": "r"}],
                "instruction": None,
                "corpus_fixes": [
                    {
                        "case_index": 1,
                        "utterance": "别的话",
                        "expected_publication_id": None,
                        "reason": "r",
                    }
                ],
            },
            "duplicate_utterance",
        ),
        (
            {
                "cases": [{"case_index": 1, "class": "corpus", "reason": "r"}],
                "instruction": None,
                "corpus_fixes": [
                    {
                        "case_index": 1,
                        "utterance": "新说法",
                        "expected_publication_id": str(UUID(int=99)),
                        "reason": "r",
                    }
                ],
            },
            "unknown_publication",
        ),
        (
            {"cases": [{"case_index": 1, "class": "corpus", "reason": "r"}], "instruction": None},
            "class_fix_mismatch",
        ),
    ],
)
def test_each_rejected_output_names_its_rule(mutation: dict[str, object], rule: str) -> None:
    from agent_platform_api.agent.failure_diagnosis_domain import check_diagnosis

    output = _with(_output(), **mutation)
    checked = check_diagnosis(
        output,
        to_classify=(1,),
        platform_flow=(),
        publication_ids=frozenset({A, B}),
        other_utterances=frozenset({"别的话"}),
    )
    assert checked == rule


def test_failure_codes_pass_agent_and_provider_codes_but_hide_everything_else() -> None:
    from agent_platform_api.agent.output_rules import OUTPUT_RULES, failure_code, invalid_output

    assert (
        failure_code(AgentError("failure_diagnosis_model_changed"), "fallback", AgentError)
        == "failure_diagnosis_model_changed"
    )
    assert (
        failure_code(RuntimeError("provider_response_unproven"), "fallback", AgentError)
        == "provider_response_unproven"
    )
    assert failure_code(RuntimeError("secret provider text"), "fallback", AgentError) == "fallback"
    assert failure_code(RuntimeError("provider_" + "x" * 90), "fallback", AgentError) == "fallback"
    assert (
        invalid_output("routing_case_generation", "coverage")
        == "routing_case_generation_output_invalid:coverage"
    )
    assert all(len(invalid_output("failure_diagnosis", rule)) <= 120 for rule in OUTPUT_RULES)
    with pytest.raises(ValueError, match="output_rule_unknown"):
        invalid_output("x", "bogus")


def test_data_qa_cases_are_corpus_or_instruction_and_fixes_keep_a_data_qa_expectation() -> None:
    from uuid import uuid4

    from agent_platform_api.agent.failure_diagnosis_domain import (
        FailureDiagnosisOutput,
        check_diagnosis,
    )

    model_id, other = uuid4(), uuid4()

    def check(klass: str, fix: dict[str, object] | None = None) -> object:
        output = FailureDiagnosisOutput.model_validate(
            {
                "cases": [{"case_index": 0, "class": klass, "reason": "话术不清"}],
                "corpus_fixes": [fix] if fix else [],
                "instruction": "遇到设备数据问题时使用设备问数" if klass == "instruction" else None,
                "capability_fixes": [],
                "flow_request": None,
            }
        )
        return check_diagnosis(
            output, to_classify=(0,), platform_flow=(), publication_ids=frozenset(),
            other_utterances=frozenset(), data_qa_ids=frozenset({model_id}),
            data_qa_cases=frozenset({0}),
        )  # fmt: skip

    fix = {"case_index": 0, "utterance": "上海一厂有多少台设备", "expected_publication_id": None,
           "reason": "原话不像真实提问", "expected_data_qa_model_id": str(model_id)}  # fmt: skip
    body = check("corpus", fix)
    assert not isinstance(body, str) and body.corpus_fixes[0].expected_data_qa_model_id == model_id
    assert not isinstance(check("instruction"), str)
    assert check("capability") == "data_qa_class" and check("flow") == "data_qa_class"
    assert (
        check("corpus", {**fix, "expected_data_qa_model_id": str(other)}) == "unknown_data_qa_model"
    )


def test_data_qa_models_are_described_as_the_routing_model_sees_them_with_a_metadata_fallback() -> (
    None
):
    from types import SimpleNamespace
    from uuid import uuid4

    from agent_platform_api.agent.failure_diagnosis import AgentFailureDiagnoses

    published, unpublished = uuid4(), uuid4()
    metadata = SimpleNamespace(name="元数据名", purpose="元数据用途")
    modeling = SimpleNamespace(
        get=lambda _id: SimpleNamespace(blueprint=SimpleNamespace(metadata=metadata))
    )
    run = SimpleNamespace(
        cases=[
            SimpleNamespace(expected_data_qa_model_id=m)
            for m in (published, unpublished, published, None)
        ]
    )
    asked: list[tuple[object, ...]] = []

    def describe(models: tuple[object, ...]) -> list[dict[str, str]]:
        asked.append(models)
        text = "问数：按指标统计数据；指标：故障次数；维度：区域"
        return [{"publication_id": str(published), "name": "设备运行问数", "kind": "data_qa",
                 "description": text, "business_name": "x"}]  # fmt: skip

    service = SimpleNamespace(
        publications=SimpleNamespace(modeling=modeling), data_qa_describe=describe
    )
    found = AgentFailureDiagnoses._data_qa_models(service, run)  # type: ignore[arg-type]
    assert asked == [(published, unpublished)]
    assert found[published] == {
        "name": "设备运行问数",
        "description": "问数：按指标统计数据；指标：故障次数；维度：区域",
    }
    assert found[unpublished] == {
        "name": "元数据名",
        "description": "元数据用途",
    }  # not returned: metadata
    service.data_qa_describe = None
    assert AgentFailureDiagnoses._data_qa_models(service, run)[published]["name"] == "元数据名"  # type: ignore[arg-type]

    def failing(_models: tuple[object, ...]) -> list[dict[str, str]]:
        raise RuntimeError("down")

    service.data_qa_describe = failing
    assert (
        AgentFailureDiagnoses._data_qa_models(service, run)[published]["description"]
        == "元数据用途"
    )  # type: ignore[arg-type]


def test_a_diagnosis_request_may_name_the_stable_failures_only() -> None:
    plain = AgentFailureDiagnosisRequest(idempotency_key="k")
    assert plain.case_indexes is None and "case_indexes" not in plain.model_dump(mode="json")
    subset = AgentFailureDiagnosisRequest(idempotency_key="k", case_indexes=(2, 5))
    assert subset.model_dump(mode="json")["case_indexes"] == [2, 5]


def test_a_retest_run_request_carries_its_source_and_each_case_index() -> None:
    from agent_platform_api.agent.routing_evaluation_domain import (
        AgentRoutingEvaluationCase,
        AgentRoutingEvaluationRequest,
    )

    case = AgentRoutingEvaluationCase(utterance="办理我的待办", source_case_index=3)
    from uuid import uuid4

    run = uuid4()
    request = AgentRoutingEvaluationRequest(
        expected_configuration_revision=1, channel="web", cases=(case, case),
        idempotency_key="r", purpose="retest", retest_of=run,
    )  # fmt: skip
    assert request.model_dump(mode="json")["purpose"] == "retest"
    ordinary = AgentRoutingEvaluationRequest(
        expected_configuration_revision=1, channel="web", cases=(AgentRoutingEvaluationCase(utterance="x"),), idempotency_key="o"
    )  # fmt: skip
    assert "purpose" not in ordinary.model_dump(
        mode="json"
    ) and "retest_of" not in ordinary.model_dump(mode="json")
    with pytest.raises(ValueError):
        AgentRoutingEvaluationRequest(
            expected_configuration_revision=1,
            channel="web",
            cases=(case,),
            idempotency_key="r",
            purpose="retest",
        )
    with pytest.raises(ValueError):  # a retest case must say which case it repeats
        AgentRoutingEvaluationRequest(
            expected_configuration_revision=1, channel="web",
            cases=(AgentRoutingEvaluationCase(utterance="x"),), idempotency_key="r", purpose="retest", retest_of=run,
        )  # fmt: skip


def test_a_diagnosis_request_covers_a_test_set_of_up_to_1000_cases() -> None:
    """CR-ROUTING-EVAL-LIMIT-20261216: the diagnosis follows the test-set limit (was 50)."""
    from agent_platform_api.agent.failure_diagnosis_domain import PreparationEntry

    entries = tuple(PreparationEntry(case_index=index, code="prepared") for index in range(1000))
    request = AgentFailureDiagnosisRequest(
        idempotency_key="k", preparation=entries, case_indexes=tuple(range(60))
    )
    assert len(request.preparation) == 1000 and request.case_indexes == tuple(range(60))
    with pytest.raises(ValueError):
        PreparationEntry(case_index=1000, code="prepared")
