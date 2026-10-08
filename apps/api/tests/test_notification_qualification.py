"""Finite profile admission against actual published PostgreSQL dependencies.

These tests qualify the adapter boundary, not activation/Flowable execution.
"""

from dataclasses import dataclass, replace
from datetime import UTC, datetime
from typing import Any
from uuid import uuid4

import pytest
from test_access_http import access_request, bearer
from test_access_http import secured as secured
from test_access_postgres import DSN
from test_access_postgres import database as database
from test_business_postgres import modeling_database as modeling_database
from test_business_v5_contract import AllResolvedSyntheticCatalog
from test_channel_domain import configuration as channel_configuration
from test_channel_modeling_catalog import channel_database as channel_database
from test_plugin_http import Scenario
from test_plugin_http import scenario as scenario
from test_runtime_blueprint_contract import runtime_blueprint_payload
from test_runtime_postgres import runtime_database as runtime_database

from agent_platform_api.authorization.domain import Subject, SubjectKind
from agent_platform_api.business.domain import Blueprint, ResourceKind
from agent_platform_api.business.proposals import Interview
from agent_platform_api.business.readiness import evaluate
from agent_platform_api.business.resources import ResourceResolver, UnavailableResourceCatalog
from agent_platform_api.business.service import ModelingService
from agent_platform_api.notification_channels.domain import (
    CreateChannel,
    DisableChannel,
    PublishChannel,
)
from agent_platform_api.notification_channels.service import ChannelService
from agent_platform_api.persistence.business_repository import PostgresBusinessRepository
from agent_platform_api.persistence.business_resources import PostgresModelingResourceCatalog
from agent_platform_api.persistence.channel_repository import PostgresChannelRepository
from agent_platform_api.persistence.runtime_repository import PostgresRuntimeRepository
from agent_platform_api.plugin_runtime.qualification import (
    NotificationQualification,
    NotificationQualificationError,
)
from agent_platform_api.plugins.domain import (
    CreateManifest,
    DisableManifest,
    ManifestConfiguration,
    PublishManifest,
    UpdateManifest,
)
from agent_platform_api.runtime.compiler import DeploymentNotReady, compile_workflow
from agent_platform_api.runtime.domain import BusinessStart, RuntimeConflict
from agent_platform_api.runtime.service import RuntimeService

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(DSN is None, reason="isolated DB required"),
]


@dataclass
class Qualified:
    scenario: Scenario
    blueprint: Blueprint
    qualifier: NotificationQualification
    channels: ChannelService


@pytest.fixture
def qualified(scenario: Scenario, channel_database: str) -> Qualified:
    scenario.grant(
        scenario.rules
        + tuple(
            replace(p, id=uuid4(), resource_type="notification_channel") for p in scenario.rules
        )
    )
    subject = Subject(scenario.secured.reader_id, SubjectKind.HUMAN)
    channels = ChannelService(PostgresChannelRepository(channel_database), scenario.secured.access)
    channel = channels.command(
        "create",
        CreateChannel(
            configuration=channel_configuration(), reason="Test", idempotency_key=uuid4()
        ),
        subject,
        uuid4(),
    )
    channels.command(
        "publish",
        PublishChannel(expected_revision=1, reason="Test", idempotency_key=uuid4()),
        subject,
        uuid4(),
        channel.channel_id,
    )
    manifest = scenario.service.command(
        "create",
        CreateManifest(
            configuration=ManifestConfiguration.model_validate(
                {
                    "name": "Task terminal local notification",
                    "mechanism": "notification",
                    "environment": "TEST",
                    "timer_semantics": "none",
                    "parameters": [
                        {"name": "event", "kind": "text", "max_length": 100},
                        {"name": "recipient", "kind": "text", "max_length": 100},
                    ],
                }
            ),
            reason="Test",
            idempotency_key=uuid4(),
        ),
        subject,
        uuid4(),
    )
    scenario.service.command(
        "publish",
        PublishManifest(expected_revision=1, reason="Test", idempotency_key=uuid4()),
        subject,
        uuid4(),
        manifest.manifest_id,
    )
    machine = scenario.secured.identities.create_service_identity(name="Explicit local worker")
    resource = PostgresModelingResourceCatalog(channel_database).get(
        ResourceKind.SERVICE, machine.id
    )
    assert resource
    data = runtime_blueprint_payload()
    requirement, role = uuid4(), uuid4()
    data["requirements"] = [
        {
            "id": str(requirement),
            "kind": "business_role",
            "description": "Reviewer",
            "source_node_id": "review",
            "confirmed": True,
        }
    ]
    data["bindings"] = [
        {
            "requirement_id": str(requirement),
            "confirmed_by": str(scenario.secured.reader_id),
            "confirmed_at": datetime.now(UTC).isoformat(),
            "reference": {"resource_id": str(role), "version": "1"},
        }
    ]
    data["schema_version"] = "5"
    data["plugin_runtime"] = {
        "bindings": [
            {
                "id": str(uuid4()),
                "node_id": "review",
                "mechanism": "notification",
                "manifest": {"resource_id": str(manifest.manifest_id), "version": "2"},
                "channel": {"resource_id": str(channel.channel_id), "version": "2"},
                "service_identity": {"resource_id": str(machine.id), "version": resource.version},
                "parameters": [
                    {"name": "event", "value": "task.completed"},
                    {"name": "recipient", "value": "applicant"},
                ],
            }
        ]
    }
    return Qualified(
        scenario,
        Blueprint.model_validate(data),
        NotificationQualification(channel_database),
        channels,
    )


def test_actual_exact_profile_never_overrides_other_readiness_gates(qualified: Qualified) -> None:
    q, blueprint = qualified.qualifier, qualified.blueprint
    assert len(q.resolve(blueprint)) == 1
    metadata = ResourceResolver(AllResolvedSyntheticCatalog())
    assert not evaluate(blueprint, metadata).test_ready
    ready = evaluate(blueprint, metadata, q)
    assert ready.test_ready and ready.evidence_origin == "synthetic"
    missing = evaluate(blueprint, ResourceResolver(UnavailableResourceCatalog()), q)
    assert not missing.test_ready
    assert (
        next(f for f in missing.facts if f.key == "plugin_runtime/qualification").state == "Ready"
    )
    assert compile_workflow(blueprint, "qualifiedProfile", q).process_key == "qualifiedProfile"
    with pytest.raises(DeploymentNotReady):
        compile_workflow(blueprint, "noInstalledProfile")


@pytest.mark.parametrize(
    "kind", ["calendar", "plugin", "data_egress_policy", "channel", "service_identity"]
)
def test_declared_manifest_dependencies_are_not_silently_ignored(
    qualified: Qualified, kind: str
) -> None:
    resolved = qualified.qualifier.resolve(qualified.blueprint)[0]
    config = resolved.manifest.configuration.model_dump(mode="json")
    config["dependencies"] = [
        {"kind": kind, "reference": {"resource_id": str(uuid4()), "version": "1"}}
    ]
    subject = Subject(qualified.scenario.secured.reader_id, SubjectKind.HUMAN)
    service = qualified.scenario.service
    service.command(
        "update",
        UpdateManifest(
            configuration=ManifestConfiguration.model_validate(config),
            expected_revision=2,
            reason="Explicit dependency",
            idempotency_key=uuid4(),
        ),
        subject,
        uuid4(),
        resolved.manifest.id,
    )
    service.command(
        "publish",
        PublishManifest(expected_revision=3, reason="Publish dependency", idempotency_key=uuid4()),
        subject,
        uuid4(),
        resolved.manifest.id,
    )
    data = qualified.blueprint.model_dump(mode="json")
    data["plugin_runtime"]["bindings"][0]["manifest"]["version"] = "4"
    with pytest.raises(NotificationQualificationError, match="manifest_dependency_unqualified"):
        qualified.qualifier.resolve(Blueprint.model_validate(data))
    # Publishing another version never mutates the original exact profile.
    assert qualified.qualifier.resolve(qualified.blueprint) == (resolved,)


def test_disabled_or_new_service_version_requires_explicit_rebinding(qualified: Qualified) -> None:
    from agent_platform_api.identity.domain import LifecycleStatus

    resolved = qualified.qualifier.resolve(qualified.blueprint)[0]
    identities = qualified.scenario.secured.identities
    identities.set_service_identity_status(
        resolved.binding.service_identity.resource_id, LifecycleStatus.DISABLED
    )
    with pytest.raises(NotificationQualificationError, match="exact_current_service_required"):
        qualified.qualifier.resolve(qualified.blueprint)
    identities.set_service_identity_status(
        resolved.binding.service_identity.resource_id, LifecycleStatus.ENABLED
    )
    with pytest.raises(NotificationQualificationError, match="exact_current_service_required"):
        qualified.qualifier.resolve(qualified.blueprint)


@pytest.mark.parametrize(
    "change",
    [
        "calendar",
        "sla",
        "schedule",
        "event_start",
        "legacy_plugin",
        "legacy_notification",
        "wrong_event",
        "wrong_recipient",
        "extra_parameter",
        "no_channel",
        "no_node",
        "empty",
        "service_version",
        "channel_version",
        "manifest_version",
    ],
)
def test_unqualified_mechanisms_and_exact_dependencies_reject(
    qualified: Qualified, change: str
) -> None:
    data: dict[str, Any] = qualified.blueprint.model_dump(mode="json")
    binding = data["plugin_runtime"]["bindings"][0]
    ref = {"resource_id": str(uuid4()), "version": "1"}
    if change == "calendar":
        binding["calendar"] = ref
    elif change == "sla":
        data["configuration"]["sla"] = [{"node_id": "review", "deadline_minutes": 30}]
    elif change in ("schedule", "event_start"):
        data["configuration"]["triggers"] = (
            [{"kind": "schedule", "name": "Scheduled", "schedule": "0 0 * * *"}]
            if change == "schedule"
            else [{"kind": "event", "name": "Event", "event_name": "task.completed"}]
        )
    elif change == "legacy_plugin":
        data["configuration"]["plugins"] = [{"plugin": ref}]
    elif change == "legacy_notification":
        data["configuration"]["notifications"] = [
            {"event_name": "task.completed", "channel": ref, "message": "legacy"}
        ]
    elif change == "wrong_event":
        binding["parameters"][0]["value"] = "workflow.completed"
    elif change == "wrong_recipient":
        binding["parameters"][1]["value"] = "everyone"
    elif change == "extra_parameter":
        binding["parameters"].append({"name": "message", "value": "not admitted"})
    elif change == "no_channel":
        binding["channel"] = None
    elif change == "no_node":
        binding["node_id"] = None
    elif change == "empty":
        data["plugin_runtime"]["bindings"] = []
    else:
        binding[
            {
                "service_version": "service_identity",
                "channel_version": "channel",
                "manifest_version": "manifest",
            }[change]
        ]["version"] = "1"
    changed = Blueprint.model_validate(data)
    assert not all(f.qualified for f in qualified.qualifier.facts(changed))
    with pytest.raises(NotificationQualificationError):
        qualified.qualifier.resolve(changed)
    with pytest.raises(DeploymentNotReady):
        compile_workflow(changed, "rejectedProfile", qualified.qualifier)


@pytest.mark.parametrize("dependency", ["manifest", "channel"])
def test_disable_rechecks_before_deploy_replay_and_dispatch(
    qualified: Qualified, runtime_database: str, dependency: str
) -> None:
    from typing import cast

    from agent_platform_api.runtime.authorization import RuntimeAuthorization
    from agent_platform_api.runtime.dispatch import RuntimeDispatcher
    from agent_platform_api.runtime.engine import WorkflowEnginePort

    s, q = qualified.scenario, qualified.qualifier
    versions = PostgresBusinessRepository(runtime_database)
    modeling = ModelingService(
        versions, catalog=AllResolvedSyntheticCatalog(), plugin_qualification=q
    )
    data = qualified.blueprint.model_dump(mode="json")
    config = data.pop("plugin_runtime")
    data.update(schema_version="4", requirements=[], bindings=[])
    data["workflow"]["nodes"][-1]["role_need"] = "Reviewer"
    business = modeling.create(
        Blueprint.model_validate(data), actor_id=s.secured.reader_id, trace_id=uuid4()
    )
    proposal = modeling.propose(
        business.id,
        1,
        Interview.model_validate(
            {
                "statement": "Explicit non Calendar profile",
                "operations": [{"kind": "set_plugin_runtime", "value": config}],
            }
        ),
        actor_id=s.secured.reader_id,
        trace_id=uuid4(),
    )
    current = modeling.confirm(
        business.id, proposal.id, 1, actor_id=s.secured.reader_id, trace_id=uuid4()
    )
    for requirement in current.blueprint.requirements:
        current = modeling.bind(
            business.id,
            current.revision,
            requirement.id,
            uuid4(),
            "1",
            actor_id=s.secured.reader_id,
            trace_id=uuid4(),
        )
    version = modeling.freeze(
        business.id, current.revision, actor_id=s.secured.reader_id, trace_id=uuid4()
    )
    repo = PostgresRuntimeRepository(runtime_database)
    runtime = RuntimeService(repo, versions, plugin_qualification=q)
    receipt = runtime.deploy(
        business.id, version.id, actor_id=s.secured.reader_id, key="exact-deploy", trace_id=uuid4()
    )
    # No activation adapter: even a qualified definition cannot dispatch or start.
    auth = s.secured.access
    dispatcher = RuntimeDispatcher(
        repo,
        cast(WorkflowEnginePort, object()),
        RuntimeAuthorization(auth.repository, auth.directory, auth.authorization),
    )
    assert dispatcher.dispatch(receipt.id).error_code == "access_denied"
    with pytest.raises(RuntimeConflict, match="plugin_runtime_activation_required"):
        runtime.start(
            BusinessStart(
                deployment_id=receipt.target_id, source="api", idempotency_key="no-activation"
            ),
            actor_id=s.secured.reader_id,
            trace_id=uuid4(),
        )
    assert qualified.blueprint.plugin_runtime
    binding = qualified.blueprint.plugin_runtime.bindings[0]
    subject = Subject(s.secured.reader_id, SubjectKind.HUMAN)
    if dependency == "manifest":
        s.service.command(
            "disable",
            DisableManifest(
                expected_revision=2, disabled=True, reason="Stop", idempotency_key=uuid4()
            ),
            subject,
            uuid4(),
            binding.manifest.resource_id,
        )
    else:
        assert binding.channel
        qualified.channels.command(
            "disable",
            DisableChannel(
                expected_revision=2, disabled=True, reason="Stop", idempotency_key=uuid4()
            ),
            subject,
            uuid4(),
            binding.channel.resource_id,
        )
    for key in ("exact-deploy", "new-deploy"):
        with pytest.raises(DeploymentNotReady):
            runtime.deploy(
                business.id, version.id, actor_id=s.secured.reader_id, key=key, trace_id=uuid4()
            )
    # Exercise the real HTTP handler: current dependency denial must not become a 500.
    s.grant(
        s.rules
        + (replace(s.rules[0], id=uuid4(), action="deploy", resource_type="workflow_deployment"),)
    )
    s.secured.app.state.runtime_service = runtime
    for key in ("exact-deploy", "another-deploy"):
        status, body = access_request(
            s.secured.app,
            "POST",
            "/v1/workflow-deployments",
            {
                "business_id": str(business.id),
                "version_id": str(version.id),
                "environment": "TEST",
                "idempotency_key": key,
            },
            bearer("reader-token"),
        )
        assert status == 422 and isinstance(body, dict)
        assert body["code"] == "deployment_not_ready"
        assert body["detail"] == "plugin_runtime_qualification_required"
