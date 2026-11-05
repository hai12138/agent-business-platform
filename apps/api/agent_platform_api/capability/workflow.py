"""Durable occurrence correlation, current admission, one-shot resume and read-only recovery."""

from typing import Protocol, runtime_checkable
from uuid import UUID, uuid4

from agent_platform_api.authorization.errors import AccessDeniedError
from agent_platform_api.business.repository import BusinessRepository
from agent_platform_api.runtime.domain import BusinessInstance
from agent_platform_api.runtime.engine import EngineError
from agent_platform_api.runtime.repository import RuntimeRepository

from .errors import CapabilityConflict, CapabilityError
from .invocation import InvocationCommand
from .runtime import CapabilityRuntime
from .workflow_plan import WorkflowCapabilityPlan
from .workflow_types import CapabilityWorkflowRepository, WorkflowCapabilityOccurrence


class CapabilityEngineRecord(Protocol):
    @property
    def id(self) -> str: ...
    @property
    def instance_id(self) -> str | None: ...
    @property
    def definition_id(self) -> str | None: ...
    @property
    def node_id(self) -> str | None: ...
    @property
    def execution_id(self) -> str | None: ...
    @property
    def activity_type(self) -> str | None: ...
    @property
    def ended(self) -> bool | None: ...
    @property
    def business_key(self) -> str | None: ...
    @property
    def command_id(self) -> str | None: ...
    @property
    def delete_reason(self) -> str | None: ...


class CapabilityEngineResult(Protocol):
    @property
    def error(self) -> EngineError | None: ...
    @property
    def records(self) -> tuple[CapabilityEngineRecord, ...]: ...
    @property
    def total(self) -> int | None: ...


@runtime_checkable
class CapabilityWorkflowPort(Protocol):
    def instance(
        self, instance_id: str, trace_id: str, *, history: bool = False
    ) -> CapabilityEngineResult: ...
    def waiting_activities(
        self, instance_id: str, trace_id: str, *, offset: int = 0
    ) -> CapabilityEngineResult: ...
    def finished_activities(
        self, instance_id: str, trace_id: str, *, offset: int = 0
    ) -> CapabilityEngineResult: ...
    def execution(self, execution_id: str, trace_id: str) -> CapabilityEngineResult: ...
    def resume_execution(
        self, execution_id: str, marker: str, command_id: str, trace_id: str
    ) -> CapabilityEngineResult: ...
    def completion_marker(
        self, instance_id: str, marker: str, trace_id: str
    ) -> CapabilityEngineResult: ...


class WorkflowCapabilityService:
    def __init__(
        self,
        runtime: RuntimeRepository,
        versions: BusinessRepository,
        repository: CapabilityWorkflowRepository,
        capabilities: CapabilityRuntime,
        engine: CapabilityWorkflowPort,
    ) -> None:
        self.runtime, self.versions, self.repository = runtime, versions, repository
        self.capabilities, self.engine = capabilities, engine
        self.plan = WorkflowCapabilityPlan()

    def _instance(self, identifier: UUID, trace: str) -> BusinessInstance:
        instance = self.runtime.instance(identifier)
        if instance.workflow_state != "running" or not instance.process_instance_id:
            raise CapabilityConflict("workflow_instance_not_running")
        observed = self.engine.instance(instance.process_instance_id, trace, history=True)
        if observed.error or len(observed.records) != 1:
            raise CapabilityConflict("workflow_instance_unverified")
        record = observed.records[0]
        if (record.id, record.definition_id, record.business_key) != (
            instance.process_instance_id,
            instance.definition_id,
            str(instance.id),
        ) or record.delete_reason is not None:
            raise CapabilityConflict("workflow_instance_association")
        return instance

    def _activities(
        self, instance: BusinessInstance, trace: str, *, finished: bool
    ) -> tuple[CapabilityEngineRecord, ...]:
        assert instance.process_instance_id is not None
        read = self.engine.finished_activities if finished else self.engine.waiting_activities
        records: list[CapabilityEngineRecord] = []
        seen: set[str] = set()
        total: int | None = None
        while True:
            result = read(instance.process_instance_id, trace, offset=len(records))
            if (
                result.error
                or result.total is None
                or not 0 <= result.total <= 10000
                or total is not None
                and total != result.total
                or result.total < len(records) + len(result.records)
            ):
                raise CapabilityConflict("workflow_activities_unavailable")
            total = result.total
            for row in result.records:
                if (
                    row.id in seen
                    or row.instance_id != instance.process_instance_id
                    or row.definition_id != instance.definition_id
                    or row.ended is not finished
                    or not finished
                    and (row.activity_type != "receiveTask" or not row.execution_id)
                ):
                    raise CapabilityConflict("workflow_activity_association")
                records.append(row)
                seen.add(row.id)
            if len(records) == total:
                return tuple(records)
            if not result.records:
                raise CapabilityConflict("workflow_activities_incomplete")

    def synchronize(self, instance_id: UUID) -> tuple[WorkflowCapabilityOccurrence, ...]:
        self.runtime.require_dispatch_boundary()
        trace = uuid4()
        instance = self._instance(instance_id, str(trace))
        version = self.versions.version(instance.business_id, instance.version_id)
        if version.blueprint.schema_version not in ("3", "4", "5"):
            return ()
        waits = self._activities(instance, str(trace), finished=False)
        # Read/validate the entire page set before admitting any new provider work.
        for wait in waits:
            self.plan.declaration(version.blueprint, wait.node_id or "")
        for wait in waits:
            error: CapabilityError | AccessDeniedError | None = None
            with self.repository.transaction():
                current = self.runtime.instance(instance_id)
                if current != instance:
                    raise CapabilityConflict("workflow_instance_changed")
                prior = self.repository.find(instance_id, wait.id)
                if prior:
                    if (prior.node_id, prior.execution_id) != (wait.node_id, wait.execution_id):
                        raise CapabilityConflict("workflow_occurrence_conflict")
                    continue
                try:
                    command = self.plan.command(
                        version.blueprint,
                        current,
                        node_id=wait.node_id or "",
                        occurrence_id=wait.id,
                        trace_id=trace,
                    )
                    invocation = self.capabilities.enqueue(command)
                    assert wait.execution_id is not None
                    self.repository.attach(
                        current, invocation, occurrence_id=wait.id, execution_id=wait.execution_id
                    )
                except (CapabilityError, AccessDeniedError) as denied:
                    error = denied
            if error is not None:
                raise error
        return tuple(
            value for value in self.repository.list(instance_id) if value.state != "resumed"
        )

    def dispatch(self, identifier: UUID) -> WorkflowCapabilityOccurrence:
        self.runtime.require_dispatch_boundary()
        value = self.repository.get(identifier)
        if value.state == "resumed":
            return value
        if value.state != "waiting":
            return self.reconcile(identifier)
        if any(
            other.id != value.id and other.state in ("resuming", "unknown")
            for other in self.repository.list(value.instance_id)
        ):
            raise CapabilityConflict("workflow_previous_resume_unverified")
        invocation = self.capabilities.ledger.get(value.invocation_id)
        trace = str(invocation.command.trace_id)
        instance = self._instance(value.instance_id, trace)
        waits = self._activities(instance, trace, finished=False)
        if not any(
            (w.id, w.execution_id, w.node_id)
            == (value.occurrence_id, value.execution_id, value.node_id)
            for w in waits
        ):
            raise CapabilityConflict("workflow_wait_not_current")
        execution = self.engine.execution(value.execution_id, trace)
        if (
            execution.error
            or len(execution.records) != 1
            or (
                execution.records[0].id,
                execution.records[0].instance_id,
                execution.records[0].node_id,
            )
            != (value.execution_id, instance.process_instance_id, value.node_id)
        ):
            raise CapabilityConflict("workflow_execution_not_current")

        def context_guard(command: InvocationCommand) -> None:
            # Same platform security latch as the Provider dispatch claim and Query retry.
            current_instance = self.runtime.instance(value.instance_id)
            current_link = self.repository.get(value.id)
            if (
                current_instance.workflow_state != "running"
                or current_link.state != "waiting"
                or self.runtime.has_pending_instance_command(current_instance.id)
                or (
                    command.instance_id,
                    command.business_id,
                    command.business_version_id,
                    command.deployment_id,
                    command.initiated_by,
                )
                != (
                    current_instance.id,
                    current_instance.business_id,
                    current_instance.version_id,
                    current_instance.deployment_id,
                    current_instance.applicant_id,
                )
            ):
                raise CapabilityConflict("workflow_dispatch_context_changed")

        invocation = self.capabilities.dispatch(value.invocation_id, context_guard=context_guard)
        if invocation.state != "verified":
            return self.repository.get(value.id)
        claimed: WorkflowCapabilityOccurrence | None = None
        error: CapabilityError | AccessDeniedError | None = None
        with self.repository.transaction():
            try:
                if self.runtime.instance(instance.id) != instance:
                    raise CapabilityConflict("workflow_instance_changed")
                current = self.capabilities.require_current(value.invocation_id)
                if current.state != "verified":
                    raise CapabilityConflict("workflow_result_unverified")
                blueprint = self.versions.version(
                    instance.business_id, instance.version_id
                ).blueprint
                patch = self.plan.results(blueprint, value.node_id, current.output)
                claimed = self.repository.claim(value.id, patch=patch)
            except (CapabilityError, AccessDeniedError) as denied:
                error = denied
        if error is not None:
            raise error
        if claimed is None:
            return self.repository.get(value.id)
        # Durable intent + current permission decision are committed before engine I/O.
        result = self.engine.resume_execution(
            claimed.execution_id, claimed.marker, str(claimed.id), trace
        )
        if result.error:
            with self.repository.transaction():
                latest = self.repository.get(claimed.id)
                if latest.state == "resuming":
                    self.repository.advance(latest, "unknown")
        return self.reconcile(claimed.id)

    def reconcile(self, identifier: UUID) -> WorkflowCapabilityOccurrence:
        self.runtime.require_dispatch_boundary()
        value = self.repository.get(identifier)
        if value.state not in ("resuming", "unknown"):
            return value
        invocation = self.capabilities.ledger.get(value.invocation_id)
        trace = str(invocation.command.trace_id)
        instance = self._instance(value.instance_id, trace)
        history = self._activities(instance, trace, finished=True)
        if not any(
            (row.id, row.execution_id, row.node_id, row.activity_type)
            == (value.occurrence_id, value.execution_id, value.node_id, "receiveTask")
            for row in history
        ):
            return value
        assert instance.process_instance_id is not None
        marker = self.engine.completion_marker(instance.process_instance_id, value.marker, trace)
        if (
            marker.error
            or len(marker.records) != 1
            or (marker.records[0].instance_id, marker.records[0].command_id)
            != (instance.process_instance_id, str(value.id))
        ):
            return value
        error: CapabilityError | AccessDeniedError | None = None
        with self.repository.transaction():
            latest = self.repository.get(value.id)
            if latest.state == "resumed":
                return latest
            try:
                current = self.capabilities.require_current(value.invocation_id)
                if current.state != "verified" or self.runtime.instance(instance.id) != instance:
                    raise CapabilityConflict("workflow_result_unverified")
                value = self.repository.advance(latest, "resumed")
            except (CapabilityError, AccessDeniedError) as denied:
                error = denied
        if error is not None:
            raise error
        return value
