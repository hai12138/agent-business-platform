from datetime import UTC, datetime
from types import SimpleNamespace
from unittest.mock import Mock
from uuid import uuid4

import pytest

from agent_platform_api.authorization.domain import Subject, SubjectKind
from agent_platform_api.authorization.errors import AccessDeniedError
from agent_platform_api.authorization.http import _route
from agent_platform_api.capability.errors import CapabilityConflict, CapabilityNotFound
from agent_platform_api.capability.runtime_application import CapabilityRuntimeApplication


def app_fixture():
    actor = Subject(uuid4(), SubjectKind.HUMAN)
    instance = SimpleNamespace(
        id=uuid4(), business_id=uuid4(), version_id=uuid4(), deployment_id=uuid4()
    )
    command = SimpleNamespace(
        instance_id=instance.id,
        business_id=instance.business_id,
        business_version_id=instance.version_id,
        deployment_id=instance.deployment_id,
        node_id="lookup",
        capability=SimpleNamespace(capability_id=uuid4(), version=1),
        contract=SimpleNamespace(verification=SimpleNamespace(query=True)),
    )
    invocation = SimpleNamespace(
        id=uuid4(),
        revision=3,
        command=command,
        state="result_unknown",
        output={"count": 1},
        updated_at=datetime.now(UTC),
    )
    runtime = SimpleNamespace(ledger=Mock(), authority=Mock())
    runtime.ledger.get.return_value = invocation
    workflow = SimpleNamespace(repository=Mock())
    workflow.repository.list.return_value = (
        SimpleNamespace(invocation_id=invocation.id, node_id=command.node_id, state="waiting"),
    )
    operations = SimpleNamespace(repository=Mock())
    app = CapabilityRuntimeApplication(
        SimpleNamespace(current_subject=lambda: actor), runtime, Mock(), operations, workflow
    )
    return app, instance, invocation, actor


@pytest.mark.parametrize("deny", [None, "read", "reconcile"])
def test_execution_results_need_independent_current_read_and_operator_authority(deny):
    app, instance, invocation, _ = app_fixture()

    def authorize(_invocation, _actor, action, _trace):
        if action == deny:
            raise AccessDeniedError()

    app.runtime.authority.require_operation.side_effect = authorize
    result = app.executions(instance)
    if deny == "read":
        assert result == ()
    else:
        assert result[0].id == invocation.id and result[0].output == {"count": 1}
        assert result[0].can_reconcile is (deny is None)
        assert "command" not in result[0].model_dump()
    app.workflow.repository.list.assert_called_once_with(instance.id)
    app.runtime.ledger.get.assert_called_once_with(invocation.id)


@pytest.mark.parametrize(
    "field", ["instance_id", "business_id", "business_version_id", "deployment_id", "node_id"]
)
def test_execution_projection_rejects_mismatched_retained_association(field):
    app, instance, invocation, _ = app_fixture()
    setattr(invocation.command, field, uuid4())
    with pytest.raises(CapabilityConflict, match="workflow_invocation_association"):
        app.executions(instance)
    app.runtime.authority.require_operation.assert_not_called()


@pytest.mark.parametrize("case", ["same", "missing", "actor", "target", "revoked"])
def test_original_operation_lookup_is_actor_target_current_authority_bound_and_read_only(case):
    app, _, invocation, actor = app_fixture()
    request = uuid4()
    retained = SimpleNamespace(invocation_id=invocation.id, actor=actor, request_id=request)
    if case == "actor":
        retained.actor = Subject(uuid4(), SubjectKind.HUMAN)
    if case == "target":
        retained.invocation_id = uuid4()
    app.operations.repository.find.return_value = None if case == "missing" else retained
    if case == "revoked":
        app.runtime.authority.require_operation.side_effect = AccessDeniedError()
        with pytest.raises(AccessDeniedError):
            app.operation_request(invocation.id, request)
        app.operations.repository.find.assert_not_called()
    elif case == "same":
        assert app.operation_request(invocation.id, request) is retained
    else:
        with pytest.raises(CapabilityNotFound):
            app.operation_request(invocation.id, request)
    assert all(call[0] == "find" for call in app.operations.repository.method_calls)


@pytest.mark.parametrize(
    "path",
    [
        "/v1/capability-invocations/by-instance/one",
        "/v1/capability-invocations/one/operation-requests/two",
    ],
)
def test_execution_read_routes_are_registered_for_get_only(path):
    assert _route("GET", path, b"").operation is None
    assert _route("POST", path, b"{}").operation.action == "unknown"
