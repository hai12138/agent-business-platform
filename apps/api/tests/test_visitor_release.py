"""Public link channels: visitor audience binds public, eligible entries; only visitors enter."""

from __future__ import annotations

from uuid import uuid4

import pytest
from test_release_governance import Scenario, base

from agent_platform_api.authorization.domain import Subject, SubjectKind
from agent_platform_api.authorization.errors import AccessDeniedError
from agent_platform_api.release_governance.domain import (
    BindChannel,
    BrowserSettings,
    ChannelConfiguration,
    CreateChannel,
    Lifecycle,
    ReleaseError,
)
from agent_platform_api.visitor.scope import VisitorGrant, visitor_scope


def public_scenario(public: bool = True) -> Scenario:
    scenario = Scenario()
    policy = scenario.source.configuration.policy.model_copy(update={"public_visitor": public})
    configuration = scenario.source.configuration.model_copy(update={"policy": policy})
    scenario.source = scenario.source.model_copy(update={"configuration": configuration})
    scenario.sources.source = scenario.source
    return scenario


def visitor_channel(scenario: Scenario) -> object:
    receipt = scenario.run(
        "channel_create",
        CreateChannel(
            **base(),
            agent_id=scenario.source.version.agent_id,
            environment="TEST",
            configuration=ChannelConfiguration(
                name="公开链接", settings=BrowserSettings(kind="h5", audience="visitor")
            ),
        ),
    )
    scenario.run("channel_verify", Lifecycle(**base(), expected_revision=1), receipt.result_id)
    return scenario.repo.channel(receipt.result_id)


def bind(scenario: Scenario, channel: object) -> None:
    deployment = scenario.publish()
    scenario.run(
        "channel_bind",
        BindChannel(
            **base(),
            expected_revision=2,
            deployment_id=deployment.result_id,
            expected_deployment_revision=1,
        ),
        channel.id,  # type: ignore[attr-defined]
    )


def test_visitor_channel_binds_only_a_public_eligible_entry() -> None:
    scenario = public_scenario(public=True)
    scenario.service.visitor_policy = lambda version: "agent_public_business"
    channel = visitor_channel(scenario)
    with pytest.raises(ReleaseError, match="release_visitor_ineligible"):
        bind(scenario, channel)
    scenario.service.visitor_policy = None
    with pytest.raises(ReleaseError, match="release_visitor_ineligible"):
        bind(scenario, channel)
    scenario.service.visitor_policy = lambda version: None
    bind(scenario, channel)
    assert scenario.repo.channel(channel.id).enabled  # type: ignore[attr-defined]
    private = public_scenario(public=False)
    private.service.visitor_policy = lambda version: None
    with pytest.raises(ReleaseError, match="release_visitor_ineligible"):
        bind(private, visitor_channel(private))


def test_only_the_visitors_own_link_admits_and_people_never_use_a_public_link() -> None:
    scenario = public_scenario()
    scenario.service.visitor_policy = lambda version: None
    channel = visitor_channel(scenario)
    bind(scenario, channel)
    configuration = scenario.source.configuration
    system = Subject(id=uuid4(), kind=SubjectKind.HUMAN)
    with visitor_scope(VisitorGrant(uuid4(), system.id, channel.id)):  # type: ignore[attr-defined]
        scenario.service.require_new_entry(configuration, "h5", system, uuid4())
        with pytest.raises(AccessDeniedError):  # the h5 slot is the visitor channel; web has none
            scenario.service.require_new_entry(configuration, "web", system, uuid4())
    with visitor_scope(VisitorGrant(uuid4(), system.id, uuid4())):  # another link
        with pytest.raises(AccessDeniedError):
            scenario.service.require_new_entry(configuration, "h5", system, uuid4())
    with pytest.raises(AccessDeniedError):  # a person (or the system user without a grant)
        scenario.service.require_new_entry(configuration, "h5", scenario.actor, uuid4())
    # disabling the link stops new conversations at once
    deployment_id = scenario.repo.channel(channel.id).deployment_id  # type: ignore[attr-defined]
    assert deployment_id is not None
    scenario.run(
        "disable",
        Lifecycle(**base(), expected_revision=scenario.repo.deployment(deployment_id).revision),
        deployment_id,
    )
    with visitor_scope(VisitorGrant(uuid4(), system.id, channel.id)):  # type: ignore[attr-defined]
        with pytest.raises(AccessDeniedError):
            scenario.service.require_new_entry(configuration, "h5", system, uuid4())
