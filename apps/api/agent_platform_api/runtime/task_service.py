from datetime import UTC, datetime
from uuid import UUID, uuid4

from agent_platform_api.authorization.domain import (
    HumanTaskFacts,
    Subject,
    SubjectKind,
    TaskActorRelation,
)
from agent_platform_api.business.domain import (
    Blueprint,
    HumanTaskDefinition,
    ResourceKind,
    TaskAssignment,
)
from agent_platform_api.business.repository import BusinessRepository

from .assignment import AssignmentResolution, SubjectContext, may_handle, resolve_assignment
from .authorization import RuntimeAuthorization
from .domain import BusinessInstance, RuntimeConflict
from .environment import WorkflowEnvironment, WorkflowExecutionBinding
from .repository import RuntimeRepository
from .rules import evaluate_rule
from .task_repository import RuntimePeople, TaskRepository
from .tasks import HumanTask, TaskObservation, TaskParticipant


class HumanTaskService:
    def __init__(
        self,
        tasks: TaskRepository,
        runtime: RuntimeRepository,
        versions: BusinessRepository,
        people: RuntimePeople,
        authorization: RuntimeAuthorization,
        *,
        environment: WorkflowEnvironment = "TEST",
    ) -> None:
        self.tasks, self.runtime, self.versions = tasks, runtime, versions
        self.people = people
        self.binding = WorkflowExecutionBinding(environment)
        self.authorization = authorization.for_runtime(runtime, environment)

    def observe(
        self, instance_id: UUID, observation: TaskObservation, *, trace_id: UUID
    ) -> HumanTask:
        """Trusted engine observation, never a public request that can invent a task."""
        with self.tasks.transaction():
            instance = self.runtime.instance(instance_id)
            self.binding.instance(instance, self.runtime)
            if (
                instance.definition_id != observation.definition_id
                or instance.process_instance_id != observation.process_instance_id
            ):
                raise RuntimeConflict("task_engine_association_mismatch")
            previous = self.tasks.find_engine_task(observation.engine_task_id)
            if previous:
                if previous.instance_id != instance_id or previous.node_id != observation.node_id:
                    raise RuntimeConflict("task_engine_association_mismatch")
                if previous.state != "intervention_required" or previous.participants:
                    return previous
            if self.runtime.has_pending_instance_command(instance_id):
                raise RuntimeConflict("instance_command_pending")
            if instance.workflow_state not in ("running", "intervention_required"):
                raise RuntimeConflict("instance_not_running")
            blueprint = self.versions.version(instance.business_id, instance.version_id).blueprint
            definition = (
                next(
                    (
                        task
                        for task in blueprint.runtime_definition.human_tasks
                        if task.node_id == observation.node_id
                    ),
                    None,
                )
                if blueprint.runtime_definition
                else None
            )
            if definition is None:
                raise RuntimeConflict("task_node_not_configured")
            identifier, now = previous.id if previous else uuid4(), datetime.now(UTC)
            assignment = (
                TaskAssignment(mode="designated", user_ids=(instance.applicant_id,))
                if definition.assignment.applicant
                else definition.assignment
            )
            principals = self.people.principals(assignment)
            role = _node_role(blueprint, definition.node_id)
            context = subject_context(self.people, instance, identifier)
            authorized = frozenset(
                principal.subject.id
                for principal in principals
                if may_handle(principal, role, assignment.scope, now, context)
                and self._can_handle(principal.subject, instance, identifier, definition, trace_id)
            )
            resolution = resolve_assignment(
                assignment,
                blueprint.rules,
                instance.fields,
                principals,
                authorized,
                evaluated_at=now,
                context=context,
            )
            node = (
                next(
                    (node for node in blueprint.workflow.nodes if node.id == observation.node_id),
                    None,
                )
                if blueprint.workflow
                else None
            )
            if node is None:
                raise RuntimeConflict("task_node_not_configured")
            if node.precondition_rule_id is not None:
                rule = next(
                    (rule for rule in blueprint.rules if rule.id == node.precondition_rule_id), None
                )
                decision = evaluate_rule(rule, instance.fields) if rule else None
                if decision is not True:
                    resolution = AssignmentResolution(
                        "intervention_required",
                        reason=(
                            "node_precondition_unresolved"
                            if decision is None
                            else "node_precondition_not_satisfied"
                        ),
                    )
            if previous and resolution.state == "intervention_required":
                return previous
            participants = (
                ()
                if definition.assignment.mode == "pool"
                else tuple(
                    TaskParticipant(id=uuid4(), user_id=user, order=index)
                    for index, user in enumerate(resolution.user_ids)
                )
            )
            task = HumanTask(
                id=identifier,
                instance_id=instance_id,
                engine_task_id=observation.engine_task_id,
                node_id=observation.node_id,
                state=resolution.state,
                participants=participants,
                candidate_ids=resolution.user_ids if definition.assignment.mode == "pool" else (),
                revision=previous.revision + 1 if previous else 1,
                error_code=resolution.reason,
                created_at=previous.created_at if previous else now,
                updated_at=now,
            )
            if previous:
                self.tasks.resolve_assignment(previous, task, trace_id=trace_id)
            else:
                self.tasks.store_task(task, trace_id=trace_id)
            return task

    def _can_handle(
        self,
        subject: Subject,
        instance: BusinessInstance,
        task_id: UUID,
        definition: HumanTaskDefinition,
        trace_id: UUID,
    ) -> bool:
        multi = definition.assignment.mode in ("multi_person", "any_one")
        actor = (
            "applicant"
            if definition.assignment.applicant
            else "participant"
            if multi
            else "assignee"
        )
        relation = TaskActorRelation(actor)
        facts = HumanTaskFacts(
            (relation,),
            assignee=subject if not multi else None,
            participant_ids=(subject.id,) if multi else (),
            applicant=Subject(instance.applicant_id, SubjectKind.HUMAN),
            forbid_self_approval=definition.forbid_self_approval,
        )
        can_complete = any(
            self.authorization.task_decision(
                subject,
                instance,
                task_id,
                action.action,
                facts,
                owner=subject if not multi else None,
                trace_id=trace_id,
            ).allowed
            for action in definition.actions
            if actor in action.actors
            and action.action in ("complete", "submit", "approve", "reject", "return")
        )
        if definition.assignment.mode != "pool" or not can_complete:
            return can_complete
        candidates = HumanTaskFacts(
            (TaskActorRelation.CANDIDATE_USER,), candidate_user_ids=(subject.id,)
        )
        return any(
            self.authorization.task_decision(
                subject, instance, task_id, action.action, candidates, owner=None, trace_id=trace_id
            ).allowed
            for action in definition.actions
            if action.action == "claim" and "candidate" in action.actors
        )


def subject_context(
    people: object, instance: BusinessInstance, task_id: UUID
) -> SubjectContext | None:
    """Leader chains for unit_leader subjects; None when the people port cannot supply them."""
    build = getattr(people, "subject_context", None)
    previous = getattr(people, "previous_handlers", None)
    if build is None:
        return None
    handlers = previous(instance.id, task_id) if previous is not None else ()
    context: SubjectContext = build(instance.applicant_id, handlers)
    return context


def _node_role(blueprint: Blueprint, node_id: str) -> UUID | None:
    requirements = [
        need
        for need in blueprint.requirements
        if need.source_node_id == node_id and need.kind is ResourceKind.ROLE and need.confirmed
    ]
    if len(requirements) != 1:
        return None
    return next(
        (
            binding.reference.resource_id
            for binding in blueprint.bindings
            if binding.requirement_id == requirements[0].id
        ),
        None,
    )
