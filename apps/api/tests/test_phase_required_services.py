"""Real service validation with in-memory persistence and fixed authority/projection ports.

No engine, database, provider or routing call occurs. Frozen models and saved instance fields
are real domain objects; the ports only supply those facts and retain explicit offers/commands.
"""

from contextlib import nullcontext
from datetime import UTC, datetime
from types import SimpleNamespace
from typing import Any, cast
from uuid import UUID, uuid4

import pytest
from pydantic import ValidationError

from agent_platform_api.agent.action_confirmation_domain import (
    ActionConfirmationRequest,
    ActionOffer,
    ConfirmedActionInvocation,
    StartActionPreparation,
    TaskActionPreparation,
)
from agent_platform_api.agent.action_confirmations import ConversationActions
from agent_platform_api.agent.action_projection import StartTarget, TaskTarget
from agent_platform_api.agent.context import CapabilityContext
from agent_platform_api.agent.conversation_domain import Conversation
from agent_platform_api.agent.domain import AssembledCapability
from agent_platform_api.agent.errors import AgentError
from agent_platform_api.agent.router import RoutingDecision
from agent_platform_api.agent.routing_domain import AssistantResponse
from agent_platform_api.authorization.domain import PrincipalFacts, Subject, SubjectKind
from agent_platform_api.business.domain import Blueprint, TaskActionName
from agent_platform_api.business.readiness import Readiness
from agent_platform_api.business.version import BusinessVersion, snapshot_hash
from agent_platform_api.runtime.domain import (
    BusinessInstance,
    BusinessStart,
    CommandReceipt,
    FieldValue,
    RuntimeValidationError,
    WorkflowDeployment,
)
from agent_platform_api.runtime.query_models import (
    DeploymentOption,
    RuntimeAction,
    RuntimeField,
    RuntimeSummary,
    StartInteraction,
    TaskInteraction,
)
from agent_platform_api.runtime.service import RuntimeService
from agent_platform_api.runtime.task_action_service import TaskActionService
from agent_platform_api.runtime.tasks import HumanTask, TaskActionRequest, TaskParticipant


class MemoryConfirmations:
    def __init__(self) -> None:
        self.offers: dict[UUID, ActionOffer] = {}
        self.confirmations: dict[UUID, ConfirmedActionInvocation] = {}

    def transaction(self) -> nullcontext[None]:
        return nullcontext()

    def offer(self, identifier: UUID) -> ActionOffer:
        return self.offers[identifier]

    def existing_offer(self, conversation_id: UUID, key: str) -> ActionOffer | None:
        return next(
            (
                o
                for o in self.offers.values()
                if o.conversation_id == conversation_id and o.request.idempotency_key == key
            ),
            None,
        )

    def add_offer(self, offer: ActionOffer) -> None:
        self.offers[offer.id] = offer

    def existing(self, conversation_id: UUID, key: str) -> ConfirmedActionInvocation | None:
        return next(
            (
                c
                for c in self.confirmations.values()
                if c.conversation_id == conversation_id and c.request.idempotency_key == key
            ),
            None,
        )

    def confirmation(self, offer_id: UUID) -> ConfirmedActionInvocation | None:
        return next((c for c in self.confirmations.values() if c.offer_id == offer_id), None)

    def add_confirmation(self, invocation: ConfirmedActionInvocation) -> None:
        self.confirmations[invocation.id] = invocation


class PhaseScenario:
    def __init__(self) -> None:
        self.now = datetime.now(UTC)
        self.subject = Subject(uuid4(), SubjectKind.HUMAN)
        self.starter, self.current, self.future, self.external = (str(uuid4()) for _ in range(4))
        role_id, need_id = uuid4(), uuid4()
        data: dict[str, Any] = {
            "schema_version": "2",
            "metadata": {"name": "Phase validation", "purpose": "Isolated service regression"},
            "fields": [
                {
                    "id": identifier,
                    "name": name,
                    "field_type": "text",
                    "required": True,
                    "source": {"kind": "PlatformOwned"},
                }
                for identifier, name in (
                    (self.starter, "Reason"),
                    (self.current, "Decision"),
                    (self.future, "Fulfillment"),
                )
            ]
            + [
                {
                    "id": self.external,
                    "name": "External",
                    "field_type": "text",
                    "source": {
                        "kind": "Snapshot",
                        "source": {"resource_id": uuid4(), "version": "1"},
                        "external_key": "result",
                    },
                }
            ],
            "statuses": [{"id": uuid4(), "code": "open", "label": "Open", "initial": True}],
            "workflow": {
                "id": uuid4(),
                "revision": 1,
                "bpmn_xml": '<definitions xmlns="http://www.omg.org/spec/BPMN/20100524/MODEL">'
                '<process id="flow"><userTask id="review"/><userTask id="fulfill"/>'
                "</process></definitions>",
                "nodes": [
                    {"id": n, "name": n, "kind": "human_task"} for n in ("review", "fulfill")
                ],
            },
            "requirements": [
                {
                    "id": need_id,
                    "kind": "business_role",
                    "description": "Reviewer",
                    "source_node_id": "review",
                    "confirmed": True,
                }
            ],
            "bindings": [
                {
                    "requirement_id": need_id,
                    "reference": {"resource_id": role_id, "version": "1"},
                    "confirmed_by": self.subject.id,
                    "confirmed_at": self.now,
                }
            ],
            "runtime_definition": {
                "human_tasks": [
                    {
                        "node_id": node,
                        "assignment": {
                            "mode": "pool",
                            "user_ids": [],
                            "scope": {"role_ids": [role_id]},
                        },
                        "actions": [
                            {
                                "action": a,
                                "actor": "assignee",
                                "outcome": a,
                                **({"target_node_id": "fulfill"} if a == "return" else {}),
                            }
                            for a in ("submit", "approve", "complete", "reject", "return")
                        ]
                        + [
                            {"action": "claim", "actor": "candidate"},
                            {"action": "release", "actor": "assignee"},
                        ],
                        "forbid_self_approval": True,
                        "editable_field_ids": editable,
                    }
                    for node, editable in (
                        ("review", [self.current, self.external]),
                        ("fulfill", [self.future]),
                    )
                ]
            },
        }
        blueprint = Blueprint.model_validate(data)
        self.version = BusinessVersion(
            id=uuid4(),
            business_id=uuid4(),
            revision=1,
            blueprint=blueprint,
            dependencies=(),
            readiness=Readiness(
                facts=(), design_ready=True, test_ready=True, evidence_origin="synthetic"
            ),
            actor_id=self.subject.id,
            trace_id=uuid4(),
            frozen_at=self.now,
            integrity_hash=snapshot_hash({"blueprint": blueprint.model_dump(mode="json")}),
        )
        self.deployment = WorkflowDeployment(
            id=uuid4(),
            business_id=self.version.business_id,
            version_id=self.version.id,
            snapshot_hash=self.version.integrity_hash,
            artifact_hash="a" * 64,
            process_key="memory-flow",
            artifact="fixture",
            engine_deployment_id="deployed",
            definition_id="definition",
            created_at=self.now,
        )
        self.instance = BusinessInstance(
            id=uuid4(),
            business_id=self.version.business_id,
            version_id=self.version.id,
            deployment_id=self.deployment.id,
            definition_id="definition",
            applicant_id=uuid4(),
            source="api",
            fields={self.starter: "request"},
            business_status_id=blueprint.statuses[0].id,
            workflow_state="running",
            integration_status="succeeded",
            revision=7,
            created_at=self.now,
            updated_at=self.now,
        )
        self.task = HumanTask(
            id=uuid4(),
            instance_id=self.instance.id,
            engine_task_id="review-1",
            node_id="review",
            state="assigned",
            participants=(TaskParticipant(id=uuid4(), user_id=self.subject.id),),
            revision=3,
            created_at=self.now,
            updated_at=self.now,
        )
        self.stored: list[tuple[BusinessInstance, CommandReceipt]] = []
        self.admissions: dict[UUID, object] = {}
        self.versions = SimpleNamespace(version=lambda *_: self.version)
        self.store = SimpleNamespace(
            transaction=nullcontext,
            deployment=lambda _: self.deployment,
            existing=lambda *_: None,
            instance=lambda _: self.instance,
            store_instance=lambda instance, receipt: self.stored.append((instance, receipt)),
            admission=self.admissions.get,
            bind_admission=self.admissions.__setitem__,
        )
        self.runtime = RuntimeService(cast(Any, self.store), cast(Any, self.versions))
        principal = PrincipalFacts(self.subject, enabled=True, business_roles=(role_id,))
        self.human = SimpleNamespace(
            runtime=self.store,
            versions=self.versions,
            authorization=SimpleNamespace(
                directory=SimpleNamespace(principal=lambda _: principal),
                task_decision=lambda *_, **__: SimpleNamespace(allowed=True),
            ),
        )
        self.actions = TaskActionService(
            cast(Any, self.human), cast(Any, SimpleNamespace(participant_origin=lambda *_: None))
        )

    def validate(self, action: TaskActionName, fields: dict[str, FieldValue]) -> None:
        task = self.task
        if action == "claim":
            task = task.model_copy(
                update={
                    "state": "unclaimed",
                    "participants": (),
                    "candidate_ids": (self.subject.id,),
                }
            )
        request = TaskActionRequest(
            action=action,
            expected_revision=task.revision,
            idempotency_key="phase-validate",
            confirmed=True,
            fields=fields,
            comment="Explicit reason",
        )
        self.actions.validate(task, self.instance, request, self.subject, uuid4())

    def conversation(
        self, action: TaskActionName | None
    ) -> tuple[ConversationActions, MemoryConfirmations, Conversation, UUID, UUID]:
        reference = AssembledCapability(
            publication_id=uuid4(),
            candidate_id=uuid4(),
            digest="b" * 64,
            business_id=self.version.business_id,
            business_version_id=self.version.id,
            business_hash=self.version.integrity_hash,
            capability_id=uuid4(),
            capability_version="1",
        )
        conversation = Conversation(
            id=uuid4(),
            owner_id=self.subject.id,
            agent_id=uuid4(),
            agent_version_id=uuid4(),
            agent_hash="c" * 64,
            configuration_id=uuid4(),
            entry_revision=1,
            entry_digest="d" * 64,
            mode="candidate_test",
            channel="web",
            title="Phase test",
            idempotency_key="conversation",
            request_hash="e" * 64,
            revision=1,
            trace_id=uuid4(),
            created_at=self.now,
            updated_at=self.now,
        )
        response = AssistantResponse(
            id=uuid4(),
            claim_id=uuid4(),
            turn_id=uuid4(),
            conversation_id=conversation.id,
            owner_id=self.subject.id,
            decision=RoutingDecision(
                outcome="single_match",
                requires_confirmation=True,
                choices=(
                    CapabilityContext(
                        reference=reference,
                        name="Phase action",
                        kind="Action",
                        description="Existing published capability",
                    ),
                ),
            ),
            text="Confirm the selected action",
            evidence_kind="test_adapter",
            created_at=self.now,
            integrity_hash="f" * 64,
        )
        fields = tuple(
            RuntimeField(
                id=f.id,
                label=f.name,
                section="Details",
                field_type=f.field_type,
                required=f.required,
                readonly=action is not None and str(f.id) != self.current,
                validation=f.validation,
                value=self.instance.fields.get(str(f.id)),
            )
            for f in self.version.blueprint.fields
        )
        interaction: StartInteraction | TaskInteraction
        if action is None:
            interaction = StartInteraction(
                deployment=DeploymentOption(
                    id=self.deployment.id,
                    business_id=self.version.business_id,
                    version_id=self.version.id,
                    business_name="Phase test",
                    ready=True,
                ),
                fields=fields,
            )
        else:
            task = self.task
            if action == "claim":
                task = task.model_copy(
                    update={
                        "state": "unclaimed",
                        "participants": (),
                        "candidate_ids": (self.subject.id,),
                    }
                )
            interaction = TaskInteraction(
                task=task,
                summary=RuntimeSummary.from_instance(
                    self.instance, name="Phase test", status_label="Open"
                ),
                node_name="Review",
                fields=fields,
                actions=(
                    RuntimeAction(
                        action=action, enabled=True, requires_reason=action in ("reject", "return")
                    ),
                ),
            )
        candidate = SimpleNamespace(
            id=reference.candidate_id,
            digest=reference.digest,
            business_hash=reference.business_hash,
            mapping=SimpleNamespace(
                business_id=reference.business_id, business_version_id=reference.business_version_id
            ),
            declaration=SimpleNamespace(
                id=reference.capability_id, version=reference.capability_version
            ),
        )
        routing = SimpleNamespace(
            turns=SimpleNamespace(conversations=SimpleNamespace(get=lambda *_, **__: conversation)),
            get=lambda *_, **__: response,
        )
        projection = SimpleNamespace(
            queries=SimpleNamespace(human=self.human),
            inspect=lambda *_, **__: SimpleNamespace(candidate=candidate, interaction=interaction),
        )
        repository = MemoryConfirmations()
        service = ConversationActions(
            cast(Any, repository), cast(Any, routing), cast(Any, projection)
        )
        return service, repository, conversation, response.turn_id, reference.publication_id


@pytest.mark.parametrize("conversation", [False, True])
def test_runtime_start_defers_both_human_fields_and_preserves_the_frozen_version(
    conversation: bool,
) -> None:
    s = PhaseScenario()
    frozen = s.version.model_dump_json()
    request = BusinessStart(
        deployment_id=s.deployment.id,
        source="conversation" if conversation else "api",
        idempotency_key="phase-start",
        fields={s.starter: "reason"},
    )
    if conversation:
        receipt = s.runtime.start_from_conversation(
            request, actor_id=s.subject.id, trace_id=uuid4(), confirmation_ref=uuid4()
        )
    else:
        receipt = s.runtime.start(request, actor_id=s.subject.id, trace_id=uuid4())
    assert receipt.state == "pending"
    assert len(s.stored) == 1 and s.stored[0][0].fields == {s.starter: "reason"}
    assert s.version.model_dump_json() == frozen


@pytest.mark.parametrize(
    "problem,error",
    [
        ("missing", "required_business_field"),
        ("type", "invalid_field_type"),
        ("source", "external_source_is_not_client_owned"),
        ("unknown", "unknown_business_field"),
    ],
)
def test_start_service_still_rejects_invalid_values_without_creating_an_instance(
    problem: str,
    error: str,
) -> None:
    s = PhaseScenario()
    values: dict[str, FieldValue] = {s.starter: "reason"}
    if problem == "missing":
        values = {}
    else:
        values[{"type": s.current, "source": s.external, "unknown": str(uuid4())}[problem]] = (
            123 if problem == "type" else "forged"
        )
    with pytest.raises(RuntimeValidationError, match=error):
        s.runtime.start(
            BusinessStart(
                deployment_id=s.deployment.id,
                source="api",
                idempotency_key="bad-start",
                fields=values,
            ),
            actor_id=s.subject.id,
            trace_id=uuid4(),
        )
    assert s.stored == []


@pytest.mark.parametrize("action", ["submit", "approve", "complete"])
def test_task_service_requires_current_field_only_and_never_rewrites_history(
    action: TaskActionName,
) -> None:
    s = PhaseScenario()
    before = (s.version.model_dump_json(), s.instance.model_dump_json(), s.task.model_dump_json())
    invalid_fields: tuple[dict[str, FieldValue], ...] = ({}, {s.current: "   "})
    for fields in invalid_fields:
        with pytest.raises(RuntimeValidationError, match="required_business_field"):
            s.validate(action, fields)
    s.validate(action, {s.current: "approved"})
    after = (s.version.model_dump_json(), s.instance.model_dump_json(), s.task.model_dump_json())
    assert after == before
    assert s.stored == []


@pytest.mark.parametrize("action", ["reject", "return"])
def test_task_service_can_release_before_later_fields_exist_but_keeps_starter_required(
    action: TaskActionName,
) -> None:
    s = PhaseScenario()
    original = s.instance.model_dump_json()
    s.validate(action, {})
    assert s.instance.model_dump_json() == original
    s.instance = s.instance.model_copy(update={"fields": {}})
    with pytest.raises(RuntimeValidationError, match="required_business_field"):
        s.validate(action, {})


def test_claim_skips_required_fields_while_other_actions_remain_strict() -> None:
    s = PhaseScenario()
    s.instance = s.instance.model_copy(update={"fields": {}})
    s.validate("claim", {})
    with pytest.raises(RuntimeValidationError, match="required_business_field"):
        s.validate("release", {})


@pytest.mark.parametrize(
    "problem,error",
    [
        ("type", "invalid_field_type"),
        ("source", "external_source_is_not_client_owned"),
        ("future", "field_not_editable_at_node"),
    ],
)
def test_release_does_not_bypass_type_source_or_node_ownership(problem: str, error: str) -> None:
    s = PhaseScenario()
    field = {"type": s.current, "source": s.external, "future": s.future}[problem]
    with pytest.raises(RuntimeValidationError, match=error):
        s.validate("reject", {field: 123 if problem == "type" else "forged"})
    assert s.instance.fields == {s.starter: "request"}


@pytest.mark.parametrize(
    "action", [None, "reject", "return", "claim", "submit", "approve", "complete"]
)
def test_conversation_offer_and_confirmation_share_phase_rules_without_runtime_writes(
    action: TaskActionName | None,
) -> None:
    s = PhaseScenario()
    before = (s.version.model_dump_json(), s.instance.model_dump_json(), s.task.model_dump_json())
    service, repository, conversation, turn_id, publication = s.conversation(action)
    request: StartActionPreparation | TaskActionPreparation
    if action is None:
        request = StartActionPreparation(
            publication_id=publication,
            target=StartTarget(deployment_id=s.deployment.id),
            fields={s.starter: "reason"},
            expected_conversation_revision=1,
            idempotency_key="offer",
        )
    else:
        request = TaskActionPreparation(
            publication_id=publication,
            target=TaskTarget(task_id=s.task.id),
            fields={s.current: "approved"} if action in ("submit", "approve", "complete") else {},
            expected_task_revision=s.task.revision,
            comment="Explicit reason",
            expected_conversation_revision=1,
            idempotency_key="offer",
        )
    offer = service.prepare(conversation.id, turn_id, request, subject=s.subject, trace_id=uuid4())
    confirmation = ActionConfirmationRequest(
        offer_hash=offer.integrity_hash,
        expected_conversation_revision=1,
        confirmed=True,
        idempotency_key="confirmation",
    )
    invocation = service.confirm(offer.id, confirmation, subject=s.subject, trace_id=uuid4())
    repeated = service.confirm(offer.id, confirmation, subject=s.subject, trace_id=uuid4())
    assert repeated == invocation
    assert len(repository.offers) == len(repository.confirmations) == 1
    assert s.stored == [] and s.admissions == {}
    after = (s.version.model_dump_json(), s.instance.model_dump_json(), s.task.model_dump_json())
    assert after == before


@pytest.mark.parametrize(
    "action,problem,error",
    [
        (None, "missing", "required_business_field"),
        ("submit", "missing", "required_business_field"),
        ("approve", "missing", "required_business_field"),
        ("complete", "missing", "required_business_field"),
        ("reject", "future", "action_field_mapping_required"),
        ("return", "reason", "action_reason_required"),
    ],
)
def test_conversation_rejects_invalid_offer_without_saving_confirmation(
    action: TaskActionName | None,
    problem: str,
    error: str,
) -> None:
    s = PhaseScenario()
    service, repository, conversation, turn_id, publication = s.conversation(action)
    request: StartActionPreparation | TaskActionPreparation
    if action is None:
        request = StartActionPreparation(
            publication_id=publication,
            target=StartTarget(deployment_id=s.deployment.id),
            expected_conversation_revision=1,
            idempotency_key="bad",
        )
    else:
        request = TaskActionPreparation(
            publication_id=publication,
            target=TaskTarget(task_id=s.task.id),
            fields={s.future: "forged"} if problem == "future" else {},
            expected_task_revision=s.task.revision,
            comment="" if problem == "reason" else "Explicit reason",
            expected_conversation_revision=1,
            idempotency_key="bad",
        )
    with pytest.raises((RuntimeValidationError, AgentError), match=error):
        service.prepare(conversation.id, turn_id, request, subject=s.subject, trace_id=uuid4())
    assert not repository.offers and not repository.confirmations and not s.stored


def test_rejection_request_still_requires_explicit_reason() -> None:
    with pytest.raises(ValidationError, match="reason_required"):
        TaskActionRequest(
            action="reject", expected_revision=1, idempotency_key="bad", confirmed=True
        )
