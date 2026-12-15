from datetime import UTC, datetime
from typing import Any
from uuid import UUID, uuid4

from agent_platform_api.authorization.domain import (
    AuthorizationDecision,
    DecisionEffect,
    HumanTaskFacts,
    Subject,
    SubjectKind,
    TaskActorRelation,
)
from agent_platform_api.authorization.errors import AccessDeniedError
from agent_platform_api.business.domain import (
    Blueprint,
    HumanTaskDefinition,
    TaskActionDefinition,
    TaskAssignment,
)
from agent_platform_api.business.version import snapshot_hash

from .assignment import in_human_scope, may_handle
from .decision_batch import active_batch
from .domain import (
    BusinessInstance,
    CommandReceipt,
    FieldValue,
    RuntimeConflict,
    RuntimeValidationError,
)
from .fields import phase_required_ids, validate_fields
from .rules import evaluate_rule
from .task_commands import TaskCommand, TaskCommandRepository
from .task_lifecycle import OPEN, actor_relations, operator_acting_user, plan_action
from .task_service import HumanTaskService, _node_role, subject_context
from .tasks import HumanTask, TaskActionRequest


class TaskActionService:
    """Current authority and typed action validation around a durable, engine-free enqueue."""

    def __init__(self, human: HumanTaskService, commands: TaskCommandRepository) -> None:
        self.human, self.commands = human, commands

    def receipt(self, command_id: UUID, *, subject: Subject, trace_id: UUID) -> CommandReceipt:
        with self.commands.transaction():
            receipt = self.human.runtime.receipt(command_id)
            if (
                receipt.kind != "task"
                or subject.kind is not SubjectKind.HUMAN
                or subject.id != receipt.actor_id
            ):
                raise AccessDeniedError()
            command = self.resolve_command(receipt)
            self.validate(
                command.before,
                self.human.runtime.instance(command.instance_id),
                command.request,
                subject,
                trace_id,
                validate_inputs=False,
            )
            return receipt

    def resolve_command(self, receipt: CommandReceipt) -> TaskCommand:
        """Resolve immutable task causation before dispatch or observation of any effect."""
        command = self.commands.command(receipt.id)
        instance = self.human.runtime.instance(command.instance_id)
        self.human.binding.instance(instance, self.human.runtime)
        current = self.human.tasks.task(receipt.target_id)
        if (
            receipt.kind != "task"
            or command.id != receipt.id
            or (receipt.business_id, receipt.version_id)
            != (instance.business_id, instance.version_id)
            or any(
                (task.id, task.instance_id, task.node_id, task.engine_task_id)
                != (
                    receipt.target_id,
                    instance.id,
                    command.before.node_id,
                    command.before.engine_task_id,
                )
                for task in (command.before, command.after, current)
            )
            or receipt.key != command.request.idempotency_key
            or receipt.request_hash
            != snapshot_hash(
                {
                    "kind": "task",
                    "task_id": str(receipt.target_id),
                    "request": command.request.model_dump(mode="json"),
                }
            )
        ):
            raise RuntimeConflict("workflow_target_mismatch")
        return command

    def read(self, task_id: UUID, *, subject: Subject, trace_id: UUID) -> HumanTask:
        with self.commands.transaction():
            batch = active_batch()
            task = batch.tasks.get(task_id) if batch is not None else None
            if task is None:
                task = self.human.tasks.task(task_id)
            if batch is not None and task.instance_id in batch.instances:
                instance = batch.instances[task.instance_id]
            else:
                instance = self.human.runtime.instance(task.instance_id)
                if batch is not None:
                    batch.instances[task.instance_id] = instance
            binding_key = (instance.id, instance.deployment_id)
            if batch is None or binding_key not in batch.deployments:
                deployment = self.human.binding.instance(instance, self.human.runtime)
                if batch is not None:
                    batch.deployments[binding_key] = deployment
            original = next(
                (
                    p.user_id
                    for p in task.participants
                    if p.placement == "original" and p.state in OPEN
                ),
                None,
            )
            owner = Subject(original, SubjectKind.HUMAN) if original else None
            delegate_id = next(
                (p.delegate_id for p in task.participants if p.state == "delegated"), None
            )
            facts = HumanTaskFacts(
                (
                    TaskActorRelation.ASSIGNEE,
                    TaskActorRelation.PARTICIPANT,
                    TaskActorRelation.DELEGATE,
                    TaskActorRelation.CANDIDATE_USER,
                    TaskActorRelation.APPLICANT,
                ),
                assignee=owner,
                participant_ids=tuple(p.user_id for p in task.participants),
                candidate_user_ids=task.candidate_ids if task.state == "unclaimed" else (),
                delegate=Subject(delegate_id, SubjectKind.HUMAN) if delegate_id else None,
                applicant=Subject(instance.applicant_id, SubjectKind.HUMAN),
            )
            decision = self.human.authorization.task_decision(
                subject, instance, task.id, "read", facts, owner=owner, trace_id=trace_id
            )
            if not decision.allowed:
                raise AccessDeniedError(decision)
            return task

    def submit(
        self, task_id: UUID, request: TaskActionRequest, *, subject: Subject, trace_id: UUID
    ) -> CommandReceipt:
        digest = snapshot_hash(
            {"kind": "task", "task_id": str(task_id), "request": request.model_dump(mode="json")}
        )
        with self.commands.transaction():
            current = self.human.tasks.task(task_id)
            instance = self.human.runtime.instance(current.instance_id)
            previous = self.human.runtime.existing(subject.id, request.idempotency_key)
            if previous:
                if (
                    previous.kind != "task"
                    or previous.request_hash != digest
                    or previous.target_id != task_id
                ):
                    raise RuntimeConflict("idempotency_key_conflict")
                saved = self.resolve_command(previous)
                self.validate(saved.before, instance, request, subject, trace_id)
                return previous
            definition, fields, targets = self.validate(
                current, instance, request, subject, trace_id
            )
            if instance.workflow_state != "running":
                raise RuntimeConflict("instance_not_running")
            acting = self.acting_user(current, definition, instance, subject)
            transition = plan_action(
                current,
                definition,
                request,
                acting,
                instance.applicant_id,
                eligible_targets=targets,
            )
            now, identifier = datetime.now(UTC), uuid4()
            receipt = CommandReceipt(
                id=identifier,
                target_id=current.id,
                business_id=instance.business_id,
                version_id=instance.version_id,
                actor_id=subject.id,
                kind="task",
                key=request.idempotency_key,
                request_hash=digest,
                state="pending",
                revision=1,
                trace_id=trace_id,
                created_at=now,
                updated_at=now,
            )
            command = TaskCommand(
                id=identifier,
                instance_id=instance.id,
                instance_revision=instance.revision,
                before=current,
                after=transition.task,
                request=request,
                engine_action=transition.engine_action,
                event_type=transition.event_type,
                outcome=transition.outcome,
                engine_user_id=transition.engine_user_id,
                fields=fields,
            )
            self.commands.reserve(receipt, command)
            return receipt

    def acting_user(
        self,
        task: HumanTask,
        definition: HumanTaskDefinition,
        instance: BusinessInstance,
        subject: Subject,
    ) -> UUID:
        """The user the lifecycle relations are checked for: the subject, except that a
        publication-test operator acts as the node's current handler (command and audit stay the
        operator's). Used by the execution path and by the action projection alike."""
        is_operator = getattr(self.human.people, "test_operator", None)
        if is_operator is not None and is_operator(
            instance.business_id, instance.source, subject.id
        ):
            return operator_acting_user(task, definition, instance.applicant_id, subject.id)
        return subject.id

    def revalidate(self, receipt: CommandReceipt) -> None:
        """Called under the worker's security transaction immediately before its one write."""
        with self.commands.transaction():
            if self.human.runtime.receipt(receipt.id) != receipt:
                raise RuntimeConflict("command_revision_conflict")
            command = self.resolve_command(receipt)
            instance = self.human.runtime.instance(command.instance_id)
            current = self.human.tasks.task(command.before.id)
            if (
                instance.workflow_state != "running"
                or instance.revision != command.instance_revision
                or current.pending_command_id != receipt.id
                or current.revision != command.before.revision + 1
            ):
                raise RuntimeConflict("task_command_reservation_conflict")
            self.validate(
                command.before,
                instance,
                command.request,
                Subject(receipt.actor_id, SubjectKind.HUMAN),
                receipt.trace_id,
            )

    def validate(
        self,
        task: HumanTask,
        instance: BusinessInstance,
        request: TaskActionRequest,
        subject: Subject,
        trace_id: UUID,
        *,
        validate_inputs: bool = True,
    ) -> tuple[HumanTaskDefinition, dict[str, FieldValue], frozenset[UUID]]:
        if subject.kind is not SubjectKind.HUMAN:
            raise AccessDeniedError()
        self.human.binding.instance(instance, self.human.runtime)
        if task.instance_id != instance.id:
            raise RuntimeConflict("workflow_target_mismatch")
        blueprint = self.human.versions.version(instance.business_id, instance.version_id).blueprint
        if blueprint.runtime_definition is None or blueprint.workflow is None:
            raise RuntimeConflict("task_node_not_configured")
        definition = next(
            (t for t in blueprint.runtime_definition.human_tasks if t.node_id == task.node_id), None
        )
        if definition is None:
            raise RuntimeConflict("task_node_not_configured")
        action = next((a for a in definition.actions if a.action == request.action), None)
        if action is None:
            raise RuntimeConflict("task_action_not_configured")
        relations = actor_relations(task, definition, subject.id, instance.applicant_id)
        operator = getattr(self.human.people, "test_operator", None)
        if operator is not None and operator(instance.business_id, instance.source, subject.id):
            return self._operator_authorize(
                subject, instance, task, request, blueprint, definition, action, trace_id,
                validate_inputs,
            )
        if not set(action.actors) & set(relations):
            raise AccessDeniedError()
        principal = self.human.authorization.directory.principal(subject)
        role = _node_role(blueprint, definition.node_id)
        if not principal.enabled or not principal.facts_complete:
            raise AccessDeniedError()
        context = subject_context(self.human.people, instance, task.id)
        now = datetime.now(UTC)
        if not ("applicant" in action.actors and "applicant" in relations) and not may_handle(
            principal, role, definition.assignment.scope, now, context
        ):
            raise AccessDeniedError()
        if request.action == "claim" and (
            definition.assignment.scope is None
            or not in_human_scope(principal, definition.assignment.scope, now, context)
        ):
            raise AccessDeniedError()
        active = tuple(p for p in task.participants if p.state in OPEN)
        # A recorded assignment is not a cached eligibility grant. Recover its exact creation
        # scope from successful immutable commands and re-evaluate current organization facts.
        if not ("applicant" in action.actors and "applicant" in relations):
            scope = None
            if "delegate" in action.actors and "delegate" in relations:
                delegation = next((a for a in definition.actions if a.action == "delegate"), None)
                if delegation is None or delegation.target_scope is None:
                    raise AccessDeniedError()
                scope = delegation.target_scope
            else:
                work = next((p for p in active if p.user_id == subject.id), None)
                if work is not None:
                    origin = self.commands.participant_origin(task.id, work.id)
                    if origin in ("transfer", "add_participant"):
                        selection = next(
                            (a for a in definition.actions if a.action == origin), None
                        )
                        if selection is None or selection.target_scope is None:
                            raise AccessDeniedError()
                        scope = selection.target_scope
                    elif definition.assignment.mode == "pool":
                        scope = definition.assignment.scope
            if scope is not None and not in_human_scope(principal, scope, now, context):
                raise AccessDeniedError()
        owner_id = next((p.user_id for p in active if p.placement == "original"), None)
        owner = Subject(owner_id, SubjectKind.HUMAN) if owner_id else None
        delegated_id = next((p.delegate_id for p in active if p.state == "delegated"), None)
        facts = HumanTaskFacts(
            tuple(
                TaskActorRelation.CANDIDATE_USER
                if actor == "candidate"
                else TaskActorRelation(actor)
                for actor in action.actors
            ),
            assignee=owner,
            participant_ids=tuple(p.user_id for p in active),
            candidate_user_ids=task.candidate_ids if task.state == "unclaimed" else (),
            delegate=Subject(delegated_id, SubjectKind.HUMAN) if delegated_id else None,
            applicant=Subject(instance.applicant_id, SubjectKind.HUMAN),
            forbid_self_approval=definition.forbid_self_approval,
        )
        decision = self.human.authorization.task_decision(
            subject, instance, task.id, request.action, facts, owner=owner, trace_id=trace_id
        )
        if not decision.allowed:
            raise AccessDeniedError(decision)
        if not validate_inputs:
            return definition, dict(instance.fields), frozenset()
        if not set(request.fields) <= {
            str(identifier) for identifier in definition.editable_field_ids
        }:
            raise RuntimeValidationError("field_not_editable_at_node")
        fields = {**instance.fields, **request.fields}
        required_ids = phase_required_ids(blueprint, definition.editable_field_ids, request.action)
        lookup = getattr(self.human.runtime, "instance_attachment_attached", None)

        def attached(value: str) -> bool:
            return bool(lookup and lookup(instance.id, UUID(value)))

        if required_ids is None:
            validate_fields(blueprint.fields, fields, attachments=attached)
        else:
            validate_fields(
                blueprint.fields, fields, required_ids=required_ids, attachments=attached
            )
        node = next(n for n in blueprint.workflow.nodes if n.id == task.node_id)
        by_id = {rule.id: rule for rule in blueprint.rules}
        for rule_id, values in (
            (node.precondition_rule_id, instance.fields),
            (action.rule_id, fields),
        ):
            if rule_id is not None and (
                rule_id not in by_id or evaluate_rule(by_id[rule_id], values) is not True
            ):
                raise RuntimeConflict("task_rule_not_satisfied")
        targets = self.eligible_targets(task, instance, definition, action, trace_id=trace_id)
        if action.target_scope is not None and request.target_user_id not in targets:
            raise AccessDeniedError()
        return definition, fields, targets

    def _operator_authorize(
        self,
        subject: Subject,
        instance: BusinessInstance,
        task: HumanTask,
        request: Any,
        blueprint: Blueprint,
        definition: HumanTaskDefinition,
        action: Any,
        trace_id: UUID,
        validate_inputs: bool,
    ) -> tuple[HumanTaskDefinition, dict[str, FieldValue], frozenset[UUID]]:
        """Test operator: acts as handler on this publication-test instance, recorded in audit."""
        authorization = self.human.authorization
        with authorization.repository.transaction():
            authorization.repository.append_audit(
                AuthorizationDecision(
                    subject_id=subject.id,
                    subject_type=subject.kind,
                    action=request.action,
                    resource_type="human_task",
                    resource_id=task.id,
                    decision=DecisionEffect.ALLOW,
                    decision_code="test_instance_operator",
                    reason="admin_or_owner_acting_on_publication_test_instance",
                    policy_version=0,
                    trace_id=str(trace_id),
                    timestamp=datetime.now(UTC),
                )
            )
        if not validate_inputs:
            return definition, dict(instance.fields), frozenset()
        if not set(request.fields) <= {
            str(identifier) for identifier in definition.editable_field_ids
        }:
            raise RuntimeValidationError("field_not_editable_at_node")
        fields = {**instance.fields, **request.fields}
        required_ids = phase_required_ids(blueprint, definition.editable_field_ids, request.action)
        lookup = getattr(self.human.runtime, "instance_attachment_attached", None)

        def attached(value: str) -> bool:
            return bool(lookup and lookup(instance.id, UUID(value)))

        if required_ids is None:
            validate_fields(blueprint.fields, fields, attachments=attached)
        else:
            validate_fields(
                blueprint.fields, fields, required_ids=required_ids, attachments=attached
            )
        assert blueprint.workflow is not None
        node = next(n for n in blueprint.workflow.nodes if n.id == task.node_id)
        by_id = {rule.id: rule for rule in blueprint.rules}
        for rule_id, values in (
            (node.precondition_rule_id, instance.fields),
            (action.rule_id, fields),
        ):
            if rule_id is not None and (
                rule_id not in by_id or evaluate_rule(by_id[rule_id], values) is not True
            ):
                raise RuntimeConflict("task_rule_not_satisfied")
        targets = self.eligible_targets(task, instance, definition, action, trace_id=trace_id)
        if action.target_scope is not None and request.target_user_id not in targets:
            raise AccessDeniedError()
        return definition, fields, targets

    def eligible_targets(
        self,
        task: HumanTask,
        instance: BusinessInstance,
        definition: HumanTaskDefinition,
        action: TaskActionDefinition,
        *,
        trace_id: UUID,
    ) -> frozenset[UUID]:
        """Current target eligibility; caller authority and lifecycle remain separately required."""
        self.human.binding.instance(instance, self.human.runtime)
        if task.instance_id != instance.id:
            raise RuntimeConflict("workflow_target_mismatch")
        blueprint = self.human.versions.version(instance.business_id, instance.version_id).blueprint
        role = _node_role(blueprint, definition.node_id)
        if action.target_scope is not None:
            candidates = self.human.people.principals(
                TaskAssignment(mode="pool", user_ids=(), scope=action.target_scope)
            )
            eligible: list[UUID] = []
            for candidate in candidates:
                if (
                    not candidate.enabled
                    or not candidate.facts_complete
                    or candidate.subject.kind is not SubjectKind.HUMAN
                    or not may_handle(
                        candidate, role, action.target_scope, datetime.now(UTC), None
                    )
                    or not in_human_scope(candidate, action.target_scope, datetime.now(UTC))
                ):
                    continue
                target_actor = (
                    "delegate"
                    if action.action == "delegate"
                    else "participant"
                    if action.action == "add_participant"
                    or definition.assignment.mode in ("multi_person", "any_one")
                    else "assignee"
                )
                target_facts = HumanTaskFacts(
                    (TaskActorRelation(target_actor),),
                    assignee=candidate.subject,
                    participant_ids=(candidate.subject.id,),
                    delegate=candidate.subject,
                    applicant=Subject(instance.applicant_id, SubjectKind.HUMAN),
                    forbid_self_approval=definition.forbid_self_approval,
                )
                if any(
                    self.human.authorization.task_decision(
                        candidate.subject,
                        instance,
                        task.id,
                        completion.action,
                        target_facts,
                        owner=candidate.subject,
                        trace_id=trace_id,
                    ).allowed
                    for completion in definition.actions
                    if target_actor in completion.actors
                    and completion.action in ("complete", "submit", "approve", "reject", "return")
                ):
                    eligible.append(candidate.subject.id)
            return frozenset(eligible)
        return frozenset()
