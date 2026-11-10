"""Exact policies and real reservation boundary; synthetic transport, no supplier I/O."""

from dataclasses import replace
from typing import cast

import pytest
from test_agent_intent_provider import Case, Records
from test_agent_intent_provider import case as case
from test_model_qualification import offline as offline
from test_model_qualification import runtime as runtime

from agent_platform_api.agent.errors import AgentError
from agent_platform_api.agent.model_policy import AgentTestModelPolicies
from agent_platform_api.authorization.http import _route
from agent_platform_api.business.domain import ResourceReference
from agent_platform_api.model_governance.domain import (
    Limits,
    MetadataError,
    Money,
    PolicyConfiguration,
)
from agent_platform_api.model_governance.execution import resolve_policy
from agent_platform_api.provider_execution.domain import ExecutionError, ProviderAdmission
from agent_platform_api.provider_execution.governed_agent import GovernedAgentPolicyResolver
from agent_platform_api.provider_execution.policy_limits import (
    PolicyUsage,
    PolicyUsageRepository,
    check_limits,
    reserved_tokens,
)


def records_for(case: Case) -> Records:
    records = case.runtime.metadata
    assert isinstance(records, Records)
    return records


def candidate(case: Case) -> ProviderAdmission:
    return case.provider._candidate(case.scope, case.claim.trace_id)[1]


def test_exact_policy_inherits_and_never_selects_an_unbound_model(case: Case) -> None:
    records = records_for(case)
    parent = case.parent.configuration.model_copy(update={"limits": Limits(concurrency=3)})
    records.records[case.parent.id] = case.parent.model_copy(update={"configuration": parent})
    selected = resolve_policy(records, case.scope.agent_policy, "fast")
    assert selected.limits.concurrency == 3
    assert selected.model.resource_id == case.scope.registry_id
    assert len(selected.chain) == 2
    with pytest.raises(MetadataError, match="execution_task_unbound"):
        resolve_policy(records, case.scope.agent_policy, "reasoning")


@pytest.mark.parametrize("target", ["parent", "agent_policy"])
def test_current_disable_blocks_retained_revisions(case: Case, target: str) -> None:
    row = getattr(case, target)
    records_for(case).records[row.id] = row.model_copy(update={"disabled": True})
    with pytest.raises(MetadataError, match="unavailable"):
        resolve_policy(case.runtime.metadata, case.scope.agent_policy, "fast")


def test_selected_policy_revision_is_not_the_current_revision(case: Case) -> None:
    original = case.agent_policy
    # Repository returns selected historical content plus current lifecycle/revision metadata.
    records_for(case).records[original.id] = original.model_copy(update={"revision": 2})
    result = resolve_policy(case.runtime.metadata, case.scope.agent_policy, "fast")
    assert result.policy.reference.version == "1"
    with pytest.raises(MetadataError, match="revision_mismatch"):
        resolve_policy(
            case.runtime.metadata, ResourceReference(resource_id=original.id, version="2"), "fast"
        )


def test_current_model_change_requires_explicit_rebinding(case: Case) -> None:
    record = records_for(case).registry.record
    records_for(case).registry.record = record.model_copy(
        update={"revision": record.revision + 1}
    )
    with pytest.raises(MetadataError, match="model_revision_changed"):
        resolve_policy(case.runtime.metadata, case.scope.agent_policy, "fast")


@pytest.mark.parametrize(
    "limits,usage,code",
    [
        (Limits(concurrency=1), PolicyUsage(active=1), "concurrency"),
        (Limits(requests_per_minute=2), PolicyUsage(minute_requests=2), "request_rate"),
        (Limits(tokens_per_minute=1), PolicyUsage(), "token_rate"),
        (Limits(daily_tokens=1), PolicyUsage(), "daily_tokens"),
        (Limits(context_tokens=100), PolicyUsage(), "context_tokens"),
        (Limits(timeout_seconds=1), PolicyUsage(), "timeout"),
        (Limits(max_output_tokens=1), PolicyUsage(), "output_tokens"),
        (Limits(daily_money=Money(amount="0", currency="USD")), PolicyUsage(), "daily_money"),
        (Limits(monthly_money=Money(amount="0", currency="USD")), PolicyUsage(), "monthly_money"),
    ],
)
def test_configured_limits_reject_before_dispatch(
    case: Case, limits: Limits, usage: PolicyUsage, code: str
) -> None:
    with pytest.raises(ExecutionError, match="policy_limit_" + code):
        check_limits(limits, usage, candidate(case))
    assert not case.wire.contexts


def test_exact_money_boundary_including_unsettled_reservations(case: Case) -> None:
    admission = candidate(case)
    amount = str((admission.configuration.max_cost_minor_units + 100) / 100)
    limits = Limits(daily_money=Money(amount=amount, currency="USD"))
    check_limits(limits, PolicyUsage(daily_minor_units=100), admission)
    with pytest.raises(ExecutionError, match="daily_money"):
        check_limits(limits, PolicyUsage(daily_minor_units=101), admission)
    with pytest.raises(ExecutionError, match="currency_mismatch"):
        check_limits(limits, PolicyUsage(currencies=("CNY",)), admission)
    assert reserved_tokens(admission) > 1_000_000


class UsageDouble:
    def __init__(self) -> None:
        self.checked = 0
        self.denied = False

    def check(self, policy: object, admission: ProviderAdmission) -> None:
        self.checked += 1
        if self.denied:
            raise ExecutionError("policy_limit_concurrency")


def test_actual_provider_reservation_checks_limits_once_then_preserves_claim(case: Case) -> None:
    usage = UsageDouble()
    case.provider.policy_usage = cast(PolicyUsageRepository, usage)
    assert case.classify().matching_publication_ids
    assert usage.checked == 1 and len(case.wire.contexts) == 1
    with pytest.raises(ExecutionError, match="already_claimed"):
        case.classify()
    assert len(case.wire.contexts) == 1 and usage.checked == 1


def test_budget_rejection_creates_no_claim_and_resolves_no_credential(case: Case) -> None:
    usage = UsageDouble()
    usage.denied = True
    case.provider.policy_usage = cast(PolicyUsageRepository, usage)
    with pytest.raises(ExecutionError, match="policy_limit_concurrency"):
        case.classify()
    assert not case.wire.contexts
    assert case.runtime.case.ledger.claim(case.claim.id) is None


def test_selected_lower_output_and_timeout_are_in_actual_admission(case: Case) -> None:
    usage = UsageDouble()
    case.provider.policy_usage = cast(PolicyUsageRepository, usage)
    config = case.agent_policy.configuration.model_copy(
        update={
            "limits": Limits(timeout_seconds=3, max_output_tokens=64),
        }
    )
    records_for(case).records[case.agent_policy.id] = case.agent_policy.model_copy(
        update={"configuration": config}
    )
    admission = candidate(case)
    assert admission.configuration.timeout_seconds == 3
    assert admission.configuration.deepseek is not None
    assert admission.configuration.deepseek.max_tokens == 64


def test_resolver_survives_knowledge_composition_and_rejects_other_policy(case: Case) -> None:
    resolver = GovernedAgentPolicyResolver(lambda: case.runtime)
    policies = AgentTestModelPolicies((), resolver=resolver).with_knowledge(None)
    assert (
        policies.resolve(
            case.scope.agent_policy,
            pool="agent_runtime",
            task="intent_classification",
            environment="TEST",
        ).evidence.policy
        == case.scope.agent_policy
    )
    with pytest.raises(AgentError, match="agent_model_policy_scope_mismatch"):
        resolver(ResourceReference(resource_id=case.parent.id, version="1"))


def test_parent_and_child_are_both_checked(case: Case) -> None:
    class Reader(PolicyUsageRepository):
        def usage(self, policy_id: object, now: object = None) -> PolicyUsage:
            return PolicyUsage(active=1 if policy_id == case.parent.id else 0)

    effective = resolve_policy(case.runtime.metadata, case.scope.agent_policy, "fast")
    assert effective.parent is not None
    parent = replace(
        effective.parent,
        configuration=effective.parent.configuration.model_copy(
            update={"limits": Limits(concurrency=1)}
        ),
    )
    with pytest.raises(ExecutionError, match="concurrency"):
        Reader("unused").check(replace(effective, parent=parent), candidate(case))


def test_execution_projection_only_admits_finite_read_route() -> None:
    path = "/v1/model-policies/00000000-0000-4000-8000-000000000001/revisions/1/execution"
    assert _route("GET", path, b"").operation is None
    assert _route("POST", path, b"{}").operation is not None
    assert _route("GET", path.replace("/1/", "/latest/"), b"").operation is not None


def test_execution_read_reports_unbound_scope_without_losing_usage(
    case: Case,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from collections.abc import Iterator
    from contextlib import contextmanager
    from unittest.mock import Mock

    from agent_platform_api.agent.errors import AgentError
    from agent_platform_api.model_governance import execution_read as reads

    connection = Mock()
    connection.execute.return_value.fetchall.return_value = []

    @contextmanager
    def connect(*args: object, **kwargs: object) -> Iterator[Mock]:
        yield connection

    def unbound(reference: ResourceReference) -> bool:
        raise AgentError("agent_model_policy_scope_mismatch")

    monkeypatch.setattr(reads, "platform_connection", connect)
    monkeypatch.setattr(PolicyUsageRepository, "usage", lambda *args: PolicyUsage())
    assert isinstance(case.agent_policy.configuration, PolicyConfiguration)
    result = reads.execution_read(
        "unused",
        case.runtime.metadata,
        case.scope.agent_policy,
        case.agent_policy.configuration,
        unbound,
    )
    assert result.routes[0].state == "unavailable"
    assert result.routes[0].reason == "agent_model_policy_scope_mismatch"
    assert result.calls == () and result.usage["active"] == 0
    assert not case.wire.contexts
