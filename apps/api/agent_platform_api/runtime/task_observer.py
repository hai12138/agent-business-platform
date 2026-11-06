from uuid import UUID, uuid4

from .domain import RuntimeConflict, RuntimeValidationError
from .engine import TaskEnginePort
from .task_service import HumanTaskService
from .tasks import HumanTask, TaskObservation


class TaskObserver:
    """Only the worker reads engine task facts. Missing observations never imply completion."""

    def __init__(self, service: HumanTaskService, engine: TaskEnginePort) -> None:
        self.service, self.engine = service, engine

    def synchronize(self, instance_id: UUID) -> tuple[HumanTask, ...]:
        self.service.runtime.require_dispatch_boundary()
        instance = self.service.runtime.instance(instance_id)
        self.service.binding.instance(instance, self.service.runtime)
        if not instance.process_instance_id or instance.workflow_state not in (
            "running",
            "intervention_required",
        ):
            return ()
        trace, offset = uuid4(), 0
        observations: list[TaskObservation] = []
        identifiers: set[str] = set()
        while True:
            result = self.engine.tasks(instance.process_instance_id, str(trace), offset=offset)
            if result.error or result.total is None or result.total > 10000:
                raise RuntimeValidationError("engine_task_observation_unavailable")
            for record in result.records:
                if (
                    record.definition_id != instance.definition_id
                    or record.instance_id != instance.process_instance_id
                    or not record.node_id
                    or record.id in identifiers
                ):
                    raise RuntimeConflict("task_engine_association_mismatch")
                observations.append(
                    TaskObservation(
                        engine_task_id=record.id,
                        process_instance_id=instance.process_instance_id,
                        definition_id=instance.definition_id,
                        node_id=record.node_id,
                    )
                )
                identifiers.add(record.id)
            offset += len(result.records)
            if offset >= result.total:
                break
            if not result.records:
                raise RuntimeValidationError("incomplete_engine_task_page")
        with self.service.tasks.transaction():
            if self.service.runtime.has_pending_instance_command(instance_id):
                return ()
            return tuple(
                self.service.observe(instance_id, observation, trace_id=trace)
                for observation in observations
            )
