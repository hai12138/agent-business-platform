"""Current-authority replay and standalone dispatch through public Service/HTTP boundaries."""

from collections.abc import Iterator
from dataclasses import replace
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from threading import Thread
from uuid import uuid4

import pytest
from test_access_http import SyntheticVerifier, access_request
from test_access_postgres import DSN
from test_access_postgres import database as database
from test_agent_assembly import agent_database as agent_database
from test_agent_assembly_integrity import assembled_agent as assembled_agent
from test_agent_entry_authority import entry_authority as entry_authority
from test_agent_entry_configuration import entry_database as entry_database
from test_agent_invocation_http import callback_headers
from test_agent_invocation_integrity import InvocationScenario
from test_agent_invocation_integrity import stored_invocation as stored_invocation
from test_agent_invocations import agent_invocation_database as agent_invocation_database
from test_business_postgres import modeling_database as modeling_database
from test_business_publication import publication_database as publication_database
from test_conversation_routing import routing_database as routing_database
from test_conversation_service import conversation_database as conversation_database
from test_conversation_turns import turn_database as turn_database
from test_runtime_dispatch import ExternalEngine
from test_runtime_postgres import runtime_database as runtime_database

from agent_platform_api.agent.capability_queries import QueryInput
from agent_platform_api.agent.gateway_authentication import GatewayForwardVerifier
from agent_platform_api.agent.invocation_dispatch import AgentInvocationDispatcher
from agent_platform_api.authorization.application import AccessApplication
from agent_platform_api.authorization.domain import PermissionDomain
from agent_platform_api.authorization.errors import AccessDeniedError
from agent_platform_api.identity.domain import LifecycleStatus
from agent_platform_api.main import create_app
from agent_platform_api.runtime.dispatch import RuntimeDispatcher
from agent_platform_api.runtime.domain import BusinessStart
from agent_platform_api.runtime.query_models import InstancePage
from agent_platform_api.runtime.service import RuntimeService

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(DSN is None, reason="isolated DB required"),
]


@pytest.fixture
def network_boundary() -> Iterator[tuple[str, list[str]]]:
    """Observe the external HTTP seam without fabricating a Gateway completion or receipt."""
    received: list[str] = []

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self) -> None:
            self.rfile.read(int(self.headers["Content-Length"]))
            received.append(self.path)
            self.send_response(503)
            self.end_headers()

        def log_message(self, *args: object) -> None:
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{server.server_port}", received
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)


@pytest.mark.parametrize("revocation", ["disabled_owner", "business_role_assignment"])
def test_completed_query_replay_denies_revoked_owner_without_exposing_or_erasing_receipt(
    stored_invocation: InvocationScenario,
    network_boundary: tuple[str, list[str]],
    revocation: str,
) -> None:
    scenario = stored_invocation
    authority = scenario.source.authority
    source = authority.assembly.source
    owner = source.other
    receipt = scenario.execute()
    assert (
        scenario.service.receipt(scenario.invocation.id, subject=owner, trace_id=uuid4()) == receipt
    )
    endpoint, requests = network_boundary
    dispatcher = AgentInvocationDispatcher(scenario.service, endpoint, b"s" * 32)
    if revocation == "disabled_owner":
        authority.identities.set_platform_user_status(owner.id, LifecycleStatus.DISABLED)
    else:
        assignment = next(
            assignment
            for assignment in authority.business_roles.list_user_assignments(owner.id)
            if assignment.role_id == source.role_id
        )
        authority.business_roles.revoke_assignment(source.role_id, assignment.id)
    with pytest.raises(AccessDeniedError):
        dispatcher.dispatch(scenario.invocation.id)
    with pytest.raises(AccessDeniedError):
        scenario.service.receipt(scenario.invocation.id, subject=owner, trace_id=uuid4())
    assert requests == []
    assert scenario.repository.get(scenario.invocation.id) == scenario.invocation
    assert scenario.repository.receipt(scenario.invocation.id) == receipt
    assert scenario.routing.repository.response(scenario.invocation.turn_id) == scenario.response


@pytest.mark.parametrize("completed", [False, True])
def test_ambient_platform_transaction_cannot_dispatch_new_or_completed_query(
    stored_invocation: InvocationScenario,
    network_boundary: tuple[str, list[str]],
    completed: bool,
) -> None:
    scenario = stored_invocation
    receipt = scenario.execute() if completed else None
    endpoint, requests = network_boundary
    dispatcher = AgentInvocationDispatcher(scenario.service, endpoint, b"s" * 32)
    with scenario.repository.transaction():
        with pytest.raises(RuntimeError, match="standalone transaction boundary"):
            dispatcher.dispatch(scenario.invocation.id)
    assert requests == []
    assert scenario.repository.get(scenario.invocation.id) == scenario.invocation
    assert scenario.repository.receipt(scenario.invocation.id) == receipt


def test_signed_callback_replay_denies_revoked_business_role_and_retains_original_receipt(
    stored_invocation: InvocationScenario,
) -> None:
    scenario = stored_invocation
    entry = scenario.source.authority
    authority = entry.assembly.service.authority
    source = entry.assembly.source
    app = create_app(
        access_application=AccessApplication(
            authority.repository, authority.directory, SyntheticVerifier(), authority.authorization
        )
    )
    app.state.agent_invocations = scenario.service
    app.state.gateway_forward_verifier = GatewayForwardVerifier(
        bytes(range(32)), clock=lambda: 1790200000.0
    )
    callback = "/internal/agent-invocations/execute"
    payload: dict[str, object] = {"invocation_ref": str(scenario.invocation.id)}
    headers = callback_headers(
        payload, str(scenario.invocation.execution_id), str(scenario.invocation.trace_id)
    )
    assert scenario.repository.receipt(scenario.invocation.id) is None
    status, result = access_request(app, "POST", callback, payload, headers)
    assert status == 200
    receipt = scenario.repository.receipt(scenario.invocation.id)
    assert receipt is not None and receipt.model_dump(mode="json") == result

    assignment = next(
        assignment
        for assignment in entry.business_roles.list_user_assignments(source.other.id)
        if assignment.role_id == source.role_id
    )
    entry.business_roles.revoke_assignment(source.role_id, assignment.id)
    assert access_request(app, "POST", callback, payload, headers) == (
        403,
        {"detail": "gateway invocation denied"},
    )
    assert scenario.repository.get(scenario.invocation.id) == scenario.invocation
    assert scenario.repository.receipt(scenario.invocation.id) == receipt
    assert scenario.routing.repository.response(scenario.invocation.turn_id) == scenario.response


def test_retained_query_receipt_cannot_reveal_an_instance_after_its_read_permission_is_revoked(
    stored_invocation: InvocationScenario,
) -> None:
    scenario = stored_invocation
    entry = scenario.source.authority
    source = entry.assembly.source
    human = scenario.source.queries.queries.human
    runtime = RuntimeService(human.runtime, human.versions)
    deployed = runtime.deploy(
        source.version.business_id,
        source.version.id,
        actor_id=source.subject.id,
        key="visibility-deploy",
        trace_id=uuid4(),
    )
    # Only the external Workflow Port is synthetic; platform instances and authority are real.
    engine = ExternalEngine(human.runtime.deployment(deployed.target_id).process_key)
    dispatcher = RuntimeDispatcher(human.runtime, engine, human.authorization)
    assert dispatcher.dispatch(deployed.id).state == "succeeded"
    started = runtime.start(
        BusinessStart(
            deployment_id=deployed.target_id,
            source="admin_test",
            idempotency_key="visibility-start",
            fields={str(source.version.blueprint.fields[0].id): "Previously visible instance"},
        ),
        actor_id=source.subject.id,
        trace_id=uuid4(),
    )
    assert dispatcher.dispatch(started.id).state == "succeeded"
    instance = human.runtime.instance(started.target_id)
    authority = entry.assembly.service.authority
    app = create_app(
        access_application=AccessApplication(
            authority.repository, authority.directory, SyntheticVerifier(), authority.authorization
        )
    )
    app.state.agent_invocations = scenario.service
    app.state.gateway_forward_verifier = GatewayForwardVerifier(
        bytes(range(32)), clock=lambda: 1790200000.0
    )
    callback = "/internal/agent-invocations/execute"
    payload: dict[str, object] = {"invocation_ref": str(scenario.invocation.id)}
    headers = callback_headers(
        payload, str(scenario.invocation.execution_id), str(scenario.invocation.trace_id)
    )
    status, result = access_request(app, "POST", callback, payload, headers)
    assert status == 200
    receipt = scenario.repository.receipt(scenario.invocation.id)
    assert receipt is not None and receipt.model_dump(mode="json") == result
    assert isinstance(receipt.result.data, InstancePage)
    assert tuple(row.id for row in receipt.result.data.items) == (instance.id,)
    facts = (
        human.runtime.list_instances(),
        human.runtime.pending_commands(),
        human.runtime.outbox(),
    )

    policies = source.access.policy_snapshot()
    source.access.replace_role_policies(
        PermissionDomain.BUSINESS,
        source.role_id,
        tuple(
            replace(policy, id=uuid4())
            for policy in policies.policies
            if policy.role_id == source.role_id
            and not (policy.resource_type == "business_resource" and policy.action == "read")
        ),
        expected_version=policies.version,
        actor_id=source.subject.id,
    )
    # Query/entry/role remain available; only the retained row has lost current visibility.
    current = scenario.source.queries.query(
        scenario.invocation.capability.publication_id,
        QueryInput(),
        subject=source.other,
        trace_id=uuid4(),
    )
    assert isinstance(current, InstancePage) and current.items == ()
    assert (
        scenario.routing.get(
            scenario.invocation.conversation_id,
            scenario.invocation.turn_id,
            subject=source.other,
            trace_id=uuid4(),
        )
        == scenario.response
    )
    with pytest.raises(AccessDeniedError):
        scenario.service.receipt(scenario.invocation.id, subject=source.other, trace_id=uuid4())
    assert access_request(app, "POST", callback, payload, headers) == (
        403,
        {"detail": "gateway invocation denied"},
    )
    assert scenario.repository.receipt(scenario.invocation.id) == receipt
    assert scenario.repository.get(scenario.invocation.id) == scenario.invocation
    assert (
        human.runtime.list_instances(),
        human.runtime.pending_commands(),
        human.runtime.outbox(),
    ) == facts
