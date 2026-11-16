"""Synthetic protocol fixtures only: all DNS/socket entry points fail the test."""

import json
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from test_provider_boundary import configuration, reference
from test_provider_http import OfflineConnection, OfflineResponse, OfflineWire
from test_provider_http import wire as wire

from agent_platform_api.provider_boundary import (
    ProviderBoundaryError,
    ProviderOperatorConfiguration,
)
from agent_platform_api.provider_http import ProviderHttpClient


def configured() -> ProviderOperatorConfiguration:
    raw = configuration().model_dump()
    raw.update(
        protocol="deepseek-chat/1",
        endpoint="https://api.deepseek.com/chat/completions",
        max_cost_minor_units=10,
        max_output_bytes=10000,
        deepseek={
            "model": "deepseek-flash",
            "max_tokens": 1024,
            "input_minor_units_per_million": 2,
            "output_minor_units_per_million": 5,
            "price_reference": reference(88),
            "price_valid_until": datetime.now(UTC) + timedelta(days=1),
        },
    )
    return ProviderOperatorConfiguration.model_validate(raw)


def response() -> dict[str, Any]:
    return {
        "id": "offline-response",
        "object": "chat.completion",
        "created": 100,
        "model": "deepseek-flash",
        "system_fingerprint": "offline-fingerprint",
        "choices": [
            {
                "index": 0,
                "finish_reason": "stop",
                "logprobs": None,
                "message": {
                    "role": "assistant",
                    "content": json.dumps(
                        {
                            "matching_publication_ids": [],
                            "clarification": None,
                        }
                    ),
                },
            }
        ],
        "usage": {
            "prompt_tokens": 20,
            "completion_tokens": 10,
            "total_tokens": 30,
            "prompt_cache_hit_tokens": 5,
            "prompt_cache_miss_tokens": 15,
            "prompt_tokens_details": {"cached_tokens": 5},
            "completion_tokens_details": {"reasoning_tokens": 0},
        },
    }


@pytest.fixture
def deepseek(wire: OfflineWire, monkeypatch: pytest.MonkeyPatch) -> OfflineWire:
    wire.raw = json.dumps(response()).encode()
    monkeypatch.setattr(
        OfflineConnection,
        "getresponse",
        lambda self: OfflineResponse(self.wire, self.wire.raw),
    )
    return wire


def invoke(wire: OfflineWire, config: ProviderOperatorConfiguration | None = None) -> Any:
    config = configured() if config is None else config
    return ProviderHttpClient(config, wire.credential).generate(
        evidence=config.evidence,
        context_kind=config.allowed_context,
        context={"input": "fiction"},
        cancelled=lambda: wire.cancelled,
    )


def test_official_wire_has_only_required_context_without_private_governance_metadata(
    deepseek: OfflineWire,
) -> None:
    assert invoke(deepseek) == {"matching_publication_ids": [], "clarification": None}
    request = deepseek.requests[0]
    assert request["method"] == "POST" and request["path"] == "/chat/completions"
    assert deepseek.addresses == [("api.deepseek.com", 443, 2)]
    body = request["body"]
    assert set(body) == {"model", "messages", "thinking", "stream", "max_tokens", "response_format"}
    assert body["model"] == "deepseek-flash" and body["stream"] is False
    assert body["thinking"] == {"type": "disabled"}
    assert body["response_format"] == {"type": "json_object"}
    assert body["max_tokens"] == 1024
    assert "JSON" in body["messages"][0]["content"]
    assert "matching_publication_ids" in body["messages"][0]["content"]
    assert json.loads(body["messages"][1]["content"]) == {"input": "fiction"}
    assert request["headers"]["Authorization"] == "Bearer offline-synthetic-only"
    assert len(deepseek.credentials) == deepseek.closed == len(deepseek.requests) == 1


@pytest.mark.parametrize("fault", ["budget", "expired", "endpoint", "model", "options", "price"])
def test_invalid_configuration_or_insufficient_worst_case_budget_denies_before_secret(
    deepseek: OfflineWire,
    fault: str,
) -> None:
    config = configured()
    raw = config.model_dump()
    if fault == "budget":
        raw["max_cost_minor_units"] = 2
    elif fault == "expired":
        raw["deepseek"]["price_valid_until"] = datetime.now(UTC) - timedelta(seconds=1)
    elif fault == "endpoint":
        raw["endpoint"] = "https://different.invalid/chat/completions"
    elif fault == "model":
        raw["deepseek"]["model"] = "invalid model\n"
    elif fault == "options":
        raw["deepseek"] = None
    else:
        raw["deepseek"]["price_reference"]["version"] = "latest"
    # Bypass construction deliberately: the public client must revalidate caller objects.
    invalid = ProviderOperatorConfiguration.model_construct(**raw)
    with pytest.raises(ProviderBoundaryError) as error:
        ProviderHttpClient(invalid, deepseek.credential).generate(
            evidence=config.evidence,
            context_kind=config.allowed_context,
            context={},
        )
    assert not error.value.outcome_unknown
    assert not deepseek.credentials and not deepseek.addresses and not deepseek.requests


def test_exact_reviewed_model_is_sent_and_different_response_model_is_rejected(
    deepseek: OfflineWire,
) -> None:
    config = configured()
    assert config.deepseek is not None
    options = config.deepseek.model_copy(update={"model": "deepseek-reviewed-fixture"})
    config = config.model_copy(update={"deepseek": options})
    raw = response()
    raw["model"] = options.model
    deepseek.raw = json.dumps(raw).encode()
    client = ProviderHttpClient(config, deepseek.credential)
    client.generate(evidence=config.evidence, context_kind=config.allowed_context, context={})
    assert deepseek.requests[-1]["body"]["model"] == options.model
    raw["model"] = "different-returned-model"
    deepseek.raw = json.dumps(raw).encode()
    with pytest.raises(ProviderBoundaryError) as error:
        client.generate(evidence=config.evidence, context_kind=config.allowed_context, context={})
    assert error.value.outcome_unknown


@pytest.mark.parametrize(
    "finish", ["length", "tool_calls", "content_filter", "aborted", "insufficient_system_resource"]
)
def test_incomplete_output_never_becomes_business_success(
    deepseek: OfflineWire, finish: str
) -> None:
    raw = response()
    raw["choices"][0]["finish_reason"] = finish
    deepseek.raw = json.dumps(raw).encode()
    with pytest.raises(ProviderBoundaryError) as error:
        invoke(deepseek)
    assert error.value.outcome_unknown and len(deepseek.requests) == deepseek.closed == 1


@pytest.mark.parametrize(
    "fault",
    [
        "model",
        "choices",
        "usage_missing",
        "total",
        "cache",
        "cached_details",
        "reasoning",
        "negative",
        "boolean",
        "output_limit",
        "context_limit",
        "tool",
        "role",
        "reasoning_text",
        "invalid_json",
        "empty",
        "duplicate",
        "nan",
        "domain",
        "extra",
    ],
)
def test_unproven_supplier_response_is_redacted_unknown_without_retry(
    deepseek: OfflineWire,
    fault: str,
) -> None:
    raw = response()
    message = raw["choices"][0]["message"]
    usage = raw["usage"]
    if fault == "model":
        raw["model"] = "unselected-model"
    elif fault == "choices":
        raw["choices"].append(raw["choices"][0].copy())
    elif fault == "usage_missing":
        raw.pop("usage")
    elif fault == "total":
        usage["total_tokens"] = 29
    elif fault == "cache":
        usage["prompt_cache_miss_tokens"] = 14
    elif fault == "cached_details":
        usage["prompt_tokens_details"]["cached_tokens"] = 4
    elif fault == "reasoning":
        usage["completion_tokens_details"]["reasoning_tokens"] = 1
    elif fault == "negative":
        usage["completion_tokens"] = -1
    elif fault == "boolean":
        usage["completion_tokens"] = True
    elif fault == "output_limit":
        usage.update(completion_tokens=1025, total_tokens=1045)
    elif fault == "context_limit":
        usage.update(prompt_tokens=1048576, total_tokens=1048586, prompt_cache_miss_tokens=1048571)
    elif fault == "tool":
        message["tool_calls"] = [{"function": {"name": "execute"}}]
    elif fault == "role":
        message["role"] = "user"
    elif fault == "reasoning_text":
        message["reasoning_content"] = "must-not-leak"
    elif fault == "invalid_json":
        message["content"] = "must-not-leak"
    elif fault == "empty":
        message["content"] = ""
    elif fault == "duplicate":
        message["content"] = '{"clarification":null,"clarification":"x"}'
    elif fault == "nan":
        message["content"] = '{"value":NaN}'
    elif fault == "domain":
        message["content"] = '{"execute_business":true}'
    else:
        raw["secret"] = "must-not-leak"
    deepseek.raw = json.dumps(raw).encode()
    with pytest.raises(ProviderBoundaryError) as error:
        invoke(deepseek)
    assert error.value.outcome_unknown and len(deepseek.requests) == deepseek.closed == 1
    assert "must-not-leak" not in str(error.value)


@pytest.mark.parametrize(
    "fault", ["timeout", "cancel", "deadline", "redirect", "rate_limit", "oversize", "nonjson"]
)
def test_existing_transport_guards_apply_to_deepseek(deepseek: OfflineWire, fault: str) -> None:
    deepseek.fail_request = fault == "timeout"
    deepseek.cancel_on_eof = fault == "cancel"
    deepseek.advance_on_eof = fault == "deadline"
    if fault == "redirect":
        deepseek.status = 302
    if fault == "rate_limit":
        deepseek.status = 429
    if fault == "oversize":
        deepseek.raw = b"x" * 10001
    if fault == "nonjson":
        deepseek.media = "text/html"
    with pytest.raises(ProviderBoundaryError) as error:
        invoke(deepseek)
    assert error.value.outcome_unknown and len(deepseek.requests) == deepseek.closed == 1


def test_analyst_retains_its_own_closed_domain_output(deepseek: OfflineWire) -> None:
    raw_config = configured().model_dump()
    raw_config["evidence"].update(pool="platform_ai", task="business_modeling")
    raw_config["allowed_context"] = "analyst-context/1"
    config = ProviderOperatorConfiguration.model_validate(raw_config)
    raw = response()
    result = {"kind": "questions", "questions": ["Synthetic question?"]}
    raw["choices"][0]["message"]["content"] = json.dumps(result)
    deepseek.raw = json.dumps(raw).encode()
    assert invoke(deepseek, config) == result
    raw["choices"][0]["message"]["content"] = '{"kind":"create_global_role","name":"x"}'
    deepseek.raw = json.dumps(raw).encode()
    with pytest.raises(ProviderBoundaryError) as error:
        invoke(deepseek, config)
    assert error.value.outcome_unknown


def test_a_length_cut_answer_has_its_own_finite_code(deepseek: OfflineWire) -> None:
    cut = response()
    cut["choices"][0]["finish_reason"] = "length"
    cut["choices"][0]["message"]["content"] = '{"cases": [{"case_index": 0, "cla'
    deepseek.raw = json.dumps(cut).encode()
    with pytest.raises(ProviderBoundaryError, match="provider_output_truncated") as raised:
        invoke(deepseek)
    assert raised.value.outcome_unknown is True


def test_complete_but_not_json_content_has_its_own_finite_code(deepseek: OfflineWire) -> None:
    bad = response()
    bad["choices"][0]["message"]["content"] = "not json at all"
    deepseek.raw = json.dumps(bad).encode()
    with pytest.raises(ProviderBoundaryError, match="provider_output_not_json"):
        invoke(deepseek)


def test_json_that_misses_the_closed_schema_has_its_own_finite_code(deepseek: OfflineWire) -> None:
    wrong = response()
    wrong["choices"][0]["message"]["content"] = json.dumps({"unexpected": True})
    deepseek.raw = json.dumps(wrong).encode()
    with pytest.raises(ProviderBoundaryError, match="provider_output_schema_invalid"):
        invoke(deepseek)
