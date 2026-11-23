"""Enterprise Action offers: session-only selection, offer tool, confirmed write, receipt."""

from contextlib import nullcontext
from datetime import UTC, datetime
from types import SimpleNamespace
from typing import Any
from unittest.mock import Mock
from uuid import UUID, uuid4

import pytest
from test_blueprint_capability_queries import action_parts

from agent_platform_api.agent.action_confirmation_domain import (
    EnterpriseActionPreparation,
)
from agent_platform_api.agent.action_confirmations import ConversationActions
from agent_platform_api.agent.action_execution import ENTERPRISE_STATES, ConversationActionExecution
from agent_platform_api.agent.action_execution_domain import EnterpriseActionExecutionLink
from agent_platform_api.agent.action_projection import (
    EnterpriseActionInteraction,
    EnterpriseActionTarget,
    ProjectedAction,
)
from agent_platform_api.agent.agent_session import build_tools
from agent_platform_api.agent.agent_session_worker import action_preparation
from agent_platform_api.agent.errors import AgentError
from agent_platform_api.agent.gateway_authentication import VerifiedForward
from agent_platform_api.authorization.domain import Subject, SubjectKind
from agent_platform_api.runtime.domain import RuntimeValidationError
from agent_platform_api.runtime.query_models import FieldValidation, RuntimeField


def runtime_field(field: Any, *, required: bool = False) -> RuntimeField:
    return RuntimeField(
        id=field.id,
        label=field.name,
        section="s",
        field_type=field.field_type,
        required=required,
        readonly=False,
        validation=FieldValidation(),
    )


class Scenario:
    def __init__(self) -> None:
        self.blueprint, self.parts = action_parts()
        self.entry = self.parts["entry"]
        self.subject = Subject(uuid4(), SubjectKind.HUMAN)
        self.conversation_id, self.turn_id = uuid4(), uuid4()
        self.reference = SimpleNamespace(
            candidate_id=uuid4(),
            digest="d" * 64,
            business_hash="b" * 64,
            business_id=uuid4(),
            business_version_id=uuid4(),
            capability_id=self.parts["declaration"].id,
            capability_version="1",
            publication_id=uuid4(),
        )
        self.candidate = SimpleNamespace(
            id=self.reference.candidate_id,
            digest="d" * 64,
            business_hash="b" * 64,
            mapping=SimpleNamespace(
                business_id=self.reference.business_id,
                business_version_id=self.reference.business_version_id,
            ),
            declaration=SimpleNamespace(
                id=self.reference.capability_id, version=self.reference.capability_version
            ),
        )
        self.call = SimpleNamespace(
            id=uuid4(),
            kind="Action",
            owner_id=self.subject.id,
            conversation_id=self.conversation_id,
            turn_id=self.turn_id,
            capability=self.reference,
            target_id=None,
            input={"fields": {}},
        )
        self.required = True
        self.conversation = SimpleNamespace(status="active", revision=3)
        projections = SimpleNamespace(
            inspect=lambda *_a, **_k: ProjectedAction.model_construct(
                candidate=self.candidate,
                interaction=EnterpriseActionInteraction(
                    fields=(runtime_field(self.entry, required=self.required),)
                ),
            ),
            queries=SimpleNamespace(
                human=SimpleNamespace(
                    versions=SimpleNamespace(
                        version=lambda *_a: SimpleNamespace(blueprint=self.blueprint)
                    )
                )
            ),
        )
        self.actions = object.__new__(ConversationActions)
        self.actions.repository = SimpleNamespace(session_tool_call=lambda _id: self.call)  # type: ignore[assignment]
        self.actions.routing = SimpleNamespace(  # type: ignore[assignment]
            turns=SimpleNamespace(
                conversations=SimpleNamespace(get=lambda *_a, **_k: self.conversation)
            )
        )
        self.actions.projections = projections  # type: ignore[assignment]
        self.actions.attachments = None

    def preparation(self, fields: dict[str, Any]) -> EnterpriseActionPreparation:
        return EnterpriseActionPreparation(
            publication_id=self.reference.publication_id,
            target=EnterpriseActionTarget(),
            fields=fields,
            expected_conversation_revision=3,
            idempotency_key=f"session-offer-{self.call.id}",
        )

    def select(self, fields: dict[str, Any], *, call: bool = True) -> Any:
        return self.actions._selection(
            self.conversation_id,
            self.turn_id,
            self.preparation(fields),
            self.subject,
            uuid4(),
            call=self.call if call else None,  # type: ignore[arg-type]
        )


def test_an_enterprise_preparation_is_accepted_only_with_a_session_tool_call() -> None:
    s = Scenario()
    s.select({str(s.entry.id): "K-1"})
    with pytest.raises(AgentError, match="action_selection_invalid"):
        s.select({str(s.entry.id): "K-1"}, call=False)


def test_the_routed_prepare_path_rejects_an_enterprise_target() -> None:
    s = Scenario()
    s.actions._resolved = lambda request, *_a: request  # type: ignore[method-assign]
    s.actions.repository.transaction = nullcontext  # type: ignore[attr-defined]
    with pytest.raises(AgentError, match="action_selection_invalid"):
        s.actions.prepare(
            s.conversation_id,
            s.turn_id,
            s.preparation({}),
            subject=s.subject,
            trace_id=uuid4(),
        )


def test_fields_must_be_declared_mapped_inputs_and_required_ones_present() -> None:
    s = Scenario()
    with pytest.raises(AgentError, match="action_field_mapping_required"):
        s.select({str(uuid4()): "x"})
    with pytest.raises((RuntimeValidationError, AgentError)):
        s.select({})


def test_a_non_active_conversation_or_stale_revision_is_rejected() -> None:
    s = Scenario()
    s.conversation = SimpleNamespace(status="closed", revision=3)
    with pytest.raises(AgentError, match="conversation_not_active"):
        s.select({str(s.entry.id): "K-1"})
    s.conversation = SimpleNamespace(status="active", revision=4)
    with pytest.raises(AgentError, match="conversation_revision_conflict"):
        s.select({str(s.entry.id): "K-1"})


def test_a_call_for_another_publication_is_rejected() -> None:
    s = Scenario()
    s.call.capability = SimpleNamespace(**{**vars(s.reference), "publication_id": uuid4()})
    with pytest.raises(AgentError, match="action_selection_invalid"):
        s.select({str(s.entry.id): "K-1"})


def test_the_session_offer_tool_carries_only_the_fields_object_and_is_not_a_query_tool() -> None:
    parameters = {"type": "object", "properties": {"k": {"type": "string"}}, "required": ["k"]}
    item = SimpleNamespace(
        kind="Action",
        enterprise_parameters=parameters,
        name="写入记录",
        description="外部写入",
        reference=SimpleNamespace(publication_id=uuid4()),
    )
    context = SimpleNamespace(
        layers=(None, None, SimpleNamespace(items=(item,)), SimpleNamespace(items=()))
    )
    (tool,) = build_tools(context)  # type: ignore[arg-type]
    assert tool.name == "offer_1" and tool.kind == "Action" and tool.enterprise is True
    assert tool.targeted is False and tool.deployment_id is None
    assert tool.parameters == {
        "type": "object",
        "properties": {"fields": parameters},
        "required": ["fields"],
        "additionalProperties": False,
    }


def test_the_worker_builds_an_enterprise_preparation_from_the_stored_call() -> None:
    s = Scenario()
    s.call.input = {"fields": {str(s.entry.id): "K-1"}}
    tool = SimpleNamespace(enterprise=True, deployment_id=None, task_revisions=())
    request = action_preparation(s.call, tool, 3)  # type: ignore[arg-type]
    assert isinstance(request, EnterpriseActionPreparation)
    assert (
        request.fields == {str(s.entry.id): "K-1"} and request.expected_conversation_revision == 3
    )


def test_offer_display_labels_come_from_the_blueprint_fields() -> None:
    s = Scenario()
    offer = SimpleNamespace(
        request=s.preparation({str(s.entry.id): "K-1"}),
        capability=s.reference,
        conversation_id=s.conversation_id,
    )
    s.actions.read_offer = lambda *_a, **_k: offer  # type: ignore[method-assign]
    display = s.actions.offer_display(uuid4(), subject=s.subject, trace_id=uuid4())
    assert display == {str(s.entry.id): {"label": s.entry.name, "file_name": None}}


class Execution:
    def __init__(self) -> None:
        self.s = Scenario()
        self.links: dict[UUID, EnterpriseActionExecutionLink] = {}
        self.ledger: dict[UUID, Any] = {}
        self.enqueue = Mock(side_effect=self._enqueue)
        self.invocation = SimpleNamespace(
            id=uuid4(),
            offer_id=uuid4(),
            owner_id=self.s.subject.id,
            conversation_id=self.s.conversation_id,
            execution_id=uuid4(),
            trace_id=uuid4(),
            capability=SimpleNamespace(
                business_id=self.s.reference.business_id,
                business_version_id=self.s.reference.business_version_id,
                publication_id=self.s.reference.publication_id,
            ),
        )
        self.offer = SimpleNamespace(
            id=self.invocation.offer_id,
            capability=self.invocation.capability,
            request=self.s.preparation({str(self.s.entry.id): "K-1"}),
        )
        self.confirm_get = Mock()
        queries = SimpleNamespace(
            capabilities=SimpleNamespace(
                enqueue=self.enqueue, ledger=SimpleNamespace(get=lambda i: self.ledger[i])
            ),
            action_command=self._command,
        )
        service = object.__new__(ConversationActionExecution)
        service.repository = SimpleNamespace(  # type: ignore[assignment]
            transaction=nullcontext,
            find=lambda _i: None,
            find_enterprise=lambda i: self.links.get(i),
            add_enterprise=lambda link: self.links.__setitem__(link.invocation_id, link),
        )
        service.confirmations = SimpleNamespace(  # type: ignore[assignment]
            repository=SimpleNamespace(get=lambda _i: self.invocation), get=self.confirm_get
        )
        service.projections = SimpleNamespace(  # type: ignore[assignment]
            publications=SimpleNamespace(resolve_available=lambda _i: self.s.candidate)
        )
        service.enterprise = queries  # type: ignore[assignment]
        service._current = lambda *_a, **_k: self.offer  # type: ignore[method-assign]
        self.service = service

    def _command(self, candidate: Any, fields: Any, subject: Any, trace: Any, **kw: Any) -> Any:
        self.kwargs = kw
        self.fields = fields
        return SimpleNamespace(
            origin="conversation_action",
            conversation_action=kw["conversation_action"],
            initiated_by=subject.id,
            idempotency_key=kw["key"],
            business_id=self.s.reference.business_id,
            business_version_id=self.s.reference.business_version_id,
        )

    def _enqueue(self, command: Any) -> Any:
        value = SimpleNamespace(
            id=uuid4(),
            state="queued",
            command=command,
            updated_at=datetime.now(UTC),
        )
        self.ledger[value.id] = value
        return value

    def forward(self) -> VerifiedForward:
        return VerifiedForward(
            invocation_ref=self.invocation.id,
            execution_id=self.invocation.execution_id,
            trace_id=self.invocation.trace_id,
            mode="action",
        )


def test_execute_enqueues_one_conversation_action_and_is_idempotent_on_reforward() -> None:
    e = Execution()
    first = e.service.execute(e.forward())
    again = e.service.execute(e.forward())
    assert first == again and e.enqueue.call_count == 1
    assert first.result.kind == "enterprise_action" and first.result.state == "pending"
    assert e.kwargs["key"] == f"conversation-action:{e.invocation.id}"
    reference = e.kwargs["conversation_action"]
    assert (reference.conversation_id, reference.offer_id, reference.confirmation_id) == (
        e.invocation.conversation_id,
        e.offer.id,
        e.invocation.id,
    )
    assert e.fields == {str(e.s.entry.id): "K-1"} and e.confirm_get.call_count == 1
    (link,) = e.links.values()
    assert link.capability_invocation_id == first.result.command_ref


@pytest.mark.parametrize(
    ("state", "expected"),
    [
        ("queued", "pending"),
        ("dispatching", "dispatching"),
        ("verified", "succeeded"),
        ("failed", "failed"),
        ("rejected", "failed"),
        ("result_unknown", "outcome_unknown"),
        ("awaiting_event", "outcome_unknown"),
    ],
)
def test_receipt_maps_ledger_states_to_the_five_agent_states(state: str, expected: str) -> None:
    assert ENTERPRISE_STATES[state] == expected
    e = Execution()
    e.service.execute(e.forward())
    (link,) = e.links.values()
    e.ledger[link.capability_invocation_id].state = state
    receipt = e.service._receipt(e.invocation, e.offer, link)  # type: ignore[arg-type]
    assert receipt.result.state == expected and receipt.mode == "action"


def test_a_receipt_for_a_foreign_ledger_row_is_a_source_conflict() -> None:
    e = Execution()
    e.service.execute(e.forward())
    (link,) = e.links.values()
    e.ledger[link.capability_invocation_id].command.idempotency_key = "conversation-action:other"
    with pytest.raises(AgentError, match="action_execution_source_conflict"):
        e.service._receipt(e.invocation, e.offer, link)  # type: ignore[arg-type]


def test_the_dispatch_guard_requires_the_stored_link_and_the_same_command() -> None:
    e = Execution()
    e.service.execute(e.forward())
    (link,) = e.links.values()
    stored = e.ledger[link.capability_invocation_id]
    stored.command.fingerprint = lambda: "same"
    e.service.guard_enterprise(stored.command)
    other = SimpleNamespace(**{**vars(stored.command), "fingerprint": lambda: "different"})
    from agent_platform_api.authorization.errors import AccessDeniedError

    with pytest.raises(AccessDeniedError):
        e.service.guard_enterprise(other)  # type: ignore[arg-type]
    e.links.clear()
    with pytest.raises(AccessDeniedError):
        e.service.guard_enterprise(stored.command)


def test_the_runtime_action_test_rejects_an_enterprise_action_explicitly() -> None:
    from agent_platform_api.agent.runtime_action_testing import AgentRuntimeActionTesting

    s = Scenario()
    service = object.__new__(AgentRuntimeActionTesting)
    with pytest.raises(AgentError, match="enterprise_action_runtime_test_unsupported"):
        service.prepare(uuid4(), s.preparation({}), subject=s.subject, trace_id=uuid4())


class WorkerFixture:
    def __init__(self, state: str, after: str | None = None) -> None:
        from agent_platform_api.agent.enterprise_actions import EnterpriseActionWorker

        self.value = SimpleNamespace(
            id=uuid4(),
            state=state,
            command=SimpleNamespace(origin="conversation_action", trace_id=uuid4()),
        )
        self.runtime = SimpleNamespace(
            dispatch=Mock(side_effect=self._dispatch), verify_once=Mock()
        )
        self.after = after
        execution = SimpleNamespace(
            enterprise=SimpleNamespace(capabilities=self.runtime), guard_enterprise=Mock()
        )
        invocations = SimpleNamespace(
            get=lambda _i: self.value, pending_conversation_actions=lambda _l: (self.value.id,)
        )
        self.worker = EnterpriseActionWorker(execution, invocations)  # type: ignore[arg-type]

    def _dispatch(self, _id: UUID, *, context_guard: Any) -> None:
        assert context_guard is not None
        self.value.state = self.after or "verified"


def test_the_worker_dispatches_a_queued_write_with_the_guard_and_never_auto_verifies_it() -> None:
    f = WorkerFixture("queued")
    assert f.worker.run_once() == (f.value.id,)
    f.runtime.dispatch.assert_called_once()
    f.runtime.verify_once.assert_not_called()


def test_an_unknown_result_is_verified_once_after_dispatch_or_when_found_unknown() -> None:
    f = WorkerFixture("queued", after="result_unknown")
    assert f.worker.run(f.value.id) is True
    f.runtime.verify_once.assert_called_once()
    g = WorkerFixture("result_unknown")
    assert g.worker.run(g.value.id) is True
    g.runtime.dispatch.assert_not_called()
    g.runtime.verify_once.assert_called_once()


@pytest.mark.parametrize("state", ["verified", "failed", "rejected", "dispatching"])
def test_the_worker_ignores_settled_invocations(state: str) -> None:
    f = WorkerFixture(state)
    assert f.worker.run(f.value.id) is False
    f.runtime.dispatch.assert_not_called()
    f.runtime.verify_once.assert_not_called()


def test_the_worker_ignores_other_origins() -> None:
    f = WorkerFixture("queued")
    f.value.command.origin = "agent_session"
    assert f.worker.run(f.value.id) is False
    f.runtime.dispatch.assert_not_called()


def test_the_enterprise_projection_comes_from_declared_fields_not_from_ui_fields(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from agent_platform_api.agent import action_projection
    from agent_platform_api.agent.action_projection import BusinessActionProjection

    monkeypatch.setattr(action_projection, "ProjectedAction", ProjectedAction.model_construct)

    blueprint, parts = action_parts()
    mapping = SimpleNamespace(
        business_id=uuid4(), business_version_id=uuid4(), operation="enterprise_action"
    )
    candidate = SimpleNamespace(mapping=mapping, declaration=parts["declaration"])
    projection = object.__new__(BusinessActionProjection)
    projection.queries = SimpleNamespace(  # type: ignore[assignment]
        human=SimpleNamespace(
            versions=SimpleNamespace(version=lambda *_a: SimpleNamespace(blueprint=blueprint))
        )
    )
    projection.authority = SimpleNamespace(require=Mock())  # type: ignore[assignment]
    assert blueprint.runtime_definition.capability_actions[0].input_mapping is not None  # type: ignore[union-attr]
    shown = projection._enterprise(candidate, Subject(uuid4(), SubjectKind.HUMAN), uuid4())  # type: ignore[arg-type]
    (field,) = shown.interaction.fields
    assert field.id == parts["entry"].id and field.label == parts["entry"].name
    assert field.readonly is False and field.required == parts["entry"].required
    assert not blueprint.ui_fields
