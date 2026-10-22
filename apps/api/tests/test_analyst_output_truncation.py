"""CR-DEMO-19 C: a complete, metered max_tokens receipt is a platform truncation verdict.

Real worker/execution/DSH-receipt mapping with a synthetic DSH exchange; no subprocess,
network, database or model text. Every other incomplete or unproven receipt stays unknown.
"""

import hashlib
import json
from pathlib import Path
from typing import Any, cast

import pytest
from dsh_integration_support import CountingTransport, IntegrationCase
from pydantic import JsonValue

from agent_platform_api.analyst.domain import AnalystError
from agent_platform_api.analyst.provider_service import ProviderAnalystService
from agent_platform_api.analyst.provider_worker import ProviderAnalystWorker
from agent_platform_api.business.version import snapshot_hash
from agent_platform_api.provider_boundary import ProviderOperatorConfiguration
from agent_platform_api.provider_execution import dsh_offline
from agent_platform_api.provider_execution.domain import ProviderResultRejected

CANARY = "synthetic-truncated-model-text-must-not-be-retained"


def adapter(tmp_path: Path) -> dsh_offline.DshOfflineExecutionTransport:
    bundle = tmp_path / "bundle.mjs"
    bundle.write_bytes(b"synthetic bundle bytes; never executed")
    return dsh_offline.DshOfflineExecutionTransport(
        node=tmp_path / "node",
        runner=tmp_path / "runner.mjs",
        bundle=bundle,
        bundle_sha256=hashlib.sha256(bundle.read_bytes()).hexdigest(),
        python=tmp_path / "python",
        index_root=tmp_path / "index",
        fixture={},
        allowed_credential="synthetic-truncation-only",
    )


def receipt(request: dict[str, JsonValue], **changes: Any) -> dict[str, JsonValue]:
    value: dict[str, Any] = {
        "contract": request["contract"],
        "execution_id": request["execution_id"],
        "source_id": request["source_id"],
        "purpose": request["purpose"],
        "snapshot_hash": snapshot_hash(cast(dict[str, object], request["snapshot"])),
        "evidence_kind": "synthetic_transport",
        "dispatch_count": 1,
        "transport_state": "complete",
        "content_state": "invalid",
        "usage_state": "reported",
        "finish_reason": "max_tokens",
        "error": {"stage": "content", "code": "invalid_content", "http_status": None},
        "output": None,
        "output_hash": None,
        "usage": {
            "input_uncached_tokens": 40,
            "cache_read_tokens": 10,
            "output_tokens": 65536,
            "total_tokens": 65586,
            "reasoning_tokens": 60000,
        },
    }
    for key, item in changes.items():
        if item is DROP:
            value.pop(key)
        else:
            value[key] = item
    return value


DROP = object()


def retained(case: IntegrationCase) -> str:
    """Every stored platform row, so a leak of model text anywhere is visible."""
    return json.dumps(
        {
            name: [repr(value) for value in rows.values()] if isinstance(rows, dict) else repr(rows)
            for name, rows in case.state.data.items()
        },
        default=str,
    )


def run(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, **changes: Any) -> tuple[Any, ...]:
    case = IntegrationCase()
    conversation, turn = case.start_turn()
    service = ProviderAnalystService(case.analyst.service, case.ledger)
    admission = case.admission(service.context(conversation, turn.id))
    raw = admission.configuration.model_dump(mode="json")
    raw.update(
        execution_profile="business-analyst-max/1",
        timeout_seconds=600,
        max_input_bytes=131072,
        max_output_bytes=262144,
        max_cost_minor_units=1000,
    )
    raw["deepseek"]["max_tokens"] = 65536
    admission = admission.model_copy(
        update={
            "configuration": ProviderOperatorConfiguration.model_validate(raw),
            "total_minor_units": 1000,
        }
    )
    case.state.data["admissions"][admission.id] = admission
    inner = adapter(tmp_path)

    def exchange(request: dict[str, JsonValue], *_args: object, **_kwargs: object) -> Any:
        inner.sent += 1
        inner.cleanup_status = "natural_exit"
        value = receipt(request, **changes)
        return value | {"extra": CANARY} if changes.get("extra") else value

    monkeypatch.setattr(inner, "_exchange", exchange)
    transport = CountingTransport(inner)
    worker = ProviderAnalystWorker(
        service,
        case.access,
        case.execution(admission, transport),
        admissions={turn.id: admission.id},
    )
    try:
        worker.run(conversation.id, turn.id)
        raised = None
    except ProviderResultRejected as error:
        raised = str(error)
    except AnalystError as error:
        raised = str(error)
    completed = case.analyst.repository.turn(conversation.id, turn.id)
    completion = next(iter(case.state.data["completions"].values()))
    messages = case.analyst.repository.messages(conversation.id)
    return case, completed, completion, messages, transport, raised


def test_complete_metered_max_tokens_receipt_fails_the_turn_as_truncated(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    case, completed, completion, messages, transport, raised = run(tmp_path, monkeypatch)
    assert raised is None
    assert completed.status == "failed" and completed.failure is not None
    assert completed.failure.code == "analyst_output_truncated"
    assert completed.failure.problems == ()
    assert completed.proposal_id is None and completed.questions == ()
    assert completion.status == "passed" and completion.diagnostic_code is None
    assert (completion.input_tokens, completion.output_tokens) == (50, 65536)
    assert completion.cost_minor_units is not None and completion.cost_minor_units > 0
    assert transport.calls == transport.inner.sent == 1
    assert len(case.state.data["claims"]) == len(case.state.data["completions"]) == 1
    assert messages[-1].role == "assistant"
    assert messages[-1].text.startswith("本轮输出超过长度上限，未产生提案")
    assert "（analyst_output_truncated）" in messages[-1].text
    assert "请简化业务描述" in messages[-1].text
    assert case.modeling.get(completed.business_id).revision == 1
    assert CANARY not in retained(case)


@pytest.mark.parametrize(
    "changes",
    [
        {"finish_reason": "stop"},
        {"finish_reason": "length"},
        {"finish_reason": None},
        {"transport_state": "unknown"},
        {"usage_state": "unavailable"},
        {"usage": DROP},
        {"content_state": "not_checked"},
        {"error": {"stage": "stream", "code": "incomplete_response", "http_status": None}},
        {"error": {"stage": "usage", "code": "usage_invalid", "http_status": None}},
        {"output": CANARY},
        {
            "usage": {
                "input_uncached_tokens": 1,
                "cache_read_tokens": 0,
                "output_tokens": 65537,
                "total_tokens": 65538,
            }
        },
        {
            "usage": {
                "input_uncached_tokens": 1,
                "cache_read_tokens": 0,
                "output_tokens": 2,
                "total_tokens": 9,
            }
        },
        {"snapshot_hash": "0" * 64},
    ],
)
def test_every_other_incomplete_or_unproven_receipt_stays_unknown(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, changes: dict[str, Any]
) -> None:
    case, completed, completion, _messages, transport, raised = run(
        tmp_path, monkeypatch, **changes
    )
    # The original boundary: an unproven call stays an unknown, cancellable generating Turn.
    assert raised == "provider_call_unknown"
    assert completion.status == "unknown"
    assert completed.status == "generating" and completed.failure is None
    assert transport.calls == transport.inner.sent == 1
    assert CANARY not in retained(case)


def test_unsent_complete_receipt_keeps_the_original_failed_generation(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Zero dispatches is not a metered call; the original non-unknown mapping is unchanged.
    case, completed, completion, _messages, transport, raised = run(
        tmp_path, monkeypatch, dispatch_count=0
    )
    assert raised == "analyst_generation_failed"
    assert completion.status == "blocked" and completed.status == "failed"
    assert completed.failure is None
    assert CANARY not in retained(case)


@pytest.mark.parametrize("profile", [None])
def test_non_maximum_profiles_never_get_a_truncation_verdict(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, profile: None
) -> None:
    # The verdict is limited to business-analyst-max/1; other Analyst admissions keep unknown.
    case = IntegrationCase()
    conversation, turn = case.start_turn()
    service = ProviderAnalystService(case.analyst.service, case.ledger)
    admission = case.admission(service.context(conversation, turn.id))
    assert admission.configuration.execution_profile is profile
    inner = adapter(tmp_path)

    def exchange(request: dict[str, JsonValue], *_args: object, **_kwargs: object) -> Any:
        inner.sent += 1
        inner.cleanup_status = "natural_exit"
        value = receipt(request)
        value["usage"] = {
            "input_uncached_tokens": 4,
            "cache_read_tokens": 0,
            "output_tokens": 1024,
            "total_tokens": 1028,
        }
        return value

    monkeypatch.setattr(inner, "_exchange", exchange)
    worker = ProviderAnalystWorker(
        service,
        case.access,
        case.execution(admission, CountingTransport(inner)),
        admissions={turn.id: admission.id},
    )
    with pytest.raises(ProviderResultRejected, match="^provider_call_unknown$"):
        worker.run(conversation.id, turn.id)
    completion = next(iter(case.state.data["completions"].values()))
    assert completion.status == "unknown"
    assert case.analyst.repository.turn(conversation.id, turn.id).status == "generating"
