"""Exact policies and real reservation boundary; synthetic transport, no supplier I/O."""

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


class UsageDouble:
    """A usage reader that would have denied every call under the former limit checks."""

    def __init__(self) -> None:
        self.checked = 0

    def check(self, policy: object, admission: ProviderAdmission) -> None:  # pragma: no cover
        self.checked += 1
        raise ExecutionError("policy_limit_concurrency")


def test_policy_limits_are_no_longer_enforced(case: Case) -> None:
    usage = UsageDouble()
    case.provider.policy_usage = cast(PolicyUsageRepository, usage)
    assert case.classify().matching_publication_ids
    assert usage.checked == 0 and len(case.wire.contexts) == 1
    with pytest.raises(ExecutionError, match="already_claimed"):
        case.classify()
    assert len(case.wire.contexts) == 1


def test_configured_limits_neither_clamp_nor_reject(case: Case) -> None:
    config = case.agent_policy.configuration.model_copy(
        update={
            "limits": Limits(
                concurrency=1,
                timeout_seconds=3,
                max_output_tokens=64,
                context_tokens=100,
                daily_money=Money(amount="0", currency="USD"),
            ),
        }
    )
    records_for(case).records[case.agent_policy.id] = case.agent_policy.model_copy(
        update={"configuration": config}
    )
    admission = candidate(case)
    assert admission.configuration.timeout_seconds != 3
    assert admission.configuration.deepseek is not None
    assert admission.configuration.deepseek.max_tokens is None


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
