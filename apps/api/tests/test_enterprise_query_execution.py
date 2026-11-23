"""Two-phase external Query: phase 1 enqueues inside the caller; phase 2 dispatches outside."""

from contextlib import contextmanager
from datetime import UTC, datetime
from types import SimpleNamespace
from typing import Any
from unittest.mock import Mock
from uuid import UUID, uuid4

import pytest
from test_blueprint_capability_queries import build

from agent_platform_api.agent.agent_session import SessionTool, build_tools
from agent_platform_api.agent.agent_session_worker import (
    ENTERPRISE_QUERIES_PER_TURN,
    DshAgentSessionWorker,
)
from agent_platform_api.agent.capability_queries import BusinessCapabilityQueries, QueryInput
from agent_platform_api.agent.context import CapabilityContext
from agent_platform_api.agent.errors import AgentError, PublicationError
from agent_platform_api.agent.publication import (
    CapabilityMapping,
    EnterpriseQueryResult,
    PublicationCandidate,
)
from agent_platform_api.authorization.domain import Subject, SubjectKind
from agent_platform_api.authorization.errors import AccessDeniedError
from agent_platform_api.business.domain import CapabilityQueryRows
from agent_platform_api.capability.invocation import InvocationSession


class Harness:
    def __init__(self, *, rows: bool = False, **overrides: Any) -> None:
        self.blueprint, self.parts = build(**overrides)
        if rows:
            query = self.parts["query"]
            shaped = query.model_copy(
                update={
                    "result_mapping": None,
                    "rows": CapabilityQueryRows(
                        source=("items",), item_mapping=query.result_mapping, max_rows=20
                    ),
                }
            )
            self.blueprint, self.parts = build(query=shaped, **overrides)
        declaration = self.parts["declaration"]
        self.subject = Subject(uuid4(), SubjectKind.HUMAN)
        self.business_id, self.version_id = uuid4(), uuid4()
        self.candidate = PublicationCandidate(
            id=uuid4(),
            mapping=CapabilityMapping(
                business_id=self.business_id,
                business_version_id=self.version_id,
                capability_id=declaration.id,
                operation="enterprise_query",
            ),
            declaration=declaration,
            business_hash="a" * 64,
            digest="b" * 64,
            created_by=uuid4(),
            created_at=datetime.now(UTC),
        )

        @contextmanager
        def transaction() -> Any:
            yield

        self.deployment = uuid4()
        publications = SimpleNamespace(
            repository=SimpleNamespace(transaction=transaction),
            resolve_available=lambda _id: self.candidate,
            modeling=SimpleNamespace(
                version=lambda _b, _v: SimpleNamespace(blueprint=self.blueprint)
            ),
        )
        self.deployments: list[Any] = [
            SimpleNamespace(
                id=self.deployment,
                version_id=self.version_id,
                environment="TEST",
                definition_id="def",
                created_at=datetime(2026, 1, 1, tzinfo=UTC),
            )
        ]
        self.queries_port = SimpleNamespace(
            require_human=Mock(),
            human=SimpleNamespace(
                runtime=SimpleNamespace(
                    list_deployments=lambda business_id, after_id=None: tuple(self.deployments)
                )
            ),
        )
        member = SimpleNamespace(unit_id=uuid4(), enabled=True, active=True)
        self.authority = SimpleNamespace(
            require=Mock(),
            directory=SimpleNamespace(principal=lambda _s: SimpleNamespace(memberships=(member,))),
        )
        self.invocation = SimpleNamespace(id=uuid4(), state="verified", output={})
        self.runtime = SimpleNamespace(
            enqueue=Mock(return_value=self.invocation),
            dispatch=Mock(side_effect=lambda _id: self.invocation),
        )
        self.service = BusinessCapabilityQueries(
            publications,  # type: ignore[arg-type]
            self.queries_port,  # type: ignore[arg-type]
            self.authority,  # type: ignore[arg-type]
        )
        self.service.attach_capabilities(self.runtime)  # type: ignore[arg-type]
        self.session = InvocationSession(
            conversation_id=uuid4(), turn_id=uuid4(), tool_call_id=uuid4()
        )

    def run(self, fields: dict[str, Any] | None = None) -> EnterpriseQueryResult:
        pending = self.service.begin_enterprise(
            uuid4(),
            QueryInput(fields=fields if fields is not None else self.valid()),
            subject=self.subject,
            trace_id=uuid4(),
            session=self.session,
        )
        return self.service.complete_enterprise(pending)

    def valid(self) -> dict[str, Any]:
        return {str(self.parts["entry"].id): "abc"}


def test_verified_single_record_maps_to_labelled_fields_and_builds_the_command() -> None:
    h = Harness()
    h.invocation.output = {"value": "hello"}
    result = h.run()
    assert result.fields is not None and result.rows is None and not result.truncated
    assert [(str(f.id), f.label, f.value) for f in result.fields] == [
        (str(h.parts["result"].id), "Record value", "hello")
    ]
    command = h.runtime.enqueue.call_args.args[0]
    assert command.origin == "agent_session" and command.session == h.session
    assert command.instance_id is None and command.node_id is None
    assert command.deployment_id == h.deployment and command.initiated_by == h.subject.id
    assert command.idempotency_key.startswith("agent-query:")
    assert command.input["key"] == "abc" and command.input["user"] == str(h.subject.id)
    assert command.classifications == ("Internal",)
    h.runtime.dispatch.assert_called_once_with(h.invocation.id)


def test_rows_are_bounded_by_max_rows_and_the_byte_cap() -> None:
    h = Harness(rows=True)
    h.invocation.output = {"items": [{"value": f"v{i}"} for i in range(25)]}
    result = h.run()
    assert result.rows is not None and len(result.rows) == 20 and result.truncated
    h.invocation.output = {"items": [{"value": "x" * 3000} for _ in range(20)]}
    capped = h.run()
    assert capped.rows is not None and 0 < len(capped.rows) < 20 and capped.truncated
    h.invocation.output = {"items": [{"value": "a"}, {"value": "b"}]}
    small = h.run()
    assert small.rows is not None and len(small.rows) == 2 and not small.truncated


@pytest.mark.parametrize(
    "state,code",
    [
        ("failed", "enterprise_query_failed"),
        ("rejected", "enterprise_query_failed"),
        ("result_unknown", "enterprise_query_result_unknown"),
    ],
)
def test_failure_and_unknown_surface_only_a_code(state: str, code: str) -> None:
    h = Harness()
    h.invocation.state = state
    with pytest.raises(PublicationError) as error:
        h.run()
    assert str(error.value) == code


def test_invalid_inputs_and_missing_deployment_never_reach_the_ledger() -> None:
    h = Harness()
    with pytest.raises(PublicationError, match="enterprise_query_input_invalid"):
        h.run({str(uuid4()): "x"})
    h.deployments.clear()
    with pytest.raises(PublicationError, match="deployment_unavailable"):
        h.run()
    h.runtime.enqueue.assert_not_called()


def test_a_denied_human_is_rejected_before_any_enqueue() -> None:
    h = Harness()
    h.authority.require.side_effect = AccessDeniedError()
    with pytest.raises(AccessDeniedError):
        h.run()
    h.runtime.enqueue.assert_not_called()


def test_service_identity_or_egress_denial_from_dispatch_is_a_bounded_code() -> None:
    from agent_platform_api.capability.errors import CapabilityConflict

    h = Harness()
    h.runtime.dispatch.side_effect = CapabilityConflict("egress_denied")
    with pytest.raises(PublicationError, match="enterprise_query_denied"):
        h.run()


def test_tool_schema_excludes_caller_inputs_and_follows_the_field_definition() -> None:
    h = Harness()
    schema = h.service.enterprise_parameters(h.candidate)
    entry = str(h.parts["entry"].id)
    assert schema["properties"] == {entry: {"type": "string", "description": "Record key"}}
    assert schema["required"] == [] and schema["additionalProperties"] is False
    context = SimpleNamespace(
        layers=(
            SimpleNamespace(items=()),
            SimpleNamespace(items=()),
            SimpleNamespace(
                items=(
                    CapabilityContext.model_construct(
                        reference=SimpleNamespace(publication_id=uuid4()),
                        name="Read record",
                        kind="Query",
                        description="d",
                        enterprise_parameters=schema,
                    ),
                )
            ),
            SimpleNamespace(items=()),
        )
    )
    tools = build_tools(context)  # type: ignore[arg-type]
    assert len(tools) == 1 and tools[0].enterprise and tools[0].parameters == schema
    assert tools[0].name == "query_1"


def worker(h: Harness) -> tuple[DshAgentSessionWorker, SessionTool, Mock]:
    value = object.__new__(DshAgentSessionWorker)
    repository = Mock()
    value.repository = repository
    value.invocations = SimpleNamespace(queries=h.service)
    value.egress = lambda data, _tool, _policy: data
    tool = SessionTool(
        name="query_1",
        description="d",
        parameters={},
        capability=SimpleNamespace(reference=SimpleNamespace(publication_id=uuid4())),  # type: ignore[arg-type]
        targeted=False,
        enterprise=True,
    )
    return value, tool, repository


def test_session_tool_returns_filtered_result_logs_the_invocation_and_stops_at_five() -> None:
    h = Harness()
    h.invocation.output = {"value": "hello"}
    value, tool, repository = worker(h)
    state: dict[str, Any] = {"enterprise": 0, "policy": SimpleNamespace()}
    call = SimpleNamespace(id=uuid4(), capability=tool.capability.reference)
    conversation, turn = uuid4(), uuid4()

    def invoke() -> dict[str, Any]:
        return value._enterprise_tool(  # noqa: SLF001
            call,
            tool,
            h.valid(),
            conversation,
            turn,
            h.subject,
            uuid4(),
            state,  # type: ignore[arg-type]
        )

    first = invoke()
    assert "result" in first and first["result"]["fields"][0]["value"] == "hello"
    logged = repository.add_tool_result.call_args.args[0]
    assert logged["status"] == "ok" and "invocation_id" not in logged
    for _ in range(ENTERPRISE_QUERIES_PER_TURN - 1):
        assert "result" in invoke()
    blocked = invoke()
    assert blocked == {"error": "本轮外部查询次数已达上限"}
    assert h.runtime.enqueue.call_count == ENTERPRISE_QUERIES_PER_TURN
    assert repository.add_tool_result.call_args.args[0]["status"] == "error"


def test_session_tool_failure_is_a_logged_code_only() -> None:
    h = Harness()
    h.invocation.state = "failed"
    value, tool, repository = worker(h)
    state: dict[str, Any] = {"enterprise": 0, "policy": SimpleNamespace()}
    call = SimpleNamespace(id=uuid4(), capability=tool.capability.reference)
    result = value._enterprise_tool(  # noqa: SLF001
        call,
        tool,
        h.valid(),
        uuid4(),
        uuid4(),
        h.subject,
        uuid4(),
        state,  # type: ignore[arg-type]
    )
    assert result == {"error": "enterprise_query_failed"}
    assert isinstance(AgentError("x"), ValueError) and UUID(str(call.id))


def test_enterprise_mapping_requires_its_binding_and_keeps_old_query_input_bytes() -> None:
    from agent_platform_api.agent.publication import validate_query_mapping

    h = Harness()
    validate_query_mapping(h.candidate.mapping, h.candidate.declaration, h.blueprint)
    unbound = h.candidate.declaration.model_copy(update={"id": uuid4()})
    with pytest.raises(PublicationError, match="enterprise_query_binding_required"):
        validate_query_mapping(h.candidate.mapping, unbound, h.blueprint)
    assert QueryInput().model_dump(mode="json") == {"target_id": None, "after_id": None}
    assert QueryInput(fields={"a": "b"}).model_dump(mode="json")["fields"] == {"a": "b"}
    with pytest.raises(ValueError):
        CapabilityMapping(
            business_id=uuid4(),
            business_version_id=uuid4(),
            capability_id=uuid4(),
            operation="enterprise_query",
            node_id="n",
        )


def test_a_query_only_user_resolves_the_newest_ready_test_deployment_by_trusted_read() -> None:
    h = Harness()
    older, newer = uuid4(), uuid4()

    def deployment(identity: UUID, year: int, **changes: Any) -> Any:
        value = {
            "id": identity,
            "version_id": h.version_id,
            "environment": "TEST",
            "definition_id": "def",
            "created_at": datetime(year, 1, 1, tzinfo=UTC),
        }
        return SimpleNamespace(**(value | changes))

    h.deployments[:] = [
        deployment(older, 2026),
        deployment(newer, 2027),
        deployment(uuid4(), 2030, definition_id=None),
        deployment(uuid4(), 2030, environment="PROD"),
        deployment(uuid4(), 2030, version_id=uuid4()),
    ]
    h.invocation.output = {"value": "v"}
    h.run()
    assert h.runtime.enqueue.call_args.args[0].deployment_id == newer
    h.authority.require.assert_called()
    h.queries_port.require_human.assert_called()


def test_a_single_record_over_the_cap_is_rejected_not_truncated() -> None:
    h = Harness()
    h.invocation.output = {"value": "x" * 30000}
    with pytest.raises(PublicationError) as error:
        h.run()
    assert str(error.value) == "enterprise_query_result_too_large"


def test_the_worker_phase_two_runs_outside_any_platform_connection() -> None:
    from agent_platform_api.persistence.connection import require_standalone_dispatch

    h = Harness()
    h.invocation.output = {"value": "v"}
    h.runtime.dispatch.side_effect = lambda _id: (require_standalone_dispatch(), h.invocation)[1]
    value, tool, _repository = worker(h)
    state: dict[str, Any] = {"enterprise": 0, "policy": SimpleNamespace()}
    call = SimpleNamespace(id=uuid4(), capability=tool.capability.reference)
    result = value._enterprise_tool(  # noqa: SLF001
        call,
        tool,
        h.valid(),
        uuid4(),
        uuid4(),
        h.subject,
        uuid4(),
        state,  # type: ignore[arg-type]
    )
    assert "result" in result
