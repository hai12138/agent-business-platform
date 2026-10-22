"""Analyst development limits are technical bounds, not Agent budgets. No I/O."""

from dataclasses import replace
from typing import Any, cast
from uuid import UUID, uuid4

import pytest
from pydantic import ValidationError
from test_model_qualification import MemoryRuntime
from test_model_qualification import offline as offline
from test_model_qualification import runtime as runtime

from agent_platform_api.analyst.provider_service import ProviderAnalystService
from agent_platform_api.model_credentials.domain import CredentialError
from agent_platform_api.model_governance.domain import Limits, MetadataRecord, ModelCallSettings
from agent_platform_api.provider_boundary import (
    ANALYST_HISTORICAL_MAX_TOKENS,
    ANALYST_MAX_TOKENS,
    ProviderOperatorConfiguration,
)
from agent_platform_api.provider_execution.configuration_binding import ConfigurationBindings
from agent_platform_api.provider_execution.domain import ExecutionError

PROFILE = "business-analyst-max/1"


def test_analyst_profile_ignores_agent_settings_and_aggregate_money(
    runtime: MemoryRuntime, monkeypatch: pytest.MonkeyPatch
) -> None:
    case = runtime.case
    record = case.credential_repository.record
    case.credential_repository.record = record.model_copy(
        update={
            "configuration": record.configuration.model_copy(
                update={"call_settings": ModelCallSettings(timeout_seconds=1, max_output_tokens=1)}
            )
        }
    )
    checks = 0

    def full(_policy: object) -> None:
        nonlocal checks
        checks += 1
        raise CredentialError("connection_test_capacity_exceeded")

    monkeypatch.setattr(runtime, "_capacity", full)
    result = runtime.qualification(case.registry_id, case.actor, uuid4())
    assert result.runtime_eligible and result.analyst_execution_profile == PROFILE
    assert checks == 0
    conversation, turn = case.start_turn()
    _, admission, execution = runtime._analyst_candidate(
        case.registry_id,
        conversation.id,
        turn.id,
        case.actor,
        uuid4(),
        ProviderAnalystService(case.analyst.service, case.ledger),
    )
    configuration = admission.configuration
    assert configuration.execution_profile == PROFILE
    assert (
        configuration.timeout_seconds,
        configuration.max_input_bytes,
        configuration.max_output_bytes,
    ) == (600, 131072, 262144)
    assert configuration.deepseek is not None and configuration.deepseek.max_tokens == 65536
    assert ANALYST_MAX_TOKENS == 65536 and ANALYST_HISTORICAL_MAX_TOKENS == 32768
    assert configuration.max_cost_minor_units == admission.total_minor_units > 0
    assert admission.attempt_limit == 1
    execution._current(admission, case.actor, uuid4(), "analyst_job", conversation.business_id)
    with pytest.raises(ExecutionError, match="provider_workload_mismatch"):
        execution._current(admission, case.actor, uuid4(), "connection_test", None)
    with pytest.raises(CredentialError, match="connection_test_capacity_exceeded"):
        runtime.offer(case.registry_id, case.actor, uuid4())
    assert checks == 1 and runtime.wire.sent == 1


def test_legacy_configuration_roundtrip_and_probe_keep_their_bounds(runtime: MemoryRuntime) -> None:
    case = runtime.case
    legacy = next(iter(case.state.data["admissions"].values())).configuration
    payload = legacy.model_dump(mode="json")
    assert "execution_profile" not in payload
    assert ProviderOperatorConfiguration.model_validate(payload).model_dump(mode="json") == payload
    with pytest.raises(ValidationError):
        ProviderOperatorConfiguration.model_validate(payload | {"timeout_seconds": 600})


def test_agent_policy_limits_do_not_limit_analyst(runtime: MemoryRuntime) -> None:
    case = runtime.case
    selected = case.metadata.policy
    limits = Limits.model_validate({"max_output_tokens": 1})
    case.metadata.policy = selected.model_copy(
        update={"configuration": selected.configuration.model_copy(update={"limits": limits})}
    )
    result = runtime.qualification(case.registry_id, case.actor, uuid4())
    assert result.runtime_eligible and result.analyst_execution_profile == PROFILE


def test_internal_model_binding_does_not_enumerate_agent_policy_ceilings(
    runtime: MemoryRuntime, monkeypatch: pytest.MonkeyPatch
) -> None:
    case = runtime.case
    conversation, turn = case.start_turn()
    _, admission, execution = runtime._analyst_candidate(
        case.registry_id,
        conversation.id,
        turn.id,
        case.actor,
        uuid4(),
        ProviderAnalystService(case.analyst.service, case.ledger),
    )

    class Bindings:
        def read(self, identifier: UUID) -> MetadataRecord:
            assert identifier == case.metadata.policy.id
            return case.metadata.policy

    def forbidden(*_args: object, **_kwargs: object) -> None:
        raise AssertionError("Analyst must not enumerate published-Agent policy ceilings")

    monkeypatch.setattr(case.metadata, "ids", forbidden, raising=False)
    execution.configuration_bindings = cast(ConfigurationBindings, Bindings())
    execution._current(admission, case.actor, uuid4(), "analyst_job", conversation.business_id)
    assert runtime.wire.sent == 1


@pytest.mark.parametrize(
    "change",
    [
        {"timeout_seconds": 599},
        {"max_input_bytes": 4096},
        {"max_output_bytes": 8192},
        {"execution_profile": "unsupported"},
        {"allowed_context": "agent-context/1"},
    ],
)
def test_profile_bounds_are_not_caller_adjustable(
    runtime: MemoryRuntime, change: dict[str, object]
) -> None:
    case = runtime.case
    policy = runtime.current_policy
    offer = runtime._build_offer(
        case.registry_id, case.actor, uuid4(), policy, connection_test=False
    )
    admission = runtime._business_candidate(policy, offer, case.actor, uuid4())
    with pytest.raises(ValidationError):
        ProviderOperatorConfiguration.model_validate(admission.configuration.model_dump() | change)


def test_accounting_estimate_does_not_reuse_a_tiny_probe_budget(runtime: MemoryRuntime) -> None:
    runtime.current_policy = runtime.current_policy.model_copy(
        update={"max_cost_minor_units": 1, "total_minor_units": 1, "attempt_limit": 1}
    )
    case = runtime.case
    assert runtime.qualification(case.registry_id, case.actor, uuid4()).runtime_eligible
    policy = runtime.current_policy
    offer = runtime._build_offer(
        case.registry_id, case.actor, uuid4(), policy, connection_test=False
    )
    candidate = runtime._business_candidate(policy, offer, case.actor, uuid4())
    options = candidate.configuration.deepseek
    assert options is not None
    expected = (
        1048576 * options.input_minor_units_per_million
        + 65536 * options.output_minor_units_per_million
        + 999999
    ) // 1000000
    assert candidate.total_minor_units == candidate.configuration.max_cost_minor_units == expected
    assert expected > runtime.current_policy.total_minor_units


@pytest.mark.parametrize("mutation", ["disabled", "owner", "egress"])
def test_analyst_profile_keeps_security_and_egress(runtime: MemoryRuntime, mutation: str) -> None:
    case = runtime.case
    if mutation == "disabled":
        case.credential_repository.record = case.credential_repository.record.model_copy(
            update={"disabled": True}
        )
    elif mutation == "owner":
        binding = case.credential_repository.binding
        assert binding is not None
        case.credential_repository.binding = replace(binding, owner_id=uuid4())
    else:
        case.egress.rows = []
    try:
        observed = runtime.qualification(case.registry_id, case.actor, uuid4())
    except CredentialError as error:
        assert error.code in {"credential_denied", "credential_unavailable"}
    else:
        assert not observed.runtime_eligible
    assert runtime.wire.sent == 1


def analyst_configuration(runtime: MemoryRuntime) -> dict[str, Any]:
    case = runtime.case
    policy = runtime.current_policy
    offer = runtime._build_offer(
        case.registry_id, case.actor, uuid4(), policy, connection_test=False
    )
    admission = runtime._business_candidate(policy, offer, case.actor, uuid4())
    return admission.configuration.model_dump(mode="json")


@pytest.mark.parametrize("tokens", [32768, 65536])
def test_stored_analyst_admissions_with_either_approved_output_bound_stay_readable(
    runtime: MemoryRuntime, tokens: int
) -> None:
    # CR-DEMO-19: 32768 admissions recorded before the raise keep verifying unchanged.
    raw = analyst_configuration(runtime)
    raw["deepseek"]["max_tokens"] = tokens
    assert ProviderOperatorConfiguration.model_validate(raw).model_dump(mode="json") == raw


@pytest.mark.parametrize("tokens", [1, 32767, 32769, 65535, 65537, 131072])
def test_analyst_output_bound_admits_no_other_value(runtime: MemoryRuntime, tokens: int) -> None:
    raw = analyst_configuration(runtime)
    raw["deepseek"]["max_tokens"] = tokens
    with pytest.raises(ValidationError):
        ProviderOperatorConfiguration.model_validate(raw)
