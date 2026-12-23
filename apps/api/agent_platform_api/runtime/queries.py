from collections.abc import Callable
from typing import Literal
from uuid import UUID, uuid4

from agent_platform_api.authorization.domain import Subject, SubjectKind
from agent_platform_api.authorization.errors import AccessDeniedError
from agent_platform_api.business.domain import Blueprint
from agent_platform_api.business.version import BusinessVersion
from agent_platform_api.request_scope import memoized, remember, remembered, request_read_memo

from .decision_batch import runtime_decision_batch
from .diagnostics import RuntimeDiagnosticRepository
from .domain import (
    BusinessInstance,
    FieldValue,
    RuntimeConflict,
    RuntimeEvent,
    WorkflowDeployment,
)
from .event_order import causal_order
from .failures import classify_failure
from .fields import start_required_ids
from .query_models import (
    DeploymentOption,
    DeploymentPage,
    InstanceDetail,
    InstancePage,
    ReturnInfo,
    ReturnItem,
    RuntimeAction,
    RuntimeField,
    RuntimeNode,
    RuntimeSummary,
    RuntimeTimeline,
    RuntimeTimelineEvent,
    StartInteraction,
    TaskInteraction,
    TaskPage,
)
from .returns import ReturnCommand, returned_from
from .rules import evaluate_rule
from .summary import summary_items
from .task_action_service import TaskActionService
from .task_lifecycle import plan_action
from .task_repository import all_instance_tasks
from .tasks import HumanTask, TaskActionRequest, TaskSummary
from .time_limits import instance_status, task_status, utcnow
from .visibility import OPEN_STATES, OwnVisibility, own_visibility, shown_at

IntegrationStatus = Literal["pending", "succeeded", "failed", "outcome_unknown"]


class RuntimeQueries:
    """Shared current-authority projections. A business filter never grants access."""

    def __init__(
        self,
        actions: TaskActionService,
        diagnostics: RuntimeDiagnosticRepository | None = None,
        integration_status: Callable[[BusinessInstance], IntegrationStatus] | None = None,
    ) -> None:
        self.actions, self.human = actions, actions.human
        self.diagnostics = diagnostics
        self.integration_status = integration_status

    def require_human(self, subject: Subject) -> None:
        principal = self.human.authorization.directory.principal(subject)
        if (
            subject.kind is not SubjectKind.HUMAN
            or not principal.enabled
            or not principal.facts_complete
        ):
            raise AccessDeniedError()

    def _read_task_once(self, task_id: UUID, subject: Subject) -> HumanTask:
        """One authorized task read per (subject, task) within a request; denials are never kept."""
        result: HumanTask = memoized(
            ("task_read", id(self.actions), subject.id, task_id),
            lambda: self.actions.read(task_id, subject=subject, trace_id=uuid4()),
        )
        return result

    def prefetch_instance_tasks(
        self, subject: Subject, business_id: UUID, instance_ids: tuple[UUID, ...]
    ) -> None:
        """Fill this request's memo with each listed instance's first task page.

        One business-level task listing replaces a listing per instance. Every task is still read
        and authorized individually through the same path as my_work(); an instance with 100 or
        more tasks keeps its exact paged read by being left out.
        """
        if remembered(("tasks_prefetched", id(self), subject.id, business_id))[0]:
            return
        wanted = set(instance_ids)
        with self.human.tasks.transaction():
            self.require_human(subject)
            by_instance: dict[UUID, list[HumanTask]] = {}
            with runtime_decision_batch(self.human.authorization.repository) as batch:
                after: UUID | None = None
                while True:
                    rows = self.human.tasks.list_tasks(business_id=business_id, after_id=after)
                    batch.tasks.update({task.id: task for task in rows})
                    for task in rows:
                        if task.instance_id in wanted:
                            by_instance.setdefault(task.instance_id, []).append(task)
                    if len(rows) < 100:
                        break
                    after = rows[-1].id
                for instance_id in wanted:
                    tasks = by_instance.get(instance_id, [])
                    if len(tasks) >= 100:
                        continue
                    page = self._visible_page(tasks, subject, next_cursor=None)
                    remember(("my_work_instance", id(self), subject.id, instance_id), page)
        remember(("tasks_prefetched", id(self), subject.id, business_id), True)

    def _visible_page(
        self,
        rows: "list[HumanTask] | tuple[HumanTask, ...]",
        subject: Subject,
        next_cursor: UUID | None,
    ) -> TaskPage:
        visible: list[HumanTask] = []
        for task in rows:
            try:
                visible.append(self._read_task_once(task.id, subject))
            except AccessDeniedError:
                continue
            except RuntimeConflict as error:
                if str(error) != "workflow_environment_mismatch":
                    raise
        return TaskPage(items=tuple(visible), next_cursor=next_cursor)

    def my_work(
        self,
        subject: Subject,
        *,
        business_id: UUID | None = None,
        instance_id: UUID | None = None,
        after_id: UUID | None = None,
        open_only: bool = False,
        with_summary: bool = False,
    ) -> TaskPage:
        if instance_id is not None and business_id is None and after_id is None and not open_only:
            found, page = remembered(("my_work_instance", id(self), subject.id, instance_id))
            if found:
                return page  # type: ignore[no-any-return]
        with self.human.tasks.transaction():
            self.require_human(subject)
            with runtime_decision_batch(self.human.authorization.repository) as batch:
                rows = self.human.tasks.list_tasks(
                    business_id=business_id,
                    instance_id=instance_id,
                    after_id=after_id,
                    open_only=open_only,
                )
                batch.tasks.update({task.id: task for task in rows})
                visible: list[HumanTask] = []
                for task in rows:
                    try:
                        visible.append(self._read_task_once(task.id, subject))
                    except AccessDeniedError:
                        continue
                    except RuntimeConflict as error:
                        if str(error) != "workflow_environment_mismatch":
                            raise
                if with_summary:
                    visible = self._with_summaries(visible)
                return TaskPage(
                    items=tuple(visible),
                    next_cursor=rows[-1].id if len(rows) == 100 else None,
                )

    def _with_summaries(self, tasks: list[HumanTask]) -> list[HumanTask]:
        """Applicant and key values for the open tasks of a page, read once per instance."""
        name_of = getattr(self.human.people, "person_name", None)
        cache: dict[
            UUID,
            tuple[
                BusinessInstance,
                Blueprint,
                tuple[HumanTask, ...],
                str | None,
                tuple[ReturnCommand, ...],
            ],
        ] = {}
        result: list[HumanTask] = []
        for task in tasks:
            if task.state not in OPEN_STATES:
                result.append(task)
                continue
            if task.instance_id not in cache:
                instance = self.human.runtime.instance(task.instance_id)
                blueprint = self.human.versions.version(
                    instance.business_id, instance.version_id
                ).blueprint
                name = name_of(instance.applicant_id) if name_of else None
                cache[task.instance_id] = (
                    instance, blueprint, all_instance_tasks(self.human.tasks, instance.id), name,
                    self._return_commands(instance.id),
                )  # fmt: skip
            instance, blueprint, siblings, name, commands = cache[task.instance_id]
            items = summary_items(
                blueprint,
                instance.fields,
                visible=shown_at(blueprint, task, siblings, instance.fields),
            )
            summary = TaskSummary(
                applicant_name=name,
                items=items,
                returned=returned_from(blueprint, task, siblings, commands) is not None,
            )
            result.append(task.model_copy(update={"summary": summary}))
        return result

    def instances(
        self, subject: Subject, *, business_id: UUID | None = None, after_id: UUID | None = None
    ) -> InstancePage:
        with self.human.runtime.transaction(), request_read_memo():
            self.require_human(subject)
            with runtime_decision_batch(self.human.authorization.repository):
                rows = self.human.runtime.list_instances(business_id=business_id, after_id=after_id)
                versions: dict[tuple[UUID, UUID], BusinessVersion] = {}
                visible: list[RuntimeSummary] = []
                for instance in rows:
                    try:
                        self.human.authorization.require_instance_read(subject, instance, uuid4())
                    except AccessDeniedError:
                        continue
                    except RuntimeConflict as error:
                        if str(error) != "workflow_environment_mismatch":
                            raise
                        continue
                    version_key = (instance.business_id, instance.version_id)
                    if version_key not in versions:
                        versions[version_key] = self.human.versions.version(*version_key)
                    blueprint = versions[version_key].blueprint
                    visible.append(self.summary(instance, blueprint))
                return InstancePage(
                    items=tuple(visible),
                    next_cursor=rows[-1].id if len(rows) == 100 else None,
                )

    def deployment_option(self, deployment: WorkflowDeployment) -> DeploymentOption:
        version = self.human.versions.version(deployment.business_id, deployment.version_id)
        return DeploymentOption(
            id=deployment.id,
            business_id=deployment.business_id,
            version_id=deployment.version_id,
            business_name=version.blueprint.metadata.name,
            ready=deployment.definition_id is not None,
        )

    def deployments(
        self, subject: Subject, *, business_id: UUID | None = None, after_id: UUID | None = None
    ) -> DeploymentPage:
        with self.human.runtime.transaction():
            self.require_human(subject)
            with runtime_decision_batch(self.human.authorization.repository):
                rows = self.human.runtime.list_deployments(
                    business_id=business_id, after_id=after_id
                )
                visible: list[DeploymentOption] = []
                for deployment in rows:
                    if deployment.environment != self.human.binding.environment:
                        continue
                    try:
                        self.human.authorization.require_start(subject, deployment, uuid4())
                    except AccessDeniedError:
                        try:
                            self.human.authorization.require_deployment(
                                subject,
                                deployment.business_id,
                                uuid4(),
                                environment=deployment.environment,
                            )
                        except AccessDeniedError:
                            continue
                    visible.append(self.deployment_option(deployment))
                return DeploymentPage(
                    items=tuple(visible),
                    next_cursor=rows[-1].id if len(rows) == 100 else None,
                )

    def start_interaction(self, deployment_id: UUID, subject: Subject) -> StartInteraction:
        with self.human.runtime.transaction():
            self.require_human(subject)
            deployment = self.human.runtime.deployment(deployment_id)
            self.human.binding.require_deployment(deployment)
            self.human.authorization.require_start(subject, deployment, uuid4())
            if deployment.definition_id is None:
                raise RuntimeConflict("deployment_unavailable")
            blueprint = self.human.versions.version(
                deployment.business_id, deployment.version_id
            ).blueprint
            return StartInteraction(
                deployment=self.deployment_option(deployment),
                fields=self.fields(
                    blueprint,
                    {},
                    editable_ids=frozenset(f.id for f in blueprint.fields),
                    required_ids=start_required_ids(blueprint),
                ),
            )

    def instance_detail(self, instance_id: UUID, subject: Subject) -> InstanceDetail:
        with self.human.runtime.transaction():
            self.require_human(subject)
            instance = self.human.runtime.instance(instance_id)
            self.human.authorization.require_instance_read(subject, instance, uuid4())
            blueprint = self.human.versions.version(
                instance.business_id, instance.version_id
            ).blueprint
            tasks = self.my_work(subject, instance_id=instance.id)
            now = utcnow()
            fields = self.fields(blueprint, instance.fields)
            scope = self.own_scope(instance, blueprint, subject)
            if scope is not None:
                fields = tuple(field for field in fields if field.id in scope.field_ids)
            return InstanceDetail(
                summary=self.summary(
                    instance, blueprint, visible=None if scope is None else scope.field_ids
                ),
                fields=fields,
                workflow_nodes=tuple(
                    RuntimeNode(id=node.id, name=node.name, kind=node.kind)
                    for node in blueprint.workflow.nodes
                )
                if blueprint.workflow
                else (),
                tasks=tuple(
                    task.model_copy(update={"time_limit": task_status(task, blueprint, now)})
                    for task in tasks.items
                ),
                next_task_cursor=tasks.next_cursor,
            )

    def own_scope(
        self, instance: BusinessInstance, blueprint: Blueprint, subject: Subject
    ) -> OwnVisibility | None:
        """None when the caller sees every node; otherwise what they handle or may handle."""
        scope_of = getattr(self.human.people, "field_scope", None)
        if scope_of is None or self.human.authorization.holds_all_tenants(subject):
            return None
        if scope_of(instance.business_id, subject.id, instance.version_id) != "own_nodes":
            return None
        return own_visibility(
            blueprint,
            subject.id,
            applicant=instance.applicant_id == subject.id,
            tasks=all_instance_tasks(self.human.tasks, instance.id),
            values=instance.fields,
        )

    def timeline(self, instance_id: UUID, subject: Subject) -> RuntimeTimeline:
        with self.human.runtime.transaction():
            self.require_human(subject)
            instance = self.human.runtime.instance(instance_id)
            self.human.authorization.require_instance_read(subject, instance, uuid4())
            if self.diagnostics is None:
                raise RuntimeConflict("runtime_diagnostics_unavailable")
            events = self.human.runtime.events(instance.id, limit=10001)
            if len(events) > 10000:
                raise RuntimeConflict("timeline_limit_exceeded")
            # Technical observation diagnostics have a separate explicitly typed projection.
            blueprint = self.human.versions.version(
                instance.business_id, instance.version_id
            ).blueprint
            scope = self.own_scope(instance, blueprint, subject)
            ordered = causal_order(
                event
                for event in events
                if not event.event_type.startswith("runtime.")
                and (scope is None or event.node_id is None or event.node_id in scope.node_ids)
            )
            return RuntimeTimeline(
                instance_id=instance.id,
                events=self._commented(instance.id, ordered),
                diagnostics=self.diagnostics.current(instance.id) if scope is None else (),
            )

    def _return_commands(self, instance_id: UUID) -> tuple[ReturnCommand, ...]:
        read = getattr(self.human.runtime, "return_commands", None)
        return read(instance_id) if read else ()

    def _returned(
        self, blueprint: Blueprint, task: HumanTask, siblings: tuple[HumanTask, ...]
    ) -> ReturnInfo | None:
        returned = returned_from(blueprint, task, siblings, self._return_commands(task.instance_id))
        if returned is None:
            return None
        name_of = getattr(self.human.people, "person_name", None)
        nodes = blueprint.workflow.nodes if blueprint.workflow else ()
        node_id = returned.source.node_id
        return ReturnInfo(
            node_id=node_id,
            node_name=next((n.name for n in nodes if n.id == node_id), node_id),
            action=returned.completing.action,
            outcome=returned.completing.outcome,
            items=tuple(
                ReturnItem(
                    handler_name=name_of(command.actor_id) if name_of else None,
                    comment=command.comment,
                    at=command.at,
                )
                for command in returned.commands
            ),
        )

    def _commented(
        self, instance_id: UUID, events: tuple[RuntimeEvent, ...]
    ) -> tuple[RuntimeTimelineEvent, ...]:
        """Join each executed task action to its handler's comment (already scope-filtered)."""
        comments_of = getattr(self.human.runtime, "command_comments", None)
        comments = comments_of(instance_id) if comments_of else {}
        return tuple(
            RuntimeTimelineEvent(
                **event.model_dump(),
                comment=comments.get(event.command_id)
                if event.event_type == "task.action_executed" and event.command_id
                else None,
            )
            for event in events
        )

    def interaction(self, task_id: UUID, subject: Subject) -> TaskInteraction:
        with self.human.tasks.transaction():
            self.require_human(subject)
            task = self.actions.read(task_id, subject=subject, trace_id=uuid4())
            instance = self.human.runtime.instance(task.instance_id)
            blueprint = self.human.versions.version(
                instance.business_id, instance.version_id
            ).blueprint
            if blueprint.runtime_definition is None or blueprint.workflow is None:
                raise RuntimeConflict("task_node_not_configured")
            definition = next(
                t for t in blueprint.runtime_definition.human_tasks if t.node_id == task.node_id
            )
            node = next(n for n in blueprint.workflow.nodes if n.id == task.node_id)
            options: list[RuntimeAction] = []
            acting = self.actions.acting_user(task, definition, instance, subject)
            rules = {rule.id: rule for rule in blueprint.rules}
            for action in definition.actions:
                failure = None
                requires_input = False
                targets: tuple[UUID, ...] = ()
                try:
                    if instance.workflow_state != "running":
                        raise RuntimeConflict("instance_not_running")
                    if self.human.runtime.has_pending_instance_command(instance.id):
                        raise RuntimeConflict("instance_command_pending")
                    request = TaskActionRequest(
                        action=action.action,
                        expected_revision=task.revision,
                        idempotency_key="interaction-projection",
                        confirmed=True,
                        comment="Projection only",
                        target_user_id=subject.id if action.target_scope is not None else None,
                    )
                    self.actions.validate(
                        task, instance, request, subject, uuid4(), validate_inputs=False
                    )
                    if (
                        node.precondition_rule_id is not None
                        and evaluate_rule(rules[node.precondition_rule_id], instance.fields)
                        is not True
                    ):
                        raise RuntimeConflict("task_rule_not_satisfied")
                    if action.rule_id is not None:
                        rule = rules[action.rule_id]
                        requires_input = bool(
                            {c.field_id for c in rule.conditions}
                            & set(definition.editable_field_ids)
                        )
                        if not requires_input and evaluate_rule(rule, instance.fields) is not True:
                            raise RuntimeConflict("task_rule_not_satisfied")
                    if action.target_scope is not None:
                        eligible = self.actions.eligible_targets(
                            task, instance, definition, action, trace_id=uuid4()
                        )
                        accepted: list[UUID] = []
                        for target in sorted(eligible):
                            try:
                                plan_action(
                                    task,
                                    definition,
                                    request.model_copy(update={"target_user_id": target}),
                                    acting,
                                    instance.applicant_id,
                                    eligible_targets=eligible,
                                )
                            except RuntimeConflict:
                                continue
                            accepted.append(target)
                        targets = tuple(accepted)
                        if not targets:
                            raise RuntimeConflict("target_human_not_eligible")
                    else:
                        plan_action(task, definition, request, acting, instance.applicant_id)
                except AccessDeniedError:
                    failure = classify_failure("access_denied")
                except RuntimeConflict as error:
                    failure = classify_failure(str(error))
                options.append(
                    RuntimeAction(
                        action=action.action,
                        enabled=failure is None,
                        requires_reason=action.action in ("reject", "return"),
                        requires_input=requires_input,
                        eligible_target_ids=targets,
                        failure=failure,
                    )
                )
            siblings = all_instance_tasks(self.human.tasks, instance.id)
            shown = shown_at(blueprint, task, siblings, instance.fields)
            fields = self.fields(
                blueprint,
                instance.fields,
                shown_ids=shown,
                editable_ids=frozenset(definition.editable_field_ids)
                if any(o.enabled for o in options)
                else frozenset(),
            )
            return TaskInteraction(
                task=task.model_copy(update={"time_limit": task_status(task, blueprint, utcnow())}),
                summary=self.summary(instance, blueprint, visible=shown),
                node_name=node.name,
                fields=fields,
                actions=tuple(options),
                returned=self._returned(blueprint, task, siblings),
            )

    def summary(
        self,
        instance: BusinessInstance,
        blueprint: Blueprint,
        *,
        visible: frozenset[UUID] | None | Literal["none"] = "none",
    ) -> RuntimeSummary:
        """`visible` given (None = everything) adds the key values the reader may see."""
        label = next(s.label for s in blueprint.statuses if s.id == instance.business_status_id)
        summary = RuntimeSummary.from_instance(
            instance, name=blueprint.metadata.name, status_label=label
        )
        summary = summary.model_copy(update=self._header(instance, blueprint))
        if visible != "none":
            summary = summary.model_copy(
                update={
                    "summary_items": summary_items(blueprint, instance.fields, visible=visible)
                    or None
                }
            )
        limit = instance_status(instance, blueprint, utcnow())
        if limit is not None:
            summary = summary.model_copy(update={"time_limit": limit})
        if (
            self.integration_status is not None
            and blueprint.runtime_definition is not None
            and blueprint.runtime_definition.capability_nodes
        ):
            return summary.model_copy(
                update={"integration_status": self.integration_status(instance)}
            )
        return summary

    def _header(self, instance: BusinessInstance, blueprint: Blueprint) -> dict[str, str | None]:
        name_of = getattr(self.human.people, "person_name", None)
        open_nodes = getattr(self.human.runtime, "current_node_ids", None)
        nodes = blueprint.workflow.nodes if blueprint.workflow else ()
        names = {node.id: node.name for node in nodes}
        current = [names.get(node, node) for node in open_nodes(instance.id)] if open_nodes else []
        return {
            "applicant_name": name_of(instance.applicant_id) if name_of else None,
            "current_node_name": "、".join(current) if current else None,
        }

    def fields(
        self,
        blueprint: Blueprint,
        values: dict[str, FieldValue],
        *,
        shown_ids: frozenset[UUID] | None = None,
        editable_ids: frozenset[UUID] = frozenset(),
        required_ids: frozenset[str] | None = None,
    ) -> tuple[RuntimeField, ...]:
        by_id = {field.id: field for field in blueprint.fields}
        return tuple(
            RuntimeField(
                id=ui.field_id,
                label=ui.label,
                section=ui.section,
                field_type=by_id[ui.field_id].field_type,
                required=by_id[ui.field_id].required
                if required_ids is None
                else str(ui.field_id) in required_ids,
                readonly=not (
                    ui.editable
                    and ui.field_id in editable_ids
                    and by_id[ui.field_id].source.kind == "PlatformOwned"
                ),
                validation=by_id[ui.field_id].validation,
                value=values.get(str(ui.field_id)),
            )
            for ui in sorted(blueprint.ui_fields, key=lambda ui: (ui.order, str(ui.field_id)))
            if ui.visible and (shown_ids is None or ui.field_id in shown_ids)
        )


def visible_own_fields(
    blueprint: Blueprint,
    fields: tuple[RuntimeField, ...],
    handled_nodes: frozenset[str],
    *,
    applicant: bool,
) -> tuple[RuntimeField, ...]:
    """field_scope own_nodes: fields editable at nodes the caller handled (and start fields for the
    applicant); every other node's fields are withheld."""
    visible = visible_own_field_ids(blueprint, handled_nodes, applicant=applicant)
    return tuple(field for field in fields if field.id in visible)


def visible_own_field_ids(
    blueprint: Blueprint, handled_nodes: frozenset[str], *, applicant: bool
) -> frozenset[UUID]:
    tasks = blueprint.runtime_definition.human_tasks if blueprint.runtime_definition else ()
    own = {f for t in tasks if t.node_id in handled_nodes for f in t.editable_field_ids}
    anywhere = {f for t in tasks for f in t.editable_field_ids}
    start = {f.id for f in blueprint.fields if f.id not in anywhere} if applicant else set()
    return frozenset(own | start)
