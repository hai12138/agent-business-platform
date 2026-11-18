"""Real isolated PostgreSQL + TCP HTTP; IdP/availability/Workflow boundaries are explicit doubles.

No model is configured/called. Availability is a controlled trusted Port, not caller JSON or
candidate-test admission. This suite proves CP3 reads, not persisted Agent TEST/SSO/Gate A/B.
"""

import json
import socket
import threading
from collections.abc import Iterator
from dataclasses import dataclass, replace
from typing import Any, Literal
from urllib.error import HTTPError
from urllib.request import Request, urlopen
from uuid import UUID, uuid4

import pytest
import uvicorn
from fastapi import FastAPI
from publication_fixtures import PublicationScenario
from test_access_http import SyntheticVerifier
from test_access_postgres import DSN
from test_access_postgres import database as database
from test_agent_assembly import agent_database as agent_database
from test_agent_assembly_integrity import assembled_agent as assembled_agent
from test_agent_entry_authority import EntryAuthorityScenario
from test_agent_entry_authority import entry_authority as entry_authority
from test_agent_entry_configuration import entry_database as entry_database
from test_business_postgres import modeling_database as modeling_database
from test_business_publication import publication_database as publication_database
from test_runtime_postgres import runtime_database as runtime_database
from test_runtime_task_effects import Record, TaskEngine

from agent_platform_api.agent.domain import AgentVersion
from agent_platform_api.agent.entry import AgentEntryService
from agent_platform_api.agent.entry_domain import (
    AgentEntryPolicy,
    AgentRuntimeConfiguration,
    HumanEntrySelector,
)
from agent_platform_api.agent.errors import AgentError
from agent_platform_api.agent.model_policy import AgentTestModelPolicies
from agent_platform_api.agent.my_work import AgentMyWorkQuery, AgentMyWorkService
from agent_platform_api.agent.publication import CapabilityMapping
from agent_platform_api.agent.runtime_composition import build_agent_runtime_services
from agent_platform_api.authorization.application import AccessApplication
from agent_platform_api.authorization.domain import PermissionDomain, Subject, SubjectKind
from agent_platform_api.authorization.errors import AccessDeniedError
from agent_platform_api.business.domain import Blueprint, ResourceKind
from agent_platform_api.business.proposals import Interview, SetCapabilities, SetMetadata
from agent_platform_api.business.version import BusinessVersion, snapshot_hash
from agent_platform_api.identity.domain import LifecycleStatus
from agent_platform_api.main import create_app
from agent_platform_api.persistence.runtime_diagnostics import PostgresRuntimeDiagnostics
from agent_platform_api.role.domain import RoleStatus
from agent_platform_api.runtime.domain import BusinessStart
from agent_platform_api.runtime.service import RuntimeService
from agent_platform_api.runtime.task_dispatch import TaskDispatcher
from agent_platform_api.runtime.tasks import HumanTask, TaskActionRequest, TaskObservation

pytestmark = [
    pytest.mark.integration, pytest.mark.skipif(DSN is None, reason="isolated DB required")
]


class ControlledAvailability:
    """Trusted availability boundary double, never installed by production composition."""

    enabled = True

    def require(self, configuration: AgentRuntimeConfiguration) -> None:
        if not self.enabled:
            raise AccessDeniedError()


@dataclass
class WorkScenario:
    dsn: str
    authority: EntryAuthorityScenario
    app: FastAPI
    configuration: AgentRuntimeConfiguration
    availability: ControlledAvailability

    @property
    def source(self) -> PublicationScenario:
        return self.authority.assembly.source

    def request(
        self, origin: str, kind: str = "tasks", *, query: str = "", token: str = "reader-token",
        configuration: UUID | None = None,
    ) -> tuple[int, object]:
        path = f"/v1/agent-runtime-configurations/{configuration or self.configuration.id}/my-work"
        return http_get(origin + path + "?channel=web&kind=" + kind + query, token)

    def fact(self, version: BusinessVersion, index: int = 0) -> HumanTask:
        queries = self.source.services.testing.queries
        human = queries.human
        runtime = RuntimeService(human.runtime, human.versions)
        deployed = runtime.deploy(
            version.business_id, version.id, actor_id=self.source.subject.id,
            key="cp3-deploy-" + str(version.id), trace_id=uuid4(),
        )
        if deployed.state == "pending":
            human.runtime.advance(human.runtime.advance(deployed, "dispatching"), "succeeded",
                                  deployment_id="cp3-deploy-" + str(version.id),
                                  definition_id="cp3-definition-" + str(version.id))
        start = runtime.start(
            BusinessStart(deployment_id=deployed.target_id, source="api",
                          idempotency_key=f"cp3-start-{version.id}-{index}", fields={}),
            actor_id=self.source.other.id, trace_id=uuid4(),
        )
        process = f"cp3-process-{version.id}-{index}"
        human.runtime.advance(human.runtime.advance(start, "dispatching"), "succeeded",
                              process_instance_id=process)
        return human.observe(
            start.target_id, TaskObservation(engine_task_id=f"cp3-task-{version.id}-{index}",
                                            process_instance_id=process,
                                            definition_id="cp3-definition-" + str(version.id),
                                            node_id="review"), trace_id=uuid4(),
        )

    def version(self, *, foreign: bool) -> BusinessVersion:
        modeling = self.source.services.publications.modeling
        original = self.source.version
        if foreign:
            draft = modeling.create(original.blueprint.model_copy(
                update={"capabilities": (), "requirements": (), "bindings": ()}),
                                    actor_id=self.source.subject.id,
                                    trace_id=uuid4())
            proposal = modeling.propose(
                draft.id, draft.revision,
                Interview(statement="Independent CP3 Business",
                          operations=(SetMetadata(value=draft.blueprint.metadata),
                                      SetCapabilities(value=original.blueprint.capabilities))),
                actor_id=self.source.subject.id, trace_id=uuid4(),
            )
            draft = modeling.confirm(draft.id, proposal.id, draft.revision,
                                     actor_id=self.source.subject.id, trace_id=uuid4())
            role = modeling.resolver.catalog.get(ResourceKind.ROLE, self.source.role_id)
            assert role is not None
            for requirement in draft.blueprint.requirements:
                assert requirement.kind is ResourceKind.ROLE
                draft = modeling.bind(draft.id, draft.revision, requirement.id, role.id,
                                      role.version, actor_id=self.source.subject.id,
                                      trace_id=uuid4())
        else:
            draft = modeling.get(original.business_id)
            data = draft.blueprint.model_dump(mode="json")
            data["metadata"]["name"] = "Another exact revision, not Agent scope"
            draft = modeling.save(draft.id, draft.revision, Blueprint.model_validate(data),
                                  actor_id=self.source.subject.id, trace_id=uuid4())
        version = modeling.freeze(draft.id, draft.revision, actor_id=self.source.subject.id,
                                  trace_id=uuid4())
        access = self.source.access
        policies = tuple(replace(p, id=uuid4()) for p in access.policy_snapshot().policies
                         if p.role_id == self.source.role_id)
        extra = tuple(replace(p, id=uuid4(), business_id=version.business_id,
                              business_version_id=version.id) for p in policies)
        access.replace_role_policies(PermissionDomain.BUSINESS, self.source.role_id,
                                     (*policies, *extra),
                                     expected_version=access.policy_snapshot().version,
                                     actor_id=self.source.subject.id)
        return version

    def assembly(self, versions: tuple[BusinessVersion, ...]) -> AgentRuntimeConfiguration:
        publications = self.source.services.publications
        ids = []
        for version in versions:
            candidate = publications.prepare(
                CapabilityMapping(business_id=version.business_id, business_version_id=version.id,
                                  capability_id=version.blueprint.capabilities[0].id,
                                  operation="instances"),
                subject=self.source.subject, trace_id=uuid4(),
            )
            self.source.services.testing.query(candidate.id, subject=self.source.subject,
                                               trace_id=uuid4())
            ids.append(publications.publish(candidate.id, subject=self.source.subject,
                                            trace_id=uuid4()).id)
        assembly = self.authority.assembly.service
        draft = assembly.create(self.authority.assembly.frozen.configuration.model_copy(
            update={"publication_ids": tuple(ids)}), subject=self.source.subject, trace_id=uuid4())
        frozen: AgentVersion = assembly.freeze(draft.id, draft.revision,
                                              subject=self.source.subject, trace_id=uuid4())
        return self.authority.administration.configure(
            draft.id, frozen.id, 0, self.configuration.policy,
            subject=self.source.subject, trace_id=uuid4(),
        )


@pytest.fixture
def work_scenario(entry_database: str, entry_authority: EntryAuthorityScenario) -> WorkScenario:
    authority = entry_authority
    source = authority.assembly.source
    authority.business_roles.assign_user(source.role_id, source.other.id)
    authority.identities.bind_identity(platform_user_id=source.other.id,
                                      issuer="https://http.example.test", subject="admin")
    config = authority.configure(AgentEntryPolicy(
        access=HumanEntrySelector(user_ids=(source.subject.id,)),
        test_audience_user_ids=(source.subject.id,), channels=("web", "h5"),
    ))
    services = build_agent_runtime_services(entry_database, source.services,
                                            authority.administration, AgentTestModelPolicies(()))
    availability = ControlledAvailability()
    services = replace(services, entry=AgentEntryService(authority.administration, availability))
    agent_authority = source.services.publications.authority
    app = create_app(access_application=AccessApplication(
        agent_authority.repository, agent_authority.directory, SyntheticVerifier(),
        agent_authority.authorization), agent_runtime_services=services)
    queries = source.services.testing.queries
    app.state.runtime_service = RuntimeService(queries.human.runtime, queries.human.versions)
    app.state.task_action_service = queries.actions
    app.state.runtime_diagnostics = PostgresRuntimeDiagnostics(entry_database)
    app.state.agent_runtime_administration = authority.administration
    return WorkScenario(entry_database, authority, app, config, availability)


@pytest.fixture
def origin(work_scenario: WorkScenario) -> Iterator[str]:
    # A fresh socket, process-local server and loopback only. Existing services are untouched.
    sock = socket.socket()
    sock.bind(("127.0.0.1", 0))
    port = sock.getsockname()[1]
    server = uvicorn.Server(uvicorn.Config(work_scenario.app, log_level="error",
                                           lifespan="off", access_log=False))
    thread = threading.Thread(target=server.run, kwargs={"sockets": [sock]}, daemon=True)
    thread.start()
    for _ in range(200):
        if server.started:
            break
        threading.Event().wait(0.01)
    assert server.started
    try:
        yield f"http://127.0.0.1:{port}"
    finally:
        server.should_exit = True
        thread.join(5)
        sock.close()
        assert not thread.is_alive()


def http_get(url: str, token: str | None = "reader-token") -> tuple[int, object]:
    request = Request(url, headers={} if token is None else {"Authorization": "Bearer " + token})
    try:
        with urlopen(request, timeout=10) as response:
            return response.status, json.load(response)
    except HTTPError as error:
        return error.code, json.load(error)


def http_action(url: str, payload: TaskActionRequest) -> tuple[int, object]:
    request = Request(url, data=payload.model_dump_json().encode(), method="POST",
                      headers={"Authorization": "Bearer reader-token",
                               "Content-Type": "application/json"})
    try:
        with urlopen(request, timeout=10) as response:
            return response.status, json.load(response)
    except HTTPError as error:
        return error.code, json.load(error)


def body(result: tuple[int, object]) -> dict[str, Any]:
    assert result[0] == 200, result
    assert isinstance(result[1], dict)
    return result[1]


@pytest.mark.parametrize("kind", ["tasks", "instances"])
def test_exact_scope_excludes_foreign_business_and_other_version_then_supports_union(
    work_scenario: WorkScenario, origin: str, kind: Literal["tasks", "instances"]
) -> None:
    scenario = work_scenario
    first = scenario.fact(scenario.source.version)
    other_version = scenario.version(foreign=False)
    second = scenario.fact(other_version)
    foreign = scenario.version(foreign=True)
    third = scenario.fact(foreign)
    result = body(scenario.request(origin, kind))
    expected = first.id if kind == "tasks" else first.instance_id
    assert result["page"] == {"items": [
        item for item in body(http_get(origin + ("/v1/human-tasks" if kind == "tasks"
                                                else "/v1/business-instances")))["items"]
        if item["id"] == str(expected)
    ], "next_cursor": None}
    assert result["configuration_id"] == str(scenario.configuration.id)
    assert result["agent_version_id"] == str(scenario.authority.assembly.frozen.id)
    union = scenario.assembly((scenario.source.version, foreign))
    page = body(scenario.request(origin, kind, configuration=union.id))["page"]
    assert isinstance(page, dict)
    assert {row["id"] for row in page["items"]} == {
        str(first.id if kind == "tasks" else first.instance_id),
        str(third.id if kind == "tasks" else third.instance_id),
    }
    assert str(second.id if kind == "tasks" else second.instance_id) not in {
        row["id"] for row in page["items"]
    }


def test_reads_do_not_borrow_administration_or_action_authority_and_preserve_facts(
    work_scenario: WorkScenario, origin: str,
) -> None:
    scenario = work_scenario
    first = scenario.fact(scenario.source.version)
    source, authority = scenario.source, scenario.authority
    runtime = source.services.testing.queries.human.runtime
    before = (runtime.outbox(), runtime.instance(first.instance_id),
              source.services.testing.queries.human.tasks.task(first.id),
              authority.administration.repository.history(scenario.configuration.id),
              authority.assembly.service.repository.events(authority.assembly.draft.id))
    source.access.replace_role_policies(PermissionDomain.PLATFORM, authority.manager_id, (),
                                       expected_version=source.access.policy_snapshot().version,
                                       actor_id=source.subject.id)
    base = origin + f"/v1/agent-runtime-configurations/{scenario.configuration.id}"
    assert http_get(base)[0] == 403
    assert scenario.request(origin)[0] == 200  # No TEST/admin read qualification needed.
    assert scenario.request(origin, "instances")[0] == 200
    assert scenario.request(origin, token="admin-token")[0] == 403  # Wrong ordinary audience.
    assert http_get(base + "/my-work", None)[0] == 401
    policies = tuple(replace(p, id=uuid4()) for p in source.access.policy_snapshot().policies
                     if p.role_id == source.role_id and p.resource_type != "human_task")
    source.access.replace_role_policies(PermissionDomain.BUSINESS, source.role_id, policies,
                                       expected_version=source.access.policy_snapshot().version,
                                       actor_id=source.subject.id)
    assert body(scenario.request(origin))["page"] == {"items": [], "next_cursor": None}
    assert body(scenario.request(origin, "instances"))["page"]["items"]  # Independent read grant.
    assert (runtime.outbox(), runtime.instance(first.instance_id),
            source.services.testing.queries.human.tasks.task(first.id),
            authority.administration.repository.history(scenario.configuration.id),
            authority.assembly.service.repository.events(authority.assembly.draft.id)) == before


@pytest.mark.parametrize("revocation", [
    "availability", "channel", "audience", "publication", "dependency", "user"
])
def test_current_entry_and_source_revocation_fails_closed(
    work_scenario: WorkScenario, origin: str, revocation: str,
) -> None:
    scenario = work_scenario
    assert scenario.request(origin)[0] == 200
    authority, source = scenario.authority, scenario.source
    if revocation == "availability":
        scenario.availability.enabled = False
    elif revocation == "dependency":
        authority.business_roles.set_role_status(source.role_id, RoleStatus.DISABLED)
    elif revocation == "publication":
        source.services.publications.disable(authority.assembly.publication.id,
                                             subject=source.subject, trace_id=uuid4())
    elif revocation == "user":
        # Explicit legitimate recovery administrator preserves the existing last-admin guard.
        bootstrap_role = next(p.role_id for p in source.access.policy_snapshot().policies
                              if p.resource_type == "platform_user")
        authority.platform_roles.assign_user(bootstrap_role, source.other.id)
        authority.identities.set_platform_user_status(source.subject.id, LifecycleStatus.DISABLED)
    else:
        old = scenario.configuration
        policy = old.policy.model_copy(update={"channels": ("h5",)} if revocation == "channel"
                                      else {"test_audience_user_ids": (source.other.id,)})
        authority.administration.configure(old.agent_id, old.agent_version_id, old.revision,
                                            policy, subject=source.subject, trace_id=uuid4())
    assert scenario.request(origin)[0] in (401, 403, 409)


def test_human_only_empty_draft_and_forged_hash_fail_closed_without_rewriting_sources(
    work_scenario: WorkScenario, origin: str,
) -> None:
    scenario = work_scenario
    services = scenario.source.services
    service = AgentMyWorkService(AgentEntryService(scenario.authority.administration,
                                                  scenario.availability),
                                 services.publications, services.testing.queries)
    with pytest.raises(AccessDeniedError):
        service.read(scenario.configuration.id, AgentMyWorkQuery(channel="web", kind="tasks"),
                     subject=Subject(scenario.source.subject.id, SubjectKind.SERVICE),
                     trace_id=uuid4())
    assembly = scenario.authority.assembly.service
    empty = assembly.create(scenario.authority.assembly.frozen.configuration.model_copy(
        update={"publication_ids": ()}), subject=scenario.source.subject, trace_id=uuid4())
    with pytest.raises(AgentError, match="published_capability_required"):
        assembly.freeze(empty.id, empty.revision, subject=scenario.source.subject, trace_id=uuid4())
    assert scenario.request(origin, configuration=empty.id)[0] == 404
    config = scenario.configuration
    forged = config.model_copy(update={"agent_hash": "0" * 64, "revision": config.revision + 1})
    forged = forged.model_copy(update={"digest": snapshot_hash(
        forged.model_dump(mode="json", exclude={"digest"}))})
    with pytest.raises(AgentError, match="agent_runtime_revision_conflict"):
        scenario.authority.administration.repository.save(forged, config.revision)
    assert scenario.authority.administration.repository.get(config.id) == config
    assert scenario.request(origin)[0] == 200


def test_readable_task_does_not_authorize_action_after_current_action_permission_revoked(
    work_scenario: WorkScenario, origin: str,
) -> None:
    scenario = work_scenario
    task = scenario.fact(scenario.source.version)
    source = scenario.source
    policies = tuple(replace(p, id=uuid4()) for p in source.access.policy_snapshot().policies
                     if p.role_id == source.role_id and p.action != "complete")
    source.access.replace_role_policies(PermissionDomain.BUSINESS, source.role_id, policies,
                                       expected_version=source.access.policy_snapshot().version,
                                       actor_id=source.subject.id)
    assert body(scenario.request(origin))["page"]["items"][0]["id"] == str(task.id)
    view = body(http_get(origin + f"/v1/human-tasks/{task.id}/interaction"))
    assert not any(action["enabled"] for action in view["actions"]
                   if action["action"] == "complete")
    before = source.services.testing.queries.human.runtime.outbox()
    assert http_action(origin + f"/v1/human-tasks/{task.id}/actions", TaskActionRequest(
        action="complete", expected_revision=task.revision, idempotency_key="cp3-denied-action",
        confirmed=True,
    ))[0] == 403
    assert source.services.testing.queries.human.runtime.outbox() == before
    assert source.services.testing.queries.human.tasks.task(task.id) == task


def test_completed_task_retains_shared_identity_history_and_receipt(
    work_scenario: WorkScenario, origin: str,
) -> None:
    scenario = work_scenario
    task = scenario.fact(scenario.source.version)
    queries = scenario.source.services.testing.queries
    instance = queries.human.runtime.instance(task.instance_id)
    assert instance.process_instance_id is not None
    engine = TaskEngine()
    engine.record = Record(id=task.engine_task_id, definition_id=instance.definition_id,
                           instance_id=instance.process_instance_id, node_id=task.node_id,
                           assignee=str(scenario.source.subject.id), business_key=str(instance.id))
    receipt = queries.actions.submit(task.id, TaskActionRequest(
        action="complete", expected_revision=task.revision, idempotency_key="cp3-completed-task",
        confirmed=True,
    ), subject=scenario.source.subject, trace_id=uuid4())
    assert TaskDispatcher(queries.actions, engine).dispatch(receipt.id).state == "succeeded"
    assert engine.writes == 1
    completed = queries.human.tasks.task(task.id)
    assert completed.state == "completed" and completed.id == task.id
    history = queries.human.runtime.events(task.instance_id)
    assert any(event.event_type == "task.completed" and event.aggregate_id == task.id
               for event in history)
    saved_receipt = queries.actions.receipt(receipt.id, subject=scenario.source.subject,
                                            trace_id=uuid4())
    outbox = queries.human.runtime.outbox()
    timeline_url = origin + f"/v1/business-instances/{task.instance_id}/timeline"
    timeline = body(http_get(timeline_url))
    assert any(event["command_id"] == str(receipt.id) for event in timeline["events"])
    receipt_url = origin + f"/v1/runtime-commands/{receipt.id}"
    receipt_view = body(http_get(receipt_url))
    assert receipt_view["target_id"] == str(task.id) and receipt_view["state"] == "succeeded"
    page = body(scenario.request(origin))["page"]
    shared = body(http_get(origin + "/v1/human-tasks"))
    assert page == shared and page["items"][0]["id"] == str(task.id)
    assert page["items"][0]["state"] == "completed"
    assert queries.human.runtime.events(task.instance_id) == history
    assert body(http_get(timeline_url)) == timeline
    assert body(http_get(receipt_url)) == receipt_view
    assert queries.actions.receipt(receipt.id, subject=scenario.source.subject,
                                   trace_id=uuid4()) == saved_receipt
    assert queries.human.runtime.outbox() == outbox and engine.writes == 1


def test_closed_query_rejects_caller_scope_invalid_kind_channel_and_cursor(
    work_scenario: WorkScenario, origin: str,
) -> None:
    for query in ("&business_id=" + str(uuid4()), "&limit=1000", "&after_id=bad",
                  "&actor_id=" + str(uuid4()), "&environment=PROD"):
        assert work_scenario.request(origin, query=query)[0] == 422
    assert work_scenario.request(origin, "unknown")[0] == 422
    path = f"/v1/agent-runtime-configurations/{work_scenario.configuration.id}/my-work"
    assert http_get(origin + path + "?kind=tasks")[0] == 422
    assert http_get(origin + path + "?channel=wecom&kind=tasks")[0] == 422
    assert work_scenario.request(origin, configuration=uuid4())[0] == 404


@pytest.mark.parametrize("kind", ["tasks", "instances"])
def test_sparse_pages_keep_underlying_cursor_and_original_fact_identity(
    work_scenario: WorkScenario, origin: str, kind: str,
) -> None:
    scenario = work_scenario
    foreign = scenario.version(foreign=True)
    # Every underlying row is a foreign Business: empty != exhausted. Same deterministic
    # cursor as the public global reader, no inaccessible count and no fake Agent task IDs.
    with scenario.source.services.testing.queries.human.runtime.transaction():
        for index in range(101):
            scenario.fact(foreign, index)
    global_path = "/v1/human-tasks" if kind == "tasks" else "/v1/business-instances"
    global_page = body(http_get(origin + global_path))
    first = body(scenario.request(origin, kind))["page"]
    assert first == {"items": [], "next_cursor": global_page["next_cursor"]}
    assert global_page["next_cursor"] is not None
    second = body(scenario.request(origin, kind,
                                   query="&after_id=" + global_page["next_cursor"]))["page"]
    assert second == {"items": [], "next_cursor": None}
    union = scenario.assembly((scenario.source.version, foreign))
    restored = body(scenario.request(origin, kind, configuration=union.id))["page"]
    assert restored == global_page


@pytest.mark.parametrize("kind", ["tasks", "instances"])
def test_response_is_identical_with_and_without_the_request_memo(
    work_scenario: WorkScenario,
    origin: str,
    kind: Literal["tasks", "instances"],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from contextlib import nullcontext

    from agent_platform_api.agent import my_work

    work_scenario.fact(work_scenario.source.version)
    memoized = body(work_scenario.request(origin, kind))
    monkeypatch.setattr(my_work, "request_read_memo", lambda: nullcontext())
    monkeypatch.setattr(my_work, "publication_resolution_cache", lambda: nullcontext())
    assert body(work_scenario.request(origin, kind)) == memoized
